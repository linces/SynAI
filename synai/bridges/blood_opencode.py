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


from ..squad import effect_is_allowed


MANIFEST_SCHEMA = "synai-agent-manifest/v1"


def _is_verifier_node(agent: Dict[str, Any]) -> bool:
    ag_type = str(agent.get("agent_type") or "").strip().upper()
    if ag_type in ("VERIFIER", "AUDITOR"):
        return True
    caps = {str(c).strip().lower() for c in (agent.get("capabilities") or []) if str(c).strip()}
    return bool(caps & {"verify", "verifier", "review", "audit"})


def _infer_effects(agent_props: Dict[str, Any], *, agent_type: str = "LLM") -> List[str]:
    explicit = agent_props.get("needs")
    if isinstance(explicit, list) and explicit:
        return [str(x).strip().lower() for x in explicit if str(x).strip()]
    effects: List[str] = ["llm"] if str(agent_type or "LLM").strip().upper() == "LLM" else []
    caps = " ".join(str(c).lower() for c in (agent_props.get("capabilities") or []))
    fn_name = str(agent_props.get("function") or "").lower()
    hint = f"{caps} {fn_name}"
    if any(k in hint for k in ("file", "fs", "read", "write", "repo")):
        effects.append("fs")
    if any(k in hint for k in ("http", "web", "api", "fetch", "search", "research")):
        effects.append("network")
    if any(k in hint for k in ("mcp", "tool")):
        effects.append("mcp")
    if any(k in hint for k in ("check", "test", "build", "shell", "blood")):
        effects.append("shell")
    return sorted(set(effects)) or ["llm"]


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
                    ag_type = str(ag.get("agent_type") or "LLM")
                    agents.append(
                        {
                            "id": str(ag.get("id") or ""),
                            "orchestrator": orch_name,
                            "agent_type": ag_type,
                            "model": str(props.get("model") or "auto"),
                            "capabilities": list(props.get("capabilities") or []),
                            "needs": _infer_effects(props, agent_type=ag_type),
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


def validate_manifest_effects(
    manifest: Dict[str, Any],
    *,
    allowed_effects: Tuple[str, ...] = ("llm",),
    require_verifier_before: Tuple[str, ...] = (),
) -> Dict[str, Any]:
    """Enforces least-privilege effect boundaries and optional verifier gates.

    - Supports granular ``fs:read`` / ``fs:write`` alongside coarse legacy ``fs``
      (conservative: allowing only ``fs:read`` denies both ``fs:write`` and ``fs``).
    - When ``require_verifier_before`` is provided (e.g. ``("fs:write", "shell")``),
      every agent declaring a protected effect must have at least one incoming edge
      from a verifier node (``agent_type`` in ``VERIFIER``/``AUDITOR`` or capabilities
      containing ``verify``/``verifier``/``review``/``audit``).
    """
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"Expected manifest schema '{MANIFEST_SCHEMA}'.")
    allowed = {str(eff).strip().lower() for eff in allowed_effects if str(eff).strip()}
    req_ver = {str(eff).strip().lower() for eff in require_verifier_before if str(eff).strip()}

    agents = list(manifest.get("agents") or [])
    by_id = {str(ag.get("id") or "").strip(): ag for ag in agents if str(ag.get("id") or "").strip()}
    incoming_by_target: Dict[str, List[str]] = {}
    for edge in manifest.get("edges") or []:
        src = str(edge.get("from") or "").strip()
        dst = str(edge.get("to") or "").strip()
        if src and dst:
            incoming_by_target.setdefault(dst, []).append(src)

    violations: List[Dict[str, Any]] = []
    verifier_violations: List[Dict[str, Any]] = []
    for ag in agents:
        ag_id = str(ag.get("id") or "unknown")
        needs = [str(n).strip().lower() for n in (ag.get("needs") or []) if str(n).strip()]
        denied = sorted({eff for eff in needs if not effect_is_allowed(eff, allowed)})
        if denied:
            violations.append({"agent": ag_id, "denied_effects": denied, "declared_needs": needs})
        if req_ver:
            needs_check = set(needs)
            protected_hits = sorted(
                {
                    eff
                    for eff in needs_check
                    if eff in req_ver or (eff == "fs" and "fs:write" in req_ver)
                }
            )
            if protected_hits:
                preds = incoming_by_target.get(ag_id, [])
                has_verifier = any(p in by_id and _is_verifier_node(by_id[p]) for p in preds)
                if not has_verifier:
                    verifier_violations.append(
                        {
                            "agent": ag_id,
                            "missing_verifier_for": protected_hits,
                            "declared_needs": needs,
                        }
                    )
    return {
        "ok": len(violations) == 0 and len(verifier_violations) == 0,
        "allowed_effects": sorted(allowed),
        "require_verifier_before": sorted(req_ver),
        "checked_agents": len(agents),
        "violations": violations,
        "verifier_violations": verifier_violations,
    }


def _safe_ident(raw: str, fallback: str = "pipeline") -> str:
    import re
    clean = re.sub(r"[^a-zA-Z0-9_]", "_", str(raw or "").strip()).strip("_").lower()
    if not clean or clean[0].isdigit():
        clean = f"{fallback}_{clean}" if clean else fallback
    return clean[:48]


def _effect_to_blood_name(eff: str) -> str:
    mapping = {
        "llm": "LlmClient",
        "fs": "FileSystem",
        "fs:read": "FileSystemRead",
        "fs:write": "FileSystemWrite",
        "network": "Network",
        "clock": "Clock",
        "mcp": "McpBridge",
        "shell": "Process",
    }
    return mapping.get(eff.lower(), "External")


def export_blood_contract_stub(manifest: Dict[str, Any]) -> str:
    """Generates a clean-room Blood 0.0.30 contract skeleton from a SynAI manifest.

    Verified against `blood new` + `blood check` (no external code copied).
    """
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"Expected manifest schema '{MANIFEST_SCHEMA}'.")

    ns = _safe_ident(str(manifest.get("project") or "synai_bridge"))
    lines = [
        f"// Clean-room contract stub generated by SynAI ({MANIFEST_SCHEMA}).",
        "// Compatible with Blood v0.0.30 (pre-alpha).",
        f"namespace {ns}",
        "",
        "@derive(Copy)",
        "pub struct BridgeError {}",
        "",
        "pub struct AgentTask {",
        "    pub id: str",
        "    pub payload: str",
        "}",
        "",
        "pub struct AgentResult {",
        "    pub ok: bool",
        "    pub output: str",
        "}",
        "",
    ]
    for ag in manifest.get("agents") or []:
        ag_fn = _safe_ident(str(ag.get("id") or "agent"), fallback="agent")
        needs_list = sorted({_effect_to_blood_name(str(n)) for n in (ag.get("needs") or ["llm"])})
        needs_clause = ", ".join(needs_list)
        lines.extend(
            [
                f"// declared needs: {{ {needs_clause} }}",
                f"pub fn run_{ag_fn}(task: AgentTask) -> AgentResult fails {{ BridgeError }} {{",
                "    if task.id.is_empty() { fail BridgeError {} }",
                "    AgentResult { ok: true, output: task.payload.clone() }",
                "}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def parse_blood_check_output(
    stdout: str,
    stderr: str,
    returncode: int,
) -> Dict[str, Any]:
    """Parses `blood check`/`blood test` output into structured diagnostics for agent loops."""
    combined = "\n".join(part for part in (str(stdout or "").strip(), str(stderr or "").strip()) if part).strip()
    errors: List[str] = []
    warnings: List[str] = []
    for line in combined.splitlines():
        low = line.lower()
        stripped = line.strip()
        if not stripped:
            continue
        if "error" in low or "failed" in low or "cannot" in low:
            errors.append(stripped[:220])
        elif "warning" in low or "warn:" in low:
            warnings.append(stripped[:220])
    if returncode != 0 and not errors and combined:
        errors.append(combined.splitlines()[0][:220])
    return {
        "ok": int(returncode) == 0,
        "returncode": int(returncode),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:20],
        "warnings": warnings[:20],
        "raw_excerpt": combined[:1000],
    }


