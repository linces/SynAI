# Changelog

All notable changes to SynAI are documented here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [1.15.1] - 2027-01-02

### Fixed
- **OpenCode V2 MCP config schema (`synai/bridges/blood_opencode.py`, `synai/mcp_server.py`):** `generate_opencode_config()` and `export_opencode_skill_file()` now default to the OpenCode V2 schema (`mcp.servers.synai`, omitting `enabled` and setting `disabled: true` only when disabled) while keeping explicit `schema_version="v1"` compatibility for legacy V1 configs.

## [1.15.0] - 2027-01-02

### Added
- **Normalized usage & cost module (`synai/providers/usage.py`):** added `DEFAULT_MODEL_PRICING_USD_PER_1M` reference rates, `estimate_cost_usd()`, `build_provider_response()`, and usage extractors for OpenAI-compatible payloads/SDK objects, Anthropic, Google Gemini, and Ollama.
- **`generate_response() -> ProviderResponse` on all 9 drivers:** implemented across OpenAI, Anthropic, Google Gemini, DeepSeek, Grok, Groq, NVIDIA NIM, Ollama, and OpenRouter while keeping `generate() -> str` 100% backward-compatible.
- **Optional `pricing_table` override on `SynRuntime`:** unknown models stay honestly `cost_usd=None`; `ollama`, `:free`, and `openrouter/free` report `0.0`; OpenRouter explicit `usage.cost` overrides estimates.
- **Offline test suite `tests/test_provider_usage_v115.py`:** added to `.github/workflows/ci.yml` (11 offline test files across Python 3.10 to 3.13).

### Changed
- **`SynRuntime._invoke_provider_attempt()`:** prefers `driver.generate_response()` over `driver.generate()`, feeding real/estimated token counts, `call_id`, and `cost_usd` directly into `ExecutionCircuitBreaker.record_actual_cost()`, `TraceRecorder`, and `routing_success` events.

## [1.14.1] - 2027-01-02

### Fixed
- **Core install without `[providers]` crashed on import:** made `AsyncOpenAI` import lazy inside `DeepSeekDriver._get_client()` and `GrokDriver._get_client()` (matching `GroqDriver`), fixing `ModuleNotFoundError: No module named 'openai'` when running `synai-mcp` or `Dockerfile` with lean core dependencies only.

## [1.14.0] - 2027-01-02

### Fixed
- **Typed tool errors (`synai/interfaces.py`, `synai/runtime.py`):** `_tool_adapter()` now raises `ToolNotRegisteredError` (fatal, no wasted retries) and `ToolExecutionError` (retryable) instead of returning warning/error strings as valid outputs.
- **Typed LLM exhaustion error:** `call_model()` and `_call_profile()` now raise `AllProvidersFailedError` when every attempted candidate fails instead of returning error text as a completed response.
- **Transitive DAG state propagation:** `execute_workflow()` now maintains explicit `node_states` (`pending`, `running`, `completed`, `failed`, `skipped`, `cancelled`); `A(fail) -> B(skipped) -> C(skipped)` propagates cleanly even with `--continue-on-error`.
- **Non-blocking sync tools:** `_tool_adapter()` runs synchronous Python functions via `asyncio.to_thread()` so `asyncio.wait_for()` timeouts fire promptly without blocking the event loop.
- **Unified governance for `_call_profile()` & `call_model()`:** both paths now route through `_invoke_provider_attempt()`, sharing `provider_health`, `ExecutionCircuitBreaker`, `TraceRecorder`, and real cost tracking.
- **DSL `async: true` bug & duration timeouts (`synai/parse.py`):** fixed `async_opt` returning `False` when `BOOL` was already `True`, and extended `timeout_opt` to accept `ms`, `s`, and `m` durations (e.g. `timeout: 500ms`, `timeout: 2m`).
- **Thread-safe tracing (`synai/trace.py`):** added `threading.Lock()` around JSONL appends and explicit `store_payload=False` privacy default (`tokens`, `input_tokens`, `output_tokens`, `cost_usd=None` when unmeasured).

