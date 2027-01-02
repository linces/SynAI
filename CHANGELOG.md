# Changelog

All notable changes to SynAI are documented here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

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
