# Public vs Private Triage (`v1.10.0`)

Objective record of what was consolidated into public `https://github.com/linces/SynAI` and what remains strictly private.

## 1. Included in Public `linces/SynAI`

| Source | Consolidated Item | Reason |
| :--- | :--- | :--- |
| `SynAI` base (`v1.6`) | Lark parser, `weave.py` validator, async runtime, router, and `9` provider drivers (`Anthropic`, `OpenAI`, `Google`, `Grok`, `DeepSeek`, `OpenRouter`, `Groq`, `Ollama`, `NvidiaDriver`). | Existing open-source core; `NvidiaDriver` now re-exported in `synai/__init__.py`. |
| `SynAIPremium` (`synai/weaver.py`) | Cycle detection (`nx.simple_cycles`) + `node_link_data(G, edges="links")` (NetworkX 3.x fix), clean ASCII logs. | Only code improvement in `SynAIPremium` missing from public `v1.6`. |
| Clean-room pattern (`SuperAgente` concept) | `synai/squad.py`: `AgentIdentity`, bounded FIFO `MemoryBuffer`, `SquadMember`, `SquadRegistry` with `allowed_effects` filter. | Reimplemented from scratch; zero private state or databases. |
| Clean-room interop (`Blood` / `OpenCode`) | `synai/bridges/blood_opencode.py`: `synai-agent-manifest/v1` import/export, `validate_manifest_effects`, `export_blood_contract_stub`, `parse_blood_check_output`, `check_and_repair_loop`, `export_opencode_skill_file`, `run_blood_check` (`shell=False`). | Interoperability with zero copied external code. |
| Packaging & DX (`v1.7.0–v1.10.0`) | Stdio JSON-RPC 2.0 MCP server (`synai-mcp`, stdlib transport; package deps via `setup.py` / `pyproject.toml`), CLI `check` / `export-manifest` / `validate-effects` / `export-blood-stub`, strict GitHub Actions CI (`3.10–3.13` + `blood 0.0.30` check/lint), auto-discovery `scripts/check_quality.py`, community health files (`SECURITY.md`, `CHANGELOG.md`, `CODE_OF_CONDUCT.md`), EN/PT-BR manuals, `docs/roadmap.md`, and external opt-in **HOL Guard** integration ([hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351)). | Self-contained developer and agent experience. |

## 2. Kept STRICTLY PRIVATE (With Reason)

| Source | Excluded Item | Reason |
| :--- | :--- | :--- |
| `SynAI` / `SynAIPremium` | `.env`, `.env.backup` | API keys and local secrets (covered by `.gitignore`). |
| `SynAIPremium` | `docs/Premium.odt`, `docs/Kit de Engenharia Reversa.odt` | Closed commercial material outside OSS scope. |
| `SuperAgente` | `backend/.env` | Provider credentials. |
| `SuperAgente` | `memory_vault.db`, `brain.db`, `super_agente.db` | Local SQLite state with private history. |
| `SuperAgente` | `backend/app/agents/juridico/themis.py` | Private legal domain (air-gapped). |
| `SuperAgente` | `backend/app/agents/linces/jarvis.py`, `lifeos*`, `ingest_lifeos_manual.py` | Personal LifeOS data and automations. |
| `SuperAgente` | `zaptvupt/hermes.py`, `netsec.py`, `shell.py` | Internal infrastructure and private execution scripts. |

## 3. Verification

- Zero `.env`, `.db`, API keys, client records, or private paths exist in `linces/SynAI`.
- All CI tests run 100% offline with mocks/fixtures.
