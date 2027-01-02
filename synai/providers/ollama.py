"""
SynAI Driver — Ollama (Local Soberano)
Executa qualquer modelo instalado localmente via Ollama.
Zero custo, zero dependência de rede, zero censura.
Env: OLLAMA_BASE_URL (default: http://localhost:11434)
"""
import os
import time
import httpx
from typing import Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_ollama_usage


class OllamaDriver:
    """Driver local para Ollama — o fallback soberano do SynAI."""

    provider_name = "ollama"
    DEFAULT_MODEL = "llama3"
    DEFAULT_EMBED_MODEL = "nomic-embed-text"

    def __init__(
        self,
        base_url: Optional[str] = None,
        default_model: Optional[str] = None,
    ):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self.default_model = default_model or self.DEFAULT_MODEL

    def is_available(self) -> bool:
        """Ollama é sempre considerado 'disponível' se base_url estiver configurado.
        A conectividade real só é verificada na primeira chamada."""
        return bool(self.base_url)

    async def generate_response(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> ProviderResponse:
        """Gera resposta normalizada via Ollama local (custo explicito 0.0)."""
        target_model = model or self.default_model
        payload = {
            "model": target_model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "num_predict": max_tokens,
                "temperature": temperature,
            },
        }
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(f"{self.base_url}/api/generate", json=payload)
            resp.raise_for_status()
            data = resp.json()
            dur_ms = (time.perf_counter() - t0) * 1000.0
            in_tok, out_tok = extract_ollama_usage(data)
            return build_provider_response(
                content=data.get("response", ""),
                provider=self.provider_name,
                model=str(data.get("model") or target_model),
                duration_ms=dur_ms,
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=0.0,
            )

    async def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> str:
        """Gera resposta via Ollama local (API /api/generate)."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str, model: Optional[str] = None) -> Optional[list[float]]:
        """Gera embedding via Ollama (requer modelo de embedding instalado)."""
        embed_model = model or self.DEFAULT_EMBED_MODEL
        payload = {"model": embed_model, "prompt": text}
        async with httpx.AsyncClient(timeout=60.0) as client:
            try:
                resp = await client.post(f"{self.base_url}/api/embeddings", json=payload)
                resp.raise_for_status()
                return resp.json().get("embedding")
            except Exception as e:
                print(f"️ [Ollama] Falha ao gerar embedding: {e}")
                return None

    async def list_models(self) -> list[str]:
        """Lista os modelos instalados localmente no Ollama."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                return [m["name"] for m in resp.json().get("models", [])]
            except Exception:
                return []
