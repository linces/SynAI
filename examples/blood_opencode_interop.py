# -*- coding: utf-8 -*-
"""Offline executable example: SquadRegistry + Blood/OpenCode interoperability bridge.

Runs with zero API keys and zero external network calls:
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
    export_agent_manifest,
    generate_agent_skill_md,
    generate_opencode_config,
    import_agent_manifest,
    run_blood_check,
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

    print("=== SQUAD REGISTRY (safe llm-only agents) ===")
    safe_agents = registry.route_by_capability("plan", allowed_effects=("llm",))
    print([m.identity.name for m in safe_agents])

    print("\n=== PORTABLE MANIFEST (synai-agent-manifest/v1) ===")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))

    print("\n=== ROUND-TRIP IMPORT DECLARATIONS ===")
    print(len(rebuilt_ast["declarations"]), "declarations rebuilt")

    print("\n=== OPENCODE CONFIG SNIPPET ===")
    print(generate_opencode_config())

    print("\n=== SKILL.MD PREVIEW (first 6 lines) ===")
    print("\n".join(generate_agent_skill_md().splitlines()[:6]))

    print("\n=== BLOOD CHECK (graceful if CLI absent) ===")
    print(json.dumps(run_blood_check(ROOT), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
