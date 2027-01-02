# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI stdlib MCP server and new CLI subcommands."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from click.testing import CliRunner

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai.cli import cli  # noqa: E402
from synai.mcp_server import handle_rpc_request  # noqa: E402


def _sample_ast_json() -> str:
    return json.dumps(
        {
            "declarations": [
                {
                    "type": "Orchestrator",
                    "name": "McpTestOrch",
                    "blocks": [
                        {
                            "type": "AgentsBlock",
                            "agents": [
                                {"id": "a", "agent_type": "LLM", "properties": {"model": "best-free", "capabilities": ["plan"]}},
                                {"id": "b", "agent_type": "LLM", "properties": {"model": "best-coder", "capabilities": ["code"]}},
                            ],
                        },
                        {
                            "type": "Workflow",
                            "name": "Flow",
                            "statements": [{"type": "Connect", "from": "a", "to": "b", "options": {}}],
                        },
                    ],
                },
                {"type": "Run", "orchestrator": "McpTestOrch", "workflow": "Flow"},
            ]
        }
    )


def test_mcp_initialize_list_and_calls():
    init = handle_rpc_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init["result"]["serverInfo"]["name"] == "synai-mcp"
    assert init["result"]["serverInfo"]["version"] == "1.15.1"

    notif = handle_rpc_request({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert notif is None

    listing = handle_rpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {t["name"] for t in listing["result"]["tools"]}
    assert {"synai_export_manifest", "synai_check_graph", "synai_route_profile", "synai_blood_check", "synai_generate_opencode_config"}.issubset(names)

    check_res = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "synai_check_graph", "arguments": {"source": _sample_ast_json()}},
        }
    )
    assert check_res["result"]["isError"] is False
    parsed = json.loads(check_res["result"]["content"][0]["text"])
    assert parsed["ok"] is True
    assert parsed["nodes"] == 2
    assert parsed["edges"] == 1

    man_res = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "synai_export_manifest", "arguments": {"source": _sample_ast_json(), "project_name": "P1"}},
        }
    )
    man = json.loads(man_res["result"]["content"][0]["text"])
    assert man["schema"] == "synai-agent-manifest/v1"
    assert man["project"] == "P1"

    oc_res = handle_rpc_request(
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "synai_generate_opencode_config", "arguments": {}}}
    )
    oc_payload = json.loads(json.loads(oc_res["result"]["content"][0]["text"])["opencode_jsonc"])
    assert oc_payload["mcp"]["servers"]["synai"]["command"] == ["python", "-m", "synai.mcp_server"]
    assert "enabled" not in oc_payload["mcp"]["servers"]["synai"]

    oc_v1_res = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "synai_generate_opencode_config", "arguments": {"schema_version": "v1"}},
        }
    )
    oc_v1_payload = json.loads(json.loads(oc_v1_res["result"]["content"][0]["text"])["opencode_jsonc"])
    assert oc_v1_payload["mcp"]["synai"]["enabled"] is True


def test_cli_check_and_export_manifest(tmp_path):
    synx = tmp_path / "demo.synx"
    synx.write_text(_sample_ast_json(), encoding="utf-8")
    runner = CliRunner()

    r_check = runner.invoke(cli, ["check", str(synx)])
    assert r_check.exit_code == 0, r_check.output
    assert "OK:" in r_check.output

    out_man = tmp_path / "manifest.json"
    r_exp = runner.invoke(cli, ["export-manifest", str(synx), "--project", "CliTest", "-o", str(out_man)])
    assert r_exp.exit_code == 0, r_exp.output
    data = json.loads(out_man.read_text(encoding="utf-8"))
    assert data["schema"] == "synai-agent-manifest/v1"
    assert data["project"] == "CliTest"
