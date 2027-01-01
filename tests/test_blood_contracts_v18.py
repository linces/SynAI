# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI v1.8.0 Blood contracts, effects guard, and repair loop."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from click.testing import CliRunner

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai import (  # noqa: E402
    check_and_repair_loop,
    export_agent_manifest,
    export_blood_contract_stub,
    export_opencode_skill_file,
    parse_blood_check_output,
    validate_manifest_effects,
)
from synai.cli import cli  # noqa: E402
from synai.mcp_server import handle_rpc_request  # noqa: E402


def _ast_with_shell():
    return {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": "Order-Engine",
                "blocks": [
                    {
                        "type": "AgentsBlock",
                        "agents": [
                            {"id": "reviewer", "agent_type": "LLM", "properties": {"model": "best-reasoner", "capabilities": ["review"]}},
                            {"id": "builder", "agent_type": "LLM", "properties": {"model": "best-coder", "capabilities": ["code", "check"]}},
                        ],
                    },
                    {
                        "type": "Workflow",
                        "name": "Main",
                        "statements": [{"type": "Connect", "from": "reviewer", "to": "builder", "options": {}}],
                    },
                ],
            },
            {"type": "Run", "orchestrator": "Order-Engine", "workflow": "Main"},
        ]
    }


def test_validate_effects_and_blood_stub():
    man = export_agent_manifest(_ast_with_shell(), project_name="Order-Engine")
    denied = validate_manifest_effects(man, allowed_effects=("llm",))
    assert denied["ok"] is False
    assert denied["violations"][0]["agent"] == "builder"
    assert "shell" in denied["violations"][0]["denied_effects"]

    allowed = validate_manifest_effects(man, allowed_effects=("llm", "shell"))
    assert allowed["ok"] is True

    stub = export_blood_contract_stub(man)
    assert "namespace order_engine" in stub
    assert "@derive(Copy)" in stub
    assert "pub struct BridgeError {}" in stub
    assert "if task.id.is_empty() { fail BridgeError {} }" in stub
    assert "pub fn run_reviewer" in stub
    assert "declared needs: { LlmClient }" in stub
    assert "declared needs: { LlmClient, Process }" in stub
    assert "fails { BridgeError }" in stub


def test_parse_output_and_closed_repair_loop(tmp_path):
    diag = parse_blood_check_output(
        "warning: unused variable x\nerror[E01]: type mismatch",
        "",
        1,
    )
    assert diag["ok"] is False
    assert diag["error_count"] == 1
    assert diag["warning_count"] == 1

    calls = {"n": 0, "fixes": []}

    def fake_check(_path):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"ok": False, "returncode": 1, "stdout": "error: missing semicolon", "stderr": ""}
        return {"ok": True, "returncode": 0, "stdout": "all green", "stderr": ""}

    def fake_fix(d, attempt):
        calls["fixes"].append((attempt, d["error_count"]))

    ok_loop = check_and_repair_loop(tmp_path, max_retries=2, check_fn=fake_check, fix_fn=fake_fix)
    assert ok_loop["ok"] is True
    assert ok_loop["attempts"] == 2
    assert calls["fixes"] == [(1, 1)]

    miss_loop = check_and_repair_loop(
        tmp_path,
        max_retries=1,
        check_fn=lambda _p: {"ok": False, "status": "blood_not_installed"},
    )
    assert miss_loop["ok"] is False
    assert miss_loop["status"] == "blood_not_installed"


def test_opencode_export_mcp_and_cli(tmp_path):
    written = export_opencode_skill_file(tmp_path, project_name="SynAI-Bridge")
    assert Path(written["skill_path"]).is_file()
    assert Path(written["config_path"]).is_file()

    src_json = json.dumps(_ast_with_shell())
    r_val = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "synai_validate_effects", "arguments": {"source": src_json, "allowed_effects": ["llm"]}},
        }
    )
    assert json.loads(r_val["result"]["content"][0]["text"])["ok"] is False

    r_stub = handle_rpc_request(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "synai_export_blood_stub", "arguments": {"source": src_json, "project_name": "MyMod"}},
        }
    )
    assert "namespace mymod" in json.loads(r_stub["result"]["content"][0]["text"])["blood_stub"]

    synx = tmp_path / "flow.synx"
    synx.write_text(src_json, encoding="utf-8")
    runner = CliRunner()
    assert runner.invoke(cli, ["validate-effects", str(synx), "--allow", "llm"]).exit_code == 1
    assert runner.invoke(cli, ["validate-effects", str(synx), "--allow", "llm,shell"]).exit_code == 0

    out_blood = tmp_path / "contract.blood"
    r_b = runner.invoke(cli, ["export-blood-stub", str(synx), "--project", "FlowMod", "-o", str(out_blood)])
    assert r_b.exit_code == 0
    assert "namespace flowmod" in out_blood.read_text(encoding="utf-8")
