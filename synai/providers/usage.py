"""
Uniform usage extraction and optional cost estimation for SynAI provider drivers.

Rates in DEFAULT_MODEL_PRICING_USD_PER_1M are reference estimates per 1M tokens
(input_usd, output_usd) and can be overridden via `pricing_table`. Unknown models
return `cost_usd=None` instead of fabricating numbers.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Tuple

from ..interfaces import ProviderResponse

PricingTable = Mapping[str, Tuple[float, float]]

# Reference USD prices per 1M tokens: (input_usd, output_usd).
# Explicitly zero-cost routes (ollama, :free, openrouter/free) return 0.0.
DEFAULT_MODEL_PRICING_USD_PER_1M: Dict[str, Tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "o3-mini": (1.10, 4.40),
    "claude-sonnet-4": (3.00, 15.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-haiku-3-5": (0.80, 4.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.0-flash": (0.10, 0.40),
    "deepseek-chat": (0.27, 1.10),
    "deepseek-coder": (0.27, 1.10),
    "deepseek-reasoner": (0.55, 2.19),
    "grok-3": (3.00, 15.00),
    "grok-3-mini": (0.30, 0.50),
    "grok-2": (2.00, 10.00),
}


def _to_int(val: Any) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return None
    try:
        out = int(val)
        return out if out >= 0 else None
    except (TypeError, ValueError):
        return None


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        out = float(val)
        return out if out >= 0.0 else None
    except (TypeError, ValueError):
        return None


def _lookup_rate(model: str, pricing_table: Optional[PricingTable]) -> Optional[Tuple[float, float]]:
    norm = (model or "").strip().lower()
    if not norm:
        return None

    # Allow provider-prefixed slugs (e.g. "openai/gpt-4o-mini") to match base model keys.
    tail = norm.rsplit("/", 1)[-1]
    tables = [pricing_table, DEFAULT_MODEL_PRICING_USD_PER_1M] if pricing_table else [DEFAULT_MODEL_PRICING_USD_PER_1M]
    for tbl in tables:
        lower_tbl = {k.lower(): v for k, v in tbl.items()}
        for candidate in (norm, tail):
            if candidate in lower_tbl:
                return lower_tbl[candidate]
        # Longest prefix match (handles dated variants like gpt-4o-mini-2024-07-18).
        prefix_matches = [
            (len(key), rate)
            for key, rate in lower_tbl.items()
            if norm.startswith(key) or tail.startswith(key)
        ]
        if prefix_matches:
            prefix_matches.sort(key=lambda item: item[0], reverse=True)
            return prefix_matches[0][1]
    return None


def estimate_cost_usd(
    provider: str,
    model: str,
    input_tokens: Optional[int],
    output_tokens: Optional[int],
    pricing_table: Optional[PricingTable] = None,
) -> Optional[float]:
    """Computes an honest USD cost estimate or returns None if unknown."""
    prov = (provider or "").strip().lower()
    mod = (model or "").strip().lower()
    if prov == "ollama" or mod == "openrouter/free" or ":free" in mod:
        return 0.0
    if input_tokens is None and output_tokens is None:
        return None
    rate = _lookup_rate(mod, pricing_table)
    if rate is None:
        return None
    in_tok = input_tokens or 0
    out_tok = output_tokens or 0
    in_rate, out_rate = rate
    return round(((in_tok * in_rate) + (out_tok * out_rate)) / 1_000_000.0, 8)


def extract_openai_usage(data: Any) -> Tuple[Optional[int], Optional[int], Optional[float], str]:
    """Extracts (input_tokens, output_tokens, cost_usd, call_id) from OpenAI-compatible dicts or SDK objects."""
    if isinstance(data, Mapping):
        usage = data.get("usage")
        call_id = str(data.get("id") or "")
        if isinstance(usage, Mapping):
            in_tok = _to_int(usage.get("prompt_tokens", usage.get("input_tokens")))
            out_tok = _to_int(usage.get("completion_tokens", usage.get("output_tokens")))
            cost = _to_float(usage.get("cost"))
            return in_tok, out_tok, cost, call_id
        return None, None, None, call_id

    usage = getattr(data, "usage", None)
    call_id = str(getattr(data, "id", "") or "")
    if usage is None:
        return None, None, None, call_id
    in_tok = _to_int(getattr(usage, "prompt_tokens", getattr(usage, "input_tokens", None)))
    out_tok = _to_int(getattr(usage, "completion_tokens", getattr(usage, "output_tokens", None)))
    cost = _to_float(getattr(usage, "cost", None))
    return in_tok, out_tok, cost, call_id


def extract_anthropic_usage(data: Mapping[str, Any]) -> Tuple[Optional[int], Optional[int], str]:
    """Extracts (input_tokens, output_tokens, call_id) from Anthropic Messages JSON."""
    usage = data.get("usage")
    call_id = str(data.get("id") or "")
    if isinstance(usage, Mapping):
        return _to_int(usage.get("input_tokens")), _to_int(usage.get("output_tokens")), call_id
    return None, None, call_id


def extract_google_usage(data: Mapping[str, Any]) -> Tuple[Optional[int], Optional[int], str]:
    """Extracts (input_tokens, output_tokens, call_id) from Gemini generateContent JSON."""
    usage = data.get("usageMetadata")
    call_id = str(data.get("responseId") or "")
    if isinstance(usage, Mapping):
        return _to_int(usage.get("promptTokenCount")), _to_int(usage.get("candidatesTokenCount")), call_id
    return None, None, call_id


def extract_ollama_usage(data: Mapping[str, Any]) -> Tuple[Optional[int], Optional[int]]:
    """Extracts (input_tokens, output_tokens) from Ollama /api/generate JSON."""
    return _to_int(data.get("prompt_eval_count")), _to_int(data.get("eval_count"))


def build_provider_response(
    *,
    content: str,
    provider: str,
    model: str,
    duration_ms: float,
    input_tokens: Optional[int] = None,
    output_tokens: Optional[int] = None,
    cost_usd: Optional[float] = None,
    call_id: str = "",
    pricing_table: Optional[PricingTable] = None,
) -> ProviderResponse:
    """Builds a normalized ProviderResponse with explicit or estimated cost."""
    resolved_cost = cost_usd
    if resolved_cost is None:
        resolved_cost = estimate_cost_usd(
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            pricing_table=pricing_table,
        )
    return ProviderResponse(
        content=content,
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=resolved_cost,
        duration_ms=round(float(duration_ms), 3),
        call_id=call_id,
    )
