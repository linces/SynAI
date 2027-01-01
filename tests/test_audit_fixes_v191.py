# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI v1.9.1 audit fixes and expanded model catalog."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import networkx as nx
import pytest

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai import (  # noqa: E402
    MODEL_PROFILES,
    MODEL_REGISTRY,
    build_synai,
    export_agent_manifest,
    weave_linker,
)


def test_tool_agent_does_not_infer_llm_effect():
    ast = {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "ToolCheck",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {"id": "reader", "agent_type": "TOOL", "properties": {"function": "read_file", "capabilities": ["file", "read"]}},
                            {"id": "reviewer", "agent_type": "LLM", "properties": {"model": "best-reasoner", "capabilities": ["review"]}},
                        ],
                    }
                ],
            }
        ]
    }
    man = export_agent_manifest(ast, project_name="ToolCheck")
    by_id = {a["id"]: a for a in man["agents"]}
    assert by_id["reader"]["needs"] == ["fs"]
    assert "llm" not in by_id["reader"]["needs"]
    assert by_id["reviewer"]["needs"] == ["llm"]


def test_weaver_and_node_link_graph_edges_links(tmp_path):
    ast = {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "LinksTest",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {"id": "a", "agent_type": "LLM", "properties": {"model": "best-free"}},
                            {"id": "b", "agent_type": "LLM", "properties": {"model": "best-coder"}},
                        ],
                    },
                    {"type": "Workflow", "name": "W", "statements": [{"type": "Connect", "from": "a", "to": "b", "options": {}}]},
                ],
            },
            {"type": "Run", "orchestrator": "LinksTest", "workflow": "W"},
        ]
    }
    src = tmp_path / "g.synx"
    weave_linker(ast, str(src))
    data = json.loads((tmp_path / "g_linked.synx").read_text(encoding="utf-8"))
    g = nx.node_link_graph(data["graph"], edges="links")
    assert list(nx.topological_sort(g)) == ["a", "b"]


def test_build_synai_english_errors_and_modern_models():
    with pytest.raises(ValueError, match="Invalid AST schema"):
        build_synai({"bad": True})

    for slug in ("deepseek-v4-pro", "qwen4-max", "glm-5.4", "llama-4-maverick", "gpt-4.1", "o4-mini", "grok-4", "kimi-k2"):
        assert slug in MODEL_REGISTRY, f"Missing {slug} in MODEL_REGISTRY"

    assert MODEL_PROFILES["best-coder"][0] == "deepseek-v4-pro"
    assert MODEL_PROFILES["best-reasoner"][0] == "deepseek-v4-pro"
