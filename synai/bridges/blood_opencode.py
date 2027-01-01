# -*- coding: utf-8 -*-
"""Clean-room interoperability bridge between SynAI, Blood, and OpenCode.

Zero external code is copied. This module exchanges strictly declarative JSON
manifests, SKILL.md agent instructions, OpenCode MCP/command stubs, and safe
subprocess invocations of `blood check` / `blood test` (shell=False).

Public references:
- Blood (MIT, Anomaly): https://github.com/anomalyco/blood
- OpenCode (Anomaly): https://opencode.ai | https://github.com/opencode-ai/opencode
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


MANIFEST_SCHEMA = "synai-agent-manifest/v1"


def _infer_effects(agent_props: Dict[str, Any]) -> List[str]:
    explicit = agent_props.get("needs")
    if isinstance(explicit, list) and explicit:
        return [str(x).strip().lower() for x in explicit if str(x).strip()]
    effects = ["llm"]
    caps = " ".join(str(c).lower() for c in (agent_props.get("capabilities") or []))
    if any(k in caps for k in ("file", "fs", "read", "write", "repo")):
        effects.append("fs")
    if any(k in caps for k in ("http", "web", "api", "fetch", "search")):
        effects.append("network")
    if any(k in caps for k in ("mcp", "tool")):
        effects.append("mcp")
    if any(k in caps for k in ("check", "test", "build", "shell", "blood")):
        effects.append("shell")
    return effects


def export_agent_manifest(ast: Dict[str, Any], *, project_name: str = "synai-pipeline") -> Dict[str, Any]:
    """Exports a SynAI AST into a portable JSON manifest with explicit `needs` boundaries."""
    if not isinstance(ast, dict) or "declarations" not in ast:
        raise ValueError("Invalid SynAI AST: missing 'declarations'.")

    agents: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    workflows: List[str] = []

    for decl in ast.get("declarations") or []:
        if decl.get("type") != "Orchestrator":
            continue
        orch_name = str(decl.get("name") or project_name)
        for block in decl.get("blocks") or []:
            btype = block.get("type")
            if btype == "AgentsBlock":
                for ag in block.get("agents") or []:
                    props = ag.get("properties") or {}
                    agents.append(
                        {
                            "id": str(ag.get("id") or ""),
                            "orchestrator": orch_name,
                            "agent_type": str(ag.get("agent_type") or "LLM"),
                            "model": str(props.get("model") or "auto"),
                            "capabilities": list(props.get("capabilities") or []),
                            "needs": _infer_effects(props),
                        }
                    )
            elif btype == "Workflow":
                wf_name = str(block.get("name") or "default")
                workflows.append(wf_name)
                for stmt in block.get("statements") or []:
                    if stmt.get("type") == "Connect":
                        edges.append(
                            {
                                "workflow": wf_name,
                                "from": str(stmt.get("from") or ""),
                                "to": str(stmt.get("to") or ""),
                                "options": dict(stmt.get("options") or {}),
                            }
                        )

    return {
        "schema": MANIFEST_SCHEMA,
        "project": project_name,
        "interop_targets": ["opencode", "blood-cli"],
        "agents": agents,
        "workflows": workflows,
        "edges": edges,
        "notes": "Explicit 'needs' declare external effects for least-privilege review and mock testing.",
    }


def import_agent_manifest(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Converts a portable `synai-agent-manifest/v1` back into a SynAI AST structure."""
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"Expected manifest schema '{MANIFEST_SCHEMA}'.")

    project = str(manifest.get("project") or "imported-pipeline")
    agents_decl = []
    for ag in manifest.get("agents") or []:
        ag_id = str(ag.get("id") or "").strip()
        if not ag_id:
            continue
        agents_decl.append(
            {
                "id": ag_id,
                "agent_type": str(ag.get("agent_type") or "LLM"),
                "properties": {
                    "model": str(ag.get("model") or "auto"),
                    "capabilities": list(ag.get("capabilities") or []),
                    "needs": list(ag.get("needs") or ["llm"]),
                },
            }
        )

    wf_map: Dict[str, List[Dict[str, Any]]] = {}
    for edge in manifest.get("edges") or []:
        wf_name = str(edge.get("workflow") or "default")
        wf_map.setdefault(wf_name, []).append(
            {
                "type": "Connect",
                "from": str(edge.get("from") or ""),
                "to": str(edge.get("to") or ""),
                "options": dict(edge.get("options") or {}),
            }
        )

    blocks: List[Dict[str, Any]] = [{"type": "AgentsBlock", "agents": agents_decl}]
    for wf_name, stmts in wf_map.items():
        blocks.append({"type": "Workflow", "name": wf_name, "statements": stmts})

    default_wf = next(iter(wf_map.keys()), (manifest.get("workflows") or ["default"])[0])
    return {
        "declarations": [
            {"type": "Orchestrator", "name": project, "blocks": blocks},
            {"type": "Run", "orchestrator": project, "workflow": default_wf},
        ]
    }


