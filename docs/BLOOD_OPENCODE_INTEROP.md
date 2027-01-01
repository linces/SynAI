# Comparativo Honesto & Cooperacao Clean-Room: SynAI, Blood e OpenCode

Estudo baseado exclusivamente em fontes publicas oficiais (sem copia de codigo, sem parceria formal presumida).

## Fontes oficiais consultadas
- **Blood** (linguagem de sistemas da Anomaly, licenca MIT, pre-alpha): https://github.com/anomalyco/blood
- **Blood `SKILL.md`** (instrucoes para agentes): https://github.com/anomalyco/blood/blob/main/skills/blood/SKILL.md
- **OpenCode** (agente de codigo no terminal, agnostico de modelo): https://opencode.ai e https://github.com/opencode-ai/opencode
- **SynAI** (DSL Python declarativa para orquestracao multi-LLM): https://github.com/linces/SynAI

## Comparativo direto (sem exagero)

| Dimensao | SynAI (`v1.7.0`) | Blood (`anomalyco/blood`) | OpenCode (`opencode.ai`) |
| :--- | :--- | :--- | :--- |
| **O que e** | DSL declarativa Python para orquestrar pipelines e multiplos LLMs com fallback. | Linguagem de sistemas compilada (LLVM/WASM) pensada para agentes de IA. | Agente de codigo no terminal (TUI/desktop) com suporte a MCP e 200+ modelos. |
| **Licenca / status** | OSS (`linces/SynAI`), Python `3.10+`. | MIT, pre-alpha (crypto/TLS ainda nao auditados segundo README oficial). | OSS, ativo e amplamente usado no terminal. |
| **Ponto forte real** | Roteamento semantico (`best-coder`, `best-free`, `best-local`), `9` drivers, deteccao de ciclos no DAG e fallback automatico. | Checagem incremental rapida (`blood check`), `blood test` seletivo, ownership sem lifetimes e efeitos explicitos (`needs`/`fails`). | UX de terminal, modos `build`/`plan`, `opencode.jsonc` e integracao MCP nativa. |
| **O que NAO faz** | Nao compila codigo nativo nem substitui checagem de tipos/memoria em sistemas. | Nao e um roteador multi-LLM nem substitui uma DSL de orquestracao de prompts/pipelines. | Nao e uma linguagem compilada nem um runtime DSL isolado de grafo. |

## Como cooperar e interoperar (clean-room, zero acoplamento forcado)

As tres ferramentas resolvem **camadas diferentes** — por isso combinam bem sem parceria formal:

1. **Camada de UX / Editor (`OpenCode`):**
   - Use `generate_opencode_config()` para gerar um bloco `opencode.jsonc` declarando um subagente/MCP local do SynAI.
   - Use `generate_agent_skill_md()` para expor um `SKILL.md` curto e direto que qualquer agente de codigo consegue ler antes de editar ou executar fluxos `.synai`.
2. **Camada de Orquestracao (`SynAI`):**
   - Define **quais** agentes participam, **qual** perfil semantico de modelo cada um usa (`best-coder`, `best-reasoner`, `best-free`, `best-local`) e **quais efeitos** cada agente pode tocar via `needs` (`llm`, `fs`, `network`, `clock`, `mcp`, `shell`).
   - Exporta e reimporta o fluxo como manifesto portavel JSON (`synai-agent-manifest/v1`) via `export_agent_manifest()` / `import_agent_manifest()`.
3. **Camada de Verificacao / Compilacao (`Blood CLI`):**
   - Apos um agente gerar ou alterar modulos Blood, o SynAI executa `run_blood_check(path, mode="check" | "test")` (sempre com `shell=False`) como portao deterministico de verificacao.
   - Se o binario `blood` nao estiver instalado localmente, o adaptador retorna `status="blood_not_installed"` de forma previsivel sem quebrar o pipeline.

## Garantias de conformidade
- Zero copia de codigo-fonte, gramatica ou compilador do Blood ou do OpenCode.
- Apenas troca de dados abertos (`JSON`, `SKILL.md`) e invocacao segura de CLI publica via lista de argumentos (`shell=False`).

## Evolucao `v1.8.0` — Contratos, Menor Privilegio & Loop Fechado
- **`validate_manifest_effects(manifest, allowed_effects)`**: bloqueia agentes que declarem efeitos acima da whitelist (ex.: revisor `llm` tentando pedir `shell`).
- **`export_blood_contract_stub(manifest)`**: gera esqueleto clean-room `.blood` (`namespace`, `AgentTask`, `AgentResult`, `needs { ... }`, `fails { BridgeError }`).
- **`parse_blood_check_output()` + `check_and_repair_loop()`**: parseia diagnosticos do `blood check` em JSON estruturado e orquestra ciclo curto de correcao com teto de tentativas (`max_retries`).
- **`export_opencode_skill_file(target_dir)`**: grava `.opencode/skills/synai/SKILL.md` e `opencode.jsonc` (`enabled: true`) prontos em qualquer projeto.
- **Lacuna real em aberto (honestidade tecnica):** o stub `.blood` ainda nao e compilado contra o binario oficial do Blood no CI porque o Blood segue em pre-alpha; assim que estabilizar, adicionar etapa opcional com `blood check` real no Actions.
