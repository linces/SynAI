__version__ = "1.14.1"

import os
from dotenv import load_dotenv

from .parse import parse_synai
from .weave import build_synai
from .weaver import weave_linker
from .cli import cli
from .runtime import SynRuntime, FALLBACK_CHAIN
from .interfaces import (
    AllProvidersFailedError,
    LLMProvider,
    ProviderResponse,
    SynAIExecutionError,
    ToolExecutionError,
    ToolNotRegisteredError,
)
from .profiles import MODEL_PROFILES, MODEL_REGISTRY, is_profile, resolve_model
from .squad import AgentIdentity, MemoryBuffer, SquadMember, SquadRegistry
from .bridges import (
    CLAIM_SCHEMA,
    MANIFEST_SCHEMA,
    build_verification_claim,
    check_and_repair_loop,
    compute_manifest_hash,
    diff_manifests,
    export_agent_manifest,
    export_blood_contract_stub,
    export_opencode_skill_file,
    import_agent_manifest,
    load_policy_file,
    generate_opencode_config,
    generate_agent_skill_md,
    parse_blood_check_output,
    run_blood_check,
    validate_manifest_effects,
    validate_verification_claim,
)
from .circuit_breaker import CircuitBreakerTripped, ExecutionCircuitBreaker
from .testing import guarded_write_in_sandbox, run_marker_file_probe
from .trace import TraceRecorder, read_trace, replay_trace_decisions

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
    "ProviderResponse",
    "SynAIExecutionError",
    "ToolNotRegisteredError",
    "ToolExecutionError",
    "AllProvidersFailedError",
    # Squads & Memory
    "AgentIdentity",
    "MemoryBuffer",
    "SquadMember",
    "SquadRegistry",
    # Interop Bridges (Blood / OpenCode)
    "CLAIM_SCHEMA",
    "MANIFEST_SCHEMA",
    "build_verification_claim",
    "compute_manifest_hash",
    "diff_manifests",
    "export_agent_manifest",
    "import_agent_manifest",
    "load_policy_file",
    "validate_manifest_effects",
    "validate_verification_claim",
    "export_blood_contract_stub",
    "parse_blood_check_output",
    "check_and_repair_loop",
    "export_opencode_skill_file",
    "generate_opencode_config",
    "generate_agent_skill_md",
    "run_blood_check",
    # Security, Trace, Circuit Breaker & Boundary Testing
    "CircuitBreakerTripped",
    "ExecutionCircuitBreaker",
    "TraceRecorder",
    "read_trace",
    "replay_trace_decisions",
    "guarded_write_in_sandbox",
    "run_marker_file_probe",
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
