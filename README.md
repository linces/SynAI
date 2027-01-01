# SynAI (`v1.9.0`)

[![CI](https://github.com/linces/SynAI/actions/workflows/ci.yml/badge.svg)](https://github.com/linces/SynAI/actions/workflows/ci.yml)

**English** | [Português (BR)](README.pt-BR.md)

Declarative Python DSL for multi-LLM orchestration, fallback routing, DAG cycle safety, least-privilege effect contracts, and clean-room interoperability with **Blood** and **OpenCode**.

## Quickstart (Zero API Keys)

```bash
pip install -e .
python examples/blood_opencode_interop.py
synai check examples/demo.synai
synai export-manifest examples/demo.synai --project demo
synai validate-effects examples/demo.synai --allow llm
synai export-blood-stub examples/demo.synai --project demo
synai-mcp
```

## Key Features (`v1.9.0`)

- **9 provider drivers with automatic fallback:** Anthropic, OpenAI, Google Gemini, xAI Grok, DeepSeek, OpenRouter, Groq, Ollama (local), and NVIDIA NIM (`NvidiaDriver` re-exported from `synai`).
- **Semantic model profiles:** route by intent (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`) instead of hardcoding model IDs.
- **DAG cycle detection (`synai/weaver.py`):** rejects infinite loops via `nx.simple_cycles` and exports NetworkX 3.x-compatible `links`.
- **Squads & bounded memory (`synai/squad.py`):** `AgentIdentity` with declared `needs`, FIFO `MemoryBuffer`, and `SquadRegistry` filtering by capability and `allowed_effects`.
- **Blood & OpenCode clean-room bridge (`synai/bridges/blood_opencode.py`):**
  - `export_agent_manifest` / `import_agent_manifest` (`synai-agent-manifest/v1`)
  - `validate_manifest_effects` (least-privilege runtime guard across `llm`, `fs`, `network`, `clock`, `mcp`, `shell`)
  - `export_blood_contract_stub` (clean-room `.blood` skeleton with `namespace`, `pub struct`, `needs { ... }`, `fails { BridgeError }`)
  - `parse_blood_check_output` + `check_and_repair_loop` (structured compiler diagnostics + capped retry loop)
  - `export_opencode_skill_file` (writes `.opencode/skills/synai/SKILL.md` and `opencode.jsonc`)
  - `run_blood_check` (argument-list invocation, `shell=False`, graceful `blood_not_installed`)
- **Real Blood `0.0.30` CI verification:** GitHub Actions scaffolds a real package via `blood new`, injects the generated `.blood` contract stub, and passes `blood check` on every push and tag (run `53194023447` green).
- **Zero-dependency MCP stdio server (`synai/mcp_server.py`):** JSON-RPC 2.0 server (`synai-mcp`) exposing 7 tools for terminal agents.

## Model Profiles

| Profile | Primary Use |
| :--- | :--- |
| `best-coder` | Code generation, refactoring, debugging |
| `best-reasoner` | Analysis, planning, verification |
| `best-fast` | Low-latency tasks |
| `best-free` | Free-tier-first routing |
| `best-rag` | Long-context retrieval |
| `best-writer` | Technical documentation |
| `best-local` | Local offline execution (Ollama) |
| `auto` | Full fallback cascade |

## Minimal Python Example

```python
from synai import (
    AgentIdentity,
    SquadRegistry,
    export_agent_manifest,
    export_blood_contract_stub,
    validate_manifest_effects,
)

reg = SquadRegistry()
reg.register(AgentIdentity(
    name="reviewer",
    squad="qa",
    role="auditor",
    capabilities=("review",),
    needs=("llm",),
    model_profile="best-reasoner",
))

only_llm = reg.route_by_capability("review", allowed_effects=("llm",))
print([m.identity.name for m in only_llm])
```

## Documentation

| Document | English (Primary) | Português (BR) |
| :--- | :--- | :--- |
| Agent Manual | [docs/AGENT_MANUAL.md](docs/AGENT_MANUAL.md) | [docs/AGENT_MANUAL.pt-BR.md](docs/AGENT_MANUAL.pt-BR.md) |
| Blood & OpenCode Interop | [docs/BLOOD_OPENCODE_INTEROP.md](docs/BLOOD_OPENCODE_INTEROP.md) | [docs/BLOOD_OPENCODE_INTEROP.pt-BR.md](docs/BLOOD_OPENCODE_INTEROP.pt-BR.md) |
| Public vs Private Triage | [docs/PUBLIC_VS_PRIVATE_TRIAGE.md](docs/PUBLIC_VS_PRIVATE_TRIAGE.md) | — |
| Examples Guide | [examples/README.md](examples/README.md) | [examples/README.md](examples/README.md) |

## Testing

```bash
pytest -q tests/test_gateway_v4_drivers.py
pytest -q tests/test_v17_consolidation_and_bridge.py
pytest -q tests/test_mcp_and_cli.py
pytest -q tests/test_blood_contracts_v18.py
pytest -q tests/test_synai_pipeline_cli.py
```

## Security

- Copy `.env.example` to `.env`; never commit API keys or local databases.
- Licensed under standard **MIT** (`2025-2027 Linces Marques`); see [CONTRIBUTING.md](CONTRIBUTING.md).
- Subprocess execution in `run_blood_check` always uses an argument list with `shell=False`.
- Historical specs (`docs/spec-v1.2.md`, `spec-v1.3.md`, `spec-v1.6.md`) are preserved for reference only.
