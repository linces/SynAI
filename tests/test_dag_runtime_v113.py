# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI v1.13.0 real DAG execution engine, CLI unification, and observability."""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai import ExecutionCircuitBreaker, SynRuntime, TraceRecorder, replay_trace_decisions  # noqa: E402
from synai.cli import cli  # noqa: E402


def _make_ast(agents, statements, name="DagOrch", wf="Main"):
    return {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": name,
                "blocks": [
                    {"type": "AgentsBlock", "agents": agents},
                    {"type": "Workflow", "name": wf, "statements": statements},
                ],
            },
            {"type": "Run", "orchestrator": name, "workflow": wf},
        ]
    }


def test_parallel_dag_waves_real_concurrency(tmp_path):
    async def slow_tool(inp):
        await asyncio.sleep(0.15)
        return f"done:{inp}"

    agents = [
        {"id": "seed", "agent_type": "TOOL", "properties": {"function": "seed_fn"}},
        {"id": "branch_a", "agent_type": "TOOL", "properties": {"function": "slow_a"}},
        {"id": "branch_b", "agent_type": "TOOL", "properties": {"function": "slow_b"}},
        {"id": "join", "agent_type": "TOOL", "properties": {"function": "join_fn"}},
    ]
    stmts = [
        {"type": "Intent", "agent": "seed", "name": "Seed", "input": "start"},
        {"type": "Intent", "agent": "branch_a", "name": "A", "input": "N/A"},
        {"type": "Intent", "agent": "branch_b", "name": "B", "input": "N/A"},
        {"type": "Intent", "agent": "join", "name": "Join", "input": "N/A"},
        {"type": "Connect", "from": "seed", "to": "branch_a", "options": {}},
        {"type": "Connect", "from": "seed", "to": "branch_b", "options": {}},
        {"type": "Connect", "from": "branch_a", "to": "join", "options": {}},
        {"type": "Connect", "from": "branch_b", "to": "join", "options": {}},
    ]
    ast = _make_ast(agents, stmts)
    trace_file = tmp_path / "dag.jsonl"
    rt = SynRuntime(real=False, trace_recorder=TraceRecorder(trace_file), max_concurrency=4)
    rt.register_tool("seed_fn", lambda x: f"seeded:{x}")
    rt.register_tool("slow_a", slow_tool)
    rt.register_tool("slow_b", slow_tool)
    rt.register_tool("join_fn", lambda x: f"joined:{x}")

    t0 = time.perf_counter()
    report = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False))
    elapsed = time.perf_counter() - t0

    assert report["status"] == "completed"
    assert report["waves"] == [["seed"], ["branch_a", "branch_b"], ["join"]]
    assert elapsed < 0.28, f"Expected parallel wave (<0.28s), got {elapsed:.3f}s"
    assert "joined:" in report["flow"]["join_output"]
    summary = replay_trace_decisions(trace_file)
    assert summary["event_count"] == 4
    assert summary["denial_count"] == 0


def test_real_timeout_retry_and_fail_fast():
    async def too_slow(inp):
        await asyncio.sleep(0.5)
        return "late"

    attempts_seen = {"n": 0}

    async def flaky_then_ok(inp):
        attempts_seen["n"] += 1
        if attempts_seen["n"] < 3:
            raise RuntimeError("transient error")
        return "recovered"

    # Wait: raise inside _tool_adapter must surface; verify timeout directly via adapter override.
    agents = [
        {"id": "t_node", "agent_type": "TOOL", "properties": {"function": "slow"}},
        {"id": "after", "agent_type": "TOOL", "properties": {"function": "noop"}},
    ]
    stmts = [
        {"type": "Intent", "agent": "t_node", "name": "Slow", "input": "x"},
        {"type": "Intent", "agent": "after", "name": "After", "input": "N/A"},
        {"type": "Connect", "from": "t_node", "to": "after", "options": {"timeout": "0.08s"}},
    ]
    ast = _make_ast(agents, stmts)
    rt = SynRuntime(real=False, default_timeout=0.08)
    rt.register_tool("slow", too_slow)
    rt.register_tool("noop", lambda x: x)

    # First wave has root 't_node' (timeout inherited from default_timeout=0.08)
    report = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False, fail_fast=True))
    assert report["status"] == "failed"
    assert "TimeoutError" in report["failed_nodes"]["t_node"]
    assert "after" in report["skipped_nodes"]

    # Real retry loop via adapter override
    rt2 = SynRuntime(real=False, default_retries=2)

    async def custom_flaky(cfg, intent, inp):
        return await flaky_then_ok(inp)

    rt2.adapters["LLM"] = custom_flaky
    ast2 = _make_ast(
        [{"id": "flaky", "agent_type": "LLM", "properties": {"model": "auto"}}],
        [{"type": "Intent", "agent": "flaky", "name": "Try", "input": "x"}],
    )
    rep2 = asyncio.run(rt2.execute_workflow(ast2, ast2["declarations"][1], mock=False))
    assert rep2["status"] == "completed"
    assert rep2["results"][0]["attempts"] == 3
    assert rep2["flow"]["flaky_output"] == "recovered"