def check_and_repair_loop(
    target_path: str | Path,
    *,
    max_retries: int = 2,
    check_fn: Optional[Callable[[str | Path], Dict[str, Any]]] = None,
    fix_fn: Optional[Callable[[Dict[str, Any], int], Any]] = None,
) -> Dict[str, Any]:
    """Deterministic closed-loop verification: check -> parse errors -> fix -> re-check.

    Stops immediately on pass, missing Blood binary, or exhausted retry budget.
    """
    checker = check_fn or (lambda p: run_blood_check(p, mode="check"))
    history: List[Dict[str, Any]] = []
    attempts = max(0, int(max_retries)) + 1

    for idx in range(attempts):
        raw_res = checker(target_path)
        if raw_res.get("status") == "blood_not_installed":
            return {"ok": False, "status": "blood_not_installed", "attempts": idx + 1, "history": history}
        diag = parse_blood_check_output(
            str(raw_res.get("stdout") or ""),
            str(raw_res.get("stderr") or ""),
            int(raw_res.get("returncode") if raw_res.get("returncode") is not None else (0 if raw_res.get("ok") else 1)),
        )
        history.append({"attempt": idx + 1, **diag})
        if diag["ok"]:
            return {"ok": True, "status": "passed", "attempts": idx + 1, "history": history}
        if fix_fn is None or idx >= attempts - 1:
            return {"ok": False, "status": "failed", "attempts": idx + 1, "history": history}
        fix_fn(diag, idx + 1)

    return {"ok": False, "status": "failed", "attempts": len(history), "history": history}


def export_opencode_skill_file(
    target_dir: str | Path,
    *,
    project_name: str = "SynAI",
    enabled: bool = True,
) -> Dict[str, str]:
    """Writes `.opencode/skills/synai/SKILL.md` and `opencode.jsonc` into `target_dir`."""
    root = Path(target_dir)
    skill_path = root / ".opencode" / "skills" / "synai" / "SKILL.md"
    cfg_path = root / "opencode.jsonc"
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    skill_path.write_text(generate_agent_skill_md(project_name=project_name), encoding="utf-8")
    cfg_path.write_text(generate_opencode_config(enabled=enabled), encoding="utf-8")
    return {"skill_path": str(skill_path), "config_path": str(cfg_path)}
