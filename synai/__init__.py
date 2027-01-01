__version__ = "1.10.0"

import os
from dotenv import load_dotenv

from .parse import parse_synai
from .weave import build_synai
from .weaver import weave_linker
from .cli import cli
from .runtime import SynRuntime, FALLBACK_CHAIN
from .interfaces import LLMProvider
from .profiles import MODEL_PROFILES, MODEL_REGISTRY, is_profile, resolve_model
from .squad import AgentIdentity, MemoryBuffer, SquadMember, SquadRegistry
from .bridges import (
    check_and_repair_loop,
    export_agent_manifest,
    export_blood_contract_stub,
    export_opencode_skill_file,
    import_agent_manifest,
    generate_opencode_config,
    generate_agent_skill_md,
    parse_blood_check_output,
    run_blood_check,
    validate_manifest_effects,
)

# Providers — imports diretos para conveniência
from .providers import (
    DeepSeekDriver,
    OpenRouterDriver,
    GroqDriver,
    OllamaDriver,
    GrokDriver,
    NvidiaDriver,
)

# Carrega variáveis de ambiente automaticamente (.env)
load_dotenv()

__all__ = [
    # Core
    "parse_synai",
    "build_synai",
    "weave_linker",
    "cli",
    "SynRuntime",
    "FALLBACK_CHAIN",
    "LLMProvider",
    # Squads & Memory
    "AgentIdentity",
    "MemoryBuffer",
    "SquadMember",
    "SquadRegistry",
    # Interop Bridges (Blood / OpenCode)
    "export_agent_manifest",
    "import_agent_manifest",
    "validate_manifest_effects",
    "export_blood_contract_stub",
    "parse_blood_check_output",
    "check_and_repair_loop",
    "export_opencode_skill_file",
    "generate_opencode_config",
    "generate_agent_skill_md",
    "run_blood_check",
    # Model Routing
    "MODEL_PROFILES",
    "MODEL_REGISTRY",
    "is_profile",
    "resolve_model",
    # Providers
    "DeepSeekDriver",
    "OpenRouterDriver",
    "GroqDriver",
    "OllamaDriver",
    "GrokDriver",
    "NvidiaDriver",
]
