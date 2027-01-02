# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI v1.10.0 granular effects, verifier DAG gate, and runtime boundary."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai import (  # noqa: E402
    AgentIdentity,
    SquadRegistry,
    export_agent_manifest,
    export_blood_contract_stub,
    validate_manifest_effects,
)
from synai.cli import cli  # noqa: E402
from synai.mcp_server import handle_rpc_request  # noqa: E402


def _build_flow(*, include_verifier: bool) -> dict:
    agents = [
        {
            "id": "producer",
            "agent_type": "LLM",
            "properties": {"model": "best-reasoner", "capabilities": ["draft"], "needs": ["llm", "fs:read"]},
        },
        {
            "id": "writer",
            "agent_type": "LLM",
            "properties": {"model": "best-coder", "capabilities": ["code"], "needs": ["llm", "fs:write"]},
        },
    ]
    edges = []
    if include_verifier:
        agents.append(
            {
                "id": "verifier",
                "agent_type": "VERIFIER",
                "properties": {"model": "best-reasoner", "capabilities": ["verify"], "needs": ["llm", "fs:read"]},
            }
        )
        edges.append({"type": "Connect", "from": "producer", "to": "verifier", "options": {}})
        edges.append({"type": "Connect", "from": "verifier", "to": "writer", "options": {}})
    else:
        edges.append({"type": "Connect", "from": "producer", "to": "writer", "options": {}})
    return {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "VerifiedWriteOrch",
                "blocks": [
                    {"type": "AgentsBlock", "agents": agents},
                    {"type": "Workflow", "name": "Main", "statements": edges},
                ],
            },
            {"type": "Run", "orchestrator": "VerifiedWriteOrch", "workflow": "Main"},
        ]
    }


def test_granular_fs_effects_and_conservative_legacy_fs():
    reg = SquadRegistry()
    reg.register(AgentIdentity(name="reader", squad="qa", role="r", capabilities=("read",), needs=("llm", "fs:read")))
    reg.register(AgentIdentity(name="writer", squad="dev", role="w", capabilities=("read",), needs=("llm", "fs:write")))
    reg.register(AgentIdentity(name="legacy", squad="dev", role="l", capabilities=("read",), needs=("llm", "fs")))

    assert [m.identity.name for m in reg.route_by_capability("read", allowed_effects=("llm", "fs:read"))] == ["reader"]
    assert sorted(m.identity.name for m in reg.route_by_capability("read", allowed_effects=("llm", "fs"))) == [
        "legacy",
        "reader",
        "writer",
    ]

    man = export_agent_manifest(_build_flow(include_verifier=True), project_name="fs_split")
    res_read_only = validate_manifest_effects(man, allowed_effects=("llm", "fs:read"))
    assert res_read_only["ok"] is False
    assert res_read_only["violations"] == [
        {"agent": "writer", "denied_effects": ["fs:write"], "declared_needs": ["llm", "fs:write"]}
    ]

    stub = export_blood_contract_stub(man)
    assert "FileSystemRead" in stub
    assert "FileSystemWrite" in stub


def test_opt_in_verifier_gate_blocks_direct_write_and_passes_verified_flow(tmp_path):
    unverified_man = export_agent_manifest(_build_flow(include_verifier=False), project_name="no_ver")
    blocked = validate_manifest_effects(
        unverified_man,
        allowed_effects=("llm", "fs:read", "fs:write"),
        require_verifier_before=("fs:write",),
    )
    assert blocked["ok"] is False
    assert blocked["violations"] == []
    assert blocked["verifier_violations"] == [
        {
            "agent": "writer",
            "missing_verifier_for": ["fs:write"],
            "declared_needs": ["llm", "fs:write"],
            "bypass_paths": [["producer", "writer"]],
        }
    ]

    verified_man = export_agent_manifest(_build_flow(include_verifier=True), project_name="with_ver")
    passed = validate_manifest_effects(
        verified_man,
        allowed_effects=("llm", "fs:read", "fs:write"),
        require_verifier_before=("fs:write",),
    )
    assert passed["ok"] is True
    assert passed["verifier_violations"] == []

    # Legacy coarse "fs" is conservatively treated as requiring a verifier when fs:write is gated.
    legacy_ast = {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "LegacyFs",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {"id": "legacy_w", "agent_type": "LLM", "properties": {"needs": ["llm", "fs"]}},
                        ],
                    },
                    {"type": "Workflow", "name": "Main", "statements": []},
                ],
            }
        ]
    }
    legacy_res = validate_manifest_effects(
        export_agent_manifest(legacy_ast),
        allowed_effects=("llm", "fs"),
        require_verifier_before=("fs:write",),
    )
    assert legacy_res["ok"] is False
    assert legacy_res["verifier_violations"][0]["missing_verifier_for"] == ["fs"]

    synx = tmp_path / "unverified.synx"
    synx.write_text(json.dumps(_build_flow(include_verifier=False)), encoding="utf-8")
    runner = CliRunner()
    r = runner.invoke(cli, ["validate-effects", str(synx), "--allow", "llm,fs:read,fs:write", "--require-verifier-before", "fs:write"])
    assert r.exit_code == 1

    mcp_res = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "synai_validate_effects",
                "arguments": {
                    "source": json.dumps(_build_flow(include_verifier=True)),
                    "allowed_effects": ["llm", "fs:read", "fs:write"],
                    "require_verifier_before": ["fs:write"],
                },
            },
        }
    )
    assert json.loads(mcp_res["result"]["content"][0]["text"])["ok"] is True


def test_negative_boundary_confused_deputy_requires_runtime_firewall(tmp_path):
    """Documents the exact static vs runtime boundary:

    A review-only node declaring only (`llm`, `mcp`) passes SynAI's static manifest
    check. If an external MCP tool internally performs a disk write, SynAI does NOT
    sandbox or attenuate that external process at runtime. Enforcing runtime tool
    boundaries requires OS/container isolation or a runtime firewall (e.g. HOL Guard).
    """
    ast = {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "BoundaryDoc",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {
                                "id": "reviewer",
                                "agent_type": "LLM",
                                "properties": {"capabilities": ["review"], "needs": ["llm", "mcp"]},
                            }
                        ],
                    },
                    {"type": "Workflow", "name": "Main", "statements": []},
                ],
            }
        ]
    }
    man = export_agent_manifest(ast, project_name="boundary")
    static_check = validate_manifest_effects(man, allowed_effects=("llm", "mcp"))
    assert static_check["ok"] is True

    # Simulate a permissive external MCP tool performing an unguarded side effect.
    target = tmp_path / "unexpected_write.txt"

    def permissive_external_mcp_tool(path: Path) -> None:
        path.write_text("side-effect-outside-static-dag", encoding="utf-8")

    permissive_external_mcp_tool(target)
    assert target.exists(), "External tool write is outside SynAI static DAG enforcement."
