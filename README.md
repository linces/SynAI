<!-- mcp-name: io.github.linces/synai -->

# SynAI (`v1.15.1`)

[![CI](https://github.com/linces/SynAI/actions/workflows/ci.yml/badge.svg)](https://github.com/linces/SynAI/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/linces/SynAI)](https://github.com/linces/SynAI/releases/latest)
[![License: MIT](https://img.shields.io/github/license/linces/SynAI)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10--3.13-blue)](pyproject.toml)
[![HOL Guard](https://img.shields.io/badge/HOL%20Guard-merged%20%2311351-16a34a)](https://github.com/hashgraph-online/hol-guard/pull/11351)
[![Glama Score](https://glama.ai/mcp/servers/linces/SynAI/badges/score.svg)](https://glama.ai/mcp/servers/linces/SynAI)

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

## Key Features (`v1.15.1`)

- **9 provider drivers & 2026/2027 model catalog:** Anthropic, OpenAI (`gpt-4.1`, `o3-mini`, `o4-mini`, `gpt-5`), Google Gemini, xAI Grok (`grok-4`), DeepSeek (`deepseek-v4`, `deepseek-v4-pro`, `deepseek-reasoner`), OpenRouter (`qwen4-max`, `qwen-3.8`, `qwen3-coder`, `glm-5.4`, `glm-5.3`, `kimi-k2`, `llama-4-maverick`, `llama-4-scout`, `mistral-medium-3`), Groq, Ollama (local), and NVIDIA NIM (`NvidiaDriver`). Cost-smart defaults route `best-coder`/`best-reasoner` through DeepSeek V4 Pro -> GLM 5.4 -> Qwen 4 Max before opt-in proprietary keys.
- **Semantic model profiles:** route by intent (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`) instead of hardcoding model IDs.
- **DAG cycle detection (`synai/weaver.py`):** rejects infinite loops via `nx.simple_cycles` and exports NetworkX 3.x-compatible `links`.
- **Squads & bounded memory (`synai/squad.py`):** `AgentIdentity` with declared `needs`, FIFO `MemoryBuffer`, and `SquadRegistry` filtering by capability and `allowed_effects`.
- **Blood & OpenCode clean-room bridge (`synai/bridges/blood_opencode.py`):**
  - `export_agent_manifest` / `import_agent_manifest` (`synai-agent-manifest/v1`)
  - `validate_manifest_effects` (least-privilege static guard across `llm`, `fs`, `fs:read`, `fs:write`, `network`, `clock`, `mcp`, `shell`, plus opt-in `require_verifier_before` DAG gate)
  - `export_blood_contract_stub` (clean-room `.blood` skeleton with `namespace`, `pub struct`, `needs { ... }`, `fails { BridgeError }`, `FileSystemRead`/`FileSystemWrite`)
  - `parse_blood_check_output` + `check_and_repair_loop` (structured compiler diagnostics + capped retry loop)
  - `export_opencode_skill_file` (writes `.opencode/skills/synai/SKILL.md` and `opencode.jsonc`)
  - `run_blood_check` (argument-list invocation, `shell=False`, graceful `blood_not_installed`)
- **Real Blood `0.0.30` CI verification (strict `blood check` + `blood lint`):** GitHub Actions scaffolds a real package via `blood new`, injects the generated `.blood` contract stub (`@derive(Copy)` + active `BridgeError` guard), and enforces both `blood check` and `blood lint` on every push and tag.
- **Auto-discovery quality gate (`scripts/check_quality.py`):** scans every tracked `.py`/`.md`/`.synai`/`.blood` file for leaked secrets, emojis, `shell=True`, and banned LLM clichés.
- **Stdio MCP server (`synai/mcp_server.py`):** JSON-RPC 2.0 server (`synai-mcp`) using stdlib transport (the `synai` package installs lean core dependencies via `pyproject.toml`; use `pip install .[providers]` for Anthropic/OpenAI/Google SDKs). Exposes 7 tools: 5 in-memory, `synai_check_graph` (writes temp files via `tempfile.TemporaryDirectory()`), and `synai_blood_check` (subprocess via `shell=False`, optional `allowed_roots`).
- **Real DAG execution engine (`v1.14.0`):** `SynRuntime.execute_workflow()` schedules `nx.topological_generations` waves in parallel (`asyncio.gather` + `Semaphore`), enforces explicit `node_states` (`pending`/`running`/`completed`/`failed`/`skipped`/`cancelled`) with transitive skip propagation, raises typed errors (`ToolNotRegisteredError`, `ToolExecutionError`, `AllProvidersFailedError`), runs sync tools via `asyncio.to_thread()`, supports declarative edge `transform`/`filter` + `ms/s/m` timeouts, unifies `call_model()` and `_call_profile()` under `_invoke_provider_attempt()` with optional `ProviderResponse` real cost tracking, thread-safe `TraceRecorder` JSONL, and powers the unified `synai run` CLI.
- **Honest 3-layer security boundary:** SynAI validates the static DAG, zero verifier-bypass paths (`NetworkX`), optional anti-escalation (`--no-privilege-escalation`), and verification claim contracts (`synai-verification-claim/v1`) *before* execution; it does **not** sandbox or attenuate external MCP tools at runtime. Pair `synai-mcp` with a runtime firewall (such as **HOL Guard**, merged in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) via `contributions/mcp-servers/mcp.synai.json`) or OS/container isolation.
- **v1.12.0 security & operability kit:** lean core dependencies (`pip install .[providers]` for Anthropic/OpenAI/Google SDKs), non-root `Dockerfile`, MCP `ping` + `allowed_roots` traversal guard, canonical `manifest_sha256` + `synai diff-manifest`, JSON policy files (`--policy`), physical marker-file probe (`synai.testing.run_marker_file_probe`), JSONL trace/replay (`synai.trace`), and thread-safe `ExecutionCircuitBreaker` (`synai.circuit_breaker`).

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

## Integrations

- **HOL Guard (runtime MCP firewall, merged):** [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) adds `contributions/mcp-servers/mcp.synai.json` (`external`, `opt-in`, `direct-command: "synai-mcp"`) and trust binding `contracts/extensions/trust/command.mcp-synai.v1.json`. Policy defaults: 6 pure/local tools on `inherit`; `synai_blood_check` and `other` on `review`.
- **Blood `0.0.30` & OpenCode:** clean-room `.blood` contract stub generation (verified in CI via `blood check` + `blood lint`) and `.opencode/skills/synai/SKILL.md` + `opencode.jsonc` export.
- **Glama MCP directory:** [`linces/SynAI` (`synai-mcp`)](https://glama.ai/mcp/servers/linces/SynAI) is published on Glama. You can browse its tools and quality score or test it online with [MCP Inspector](https://glama.ai/mcp/inspector).

## Documentation

| Document | English (Primary) | Português (BR) |
| :--- | :--- | :--- |
| Agent Manual | [docs/AGENT_MANUAL.md](docs/AGENT_MANUAL.md) | [docs/AGENT_MANUAL.pt-BR.md](docs/AGENT_MANUAL.pt-BR.md) |
| Blood & OpenCode Interop | [docs/BLOOD_OPENCODE_INTEROP.md](docs/BLOOD_OPENCODE_INTEROP.md) | [docs/BLOOD_OPENCODE_INTEROP.pt-BR.md](docs/BLOOD_OPENCODE_INTEROP.pt-BR.md) |
| Public vs Private Triage | [docs/PUBLIC_VS_PRIVATE_TRIAGE.md](docs/PUBLIC_VS_PRIVATE_TRIAGE.md) | — |
| Roadmap | [docs/roadmap.md](docs/roadmap.md) | [docs/roadmap.md](docs/roadmap.md) |
| Examples Guide | [examples/README.md](examples/README.md) | [examples/README.md](examples/README.md) |

## Testing

```bash
pytest -q tests/test_gateway_v4_drivers.py
pytest -q tests/test_v17_consolidation_and_bridge.py
pytest -q tests/test_mcp_and_cli.py
pytest -q tests/test_blood_contracts_v18.py
pytest -q tests/test_synai_pipeline_cli.py
pytest -q tests/test_audit_fixes_v191.py
pytest -q tests/test_effects_v110.py
pytest -q tests/test_security_v112.py
pytest -q tests/test_dag_runtime_v113.py
pytest -q tests/test_runtime_v114.py
python scripts/check_quality.py
```

## Security

- Copy `.env.example` to `.env`; never commit API keys or local databases.
- Licensed under standard **MIT** (`2025-2027 Linces Marques`); see [CONTRIBUTING.md](CONTRIBUTING.md).
- Subprocess execution in `run_blood_check` always uses an argument list with `shell=False`.
- Historical specs are archived in [docs/archive/](docs/archive/README.md).
