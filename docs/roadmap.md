# SynAI Roadmap

**Last updated:** January 2027 (`v1.15.1`)

## Completed

### v1.0 to v1.6 - DSL, DAG Linker, Multi-Provider Registry & Semantic Profiles
- Lark grammar (`orchestrator`, `agents`, `workflow`, `intent`, `connect`, `runtime`) and JSONSchema validation.
- NetworkX DAG cycle detection (`nx.simple_cycles`) and `links` export.
- 9 provider drivers (Anthropic, OpenAI, Google Gemini, xAI Grok, DeepSeek, OpenRouter, Groq, Ollama, NVIDIA NIM) and semantic profiles (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`).

### v1.7.0 to v1.9.1 - Squads, Clean-Room Blood/OpenCode Bridge, MCP Stdio & Strict CI
- `AgentIdentity`, bounded FIFO `MemoryBuffer`, `SquadRegistry`.
- Portable `synai-agent-manifest/v1`, `validate_manifest_effects`, `.blood` contract stub generator (`export_blood_contract_stub`), structured `parse_blood_check_output`, and capped `check_and_repair_loop`.
- Stdio JSON-RPC 2.0 MCP server (`synai-mcp`, stdlib transport; 7 tools: 5 in-memory + `synai_check_graph` temp files + `synai_blood_check` subprocess via `shell=False`).
- Strict GitHub Actions CI across Python `3.10-3.13` plus real **Blood `0.0.30`** `blood check` + `blood lint` verification.
- Auto-discovery quality gate (`scripts/check_quality.py`), EN/PT-BR manuals, standard MIT license.

### v1.10.0 - Granular Effects, Opt-In Verifier DAG Stage & HOL Guard Integration
Based directly on technical feedback from `r/LLMDevs` (`alissonidalo` / Ailin¹, `segadiarrah`, and `kantorcodes1` / HOL Guard):
- Granular `fs:read` and `fs:write` effects alongside conservative legacy `fs` (allowing only `fs:read` denies both `fs:write` and coarse `fs`).
- Opt-in `--require-verifier-before` DAG stage check in CLI, Python API, and `synai_validate_effects` MCP tool (`producer -> verifier -> writer`).
- Negative boundary test documenting the static vs runtime (*confused-deputy*) split (`tests/test_effects_v110.py`).
- Mapped `FileSystemRead` / `FileSystemWrite` names in `.blood` contract stubs.
- External opt-in integration merged upstream in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) by `kantorcodes` (approved by `kantorcodes` and `internet-dot`, 3 commits, 309 checks) via `contributions/mcp-servers/mcp.synai.json` and `contracts/extensions/trust/command.mcp-synai.v1.json`.
- Published on Glama MCP Directory: [glama.ai/mcp/servers/linces/SynAI](https://glama.ai/mcp/servers/linces/SynAI).

### v1.12.0 - Full 3-Wave Security & Operability Upgrade (Completed 2027-01-02)
Based directly on code audit and `r/LLMDevs` discussion (`segadiarrah`, `Festum`, `alissonidalo`):
- **Wave 1 (Hardening, supply-chain & packaging):**
  - Split heavy provider SDKs (`anthropic`, `openai`, `google-generativeai`) into optional extras (`synai[providers]`) in `pyproject.toml` and `setup.py`; kept lean core dependencies.
  - Updated legacy `opencode-ai/opencode` reference to `anomalyco/opencode` in `synai/bridges/blood_opencode.py`.
  - Added MCP `ping` method, strict JSON-RPC `-32602` validation for non-object `params`/`arguments`, and optional `allowed_roots` traversal guard on `run_blood_check` / `synai_blood_check`.
  - Added explicit `warnings[]` whenever coarse legacy `fs` is used.
  - Added minimal non-root `Dockerfile` and `.dockerignore` running `synai-mcp`.
- **Wave 2 (Verifier path soundness, anti-escalation, claim contract & physical probe):**
  - Closed verifier-shortcut bypass in `validate_manifest_effects()` via NetworkX: now enforces **zero bypass paths** from entry/producer nodes to protected effects (`bypass_paths` reported).
  - Added opt-in `no_privilege_escalation` (`--no-privilege-escalation` CLI and MCP flag) rejecting downstream edges that widen effects unless `options.approval_gate` is set.
  - Added first-class verification claim contract (`build_verification_claim` / `validate_verification_claim`, `synai-verification-claim/v1`, SHA-256 `evidence_hash`, `pass|fail|inconclusive`).
  - Added offline physical marker-file boundary probe (`synai/testing/boundary_probe.py`: `run_marker_file_probe` + `guarded_write_in_sandbox`), asserting both explicit denial AND physical marker absence on disk afterward (single isolation boundary at a time, zero remote LLM/Ollama).
- **Wave 3 (Policy-as-code, canonical hashing, trace/replay & circuit breaker):**
  - Added canonical `manifest_sha256` (`compute_manifest_hash`) to exported manifests and deterministic `diff_manifests` + CLI `synai diff-manifest --fail-on-escalation`.
  - Added declarative JSON policy loader (`load_policy_file`) and CLI `synai validate-effects --policy <file>`.
  - Added append-only JSONL trace recorder and offline replay summary (`synai/trace.py`: `TraceRecorder`, `read_trace`, `replay_trace_decisions`).
  - Added thread-safe local circuit breaker (`synai/circuit_breaker.py`: `ExecutionCircuitBreaker`, `CircuitBreakerTripped`) covering `max_calls`, `max_cost_usd`, sliding-window `max_calls_per_minute`, and `max_retries_per_node`.

### v1.13.0 - Real DAG Execution Engine, Unified CLI, Wired Governance & CI Parity (Completed 2027-01-02)
Based directly on the architectural review of `runtime.py`, `cli.py`, `ci.yml`, and packaging:
- **DAG execution engine (`synai/runtime.py`):** NetworkX `topological_generations` wave scheduling, parallel `asyncio.gather` + `Semaphore(max_concurrency)`, real `asyncio.wait_for` timeout (`45s`/`500ms`/numeric), real retries with backoff, cycle rejection, and `fail_fast` / branch-skip propagation (removed artificial `asyncio.sleep` placeholders).
- **Unified CLI/runtime (`synai/cli.py`):** `synai run` delegates straight to `SynRuntime.execute_workflow()` (same path for `LLM` and `TOOL` agents; added `--max-concurrency`, `--timeout`, `--retries`, `--trace`, `--continue-on-error`).
- **Wired governance & observability:** `ExecutionCircuitBreaker`, `TraceRecorder`, and `provider_health` deprioritization (`>= 3` consecutive failures) now run inside `SynRuntime.execute_workflow()` and `SynRuntime.call_model()`.
- **CI & packaging hygiene:** `.github/workflows/ci.yml` now executes all 9 offline test files (including `test_effects_v110.py`, `test_security_v112.py`, and `test_dag_runtime_v113.py`); removed duplicate `setup.py` in favor of `pyproject.toml`; updated `Dockerfile`; migrated `examples/sovereign_pipeline.synai` `writer` to explicit `fs:write`.

### v1.14.0 - Typed Failures, Explicit DAG States, Unified Profile Governance & DSL Fixes (Completed 2027-01-02)
Based directly on the second deep code audit of `runtime.py`, `parse.py`, and `trace.py`:
- **Typed failure semantics:** `ToolNotRegisteredError`, `ToolExecutionError`, and `AllProvidersFailedError` replace silent string-wrapped errors.
- **Explicit DAG state machine:** `node_states` (`pending`/`running`/`completed`/`failed`/`skipped`/`cancelled`) ensures transitive skip propagation across `A(fail) -> B(skipped) -> C(skipped)` with `--continue-on-error`.
- **Non-blocking sync tools:** synchronous tools execute via `asyncio.to_thread()` so timeouts fire cleanly without freezing the event loop.
- **Unified governance & real cost hook:** `call_model()` and `_call_profile()` share `_invoke_provider_attempt()`, supporting optional `ProviderResponse` (`input_tokens`, `output_tokens`, `cost_usd`) feeding `ExecutionCircuitBreaker.record_actual_cost()` and `TraceRecorder`.
- **DSL & tracing fixes:** fixed `async: true` boolean bug in `parse.py`, added `timeout: ms/s/m` grammar support, implemented safe declarative edge `transform`/`filter`, added `threading.Lock()` to `TraceRecorder`, and added `tests/test_runtime_v114.py` to `.github/workflows/ci.yml` (10 test files).

### v1.14.1 - Lean Core Packaging Fix (Completed 2027-01-02)
- Made `AsyncOpenAI` lazy-imported inside `DeepSeekDriver._get_client()` and `GrokDriver._get_client()`, fixing `synai-mcp` and `Dockerfile` startup without `[providers]` extras (Glama build `01a2d65f-5ec7-70e7-986e-2c7f446bda21` passed in `13.2s` with `7/7` tools).

### v1.15.0 - Normalized ProviderResponse Across All 9 Drivers & Real Cost Accounting (Completed 2027-01-02)
- Added `synai/providers/usage.py` (`DEFAULT_MODEL_PRICING_USD_PER_1M`, `estimate_cost_usd`, `build_provider_response`, and OpenAI/Anthropic/Google/Ollama usage extractors).
- Added backward-compatible `generate_response() -> ProviderResponse` to all 9 drivers while preserving `generate() -> str`.
- Wired `SynRuntime._invoke_provider_attempt()` to call `generate_response()` when available, feeding actual/estimated USD cost, tokens, and `call_id` into `ExecutionCircuitBreaker.record_actual_cost()`, `TraceRecorder`, and `routing_success` events.
- Added optional `pricing_table` override on `SynRuntime`; explicitly zero-cost routes (`ollama`, `:free`, `openrouter/free`) return `0.0`, OpenRouter `usage.cost` takes precedence, and unknown models stay honestly `None`.
- Added `tests/test_provider_usage_v115.py` to `.github/workflows/ci.yml` (11 offline test files).

### v1.15.1 - OpenCode V2 MCP Config Schema Alignment (Completed 2027-01-02)
- Updated `generate_opencode_config()`, `export_opencode_skill_file()`, and MCP tool `synai_generate_opencode_config` to emit OpenCode V2 format by default (`mcp.servers.synai`, `disabled: true` only when disabled) while retaining `schema_version="v1"` for legacy V1 configs.

## Next / Planned (External / Approval-Gated)

- Wait for maintainer review/merge on `punkpeye/awesome-mcp-servers` PR [#25997](https://github.com/punkpeye/awesome-mcp-servers/pull/25997) (checks green: `has-emoji`, `has-glama`, `valid-name`).
- Publish `synai` on PyPI + register on the official **MCP Registry** (`registry.modelcontextprotocol.io`, replacing maintainer-only `modelcontextprotocol/servers`). Packaging, `server.json`, and OIDC workflow (`publish-pypi.yml`) are ready; pending one-time Trusted Publisher setup on `pypi.org` (see `docs/PUBLISHING.md`).
- Submit YAML listing to `awesome-opencode/awesome-opencode` once `linces/SynAI` reaches its `25`-star requirement (`anomalyco/opencode` `packages/plugins` is official-only; `cline/cline` requires an approved issue first).
- Optional PyPI publication (`pip install synai` + `pip install synai[providers]`) to simplify `pipx` / `uv` installs.
- Claim/publish remaining HOL Guard Extension Studio Setup guide once Cloudflare WAF rule on `PATCH /api/guard/extensions/mcp.synai/profile` is cleared (`hashgraph-online/hol-guard` Discussion `#11371`).
- Keep `.blood` stub idioms aligned with newer pre-alpha Blood compiler releases.
- Pluggable memory interface (in-memory default; keep core DB-free) and longer-term DSL control flow (`if`/`else`, bounded `repeat until`).
- External SDKs (Delphi/PHP/Dart), REST/WebSocket API, and visual builder intentionally deferred until runtime API stabilizes further.

## Contributions

- Issues: [github.com/linces/SynAI/issues](https://github.com/linces/SynAI/issues)
- Quality gate: `python scripts/check_quality.py`
- License: standard **MIT** (`2025-2027 Linces Marques`)
