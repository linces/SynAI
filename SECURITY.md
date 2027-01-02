# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `1.13.x` | Yes |
| `< 1.13` | No |

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities, exposed credentials, or exploit details.

Report privately via **GitHub Private Vulnerability Reporting** (`Security -> Advisories -> Report a vulnerability`) on `https://github.com/linces/SynAI`.

Include:
- affected version or commit SHA;
- minimal offline reproduction steps;
- expected vs actual boundary behavior.

You should receive an initial acknowledgment within 7 days.

## Scope & Honest Security Boundaries

To set accurate expectations for integrators and runtime firewalls (such as **HOL Guard**, merged in [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351)):

- **MCP stdio server (`synai-mcp`):** the JSON-RPC 2.0 transport uses Python stdlib only; the `synai` package installs runtime dependencies via `pyproject.toml` (with heavy LLM SDKs isolated under `[providers]`).
- **Tool surface (`7` tools):**
  - `5` tools run in memory with no network calls or subprocesses: `synai_export_manifest`, `synai_route_profile`, `synai_generate_opencode_config`, `synai_validate_effects`, `synai_export_blood_stub`.
  - `synai_check_graph` writes a temporary file (`check_linked.synx`) inside `tempfile.TemporaryDirectory()`.
  - `synai_blood_check` invokes `blood check` or `blood test` as a subprocess (`shell=False`) against `target_path`.
- **Static vs runtime boundary:** SynAI enforces DAG cycle detection, declared `needs`, and optional verifier predecessors (`--require-verifier-before`) **before execution**. It does **not** sandbox or attenuate external MCP servers at runtime. Pair `synai-mcp` with a runtime tool firewall or OS/container isolation when running untrusted tools.
- **Secrets:** never commit `.env`, API keys, tokens, or local databases. Copy `.env.example` to `.env` for local runs.