### Added
- **`ProviderResponse` contract (`synai/interfaces.py`):** optional structured driver response (`content`, `provider`, `model`, `input_tokens`, `output_tokens`, `cost_usd`, `duration_ms`, `call_id`) feeding `ExecutionCircuitBreaker.record_actual_cost()` and `TraceRecorder` (plain `str` remains backward-compatible).
- **Safe declarative edge `transform` / `filter` (`synai/runtime.py`):** `transform` supports `trim`/`strip`, `lower`, `upper`, `lines`, `json`; `filter` supports `non_empty`, `contains:`, `not_contains:`, `regex:` (unknown values fail loudly).
- **Offline test suite `tests/test_runtime_v114.py`:** added to `.github/workflows/ci.yml` (all 10 offline test files now run on Python 3.10 to 3.13).

## [1.13.0] - 2027-01-02

### Added
- **Real DAG execution engine (`synai/runtime.py`):** replaced sequential statement execution and artificial `asyncio.sleep` delays with NetworkX `topological_generations` wave scheduling, parallel `asyncio.gather` bounded by `Semaphore(max_concurrency)`, real `asyncio.wait_for` per-node timeouts (numeric or duration strings like `45s`/`500ms`), real retries with bounded exponential backoff, cycle rejection, and `fail_fast` / branch-skip propagation.
- **Runtime governance & observability wired in:** integrated optional `ExecutionCircuitBreaker`, `TraceRecorder`, and per-provider health tracking (`provider_health`, deprioritizing providers with `>= 3` consecutive failures) directly into `SynRuntime.execute_workflow()` and `SynRuntime.call_model()`.
- **Offline unit test suite:** added `tests/test_dag_runtime_v113.py` covering parallel waves, real timeouts, retries, cycle rejection, circuit breaker integration, provider health ordering, and unified CLI execution.

### Changed
- **Unified CLI and Runtime (`synai/cli.py`):** `synai run` now delegates directly to `SynRuntime.execute_workflow()` for both `LLM` and `TOOL` agents (added `--max-concurrency`, `--timeout`, `--retries`, `--trace`, `--continue-on-error`).
- **Single-source packaging:** removed duplicated `setup.py` and consolidated all metadata, dependencies, extras, and entry points in `pyproject.toml`; updated `Dockerfile`, `SECURITY.md`, READMEs, and manuals.
- **CI parity (`.github/workflows/ci.yml`):** added `tests/test_effects_v110.py`, `tests/test_security_v112.py`, and `tests/test_dag_runtime_v113.py` to the offline pytest matrix (all 9 test files now run on Python 3.10 to 3.13).
- **Clean example:** declared explicit `needs: ["llm", "fs:write"]` on `writer` in `examples/sovereign_pipeline.synai` (zero legacy `fs` warnings).

## [1.12.0] - 2027-01-02

### Added
- **Wave 1 (Hardening & packaging):** optional `providers` extras (`anthropic`, `openai`, `google-generativeai`) in `pyproject.toml` and `setup.py`; non-root `Dockerfile` and `.dockerignore`; MCP `ping` method; strict JSON-RPC `-32602` validation; optional `allowed_roots` traversal guard in `run_blood_check` / `synai_blood_check`; explicit `warnings[]` for coarse legacy `fs`.
- **Wave 2 (Graph soundness, delegation & physical probe):** NetworkX bypass-path verification (`bypass_paths`) ensuring all paths to protected effects pass through a verifier node; opt-in `no_privilege_escalation` (`--no-privilege-escalation` CLI/MCP); first-class verification claim contract (`build_verification_claim`, `validate_verification_claim`, `synai-verification-claim/v1`); offline physical marker-file boundary probe (`synai/testing/boundary_probe.py`: `run_marker_file_probe`, `guarded_write_in_sandbox`).
- **Wave 3 (Policy, hashing, trace & circuit breaker):** canonical `manifest_sha256` (`compute_manifest_hash`), deterministic `diff_manifests` and CLI `synai diff-manifest --fail-on-escalation`, declarative JSON policy loader (`load_policy_file`) and CLI `synai validate-effects --policy`, append-only JSONL trace recorder/replay (`synai/trace.py`), and thread-safe local `ExecutionCircuitBreaker` (`synai/circuit_breaker.py`).
- Comprehensive offline unit test suite `tests/test_security_v112.py`.

