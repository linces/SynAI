"""
SynAI Driver — xAI Grok
API compatível com OpenAI SDK via base_url alternativo (https://api.x.ai/v1).
Driver dedicado para manter o registry explícito e não poluir o driver OpenAI.
Env: XAI_API_KEY
"""
import os
import time
from typing import Any, Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_openai_usage


class GrokDriver:
    """Driver para xAI Grok (API compatível com OpenAI)."""

    provider_name = "grok"
    BASE_URL = "https://api.x.ai/v1"
    DEFAULT_MODEL = "grok-3"

    MODELS = [
        "grok-3",         # Mais poderoso
        "grok-3-mini",    # Mais rápido/barato
        "grok-2",         # Geração anterior
    ]

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("XAI_API_KEY", "")
        self._client: Optional[Any] = None

    def is_available(self) -> bool:
        """Retorna True se a API key está configurada."""
        return bool(self.api_key)

    def _get_client(self) -> Any:
        if not self._client:
            try:
                from openai import AsyncOpenAI
            except ImportError as exc:
                raise ImportError(
                    "SDK openai nao instalado. Execute: pip install 'synai[providers]'"
                ) from exc
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.BASE_URL,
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
        """Gera resposta normalizada via xAI Grok."""
        client = self._get_client()
        t0 = time.perf_counter()
        resp = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        dur_ms = (time.perf_counter() - t0) * 1000.0
        content = resp.choices[0].message.content or ""
        in_tok, out_tok, api_cost, call_id = extract_openai_usage(resp)
        eff_model = str(getattr(resp, "model", None) or model)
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

    async def generate(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> str:
        """Gera resposta via xAI Grok."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """xAI não possui API pública de embeddings."""
        return None
