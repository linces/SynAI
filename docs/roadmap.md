# SynAI — Roadmap

**Last updated:** January 2027 (`v1.10.0`)

## Completed

### v1.0 – v1.6 — DSL, DAG Linker, Multi-Provider Registry & Semantic Profiles
- Lark grammar (`orchestrator`, `agents`, `workflow`, `intent`, `connect`, `runtime`) and JSONSchema validation.
- NetworkX DAG cycle detection (`nx.simple_cycles`) and `links` export.
- 9 provider drivers (Anthropic, OpenAI, Google Gemini, xAI Grok, DeepSeek, OpenRouter, Groq, Ollama, NVIDIA NIM) and semantic profiles (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`).

### v1.7.0 – v1.9.1 — Squads, Clean-Room Blood/OpenCode Bridge, MCP Stdio & Strict CI
- `AgentIdentity`, bounded FIFO `MemoryBuffer`, `SquadRegistry`.
- Portable `synai-agent-manifest/v1`, `validate_manifest_effects`, `.blood` contract stub generator (`export_blood_contract_stub`), structured `parse_blood_check_output`, and capped `check_and_repair_loop`.
- Stdio JSON-RPC 2.0 MCP server (`synai-mcp`, stdlib transport; `synai` package installs deps via `setup.py`; 7 tools: 5 in-memory + `synai_check_graph` temp files + `synai_blood_check` subprocess via `shell=False`).
- Strict GitHub Actions CI across Python `3.10–3.13` plus real **Blood `0.0.30`** `blood check` + `blood lint` verification.
- Auto-discovery quality gate (`scripts/check_quality.py`), EN/PT-BR manuals, standard MIT license.

### v1.10.0 — Granular Effects, Opt-In Verifier DAG Stage & Honest Boundary Tests
Based directly on technical feedback from `r/LLMDevs` (`alissonidalo` / Ailin¹, `segadiarrah`, and `kantorcodes1` / HOL Guard):
- Granular `fs:read` and `fs:write` effects alongside conservative legacy `fs` (allowing only `fs:read` denies both `fs:write` and coarse `fs`).
- Opt-in `--require-verifier-before` DAG stage check in CLI, Python API, and `synai_validate_effects` MCP tool (`producer -> verifier -> writer`).
- Negative boundary test documenting the static vs runtime (*confused-deputy*) split (`tests/test_effects_v110.py`).
- Mapped `FileSystemRead` / `FileSystemWrite` names in `.blood` contract stubs.
- Fixed `synai/mcp_server.py` docstring (5 -> 7 tools) and synchronized EN/PT-BR docs.

### HOL Guard External MCP Integration (`hashgraph-online/hol-guard#11351` - Merged 2027-01-02)
- Merged upstream in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) by `kantorcodes` (approved by `kantorcodes` and `internet-dot`, 3 commits, 309 checks).
- `contributions/mcp-servers/mcp.synai.json` (`trustClass: "external"`, `activation: "opt-in"`, `launch.kind: "direct-command"`, `command: "synai-mcp"`).
- 6 pure/local tools on `inherit`, `synai_blood_check` and `other` on `review`.
- Per-extension trust binding `contracts/extensions/trust/command.mcp-synai.v1.json`.

## Next / Planned

### Packaging & Registry Hygiene
- Optional PyPI publishing (`pyproject.toml` and `setup.py` are now present) to simplify `pipx` / `uv` installs.
- Claim the `mcp.synai` publisher page on Extension Studio and evaluate directory listings (`glama.ai` + `awesome-mcp-servers`).
- Keep `.blood` stub idioms aligned with newer pre-alpha Blood compiler releases.

### Longer-Term (DSL & Runtime)
- Declarative `if` / `else` and bounded `repeat until` workflow control flow.
- Optional runtime policy examples pairing `synai-mcp` (static DAG + effects) with runtime tool firewalls / OS sandboxing.

## Contributions

- Issues: [github.com/linces/SynAI/issues](https://github.com/linces/SynAI/issues)
- Quality gate: `python scripts/check_quality.py`
- License: standard **MIT** (`2025-2027 Linces Marques`)
