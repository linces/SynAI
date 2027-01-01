# -*- coding: utf-8 -*-
"""Interoperability bridges for SynAI (clean-room adapters)."""
from .blood_opencode import (
    check_and_repair_loop,
    export_agent_manifest,
    export_blood_contract_stub,
    export_opencode_skill_file,
    generate_agent_skill_md,
    generate_opencode_config,
    import_agent_manifest,
    parse_blood_check_output,
    run_blood_check,
    validate_manifest_effects,
)

__all__ = [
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
]
