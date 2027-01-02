"""
SynAI Driver — Anthropic Claude
Acesso direto à API do Anthropic usando httpx para evitar dependências extras.
Env: ANTHROPIC_API_KEY
"""
import os
import time
import httpx
from typing import Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_anthropic_usage


class AnthropicDriver:
    """Driver para Anthropic Claude API — httpx-based."""

    provider_name = "anthropic"
    DEFAULT_MODEL = "claude-haiku-3-5"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")

    def is_available(self) -> bool:
        """Retorna True se a API key da Anthropic está configurada."""
        return bool(self.api_key)

    def _headers(self) -> dict:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

    async def generate_response(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> ProviderResponse:
        """Gera resposta normalizada (conteudo, tokens, custo e latencia) via Anthropic."""
        url = "https://api.anthropic.com/v1/messages"

        payload = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature
        }

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
            dur_ms = (time.perf_counter() - t0) * 1000.0

            try:
                content = data["content"][0]["text"] or ""
            except (KeyError, IndexError) as e:
                raise RuntimeError(f"Unexpected response format from Anthropic: {data}. Error: {e}")

            in_tok, out_tok, call_id = extract_anthropic_usage(data)
            eff_model = str(data.get("model") or model)
            return build_provider_response(
                content=content,
                provider=self.provider_name,
                model=eff_model,
                duration_ms=dur_ms,
                input_tokens=in_tok,
                output_tokens=out_tok,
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
        """Gera resposta usando a API do Anthropic."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """Anthropic não possui API de embeddings."""
        return None
