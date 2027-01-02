# SynAI (`v1.14.0`)

[![CI](https://github.com/linces/SynAI/actions/workflows/ci.yml/badge.svg)](https://github.com/linces/SynAI/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/linces/SynAI)](https://github.com/linces/SynAI/releases/latest)
[![License: MIT](https://img.shields.io/github/license/linces/SynAI)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10--3.13-blue)](pyproject.toml)
[![HOL Guard](https://img.shields.io/badge/HOL%20Guard-merged%20%2311351-16a34a)](https://github.com/hashgraph-online/hol-guard/pull/11351)
[![Glama Score](https://glama.ai/mcp/servers/linces/SynAI/badges/score.svg)](https://glama.ai/mcp/servers/linces/SynAI)

[English](README.md) | **Português (BR)**

DSL declarativa em Python para orquestração multi-LLM, fallback automático, detecção de ciclos no DAG, contratos de efeitos de menor privilégio e interoperabilidade clean-room com **Blood** e **OpenCode**.

## Início Rápido (Sem Chave de API)

```bash
pip install -e .
python examples/blood_opencode_interop.py
synai check examples/demo.synai
synai export-manifest examples/demo.synai --project demo
synai validate-effects examples/demo.synai --allow llm
synai export-blood-stub examples/demo.synai --project demo
synai-mcp
```

## Principais Recursos (`v1.14.0`)

- **9 drivers e catálogo 2026/2027:** Anthropic, OpenAI (`gpt-4.1`, `o3-mini`, `o4-mini`, `gpt-5`), Google Gemini, xAI Grok (`grok-4`), DeepSeek (`deepseek-v4`, `deepseek-v4-pro`, `deepseek-reasoner`), OpenRouter (`qwen4-max`, `qwen-3.8`, `qwen3-coder`, `glm-5.4`, `glm-5.3`, `kimi-k2`, `llama-4-maverick`, `llama-4-scout`, `mistral-medium-3`), Groq, Ollama (local) e NVIDIA NIM (`NvidiaDriver`). Os perfis `best-coder`/`best-reasoner` priorizam DeepSeek V4 Pro -> GLM 5.4 -> Qwen 4 Max antes de provedores pagos opcionais.
- **Perfis semânticos de modelo:** roteie por intenção (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`) sem fixar IDs no código.
- **Detecção de ciclos no DAG (`synai/weaver.py`):** rejeita loops infinitos com `nx.simple_cycles` e exporta `links` compatível com NetworkX 3.x.
- **Squads e memória limitada (`synai/squad.py`):** `AgentIdentity` com `needs` explícitos, `MemoryBuffer` FIFO e `SquadRegistry` filtrando por capacidade e `allowed_effects`.
- **Ponte clean-room Blood & OpenCode (`synai/bridges/blood_opencode.py`):**
  - `export_agent_manifest` / `import_agent_manifest` (`synai-agent-manifest/v1`)
  - `validate_manifest_effects` (trava estática de menor privilégio para `llm`, `fs`, `fs:read`, `fs:write`, `network`, `clock`, `mcp`, `shell` + gate opt-in `require_verifier_before` no DAG)
  - `export_blood_contract_stub` (esqueleto clean-room `.blood` com `namespace`, `pub struct`, `needs { ... }`, `fails { BridgeError }`, `FileSystemRead`/`FileSystemWrite`)
  - `parse_blood_check_output` + `check_and_repair_loop` (diagnósticos estruturados + loop limitado de correção)
  - `export_opencode_skill_file` (grava `.opencode/skills/synai/SKILL.md` e `opencode.jsonc`)
  - `run_blood_check` (lista de argumentos, `shell=False`, fallback previsível `blood_not_installed`)
- **Verificação real no CI com Blood `0.0.30` (`blood check` + `blood lint` estritos):** o GitHub Actions cria um pacote real via `blood new`, copia o stub `.blood` gerado (`@derive(Copy)` + guard ativo `BridgeError`) e valida ambos os comandos em todo push e tag.
- **Gate automático de qualidade (`scripts/check_quality.py`):** varre todos os `.py`/`.md`/`.synai`/`.blood` contra segredos, emojis, `shell=True` e clichês de LLM.
- **Servidor MCP stdio (`synai/mcp_server.py`):** servidor JSON-RPC 2.0 (`synai-mcp`) com transporte em stdlib (o pacote `synai` instala dependências leves via `pyproject.toml`; use `pip install .[providers]` para SDKs Anthropic/OpenAI/Google). Expõe 7 tools: 5 em memória, `synai_check_graph` (grava arquivos temporários via `tempfile.TemporaryDirectory()`) e `synai_blood_check` (subprocesso com `shell=False`, `allowed_roots` opcional).
- **Motor real de execução por DAG (`v1.14.0`):** `SynRuntime.execute_workflow()` agenda ondas `nx.topological_generations` em paralelo (`asyncio.gather` + `Semaphore`), mantém `node_states` explícitos com propagação transitiva de `skipped`, lança erros tipados (`ToolNotRegisteredError`, `ToolExecutionError`, `AllProvidersFailedError`), roda tools síncronas em `asyncio.to_thread()`, aplica `transform`/`filter` declarativos e timeouts `ms/s/m`, unifica `call_model()` e `_call_profile()` com `ProviderResponse` opcional (custo real no `ExecutionCircuitBreaker` + `TraceRecorder` thread-safe) e unifica o `synai run` no CLI.
- **Fronteira honesta em 3 camadas:** o SynAI valida estaticamente o DAG, ausência de atalhos sem verificador (`NetworkX`), anti-escalada opt-in (`--no-privilege-escalation`) e contratos de claim (`synai-verification-claim/v1`) *antes* da execução; ele **não** faz sandbox nem atenuação dentro de tools MCP externas em runtime. Use junto com um firewall de runtime (como o **HOL Guard**, integração aceita em [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) via `contributions/mcp-servers/mcp.synai.json`) ou isolamento de SO/container.
- **Kit de segurança e operação v1.12.0:** core enxuto (`pip install .[providers]` para SDKs Anthropic/OpenAI/Google), `Dockerfile` não-root, MCP `ping` + trava `allowed_roots` contra traversal, `manifest_sha256` canônico + `synai diff-manifest`, políticas JSON (`--policy`), sonda física de arquivo-marcador (`synai.testing.run_marker_file_probe`), trace/replay JSONL (`synai.trace`) e `ExecutionCircuitBreaker` thread-safe (`synai.circuit_breaker`).

## Perfis de Modelo

| Perfil | Uso Principal |
| :--- | :--- |
| `best-coder` | Geração, refatoração e debug de código |
| `best-reasoner` | Análise, planejamento e verificação |
| `best-fast` | Baixa latência |
| `best-free` | Prioriza modelos gratuitos |
| `best-rag` | Contexto longo |
| `best-writer` | Documentação técnica |
| `best-local` | Execução local offline (Ollama) |
| `auto` | Cascata completa de fallback |

## Integrações

- **HOL Guard (firewall MCP de runtime, aceito em `main`):** [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) adiciona `contributions/mcp-servers/mcp.synai.json` (`external`, `opt-in`, `direct-command: "synai-mcp"`) e o contrato `contracts/extensions/trust/command.mcp-synai.v1.json`. Política padrão: 6 tools puras/locais em `inherit`; `synai_blood_check` e `other` em `review`.
- **Blood `0.0.30` & OpenCode:** geração clean-room de stubs `.blood` (validados no CI com `blood check` + `blood lint`) e exportação de `.opencode/skills/synai/SKILL.md` + `opencode.jsonc`.
- **Diretório Glama MCP:** [`linces/SynAI` (`synai-mcp`)](https://glama.ai/mcp/servers/linces/SynAI) está publicado no Glama, onde você pode inspecionar as tools, ver a nota de qualidade e testar online com o [MCP Inspector](https://glama.ai/mcp/inspector).

## Documentação

| Documento | English (Primário) | Português (BR) |
| :--- | :--- | :--- |
| Manual de Agentes | [docs/AGENT_MANUAL.md](docs/AGENT_MANUAL.md) | [docs/AGENT_MANUAL.pt-BR.md](docs/AGENT_MANUAL.pt-BR.md) |
| Interop Blood & OpenCode | [docs/BLOOD_OPENCODE_INTEROP.md](docs/BLOOD_OPENCODE_INTEROP.md) | [docs/BLOOD_OPENCODE_INTEROP.pt-BR.md](docs/BLOOD_OPENCODE_INTEROP.pt-BR.md) |
| Triagem Público vs Privado | [docs/PUBLIC_VS_PRIVATE_TRIAGE.md](docs/PUBLIC_VS_PRIVATE_TRIAGE.md) | — |
| Roadmap | [docs/roadmap.md](docs/roadmap.md) | [docs/roadmap.md](docs/roadmap.md) |
| Guia de Exemplos | [examples/README.md](examples/README.md) | [examples/README.md](examples/README.md) |

## Segurança

- Copie `.env.example` para `.env`; nunca versione chaves de API ou bancos locais.
- Licença **MIT padrão** (`2025-2027 Linces Marques`); veja [CONTRIBUTING.md](CONTRIBUTING.md).
- A execução de subprocesso em `run_blood_check` usa sempre lista de argumentos com `shell=False`.
- Especificações antigas estão arquivadas em [docs/archive/](docs/archive/README.md).