def generate_opencode_config(
    *,
    synai_command: str = "synai-mcp",
    mcp_command: Optional[List[str]] = None,
    enabled: bool = True,
) -> str:
    """Returns a minimal OpenCode (`opencode.jsonc`) snippet invoking the local SynAI MCP stdio server."""
    cmd = mcp_command or ["python", "-m", "synai.mcp_server"]
    payload = {
        "$schema": "https://opencode.ai/config.json",
        "agent": {
            "synai-orchestrator": {
                "description": "Runs declarative SynAI multi-LLM workflows and exports explicit effect manifests.",
                "mode": "subagent",
            }
        },
        "mcp": {
            "synai": {
                "type": "local",
                "command": cmd,
                "enabled": bool(enabled),
                "comment": f"Local stdio MCP server ({synai_command}).",
            }
        },
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def generate_agent_skill_md(*, project_name: str = "SynAI") -> str:
    """Generates a compact SKILL.md manual for coding agents (OpenCode, Blood agents, etc.)."""
    return f"""---
name: synai-orchestrator
description: Orchestrate declarative multi-LLM workflows with explicit effect boundaries and fallback cascades.
---

# {project_name} Agent Skill

## Core Flow
1. Parse and validate a `.synai` pipeline before running live calls.
2. Link DAG with `weave_linker` (rejects cycles automatically).
3. Export a portable manifest (`synai-agent-manifest/v1`) and review each agent's declared `needs` (`llm`, `fs`, `network`, `clock`, `mcp`, `shell`).
4. Prefer semantic model profiles (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-local`) over hardcoded model IDs.
5. Never commit `.env` or API keys.

## Interoperating with Blood CLI
- Blood builds/checks systems modules (`blood check`, `blood test`).
- SynAI orchestrates LLM reasoning and routes across 9 providers with fallback.
- Combine them via `run_blood_check(path)` as a deterministic verification gate after code generation.
"""


def run_blood_check(
    target_path: str | Path,
    *,
    mode: str = "check",
    timeout_sec: int = 30,
    runner: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Safely invokes `blood check` or `blood test` without a shell (shell=False).

    Returns a structured dictionary even when `blood` is not installed locally.
    """
    if mode not in ("check", "test"):
        raise ValueError("mode must be 'check' or 'test'.")
    target = str(Path(target_path))
    cmd: Tuple[str, ...] = ("blood", mode, target)

    if runner is not None:
        proc = runner(list(cmd), capture_output=True, text=True, timeout=timeout_sec, shell=False)
        rc = int(getattr(proc, "returncode", 1))
        return {
            "ok": rc == 0,
            "mode": mode,
            "command": list(cmd),
            "returncode": rc,
            "stdout": str(getattr(proc, "stdout", "") or "").strip()[:2000],
            "stderr": str(getattr(proc, "stderr", "") or "").strip()[:2000],
        }

    try:
        proc = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            shell=False,
        )
        return {
            "ok": proc.returncode == 0,
            "mode": mode,
            "command": list(cmd),
            "returncode": proc.returncode,
            "stdout": (proc.stdout or "").strip()[:2000],
            "stderr": (proc.stderr or "").strip()[:2000],
        }
    except FileNotFoundError:
        return {
            "ok": False,
            "mode": mode,
            "command": list(cmd),
            "status": "blood_not_installed",
            "message": "Install Blood from https://github.com/anomalyco/blood to enable native checks.",
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "mode": mode,
            "command": list(cmd),
            "status": "timeout",
            "message": f"blood {mode} timed out after {timeout_sec}s.",
        }
