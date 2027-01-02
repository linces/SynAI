# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI v1.7.0 consolidation and Blood/OpenCode bridge."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai import (  # noqa: E402
    AgentIdentity,
    MemoryBuffer,
    NvidiaDriver,
    SquadRegistry,
    export_agent_manifest,
    generate_agent_skill_md,
    generate_opencode_config,
    import_agent_manifest,
    run_blood_check,
    weave_linker,
)


def _sample_ast(*, cyclic: bool = False):
    stmts = [{"type": "Connect", "from": "planner", "to": "builder", "options": {"async": False}}]
    if cyclic:
        stmts.append({"type": "Connect", "from": "builder", "to": "planner", "options": {}})
    return {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "DemoOrch",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {"id": "planner", "agent_type": "LLM", "properties": {"model": "best-reasoner", "capabilities": ["plan"]}},
                            {"id": "builder", "agent_type": "LLM", "properties": {"model": "best-coder", "capabilities": ["code", "check"]}},
                        ],
                    },
                    {"type": "Workflow", "name": "Main", "statements": stmts},
                ],
            },
            {"type": "Run", "orchestrator": "DemoOrch", "workflow": "Main"},
        ]
    }


def test_weaver_detects_cycles_and_exports_links(tmp_path):
    with pytest.raises(ValueError, match="Cycles detected"):
        weave_linker(_sample_ast(cyclic=True), str(tmp_path / "cyclic.synx"))

    src = tmp_path / "ok.synx"
    res = weave_linker(_sample_ast(cyclic=False), str(src))
    assert "2 nodes" in res
    linked = json.loads((tmp_path / "ok_linked.synx").read_text(encoding="utf-8"))
    assert linked["metadata"]["version"] == "1.15.1"
    assert "links" in linked["graph"]
    assert len(linked["graph"]["links"]) == 1


def test_squad_registry_bounded_memory_and_effect_filter():
    mem = MemoryBuffer(max_items=2)
    mem.push("a")
    mem.push("b")
    mem.push("c")
    assert mem.snapshot() == ["b", "c"]

    reg = SquadRegistry()
    reg.register(AgentIdentity(name="rev", squad="qa", role="reviewer", capabilities=("review",), needs=("llm",)))
    reg.register(AgentIdentity(name="ops", squad="infra", role="runner", capabilities=("review",), needs=("llm", "shell")))
    assert [m.identity.name for m in reg.route_by_capability("review", allowed_effects=("llm",))] == ["rev"]
    assert NvidiaDriver is not None

    with pytest.raises(ValueError, match="Unsupported effect"):
        AgentIdentity(name="bad", squad="qa", role="x", needs=("root_magic",))


def test_blood_opencode_bridge_roundtrip_and_safe_runner(tmp_path):
    manifest = export_agent_manifest(_sample_ast(), project_name="DemoOrch")
    assert manifest["schema"] == "synai-agent-manifest/v1"
    builder = next(a for a in manifest["agents"] if a["id"] == "builder")
    assert "shell" in builder["needs"]

    rebuilt = import_agent_manifest(manifest)
    assert len(rebuilt["declarations"]) == 2
    assert rebuilt["declarations"][0]["name"] == "DemoOrch"

    oc = json.loads(generate_opencode_config())
    assert "mcp" in oc and "servers" in oc["mcp"] and "synai" in oc["mcp"]["servers"]
    assert "enabled" not in oc["mcp"]["servers"]["synai"]
    oc_disabled = json.loads(generate_opencode_config(enabled=False))
    assert oc_disabled["mcp"]["servers"]["synai"]["disabled"] is True
    oc_v1 = json.loads(generate_opencode_config(schema_version="v1"))
    assert oc_v1["mcp"]["synai"]["enabled"] is True
    assert "synai-orchestrator" in generate_agent_skill_md()

    captured = {}

    def fake_runner(cmd, **kw):
        captured["cmd"] = cmd
        captured["shell"] = kw.get("shell")
        return SimpleNamespace(returncode=0, stdout="check ok", stderr="")

    res = run_blood_check(tmp_path, mode="check", runner=fake_runner)
    assert res["ok"] is True
    assert captured["shell"] is False
    assert captured["cmd"][0:2] == ["blood", "check"]

    with pytest.raises(ValueError, match="mode must be"):
        run_blood_check(tmp_path, mode="rm -rf", runner=fake_runner)
