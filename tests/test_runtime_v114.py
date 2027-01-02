# -*- coding: utf-8 -*-
"""Offline unit tests for SynAI v1.14.0 audit fixes (typed failures, state propagation, unified governance, DSL)."""
from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
import sys

import pytest

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai import (  # noqa: E402
    AllProvidersFailedError,
    CircuitBreakerTripped,
    ExecutionCircuitBreaker,
    ProviderResponse,
    SynRuntime,
    TraceRecorder,
    parse_synai,
    read_trace,
    replay_trace_decisions,
)


def _ast(agents, stmts, name="Orch114", wf="Main"):
    return {
        "declarations": [
            {
                "type": "Orchestrator",
                "name": name,
                "blocks": [
                    {"type": "AgentsBlock", "agents": agents},
                    {"type": "Workflow", "name": wf, "statements": stmts},
                ],
            },
            {"type": "Run", "orchestrator": name, "workflow": wf},
        ]
    }


def test_p0_tool_errors_and_unregistered_tools_fail_typed():
    rt = SynRuntime(real=False, default_retries=2)
    tries = {"n": 0}

    def boom(inp):
        tries["n"] += 1
        raise ValueError("disk error")

    rt.register_tool("boom", boom)
    ast = _ast(
        [
            {"id": "missing", "agent_type": "TOOL", "properties": {"function": "nope"}},
            {"id": "broken", "agent_type": "TOOL", "properties": {"function": "boom"}},
        ],
        [
            {"type": "Intent", "agent": "missing", "name": "M", "input": "x"},
            {"type": "Intent", "agent": "broken", "name": "B", "input": "x"},
        ],
    )
    rep = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False, fail_fast=False))
    assert rep["status"] == "failed"
    assert rep["node_states"]["missing"] == "failed"
    assert "ToolNotRegisteredError" in rep["failed_nodes"]["missing"]
    assert rep["node_states"]["broken"] == "failed"
    assert "ToolExecutionError" in rep["failed_nodes"]["broken"]
    assert tries["n"] == 3  # retried cleanly (1 + 2 retries)
    missing_res = next(r for r in rep["results"] if r["agent"] == "missing")
    assert missing_res["attempts"] == 1  # fatal missing tool does not waste retries


def test_p0_transitive_skip_propagation_with_continue_on_error():
    rt = SynRuntime(real=False)

    def fail_a(inp):
        raise RuntimeError("A broke")

    rt.register_tool("fail_a", fail_a)
    rt.register_tool("ok", lambda x: f"ok:{x}")
    ast = _ast(
        [
            {"id": "a", "agent_type": "TOOL", "properties": {"function": "fail_a"}},
            {"id": "b", "agent_type": "TOOL", "properties": {"function": "ok"}},
            {"id": "c", "agent_type": "TOOL", "properties": {"function": "ok"}},
            {"id": "d", "agent_type": "TOOL", "properties": {"function": "ok"}},
        ],
        [
            {"type": "Intent", "agent": "a", "name": "A", "input": "1"},
            {"type": "Intent", "agent": "b", "name": "B", "input": "N/A"},
            {"type": "Intent", "agent": "c", "name": "C", "input": "N/A"},
            {"type": "Intent", "agent": "d", "name": "D", "input": "indep"},
            {"type": "Connect", "from": "a", "to": "b", "options": {}},
            {"type": "Connect", "from": "b", "to": "c", "options": {}},
        ],
    )
    rep = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False, fail_fast=False))
    assert rep["status"] == "failed"
    assert rep["node_states"] == {
        "a": "failed",
        "b": "skipped",
        "c": "skipped",
        "d": "completed",
    }
    assert "b" in rep["skipped_nodes"]
    assert "c" in rep["skipped_nodes"]
    assert rep["flow"]["d_output"] == "ok:indep"


def test_p0_all_providers_failed_raises_typed_exception():
    class FailingDriver:
        provider_name = "fakefail"

        def is_available(self):
            return True

        async def generate(self, prompt, model, **kwargs):
            raise ConnectionError("provider down")

    rt = SynRuntime(real=False, policy="balanced")
    rt.register_llm_provider("openrouter", FailingDriver(), set_default=True)
    with pytest.raises(AllProvidersFailedError):
        asyncio.run(rt.call_model("deepseek/deepseek-v4", "hi"))

    ast = _ast(
        [{"id": "writer", "agent_type": "LLM", "properties": {"model": "deepseek/deepseek-v4"}}],
        [{"type": "Intent", "agent": "writer", "name": "W", "input": "hello"}],
    )
    rep = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False))
    assert rep["status"] == "failed"
    assert "AllProvidersFailedError" in rep["failed_nodes"]["writer"]


