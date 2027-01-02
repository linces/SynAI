"""
SynAI Driver — OpenAI GPT
Acesso direto à API do OpenAI usando httpx para evitar dependências extras.
Env: OPENAI_API_KEY
"""
import os
import time
import httpx
from typing import Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_openai_usage


class OpenAIDriver:
    """Driver para OpenAI GPT API — httpx-based."""

    provider_name = "openai"
    DEFAULT_MODEL = "gpt-4o-mini"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")

    def is_available(self) -> bool:
        """Retorna True se a API key da OpenAI está configurada."""
        return bool(self.api_key)

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    async def generate_response(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> ProviderResponse:
        """Gera resposta normalizada (conteudo, tokens, custo e latencia) via OpenAI."""
        url = "https://api.openai.com/v1/chat/completions"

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
                content = data["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError) as e:
                raise RuntimeError(f"Unexpected response format from OpenAI: {data}. Error: {e}")

            in_tok, out_tok, api_cost, call_id = extract_openai_usage(data)
            eff_model = str(data.get("model") or model)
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
        """Gera resposta usando a API do OpenAI."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """Gera embeddings usando a API do OpenAI."""
        url = "https://api.openai.com/v1/embeddings"
        
        payload = {
            "model": "text-embedding-3-small",
            "input": text
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
            try:
                return data["data"][0]["embedding"]
            except (KeyError, IndexError):
                return None
