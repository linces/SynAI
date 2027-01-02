# Honest Comparison & Clean-Room Cooperation: SynAI, Blood, and OpenCode

**English** | [Português (BR)](BLOOD_OPENCODE_INTEROP.pt-BR.md)

This study relies exclusively on public official sources. Zero external code is copied, and no formal partnership is assumed.

## Official Public Sources

- **Blood** (systems programming language by Anomaly, MIT license, pre-alpha): https://github.com/anomalyco/blood
- **Blood `SKILL.md`** (agent instructions, `dev` default branch): https://github.com/anomalyco/blood/blob/dev/skills/blood/SKILL.md
- **OpenCode** (model-agnostic terminal coding agent): https://opencode.ai | https://github.com/opencode-ai/opencode
- **SynAI** (declarative Python DSL for multi-LLM orchestration): https://github.com/linces/SynAI

## Side-by-Side Comparison

| Dimension | SynAI (`v1.10.0`) | Blood (`anomalyco/blood`) | OpenCode (`opencode.ai`) |
| :--- | :--- | :--- | :--- |
| **Role** | Declarative Python DSL for orchestrating multi-LLM pipelines with fallback routing. | Compiled systems language (LLVM/WASM) built for AI coding agents. | Terminal/desktop AI coding agent with MCP support and 200+ models. |
| **License / status** | OSS (`linces/SynAI`), Python `3.10+`. | MIT, pre-alpha (crypto/TLS unaudited per official README). | OSS, active terminal agent. |
| **Core strength** | Semantic routing (`best-coder`, `best-free`, `best-local`), `9` drivers, DAG cycle detection, effect guards, MCP stdio server. | Fast incremental `blood check`, selective `blood test`, ownership without lifetimes, explicit `needs`/`fails` effects. | Terminal UX, `build`/`plan` modes, `opencode.jsonc`, native MCP integration. |
| **What it is NOT** | Not a native compiler or memory-safety verifier. | Not a multi-LLM prompt/pipeline router. | Not a compiled language or standalone DAG runtime. |

## Clean-Room Cooperation Architecture

Because each tool owns a distinct layer, they cooperate cleanly with zero hard coupling:

1. **UX / Editor Layer (`OpenCode`):**
   - `export_opencode_skill_file(target_dir)` writes `.opencode/skills/synai/SKILL.md` and `opencode.jsonc` (OpenCode V2 default: `mcp.servers.synai`, `["python", "-m", "synai.mcp_server"]`; pass `schema_version="v1"` for legacy V1 configs, or run `opencode mcp add synai -- synai-mcp`).
2. **Orchestration & Policy Layer (`SynAI`):**
   - Declares agent capabilities, semantic model profiles, and explicit `needs` (`llm`, `fs`, `fs:read`, `fs:write`, `network`, `clock`, `mcp`, `shell`).
   - Enforces static least privilege and opt-in verifier DAG gates via `validate_manifest_effects(manifest, allowed_effects, require_verifier_before)`.
   - Exchanges pipelines via portable JSON (`synai-agent-manifest/v1`).
   - Emits clean-room `.blood` interface skeletons via `export_blood_contract_stub(manifest)`.
   - **Explicit boundary (confused-deputy note):** SynAI checks static declarations before execution and does not attenuate or sandbox external MCP servers at runtime. Runtime enforcement belongs in an adjacent tool firewall (such as **HOL Guard**, Apache-2.0, merged in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) via `contributions/mcp-servers/mcp.synai.json`) or OS/container sandbox.
3. **Deterministic Verification Layer (`Blood CLI`):**
   - `run_blood_check(path, mode="check"|"test")` invokes `blood` with an argument list (`shell=False`) and gracefully returns `blood_not_installed` if absent.
   - `parse_blood_check_output()` + `check_and_repair_loop()` feed structured compiler errors into a capped retry loop.

## Verified Compiler Status (`blood 0.0.30`)

- **Closed gap:** GitHub Actions CI (`blood-check` job) installs the official **Blood `0.0.30`** toolchain, scaffolds a real package via `blood new`, injects the `.blood` stub generated from `examples/sovereign_pipeline.synai` (with `@derive(Copy)` and active `if task.id.is_empty() { fail BridgeError {} }` guard), and enforces **both `blood check` and `blood lint` strictly** (zero errors, zero advices; verified green in [run/53194654692](https://github.com/linces/SynAI/actions/runs/53194654692)).
- **Remaining caveat:** Blood is still pre-alpha (no pre-1.0 backward-compatibility guarantee), so future Blood releases may require adjusting generated stub idioms.

## Compliance Guarantees

- Zero copied source code, grammar, or compiler internals from Blood or OpenCode.
- Open data exchange only (`JSON`, `SKILL.md`, stub text) plus safe argument-list CLI execution (`shell=False`).
