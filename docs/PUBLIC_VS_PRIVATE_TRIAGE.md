# Triagem Publico vs Privado (Consolidacao v1.7.0)

Registro objetivo do que foi consolidado no repositorio publico `https://github.com/linces/SynAI` a partir dos projetos locais `SynAIPremium` e `SuperAgente`, e do que permanece estritamente privado.

## 1. O que entrou no `linces/SynAI` publico

| Origem | Item consolidado | Motivo |
| :--- | :--- | :--- |
| `SynAI` (base `v1.6`) | Parser Lark, validator `weave.py`, runtime assincrono, router e `9` drivers (`Anthropic`, `OpenAI`, `Google`, `Grok`, `DeepSeek`, `OpenRouter`, `Groq`, `Ollama`, `NvidiaDriver NIM`). | Nucleo open-source ja publico; `NvidiaDriver` agora reexportado em `synai/__init__.py`. |
| `SynAIPremium` (`synai/weaver.py`) | Deteccao de ciclos (`nx.simple_cycles`) e `json_graph.node_link_data(G, edges="links")` (correcao NetworkX 3.x), sem emojis nos logs. | Unica melhoria tecnica de codigo em `SynAIPremium` ausente no publico `v1.6`. |
| `SuperAgente` (padrao conceitual clean-room) | Novo `synai/squad.py`: `AgentIdentity`, `MemoryBuffer` limitado (FIFO), `SquadMember`, `SquadRegistry` com roteamento por capacidade e filtro `allowed_effects`. | Reimplementacao limpa do zero, sem estado privado nem banco de dados. |
| Estudo publico clean-room (`Blood` / `OpenCode`) | Novo `synai/bridges/blood_opencode.py`: export/import `synai-agent-manifest/v1`, snippet `opencode.jsonc`, gerador `SKILL.md` e `run_blood_check` (`shell=False`). | Interoperabilidade sem copiar codigo externo e sem depender de parceria formal. |

## 2. O que permaneceu PRIVADO (e por que)

| Origem | Item bloqueado | Motivo |
| :--- | :--- | :--- |
| `SynAI` / `SynAIPremium` | `.env`, `.env.backup` | Chaves de API e segredos locais (ja cobertos por `.gitignore`). |
| `SynAIPremium` | `docs/Premium.odt`, `docs/Kit de Engenharia Reversa.odt` | Material comercial fechado e conteudo sensivel fora do escopo OSS. |
| `SuperAgente` | `backend/.env` | Credenciais e chaves de provedores. |
| `SuperAgente` | `memory_vault.db`, `brain.db`, `super_agente.db` | Bancos locais com historico/estado privado. |
| `SuperAgente` | `backend/app/agents/juridico/themis.py` | Dominio juridico privado (Air-Gap). |
| `SuperAgente` | `backend/app/agents/linces/jarvis.py`, `lifeos*`, `ingest_lifeos_manual.py` | Dados pessoais e automacoes LifeOS. |
| `SuperAgente` | `zaptvupt/hermes.py`, `netsec.py`, `shell.py` | Integracoes internas e execucao operacional privada. |

## 3. Verificacao de seguranca
- Nenhum `.env`, `.db`, chave de API, dado de cliente ou caminho interno foi copiado para `linces/SynAI`.
- Todos os testes em `tests/` rodam 100% offline com mocks/fixtures.
