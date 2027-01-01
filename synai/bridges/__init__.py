# -*- coding: utf-8 -*-
"""Interoperability bridges for SynAI (clean-room adapters)."""
from .blood_opencode import (
    export_agent_manifest,
    generate_agent_skill_md,
    generate_opencode_config,
    import_agent_manifest,
    run_blood_check,
)

__all__ = [
    "export_agent_manifest",
    "import_agent_manifest",
    "generate_opencode_config",
    "generate_agent_skill_md",
    "run_blood_check",
]
