# SynAI Agent Manual (`v1.10.0`)

**English** | [Português (BR)](AGENT_MANUAL.pt-BR.md)

Operational manual for CLI agents (OpenCode, Blood agents, or custom scripts) integrating with SynAI safely and cheaply.

## 1. Safe 5-Step Workflow

1. **Validate syntax & DAG cycles:** run `synai check <file.synai>` (or MCP `synai_check_graph`) before calling any paid LLM.
2. **Export portable manifest:** run `synai export-manifest <file.synai> --project <name>` to produce `synai-agent-manifest/v1`.
3. **Enforce least-privilege effects (and optional verifier gates):** run `synai validate-effects <file.synai> --allow llm,fs:read` (use `fs:write`, `network`, `clock`, `mcp`, `shell` only when required; legacy `fs` is conservatively denied when only `fs:read` is allowed). Add `--require-verifier-before fs:write,shell` to require an explicit `VERIFIER`/`AUDITOR` (or `verify`/`review`/`audit` capability) predecessor in the DAG before write/shell nodes.
4. **Route via semantic profiles:** prefer `best-free`, `best-local`, `best-fast`, `best-coder`, or `best-reasoner` instead of hardcoded vendor models.
5. **Close the loop with deterministic checks:** when editing Blood modules, export a contract stub (`synai export-blood-stub`) and run `check_and_repair_loop()` with a tight retry budget (`max_retries=2`).

## 2. CLI Reference

| Command | Purpose | Network / Keys |
| :--- | :--- | :--- |
| `synai parse <file.synai> [-o ast.json]` | Parse DSL to AST JSON | None |
| `synai build <file.synai> [-o val.synx]` | Validate AST schema | None |
| `synai link <val.synx>` | Link DAG & reject cycles (`edges="links"`) | None |
| `synai check <file.synai\|.synx>` | Parse + validate + cycle check in one step | None |
| `synai export-manifest <file> [--project] [-o]` | Export `synai-agent-manifest/v1` JSON | None |
| `synai validate-effects <file> --allow llm,fs:read [--require-verifier-before fs:write,shell]` | Exit `1` if any agent exceeds allowed `needs` or misses a verifier predecessor | None |
| `synai export-blood-stub <file> [--project] [-o]` | Emit clean-room `.blood` contract stub | None |
| `synai run <val.synx> [--real] [--policy free] [--api-key] [--xai-key] [--google-key]` | Execute workflow (topological check, single event loop, mock by default) | Only with `--real` |
| `synai-mcp` | Start stdio MCP server (stdlib JSON-RPC transport; `synai` package installs deps via `pyproject.toml`) | None |

## 3. MCP Stdio Server (`synai-mcp`)

Run `python -m synai.mcp_server` (or `synai-mcp`) using newline-delimited JSON-RPC 2.0 over stdin/stdout.

| Tool | Inputs | Returns |
| :--- | :--- | :--- |
| `synai_export_manifest` | `source`, `project_name?` | `synai-agent-manifest/v1` JSON (in-memory) |
| `synai_check_graph` | `source` | `ok`, `nodes`, `edges`, `version`, `summary` (writes temp files via `TemporaryDirectory()`) |
| `synai_route_profile` | `profile?` | Resolved model chain + available profiles |
| `synai_blood_check` | `target_path`, `mode?` (`check`\|`test`) | Structured CLI result (`shell=False`) |
| `synai_generate_opencode_config` | `schema_version` (`v2`/`v1`), `enabled` | Ready `opencode.jsonc` (V2 `mcp.servers.synai` default; V1 legacy opt-in) |
| `synai_validate_effects` | `source`, `allowed_effects?`, `require_verifier_before?` | `ok`, `checked_agents`, `violations[]`, `verifier_violations[]` |
| `synai_export_blood_stub` | `source`, `project_name?` | Clean-room `.blood` contract skeleton |

## 4. OpenCode One-Line Drop-In

```python
from synai import export_opencode_skill_file

written = export_opencode_skill_file(".", project_name="MyProject")
print(written)  # .opencode/skills/synai/SKILL.md + opencode.jsonc
```

## 5. Squads & Bounded Memory

```python
from synai import AgentIdentity, SquadRegistry

reg = SquadRegistry()
reg.register(AgentIdentity(
    name="reviewer",
    squad="qa",
    role="auditor",
    capabilities=("review",),
    needs=("llm",),
    model_profile="best-reasoner",
))

safe = reg.route_by_capability("review", allowed_effects=("llm",))
```

## 6. Security Rules

- Never commit `.env`, API keys, or local `.db` files.
- Keep `run_blood_check` strictly on argument-list execution (`shell=False`).
- Always test offline first with mocked `runner` / `check_fn` hooks.
- `TOOL` agents never infer the `"llm"` effect automatically; declare only what they need.
- Run `python scripts/check_quality.py` before opening a PR.
- Use `MemoryBuffer(max_items=50)` to prevent unbounded prompt growth.
- **Static vs runtime boundary:** `synai_validate_effects` checks declared `needs` before execution and does not sandbox external MCP tools at runtime. Pair `synai-mcp` with a runtime tool firewall (such as **HOL Guard**, merged in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351)) or OS/container sandboxing for untrusted tools.