### Fixed
- Updated stale `opencode-ai/opencode` reference to `anomalyco/opencode` in `synai/bridges/blood_opencode.py`.
- Synchronized package metadata version (`1.12.0`) across `synai/__init__.py`, `synai/weaver.py`, `synai/mcp_server.py`, `setup.py`, and `pyproject.toml`.

## [1.10.0] - 2027-01-01

### Added
- Granular filesystem effects `fs:read` and `fs:write` alongside conservative legacy `fs` (`effect_is_allowed()` in `synai/squad.py`).
- Opt-in verifier DAG gate (`require_verifier_before` in `validate_manifest_effects()`, CLI flag `--require-verifier-before`, and MCP `synai_validate_effects` argument).
- Negative boundary unit test (`tests/test_effects_v110.py`) documenting the static DAG vs runtime (*confused-deputy*) boundary.
- `FileSystemRead` / `FileSystemWrite` mappings in `.blood` contract stubs.
- Repository community health and governance files (`SECURITY.md`, `CHANGELOG.md`, `CODE_OF_CONDUCT.md`, `pyproject.toml`, `.github/` templates, `dependabot.yml`).
- External opt-in **HOL Guard** MCP integration merged upstream in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) (`contributions/mcp-servers/mcp.synai.json` + trust contract `command.mcp-synai.v1.json`).

### Fixed
- Clarified `synai-mcp` documentation across READMEs, manuals, and `synai/mcp_server.py` docstring (7 tools; stdlib JSON-RPC transport vs `setup.py` runtime deps; `synai_check_graph` temp file `check_linked.synx`; `synai_blood_check` subprocess `shell=False`).
- Published `docs/roadmap.md` publicly (removed from `.gitignore`).

## [1.9.1]

### Fixed
- Resolved audit findings, expanded 2026/2027 LLM model catalog, archived legacy specs, and enabled auto-discovery scanning in `scripts/check_quality.py`.
- Synchronized EN/PT-BR READMEs, manuals, examples, and package versions.
- Untracked compiled `__pycache__` `.pyc` bytecode files.

## [1.9.0]

### Added
- Promoted real **Blood `0.0.30`** verification (`blood check` + strict `blood lint` with `@derive(Copy)` and active `BridgeError` guard) to GitHub Actions CI.
- Standardized English-primary CLI/weaver/docs with PT-BR companions.

## [1.8.0] - [1.8.1]

### Added
- Least-privilege `validate_manifest_effects`, clean-room `.blood` contract stub generator (`export_blood_contract_stub`), structured `parse_blood_check_output`, and capped `check_and_repair_loop`.
- `export_opencode_skill_file` writing `.opencode/skills/synai/SKILL.md` and `opencode.jsonc`.
- Refreshed EN/PT-BR manuals and DSL `//` comment handling.

## [1.7.0]

### Added
- Stdio MCP server (`synai-mcp`), CLI `check` / `export-manifest`, `SquadRegistry`, bounded FIFO `MemoryBuffer`, and GitHub Actions CI.

## [1.0.0] - [1.6.0]

### Added
- Lark DSL parser (`orchestrator`, `agents`, `workflow`, `intent`, `connect`, `runtime`), NetworkX DAG linker with cycle detection, 9 provider drivers, and semantic model profiles (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`).