def test_p1_sync_tool_does_not_block_event_loop():
    def blocking_sync(inp):
        time.sleep(0.35)
        return "slow"

    rt = SynRuntime(real=False, default_timeout=0.08)
    rt.register_tool("blocking", blocking_sync)
    rt.register_tool("fast", lambda x: f"fast:{x}")
    ast = _ast(
        [
            {"id": "slow_sync", "agent_type": "TOOL", "properties": {"function": "blocking"}},
            {"id": "fast_sync", "agent_type": "TOOL", "properties": {"function": "fast"}},
        ],
        [
            {"type": "Intent", "agent": "slow_sync", "name": "S", "input": "x"},
            {"type": "Intent", "agent": "fast_sync", "name": "F", "input": "y"},
        ],
    )
    t0 = time.perf_counter()
    rep = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False, fail_fast=False))
    fast_res = next(r for r in rep["results"] if r["agent"] == "fast_sync")
    slow_res = next(r for r in rep["results"] if r["agent"] == "slow_sync")
    # asyncio.run() waits for the default thread-pool thread to exit on shutdown,
    # so assert in-loop timing to prove the event loop stayed responsive and timeout fired promptly.
    assert fast_res["duration_ms"] < 100.0, f"fast_sync blocked by sync tool: {fast_res['duration_ms']}ms"
    assert slow_res["duration_ms"] < 220.0, f"wait_for did not fire promptly: {slow_res['duration_ms']}ms"
    assert rep["node_states"]["slow_sync"] == "failed"
    assert "TimeoutError" in rep["failed_nodes"]["slow_sync"]
    assert rep["node_states"]["fast_sync"] == "completed"


def test_p1_profile_unified_governance_cost_and_trace(tmp_path):
    class CostDriver:
        provider_name = "openrouter"

        def is_available(self):
            return True

        async def generate(self, prompt, model, **kwargs):
            return ProviderResponse(
                content="structured ok",
                provider="openrouter",
                model=model,
                input_tokens=120,
                output_tokens=30,
                cost_usd=0.04,
                call_id="call_1",
            )

    tp = tmp_path / "profile.jsonl"
    cb = ExecutionCircuitBreaker(max_calls=10, max_cost_usd=0.05, max_calls_per_minute=10, max_retries_per_node=2)
    rt = SynRuntime(real=False, policy="balanced", circuit_breaker=cb, trace_recorder=TraceRecorder(tp))
    rt.register_llm_provider("openrouter", CostDriver(), set_default=True)

    # First call succeeds and records actual cost 0.04
    out = asyncio.run(rt.call_model("best-coder", "write fn"))
    assert out == "structured ok"
    assert cb.snapshot()["total_cost_usd"] == 0.04
    assert rt.provider_health["openrouter"]["successes"] == 1

    # Manually force cost over cap and verify next profile call trips
    cb.record_actual_cost(0.02)
    with pytest.raises(CircuitBreakerTripped) as exc:
        asyncio.run(rt.call_model("best-coder", "second call"))
    assert exc.value.dimension == "max_cost_usd"

    summary = replay_trace_decisions(tp)
    assert summary["total_tokens"] == 150
    assert summary["total_cost_usd"] == 0.04
    assert summary["measured_cost_events"] == 1


def test_p1_dsl_async_bool_duration_timeout_and_edge_transform_filter():
    code = """
orchestrator "DslTest" {
  agents {
    a: TOOL { function: "emit" }
    b: TOOL { function: "echo" }
    c: TOOL { function: "echo" }
  }
  workflow "Main" {
    start: a.intent("Emit", input: "x")
    connect a.output -> b.input { async: true timeout: 500ms transform: "trim" }
    connect b.output -> c.input { async: false timeout: 2m filter: "contains:MISSING" }
    end: c.intent("End", input: "N/A")
  }
}
run "DslTest" with workflow "Main"
"""
    ast = parse_synai(code)
    wf = ast["declarations"][0]["blocks"][1]
    c1 = next(s for s in wf["statements"] if s["type"] == "Connect" and s["to"] == "b")
    c2 = next(s for s in wf["statements"] if s["type"] == "Connect" and s["to"] == "c")
    assert c1["options"]["async"] is True
    assert c1["options"]["timeout"] == "500ms"
    assert c2["options"]["timeout"] == "2m"

    rt = SynRuntime(real=False)
    rt.register_tool("emit", lambda x: "   hello world   ")
    rt.register_tool("echo", lambda x: x)
    # Add explicit intent for b so transform applies cleanly
    wf["statements"].append({"type": "Intent", "agent": "b", "name": "B", "input": "N/A"})
    rep = asyncio.run(rt.execute_workflow(ast, ast["declarations"][1], mock=False))
    assert rep["flow"]["b_output"] == "hello world"
    assert rep["node_states"]["c"] == "skipped"


def test_p1_trace_recorder_thread_safety_and_payload_privacy(tmp_path):
    tp = tmp_path / "concurrent.jsonl"
    rec = TraceRecorder(tp, run_id="conc")

    def writer(tid):
        for i in range(20):
            rec.record(node_id=f"t{tid}", event="evt", verdict="allow", payload=f"secret-{tid}-{i}")

    threads = [threading.Thread(target=writer, args=(t,)) for t in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    entries = read_trace(tp)
    assert len(entries) == 160
    assert all("payload" not in e for e in entries)  # privacy default
    assert all(len(e["evidence_hash"]) == 64 for e in entries)
