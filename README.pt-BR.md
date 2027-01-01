# SynAI (`v1.9.0`)

[![CI](https://github.com/linces/SynAI/actions/workflows/ci.yml/badge.svg)](https://github.com/linces/SynAI/actions/workflows/ci.yml)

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

## Principais Recursos (`v1.9.0`)

- **9 drivers de provedores com fallback automático:** Anthropic, OpenAI, Google Gemini, xAI Grok, DeepSeek, OpenRouter, Groq, Ollama (local) e NVIDIA NIM (`NvidiaDriver` reexportado em `synai`).
- **Perfis semânticos de modelo:** roteie por intenção (`best-coder`, `best-reasoner`, `best-fast`, `best-free`, `best-rag`, `best-writer`, `best-local`, `auto`) sem fixar IDs no código.
- **Detecção de ciclos no DAG (`synai/weaver.py`):** rejeita loops infinitos com `nx.simple_cycles` e exporta `links` compatível com NetworkX 3.x.
- **Squads e memória limitada (`synai/squad.py`):** `AgentIdentity` com `needs` explícitos, `MemoryBuffer` FIFO e `SquadRegistry` filtrando por capacidade e `allowed_effects`.
- **Ponte clean-room Blood & OpenCode (`synai/bridges/blood_opencode.py`):**
  - `export_agent_manifest` / `import_agent_manifest` (`synai-agent-manifest/v1`)
  - `validate_manifest_effects` (trava de menor privilégio para `llm`, `fs`, `network`, `clock`, `mcp`, `shell`)
  - `export_blood_contract_stub` (esqueleto clean-room `.blood` com `namespace`, `pub struct`, `needs { ... }`, `fails { BridgeError }`)
  - `parse_blood_check_output` + `check_and_repair_loop` (diagnósticos estruturados + loop limitado de correção)
  - `export_opencode_skill_file` (grava `.opencode/skills/synai/SKILL.md` e `opencode.jsonc`)
  - `run_blood_check` (lista de argumentos, `shell=False`, fallback previsível `blood_not_installed`)
- **Verificação real no CI com Blood `0.0.30`:** o GitHub Actions cria um pacote real via `blood new`, copia o stub `.blood` gerado e passa no `blood check` em todo push e tag (run `53194023447` verde).
- **Servidor MCP stdio zero-dependência (`synai/mcp_server.py`):** servidor JSON-RPC 2.0 (`synai-mcp`) expondo 7 tools para agentes de terminal.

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

## Documentação

| Documento | English (Primário) | Português (BR) |
| :--- | :--- | :--- |
| Manual de Agentes | [docs/AGENT_MANUAL.md](docs/AGENT_MANUAL.md) | [docs/AGENT_MANUAL.pt-BR.md](docs/AGENT_MANUAL.pt-BR.md) |
| Interop Blood & OpenCode | [docs/BLOOD_OPENCODE_INTEROP.md](docs/BLOOD_OPENCODE_INTEROP.md) | [docs/BLOOD_OPENCODE_INTEROP.pt-BR.md](docs/BLOOD_OPENCODE_INTEROP.pt-BR.md) |
| Triagem Público vs Privado | [docs/PUBLIC_VS_PRIVATE_TRIAGE.md](docs/PUBLIC_VS_PRIVATE_TRIAGE.md) | — |
| Guia de Exemplos | [examples/README.md](examples/README.md) | [examples/README.md](examples/README.md) |

## Segurança

- Copie `.env.example` para `.env`; nunca versione chaves de API ou bancos locais.
- Licença **MIT padrão** (`2025-2027 Linces Marques`); veja [CONTRIBUTING.md](CONTRIBUTING.md).
- A execução de subprocesso em `run_blood_check` usa sempre lista de argumentos com `shell=False`.
- Especificações antigas (`docs/spec-v1.2.md`, `spec-v1.3.md`, `spec-v1.6.md`) são mantidas apenas como histórico.
