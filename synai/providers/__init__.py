"""
synai.providers — Registry de Drivers de LLM para o SynAI.

Cada driver implementa o protocolo LLMProvider (synai.interfaces).
Imports são lazy por padrão para não quebrar instalações parciais.

Providers disponíveis:
    anthropic   → AnthropicDriver  (Claude)
    openai      → OpenAIDriver     (GPT-4o)
    google      → GoogleDriver     (Gemini)
    deepseek    → DeepSeekDriver   (DeepSeek Chat / Coder / Reasoner)
    openrouter  → OpenRouterDriver (Qwen, Mistral, Llama, 300+ modelos)
    groq        → GroqDriver       (Llama / Qwen / GPT-OSS ultra-rápido)
    nvidia      → NvidiaDriver     (NVIDIA NIM Nemotron / Mistral / Gemma)
    ollama      → OllamaDriver     (Local soberano)
    grok        → GrokDriver       (xAI Grok)
"""

from .deepseek import DeepSeekDriver
from .openrouter import OpenRouterDriver
from .groq import GroqDriver
from .nvidia import NvidiaDriver
from .ollama import OllamaDriver
from .grok import GrokDriver
from .google import GoogleDriver
from .openai import OpenAIDriver
from .anthropic import AnthropicDriver
from .usage import DEFAULT_MODEL_PRICING_USD_PER_1M, estimate_cost_usd

__all__ = [
    "DeepSeekDriver",
    "OpenRouterDriver",
    "GroqDriver",
    "NvidiaDriver",
    "OllamaDriver",
    "GrokDriver",
    "GoogleDriver",
    "OpenAIDriver",
    "AnthropicDriver",
    "DEFAULT_MODEL_PRICING_USD_PER_1M",
    "estimate_cost_usd",
]
