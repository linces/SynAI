# -*- coding: utf-8 -*-
"""Stdlib JSON-RPC stdio MCP (Model Context Protocol) server for SynAI.

The MCP transport itself uses Python stdlib only; the `synai` package installs
runtime dependencies (lark, click, networkx, jsonschema, etc.) via pyproject.toml.

Implements JSON-RPC 2.0 over stdin/stdout (newline-delimited) exposing 7 tools:
- synai_export_manifest (in-memory)
- synai_check_graph (writes temporary files via tempfile.TemporaryDirectory())
- synai_route_profile (in-memory)
- synai_blood_check (subprocess: `blood check` / `blood test`, shell=False)
- synai_generate_opencode_config (in-memory)
- synai_validate_effects (in-memory)
- synai_export_blood_stub (in-memory)

Usage:
    python -m synai.mcp_server
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .bridges import (
    export_agent_manifest,
    export_blood_contract_stub,
    generate_opencode_config,
    run_blood_check,
    validate_manifest_effects,
)
from .parse import parse_synai
from .profiles import MODEL_PROFILES, resolve_model
from .weave import build_synai
from .weaver import weave_linker

SERVER_INFO = {"name": "synai-mcp", "version": "1.15.1"}
PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "synai_export_manifest",
        "description": "Export a SynAI .synai source string or AST JSON to portable synai-agent-manifest/v1 with explicit needs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Raw .synai DSL source or JSON AST string."},
                "project_name": {"type": "string", "default": "synai-pipeline"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "synai_check_graph",
        "description": "Validate a SynAI .synai source or AST JSON and check for DAG cycles without calling any LLM.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "Raw .synai DSL source or JSON AST string."},
            },
            "required": ["source"],
        },
    },
    {
        "name": "synai_route_profile",
        "description": "Resolve a semantic SynAI model profile (best-coder, best-reasoner, best-fast, best-free, best-local, auto).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "default": "best-free"},
            },
        },
    },
    {
        "name": "synai_blood_check",
        "description": "Run `blood check` or `blood test` safely (shell=False) on a target path.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_path": {"type": "string"},
                "mode": {"type": "string", "enum": ["check", "test"], "default": "check"},
                "allowed_roots": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of directories constraining target_path against traversal.",
                },
            },
            "required": ["target_path"],
        },
    },
    {
        "name": "synai_generate_opencode_config",
        "description": "Return an opencode.jsonc snippet for the local SynAI MCP stdio server (OpenCode V2 default, V1 optional).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schema_version": {
                    "type": "string",
                    "enum": ["v2", "v1"],
                    "default": "v2",
                    "description": "OpenCode config schema version ('v2' uses mcp.servers.synai; 'v1' uses legacy mcp.synai.enabled).",
                },
                "enabled": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "synai_validate_effects",
        "description": "Validate least-privilege declared effects (`needs`) and optional verifier DAG gates across all agents in a SynAI manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "allowed_effects": {"type": "array", "items": {"type": "string"}, "default": ["llm"]},
                "require_verifier_before": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": [],
                    "description": "Optional protected effects (e.g. fs:write, shell) requiring all paths to pass through a verifier node.",
                },
                "no_privilege_escalation": {
                    "type": "boolean",
                    "default": False,
                    "description": "Reject downstream edges granting wider effects than the caller unless approval_gate is set.",
                },
            },
            "required": ["source"],
        },
    },
    {
        "name": "synai_export_blood_stub",
        "description": "Generate a clean-room .blood contract stub from a SynAI pipeline manifest.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "project_name": {"type": "string", "default": "synai_bridge"},
            },
            "required": ["source"],
        },
    },
]


def _load_ast_from_source(raw: str) -> Dict[str, Any]:
    txt = str(raw or "").strip()
    if not txt:
        raise ValueError("source must not be empty.")
    if txt.startswith("{"):
        parsed = json.loads(txt)
        return parsed.get("validated_ast", parsed)
    ast = parse_synai(txt)
    return build_synai(ast)


def _call_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "synai_export_manifest":
        ast = _load_ast_from_source(str(args.get("source") or ""))
        return export_agent_manifest(ast, project_name=str(args.get("project_name") or "synai-pipeline"))

    if name == "synai_check_graph":
        ast = _load_ast_from_source(str(args.get("source") or ""))
        with tempfile.TemporaryDirectory() as tmpdir:
            summary = weave_linker(ast, str(Path(tmpdir) / "check.synx"))
            linked = json.loads((Path(tmpdir) / "check_linked.synx").read_text(encoding="utf-8"))
        return {
            "ok": True,
            "summary": summary,
            "nodes": linked["metadata"]["nodes"],
            "edges": linked["metadata"]["edges"],
            "version": linked["metadata"]["version"],
        }

    if name == "synai_route_profile":
        prof = str(args.get("profile") or "best-free").strip()
        return {
            "profile": prof,
            "resolved": resolve_model(prof),
            "available_profiles": sorted(MODEL_PROFILES.keys()),
        }

    if name == "synai_blood_check":
        roots_raw = args.get("allowed_roots")
        allowed_roots = tuple(str(r) for r in roots_raw if str(r).strip()) if isinstance(roots_raw, list) and roots_raw else None
        return run_blood_check(
            str(args.get("target_path") or "."),
            mode=str(args.get("mode") or "check"),
            allowed_roots=allowed_roots,
        )

    if name == "synai_generate_opencode_config":
        schema_ver = str(args.get("schema_version") or "v2")
        enabled_flag = bool(args.get("enabled", True))
        return {"opencode_jsonc": generate_opencode_config(enabled=enabled_flag, schema_version=schema_ver)}

    if name == "synai_validate_effects":
        ast = _load_ast_from_source(str(args.get("source") or ""))
        man = export_agent_manifest(ast)
        allowed = tuple(args.get("allowed_effects") or ["llm"])
        req_ver = tuple(args.get("require_verifier_before") or ())
        no_esc = bool(args.get("no_privilege_escalation", False))
        return validate_manifest_effects(
            man,
            allowed_effects=allowed,
            require_verifier_before=req_ver,
            no_privilege_escalation=no_esc,
        )

    if name == "synai_export_blood_stub":
        ast = _load_ast_from_source(str(args.get("source") or ""))
        man = export_agent_manifest(ast, project_name=str(args.get("project_name") or "synai_bridge"))
        return {"blood_stub": export_blood_contract_stub(man)}

    raise ValueError(f"Unknown tool: {name}")


def handle_rpc_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Pure JSON-RPC 2.0 request handler (unit-testable offline)."""
    if not isinstance(req, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method = str(req.get("method") or "")
    req_id = req.get("id")
    raw_params = req.get("params")
    if raw_params is not None and not isinstance(raw_params, dict):
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid params: expected object"}}
    params = raw_params or {}

    if method == "notifications/initialized":
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        t_name = str(params.get("name") or "")
        t_args = params.get("arguments", {})
        if not isinstance(t_args, dict):
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid params: arguments must be an object"}}
        try:
            data = _call_tool(t_name, t_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> None:
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except json.JSONDecodeError:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_rpc_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
