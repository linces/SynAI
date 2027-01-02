"""
SynAI Driver — Groq Cloud
Inferência ultra-rápida (~800 tok/s). Ideal para agentes com latência crítica.
Suporta: Llama 3.3, Mixtral, Gemma2, entre outros.
Env: GROQ_API_KEY
"""
import os
import time
from typing import Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_openai_usage


class GroqDriver:
    """Driver para Groq Cloud — inferência open-source ultra-rápida."""

    provider_name = "groq"
    DEFAULT_MODEL = "qwen/qwen3.8-27b"

    # Modelos disponíveis via Groq (gratuitos no free tier 2026)
    MODELS = [
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "llama-3.3-70b-versatile",
    ]

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        self._client = None

    def is_available(self) -> bool:
        """Retorna True se a API key está configurada."""
        return bool(self.api_key)

    def _get_client(self):
        """Lazy import do SDK Groq para não quebrar se não instalado."""
        if not self._client:
            try:
                from groq import AsyncGroq
                self._client = AsyncGroq(api_key=self.api_key)
            except ImportError:
                raise ImportError(
                    "SDK groq não instalado. Execute: pip install groq>=0.9.0"
                )
        return self._client

    async def generate_response(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> ProviderResponse:
        """Gera resposta normalizada via Groq Cloud com failover de modelo."""
        client = self._get_client()
        candidates = [model] + [m for m in self.MODELS if m != model]
        t0 = time.perf_counter()
        for idx, cand in enumerate(candidates):
            try:
                resp = await client.chat.completions.create(
                    model=cand,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                dur_ms = (time.perf_counter() - t0) * 1000.0
                content = resp.choices[0].message.content or ""
                in_tok, out_tok, api_cost, call_id = extract_openai_usage(resp)
                eff_model = str(getattr(resp, "model", None) or cand)
                return build_provider_response(
                    content=content,
                    provider=self.provider_name,
                    model=eff_model,
                    duration_ms=dur_ms,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    cost_usd=api_cost,
                    call_id=call_id,
                )
            except Exception as exc:
                lower = str(exc).lower()
                is_model_dead = any(
                    k in lower
                    for k in (
                        "model_permission_blocked",
                        "blocked at the project level",
                        "model_not_found",
                        "decommissioned",
                        "404",
                        "410",
                    )
                )
                if is_model_dead and idx < len(candidates) - 1:
                    continue
                raise
        return build_provider_response(
            content="",
            provider=self.provider_name,
            model=model,
            duration_ms=(time.perf_counter() - t0) * 1000.0,
        )

    async def generate(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> str:
        """Gera resposta via Groq Cloud com failover em modelo indisponivel ou bloqueado."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """Groq não possui API de embeddings."""
        return None
