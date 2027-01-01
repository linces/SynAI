# -*- coding: utf-8 -*-
"""Offline executable example for SynAI v1.10.0 (zero API keys, zero network calls).

Demonstrates:
- SquadRegistry + bounded MemoryBuffer + allowed_effects filtering
- Portable synai-agent-manifest/v1 export & round-trip import
- Least-privilege effect validation (`validate_manifest_effects`)
- Clean-room Blood contract stub generation (`export_blood_contract_stub`)
- Closed-loop `check_and_repair_loop` with mocked diagnostics
- OpenCode MCP config & SKILL.md preview

Run:
    python examples/blood_opencode_interop.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from synai import (
    AgentIdentity,
    SquadRegistry,
    check_and_repair_loop,
    export_agent_manifest,
    export_blood_contract_stub,
    generate_agent_skill_md,
    generate_opencode_config,
    import_agent_manifest,
    run_blood_check,
    validate_manifest_effects,
)


def main() -> None:
    registry = SquadRegistry()
    registry.register(
        AgentIdentity(
            name="planner",
            squad="core",
            role="architect",
            mission="Break tasks into small verifiable steps.",
            capabilities=("plan", "review"),
            needs=("llm",),
            model_profile="best-reasoner",
        )
    )
    registry.register(
        AgentIdentity(
            name="builder",
            squad="core",
            role="developer",
            mission="Implement safe changes and run native checks.",
            capabilities=("code", "check"),
            needs=("llm", "fs", "shell"),
            model_profile="best-coder",
        )
    )

    sample_ast = {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "SynAI_Blood_Flow",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {
                                "id": "planner",
                                "agent_type": "LLM",
                                "properties": {"model": "best-reasoner", "capabilities": ["plan"]},
                            },
                            {
                                "id": "builder",
                                "agent_type": "LLM",
                                "properties": {"model": "best-coder", "capabilities": ["code", "check"]},
                            },
                        ],
                    },
                    {
                        "type": "Workflow",
                        "name": "PlanAndVerify",
                        "statements": [
                            {"type": "Connect", "from": "planner", "to": "builder", "options": {"async": False}}
                        ],
                    },
                ],
            },
            {"type": "Run", "orchestrator": "SynAI_Blood_Flow", "workflow": "PlanAndVerify"},
        ]
    }

    manifest = export_agent_manifest(sample_ast, project_name="SynAI_Blood_Flow")
    rebuilt_ast = import_agent_manifest(manifest)

    print("=== SQUAD REGISTRY (llm-only safe agents) ===")
    print([m.identity.name for m in registry.route_by_capability("plan", allowed_effects=("llm",))])

    print("\n=== EFFECT POLICY CHECK (llm-only vs llm+shell) ===")
    print("llm-only:", validate_manifest_effects(manifest, allowed_effects=("llm",))["ok"])
    print("llm+shell:", validate_manifest_effects(manifest, allowed_effects=("llm", "shell"))["ok"])

    print("\n=== BLOOD CONTRACT STUB (.blood) ===")
    print(export_blood_contract_stub(manifest))

    print("=== CLOSED REPAIR LOOP (mocked fail -> fix -> pass) ===")
    attempts = {"count": 0}

    def fake_check(_path):
        attempts["count"] += 1
        if attempts["count"] == 1:
            return {"ok": False, "returncode": 1, "stdout": "error: missing field", "stderr": ""}
        return {"ok": True, "returncode": 0, "stdout": "check passed", "stderr": ""}

    loop_res = check_and_repair_loop(
        ROOT,
        max_retries=2,
        check_fn=fake_check,
        fix_fn=lambda diag, n: print(f"  fix attempt {n} for {diag['error_count']} error(s)"),
    )
    print(json.dumps({"ok": loop_res["ok"], "attempts": loop_res["attempts"], "status": loop_res["status"]}))

    print("\n=== ROUND-TRIP DECLARATIONS ===")
    print(len(rebuilt_ast["declarations"]), "declarations rebuilt")

    print("\n=== OPENCODE CONFIG SNIPPET (enabled=true) ===")
    print(generate_opencode_config(enabled=True))

    print("\n=== SKILL.MD PREVIEW (first 5 lines) ===")
    print("\n".join(generate_agent_skill_md().splitlines()[:5]))

    print("\n=== REAL BLOOD CHECK (graceful if CLI absent) ===")
    print(json.dumps(run_blood_check(ROOT), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
