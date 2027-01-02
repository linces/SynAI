"""Offline unit tests for SynAI v1.15.0: ProviderResponse across all 9 drivers and real cost accounting."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai.circuit_breaker import CircuitBreakerTripped, ExecutionCircuitBreaker  # noqa: E402
from synai.interfaces import ProviderResponse  # noqa: E402
from synai.providers import (  # noqa: E402
    AnthropicDriver,
    DeepSeekDriver,
    GoogleDriver,
    GrokDriver,
    GroqDriver,
    NvidiaDriver,
    OllamaDriver,
    OpenAIDriver,
    OpenRouterDriver,
    estimate_cost_usd,
)
from synai.runtime import SynRuntime  # noqa: E402
from synai.trace import TraceRecorder, read_trace  # noqa: E402


def _make_mock_async_client(response_factory):
    class _FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            resp = response_factory(url, headers, json)
            if resp._request is None:
                resp._request = httpx.Request("POST", url)
            return resp

    return _FakeAsyncClient


def test_estimate_cost_usd_rules():
    # gpt-4o-mini: $0.15/1M in, $0.60/1M out
    assert estimate_cost_usd("openai", "gpt-4o-mini", 1000, 500) == pytest.approx(0.00045)
    # Prefix match for dated variant and provider-prefixed slug
    assert estimate_cost_usd("openai", "gpt-4o-mini-2024-07-18", 1000, 500) == pytest.approx(0.00045)
    assert estimate_cost_usd("openrouter", "openai/gpt-4o-mini", 1000, 500) == pytest.approx(0.00045)
    # Explicitly zero-cost routes
    assert estimate_cost_usd("ollama", "llama3", 1000, 500) == 0.0
    assert estimate_cost_usd("openrouter", "openrouter/free", 1000, 500) == 0.0
    assert estimate_cost_usd("openrouter", "qwen/qwen3-coder:free", 1000, 500) == 0.0
    # Unknown model stays honestly None instead of inventing a price
    assert estimate_cost_usd("openai", "totally-unknown-model", 1000, 500) is None
    assert estimate_cost_usd("openai", "gpt-4o-mini", None, None) is None
    # Custom override works
    assert estimate_cost_usd("custom", "my-model", 1_000_000, 1_000_000, {"my-model": (1.0, 2.0)}) == 3.0


def test_httpx_drivers_return_normalized_provider_response(monkeypatch):
    def _route(url, headers, body):
        if "api.openai.com" in url:
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-oa-1",
                    "model": "gpt-4o-mini",
                    "choices": [{"message": {"content": "OA_OK"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50},
                },
            )
        if "api.anthropic.com" in url:
            return httpx.Response(
                200,
                json={
                    "id": "msg-an-1",
                    "model": "claude-haiku-3-5",
                    "content": [{"text": "AN_OK"}],
                    "usage": {"input_tokens": 200, "output_tokens": 100},
                },
            )
        if "generativelanguage.googleapis.com" in url:
            return httpx.Response(
                200,
                json={
                    "responseId": "gem-1",
                    "candidates": [{"content": {"parts": [{"text": "GE_OK"}]}}],
                    "usageMetadata": {"promptTokenCount": 300, "candidatesTokenCount": 150},
                },
            )
        if "openrouter.ai" in url:
            return httpx.Response(
                200,
                json={
                    "id": "or-1",
                    "model": "openai/gpt-4o-mini",
                    "choices": [{"message": {"content": "OR_OK"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "cost": 0.00123},
                },
            )
        if "integrate.api.nvidia.com" in url:
            return httpx.Response(
                200,
                json={
                    "id": "nv-1",
                    "model": "nvidia/nemotron-3.5-lightning-30b-a3b",
                    "choices": [{"message": {"content": "NV_OK"}}],
                    "usage": {"prompt_tokens": 40, "completion_tokens": 20},
                },
            )
        if "/api/generate" in url:
            return httpx.Response(
                200,
                json={
                    "model": "llama3",
                    "response": "OL_OK",
                    "prompt_eval_count": 80,
                    "eval_count": 20,
                },
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_route))

    oa = asyncio.run(OpenAIDriver(api_key="test-oa").generate_response("hi", model="gpt-4o-mini"))
    assert isinstance(oa, ProviderResponse)
    assert (oa.content, oa.provider, oa.input_tokens, oa.output_tokens, oa.call_id) == ("OA_OK", "openai", 100, 50, "chatcmpl-oa-1")
    assert oa.cost_usd == pytest.approx(0.000045)

    an = asyncio.run(AnthropicDriver(api_key="test-an").generate_response("hi", model="claude-haiku-3-5"))
    assert (an.content, an.provider, an.input_tokens, an.output_tokens, an.call_id) == ("AN_OK", "anthropic", 200, 100, "msg-an-1")
    assert an.cost_usd == pytest.approx(0.00056)

    ge = asyncio.run(GoogleDriver(api_key="test-ge").generate_response("hi", model="gemini-2.5-flash"))
    assert (ge.content, ge.provider, ge.input_tokens, ge.output_tokens, ge.call_id) == ("GE_OK", "google", 300, 150, "gem-1")
    assert ge.cost_usd == pytest.approx(0.000465)

    # OpenRouter explicit usage.cost wins over table estimate.
    orr = asyncio.run(OpenRouterDriver(api_key="test-or").generate_response("hi", model="openai/gpt-4o-mini"))
    assert (orr.content, orr.provider, orr.cost_usd, orr.call_id) == ("OR_OK", "openrouter", pytest.approx(0.00123), "or-1")

    # Unknown NVIDIA pricing stays honestly None.
    nv = asyncio.run(NvidiaDriver(api_key="test-nv").generate_response("hi"))
    assert (nv.content, nv.provider, nv.input_tokens, nv.output_tokens, nv.cost_usd) == ("NV_OK", "nvidia", 40, 20, None)

    # Local Ollama is explicitly 0.0 USD.
    ol = asyncio.run(OllamaDriver().generate_response("hi", model="llama3"))
    assert (ol.content, ol.provider, ol.input_tokens, ol.output_tokens, ol.cost_usd) == ("OL_OK", "ollama", 80, 20, 0.0)


def test_sdk_drivers_return_normalized_provider_response():
    def _fake_sdk(call_id, model, text, p_tok, c_tok):
        async def _create(**kw):
            return SimpleNamespace(
                id=call_id,
                model=model,
                choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                usage=SimpleNamespace(prompt_tokens=p_tok, completion_tokens=c_tok),
            )
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))

    ds = DeepSeekDriver(api_key="test-ds")
    ds._client = _fake_sdk("ds-1", "deepseek-chat", "DS_OK", 1000, 500)
    ds_res = asyncio.run(ds.generate_response("hi", model="deepseek-chat"))
    assert (ds_res.content, ds_res.provider, ds_res.input_tokens, ds_res.output_tokens, ds_res.call_id) == (
        "DS_OK",
        "deepseek",
        1000,
        500,
        "ds-1",
    )
    assert ds_res.cost_usd == pytest.approx(0.00082)

    gk = GrokDriver(api_key="test-gk")
    gk._client = _fake_sdk("gk-1", "grok-3-mini", "GK_OK", 1000, 1000)
    gk_res = asyncio.run(gk.generate_response("hi", model="grok-3-mini"))
    assert (gk_res.content, gk_res.provider, gk_res.cost_usd) == ("GK_OK", "grok", pytest.approx(0.0008))

    gq = GroqDriver(api_key="test-gq")
    gq._client = _fake_sdk("gq-1", "qwen/qwen3.8-27b", "GQ_OK", 200, 100)
    gq_res = asyncio.run(gq.generate_response("hi", model="qwen/qwen3.8-27b"))
    assert (gq_res.content, gq_res.provider, gq_res.input_tokens, gq_res.output_tokens, gq_res.cost_usd) == (
        "GQ_OK",
        "groq",
        200,
        100,
        None,
    )


def test_runtime_wires_driver_cost_to_circuit_breaker_and_trace(tmp_path, monkeypatch):
    def _route(url, headers, body):
        return httpx.Response(
            200,
            json={
                "id": "or-budget-1",
                "model": "openai/gpt-4o-mini",
                "choices": [{"message": {"content": "BUDGET_OK"}}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "cost": 0.008},
            },
        )

    monkeypatch.setattr(httpx, "AsyncClient", _make_mock_async_client(_route))

    trace_path = tmp_path / "trace.jsonl"
    cb = ExecutionCircuitBreaker(max_calls=10, max_cost_usd=0.01)
    rt = SynRuntime(real=False, policy="balanced", circuit_breaker=cb, trace_recorder=TraceRecorder(trace_path))
    rt.register_llm_provider("openrouter", OpenRouterDriver(api_key="test-or"), set_default=True)

    out = asyncio.run(rt.call_model("openai/gpt-4o-mini", "First call"))
    assert out == "BUDGET_OK"
    assert cb.snapshot()["total_cost_usd"] == pytest.approx(0.008)

    records = read_trace(trace_path)
    llm_rec = [r for r in records if r["event"] == "llm_call"][0]
    assert llm_rec["input_tokens"] == 1000
    assert llm_rec["output_tokens"] == 500
    assert llm_rec["cost_usd"] == pytest.approx(0.008)
    assert llm_rec["metadata"]["call_id"] == "or-budget-1"

    # Second call pushes total to 0.016 > max_cost_usd=0.01, so the third call is blocked.
    out2 = asyncio.run(rt.call_model("openai/gpt-4o-mini", "Second call"))
    assert out2 == "BUDGET_OK"
    assert cb.snapshot()["total_cost_usd"] == pytest.approx(0.016)

    with pytest.raises(CircuitBreakerTripped):
        asyncio.run(rt.call_model("openai/gpt-4o-mini", "Blocked call"))