def test_cycle_rejected_circuit_breaker_and_health_deprioritization():
    cyc_ast = _make_ast(
        [{"id": "a", "agent_type": "LLM", "properties": {}}, {"id": "b", "agent_type": "LLM", "properties": {}}],
        [
            {"type": "Intent", "agent": "a", "name": "A", "input": "x"},
            {"type": "Intent", "agent": "b", "name": "B", "input": "y"},
            {"type": "Connect", "from": "a", "to": "b", "options": {}},
            {"type": "Connect", "from": "b", "to": "a", "options": {}},
        ],
    )
    rt = SynRuntime(real=False)
    with pytest.raises(ValueError, match="cycle"):
        asyncio.run(rt.execute_workflow(cyc_ast, cyc_ast["declarations"][1]))

    cb = ExecutionCircuitBreaker(max_calls=1, max_cost_usd=1.0, max_calls_per_minute=10, max_retries_per_node=0)
    rt_cb = SynRuntime(real=False, circuit_breaker=cb)
    ast_two = _make_ast(
        [{"id": "n1", "agent_type": "LLM", "properties": {}}, {"id": "n2", "agent_type": "LLM", "properties": {}}],
        [
            {"type": "Intent", "agent": "n1", "name": "N1", "input": "x"},
            {"type": "Intent", "agent": "n2", "name": "N2", "input": "y"},
            {"type": "Connect", "from": "n1", "to": "n2", "options": {}},
        ],
    )
    rep_cb = asyncio.run(rt_cb.execute_workflow(ast_two, ast_two["declarations"][1], mock=True))
    assert rep_cb["status"] == "failed"
    assert "Circuit breaker tripped" in rep_cb["failed_nodes"]["n2"]

    rt_hp = SynRuntime(real=False)
    for _ in range(3):
        rt_hp._record_provider_outcome("openrouter", ok=False, latency_ms=100.0, error="503")
    rt_hp._record_provider_outcome("deepseek", ok=True, latency_ms=50.0)
    ordered = rt_hp._prioritize_by_health(["openrouter", "deepseek"])
    assert ordered == ["deepseek", "openrouter"]


def test_unified_cli_run_uses_dag_waves_and_trace(tmp_path):
    synx = tmp_path / "ok.synx"
    trace = tmp_path / "cli_trace.jsonl"
    ast = _make_ast(
        [
            {"id": "a", "agent_type": "LLM", "properties": {"model": "best-fast"}},
            {"id": "b", "agent_type": "LLM", "properties": {"model": "best-fast"}},
        ],
        [
            {"type": "Intent", "agent": "a", "name": "StepA", "input": "hello"},
            {"type": "Intent", "agent": "b", "name": "StepB", "input": "N/A"},
            {"type": "Connect", "from": "a", "to": "b", "options": {}},
        ],
    )
    synx.write_text(json.dumps({"validated_ast": ast}), encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(cli, ["run", str(synx), "--trace", str(trace), "--max-concurrency", "2"])
    assert res.exit_code == 0, res.output
    assert '"waves"' in res.output
    assert trace.exists()
    assert replay_trace_decisions(trace)["event_count"] == 2
