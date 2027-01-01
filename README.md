# SynAI (`v1.8.0`)

[![CI](https://github.com/linces/SynAI/actions/workflows/ci.yml/badge.svg)](https://github.com/linces/SynAI/actions/workflows/ci.yml)

DSL declarativa em Python para orquestracao de agentes e pipelines multi-LLM com fallback automatico, deteccao de ciclos no DAG, roteamento por squads e ponte clean-room de interoperabilidade com **Blood** e **OpenCode**.

## O que mudou na `v1.8.0`
- **Contrato de efeitos em runtime (`validate_manifest_effects`):** valida e bloqueia agentes que pecam efeitos acima do permitido (`llm`, `fs`, `network`, `clock`, `mcp`, `shell`).
- **Stub de contrato Blood (`export_blood_contract_stub`):** gera um esqueleto clean-room `.blood` (`namespace`, `pub struct`, `needs { ... }`, `fails { ... }`) para interoperar projetos Blood com manifestos SynAI.
- **Loop deterministico `check_and_repair_loop` + `parse_blood_check_output`:** transforma saida do `blood check` em diagnostico estruturado JSON para ciclos curtos de correcao com teto de tentativas.
- **Exportador OpenCode (`export_opencode_skill_file`):** grava `.opencode/skills/synai/SKILL.md` e `opencode.jsonc` prontos no projeto.
- **Badge oficial de CI** verde em Python `3.10`–`3.13`.

## O que mudou na `v1.7.0`
- **Consolidacao `SynAIPremium` (triado e limpo):** `synai/weaver.py` agora detecta ciclos (`nx.simple_cycles`) e usa `node_link_data(G, edges="links")` (sem warning no NetworkX 3.x).
- **Consolidacao `SuperAgente` (clean-room):** novo `synai/squad.py` com `AgentIdentity`, `MemoryBuffer` limitado (FIFO) e `SquadRegistry` com filtro `allowed_effects`.
- **Ponte Blood / OpenCode (clean-room, zero copia):** novo `synai/bridges/blood_opencode.py` com manifesto portavel `synai-agent-manifest/v1` (import/export), snippet `opencode.jsonc`, gerador `SKILL.md` e wrapper seguro `run_blood_check()` (`shell=False`).
- **`NvidiaDriver` reexportado** no pacote raiz (`from synai import NvidiaDriver`).
- **Triagem de seguranca documentada:** veja [docs/PUBLIC_VS_PRIVATE_TRIAGE.md](docs/PUBLIC_VS_PRIVATE_TRIAGE.md).

## Inicio rapido (sem chave de API)
```bash
pip install -e .
python examples/blood_opencode_interop.py
synai check examples/demo.synai
synai export-manifest examples/demo.synai --project demo
synai validate-effects examples/demo.synai --allow llm
synai export-blood-stub examples/demo.synai --project demo
synai-mcp   # servidor MCP stdio local (zero dependencias extras)
pytest -q tests/test_blood_contracts_v18.py
```

## Provedores suportados (`9`)
Anthropic, OpenAI, Google Gemini, xAI Grok, DeepSeek, OpenRouter, Groq, Ollama (local) e **NVIDIA NIM**.

| Profile | Uso principal |
| :--- | :--- |
| `best-coder` | Geracao de codigo, revisao e refatoracao |
| `best-reasoner` | Analise, planejamento e verificacao logica |
| `best-fast` | Baixa latencia |
| `best-free` | Prioriza modelos gratuitos |
| `best-rag` | Contexto longo |
| `best-writer` | Documentacao tecnica |
| `best-local` | Execucao local via Ollama |
| `auto` | Fallback em cadeia |

## Exemplo minimo com efeitos explicitos (`needs`)
```python
from synai import (
    AgentIdentity,
    SquadRegistry,
    export_agent_manifest,
    generate_opencode_config,
    run_blood_check,
)

reg = SquadRegistry()
reg.register(AgentIdentity(
    name="reviewer",
    squad="qa",
    role="auditor",
    capabilities=("review",),
    needs=("llm",),
    model_profile="best-reasoner",
))

only_llm = reg.route_by_capability("review", allowed_effects=("llm",))
print([m.identity.name for m in only_llm])
print(generate_opencode_config())
print(run_blood_check("."))
```

## Documentacao
- [docs/PUBLIC_VS_PRIVATE_TRIAGE.md](docs/PUBLIC_VS_PRIVATE_TRIAGE.md) — o que entrou no repo publico e o que ficou privado (com motivo).
- [docs/BLOOD_OPENCODE_INTEROP.md](docs/BLOOD_OPENCODE_INTEROP.md) — comparativo honesto e cooperacao clean-room com Blood ([github.com/anomalyco/blood](https://github.com/anomalyco/blood)) e OpenCode ([opencode.ai](https://opencode.ai)).
- [docs/AGENT_MANUAL.md](docs/AGENT_MANUAL.md) — guia rapido para agentes de IA.
- [docs/AUTHORITY_POST_DRAFT_REGRA001.md](docs/AUTHORITY_POST_DRAFT_REGRA001.md) — rascunho tecnico auditado (sem autopromocao).

## Seguranca
- Copie `.env.example` para `.env`; nunca commite chaves ou bancos locais.
- A ponte `run_blood_check` usa exclusivamente lista de argumentos (`shell=False`) e falha de forma previsivel se `blood` nao estiver instalado.
