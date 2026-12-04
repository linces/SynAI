import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx

SYNAI_ROOT = Path(__file__).resolve().parents[1]
if str(SYNAI_ROOT) not in sys.path:
    sys.path.insert(0, str(SYNAI_ROOT))

from synai.providers import GroqDriver, NvidiaDriver, OpenRouterDriver  # noqa: E402
from synai.router import RouterEngine  # noqa: E402
from synai.runtime import _infer_provider  # noqa: E402


def test_nvidia_driver_410_failover_and_no_cot_leak(monkeypatch):
    calls = []

    class _FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            model = (json or {}).get("model")
            calls.append(model)
            if model == "nvidia/nemotron-3.5-lightning-30b-a3b":
                return httpx.Response(410, json={"error": {"message": "410 Gone"}})
            if model == "nvidia/nemotron-3-ultra-550b-a55b":
                # Empty content with reasoning_content only must NOT leak scratchpad CoT
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "", "reasoning_content": "Internal CoT"}}]},
                )
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "RESPOSTA_LIMPA_NVIDIA"}}]},
            )

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    drv = NvidiaDriver(api_key="nvapi-test-key")
    assert drv.is_available() is True

    out = asyncio.run(drv.generate("Oi"))
    assert out == "RESPOSTA_LIMPA_NVIDIA"
    assert calls == [
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3-ultra-550b-a55b",
        "mistralai/mistral-large-4-1t-a52b",
    ]


def test_groq_driver_project_block_failover():
    tried = []

    class _FakeCompletions:
        async def create(self, model=None, **kw):
            tried.append(model)
            if model == "qwen/qwen3.8-27b":
                raise RuntimeError("Error 403: model_permission_blocked_project")
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="GROQ_FAILOVER_OK"))])

    drv = GroqDriver(api_key="gsk-test")
    drv._client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))

    out = asyncio.run(drv.generate("Oi"))
    assert out == "GROQ_FAILOVER_OK"
    assert tried == ["qwen/qwen3.8-27b", "openai/gpt-oss-120b"]


def test_openrouter_free_cap_and_402_downscale(monkeypatch):
    seen_tokens = []

    class _FakeAsyncClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            tok = (json or {}).get("max_tokens")
            seen_tokens.append((json or {}).get("model"))
            seen_tokens.append(tok)
            if tok > 256:
                return httpx.Response(402, json={"error": {"message": "can only afford 256 tokens"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "OR_256_OK"}}]})

    monkeypatch.setattr(httpx, "AsyncClient", _FakeAsyncClient)
    drv = OpenRouterDriver(api_key="sk-or-test", prefer_free=True)
    out = asyncio.run(drv.generate("Resumo", model="openrouter/free", max_tokens=2048))
    assert out == "OR_256_OK"
    assert seen_tokens == ["openrouter/free", 750, "openrouter/free", 256]


def test_router_free_chain_includes_nvidia_and_openrouter_free():
    chain = RouterEngine.get_chain("free")
    assert "nvidia" in chain
    assert "groq" in chain
    assert "openrouter" in chain
    assert RouterEngine.is_provider_allowed("nvidia", "free") is True
    assert RouterEngine.get_free_model("geral") == "openrouter/free"
    assert _infer_provider("nvidia/nemotron-3.5-lightning-30b-a3b") == "nvidia"
