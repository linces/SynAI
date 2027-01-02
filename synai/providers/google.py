"""
SynAI Driver — Google Gemini
Acesso direto à API do Gemini (v1beta) usando httpx para evitar dependências extras.
Env: GOOGLE_API_KEY
"""
import os
import time
import httpx
from typing import Optional

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_google_usage


class GoogleDriver:
    """Driver para Google Gemini API — httpx-based."""

    provider_name = "google"
    DEFAULT_MODEL = "gemini-2.5-flash"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY", "")

    def is_available(self) -> bool:
        """Retorna True se a API key do Google está configurada."""
        return bool(self.api_key)

    async def generate_response(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> ProviderResponse:
        """Gera resposta normalizada (conteudo, tokens, custo e latencia) via Gemini."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"

        payload = {
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature
            }
        }

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            dur_ms = (time.perf_counter() - t0) * 1000.0

            if "candidates" in data and len(data["candidates"]) > 0:
                content_obj = data["candidates"][0].get("content", {})
                parts = content_obj.get("parts", [])
                text = parts[0].get("text", "") if len(parts) > 0 else ""
                in_tok, out_tok, call_id = extract_google_usage(data)
                return build_provider_response(
                    content=text,
                    provider=self.provider_name,
                    model=model,
                    duration_ms=dur_ms,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    call_id=call_id,
                )

            raise RuntimeError(f"Unexpected response format from Gemini: {data}")

    async def generate(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        **kwargs,
    ) -> str:
        """Gera resposta usando a API do Gemini."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """Gera embeddings usando o modelo de embedding padrão do Google."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/text-embedding-004:embedContent?key={self.api_key}"
        
        payload = {
            "content": {
                "parts": [{"text": text}]
            }
        }
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            try:
                return data["embedding"]["values"]
            except KeyError:
                return None
