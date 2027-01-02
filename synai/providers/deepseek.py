"""
SynAI Driver — DeepSeek
Suporta: deepseek-chat, deepseek-coder, deepseek-reasoner (R1)
API compatível com OpenAI SDK via base_url alternativo.
Env: DEEPSEEK_API_KEY
"""
import os
import time
from typing import Any, Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_openai_usage


class DeepSeekDriver:
    """Driver para a API da DeepSeek (compatível com OpenAI SDK)."""

    provider_name = "deepseek"
    BASE_URL = "https://api.deepseek.com/v1"
    DEFAULT_MODEL = "deepseek-chat"

    # Modelos disponíveis
    MODELS = [
        "deepseek-chat",       # V3 — uso geral, muito competitivo
        "deepseek-coder",      # Especializado em código
        "deepseek-reasoner",   # R1 — raciocínio passo-a-passo (o1-like)
    ]

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("DEEPSEEK_API_KEY", "")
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
        """Gera resposta normalizada via DeepSeek API."""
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
        """Gera resposta via DeepSeek API."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """DeepSeek não possui API pública de embeddings (use Google ou Ollama)."""
        return None
