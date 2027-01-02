"""
SynAI Driver — NVIDIA NIM (Free Tier OpenAI-Compatible)
Microsservicos de inferencia NVIDIA NIM (Nemotron 3.5 Lightning / Ultra, Mistral Large 4, Gemma 3).
Inclui failover intra-provedor automatico (410/404/project block) e extracao limpa sem vazar reasoning_content.
Env: NVIDIA_API_KEY
"""
import os
import time
from typing import Optional
import httpx

from ..interfaces import ProviderResponse
from .usage import build_provider_response, extract_openai_usage


class NvidiaDriver:
    """Driver para NVIDIA NIM com auto-failover intra-provedor."""

    provider_name = "nvidia"
    BASE_URL = "https://integrate.api.nvidia.com/v1"
    DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"

    MODELS = [
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3-ultra-550b-a55b",
        "mistralai/mistral-large-4-1t-a52b",
        "google/gemma-3-12b-it",
    ]

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY", "")

    def is_available(self) -> bool:
        """Retorna True se NVIDIA_API_KEY esta configurada."""
        return bool(self.api_key)

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @staticmethod
    def _is_model_unavailable(status_code: int, body_text: str) -> bool:
        lower = (body_text or "").lower()
        return status_code in (404, 410) or (
            status_code == 403
            and ("model_permission_blocked" in lower or "blocked at the project level" in lower)
        )

    async def generate_response(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.3,
        **kwargs,
    ) -> ProviderResponse:
        """Gera resposta normalizada via NVIDIA NIM com failover intra-provedor e anti-vazamento CoT."""
        candidates = [model] + [m for m in self.MODELS if m != model]
        last_error: Optional[Exception] = None
        t0 = time.perf_counter()

        async with httpx.AsyncClient(timeout=22.0) as client:
            for idx, cand in enumerate(candidates):
                payload = {
                    "model": cand,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": int(max_tokens),
                    "temperature": float(temperature),
                }
                resp = await client.post(
                    f"{self.BASE_URL}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
                if resp.status_code >= 400:
                    err_txt = resp.text
                    if self._is_model_unavailable(resp.status_code, err_txt) and idx < len(candidates) - 1:
                        last_error = RuntimeError(f"NVIDIA HTTP {resp.status_code} ({cand}): {err_txt[:160]}")
                        continue
                    raise RuntimeError(f"NVIDIA HTTP {resp.status_code}: {err_txt[:240]}")

                data = resp.json()
                choices = data.get("choices") or []
                msg = (choices[0].get("message") if choices else None) or {}
                content = str(msg.get("content") or "").strip()
                if not content:
                    if idx < len(candidates) - 1:
                        last_error = RuntimeError(f"NVIDIA empty content for {cand}")
                        continue
                    raise RuntimeError("NVIDIA empty completion content")
                dur_ms = (time.perf_counter() - t0) * 1000.0
                in_tok, out_tok, api_cost, call_id = extract_openai_usage(data)
                eff_model = str(data.get("model") or cand)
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

        raise last_error or RuntimeError("NVIDIA driver exhausted candidates")

    async def generate(
        self,
        prompt: str,
        model: str = DEFAULT_MODEL,
        max_tokens: int = 1024,
        temperature: float = 0.3,
        **kwargs,
    ) -> str:
        """Gera resposta via NVIDIA NIM com failover intra-provedor e anti-vazamento CoT."""
        res = await self.generate_response(
            prompt=prompt,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        return res.content

    async def get_embedding(self, text: str) -> Optional[list[float]]:
        """Nao exposto diretamente neste driver de chat."""
        return None
