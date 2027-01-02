# Comparativo Honesto & Cooperação Clean-Room: SynAI, Blood e OpenCode

[English](BLOOD_OPENCODE_INTEROP.md) | **Português (BR)**

Estudo baseado exclusivamente em fontes públicas oficiais. Zero código externo copiado e nenhuma parceria formal presumida.

## Fontes Públicas Oficiais

- **Blood** (linguagem de sistemas da Anomaly, licença MIT, pre-alpha): https://github.com/anomalyco/blood
- **Blood `SKILL.md`** (instruções para agentes, branch padrão `dev`): https://github.com/anomalyco/blood/blob/dev/skills/blood/SKILL.md
- **OpenCode** (agente de código no terminal, agnóstico de modelo): https://opencode.ai | https://github.com/opencode-ai/opencode
- **SynAI** (DSL Python declarativa para orquestração multi-LLM): https://github.com/linces/SynAI

## Comparativo Direto

| Dimensão | SynAI (`v1.10.0`) | Blood (`anomalyco/blood`) | OpenCode (`opencode.ai`) |
| :--- | :--- | :--- | :--- |
| **Papel** | DSL declarativa Python para pipelines multi-LLM com fallback. | Linguagem de sistemas compilada (LLVM/WASM) pensada para agentes. | Agente de código no terminal/desktop com MCP e 200+ modelos. |
| **Licença / status** | OSS (`linces/SynAI`), Python `3.10+`. | MIT, pre-alpha (crypto/TLS não auditados segundo README oficial). | OSS, ativo. |
| **Ponto forte real** | Roteamento semântico (`best-coder`, `best-free`, `best-local`), `9` drivers, detecção de ciclos, trava de efeitos, servidor MCP stdio. | `blood check` incremental rápido, `blood test` seletivo, ownership sem lifetimes e efeitos explícitos (`needs`/`fails`). | UX de terminal, modos `build`/`plan`, `opencode.jsonc` e MCP nativo. |
| **O que NÃO é** | Não é compilador nativo nem verificador de memória. | Não é roteador multi-LLM de prompts/pipelines. | Não é linguagem compilada nem runtime DAG isolado. |

## Arquitetura de Cooperação Clean-Room

Como cada ferramenta cobre uma camada diferente, elas cooperam sem acoplamento rígido:

1. **Camada UX / Editor (`OpenCode`):**
   - `export_opencode_skill_file(target_dir)` grava `.opencode/skills/synai/SKILL.md` e `opencode.jsonc` (padrão OpenCode V2: `mcp.servers.synai`, `["python", "-m", "synai.mcp_server"]`; use `schema_version="v1"` para V1 legado, ou rode `opencode mcp add synai -- synai-mcp`).
2. **Camada de Orquestração & Política (`SynAI`):**
   - Declara capacidades, perfis semânticos e efeitos explícitos `needs` (`llm`, `fs`, `fs:read`, `fs:write`, `network`, `clock`, `mcp`, `shell`).
   - Aplica menor privilégio estático e gate verificador opt-in via `validate_manifest_effects(manifest, allowed_effects, require_verifier_before)`.
   - Troca pipelines em JSON portável (`synai-agent-manifest/v1`).
   - Emite esqueletos `.blood` clean-room via `export_blood_contract_stub(manifest)`.
   - **Fronteira explícita (nota de *confused deputy*):** o SynAI valida declarações estáticas antes da execução e não faz atenuação/sandbox de servidores MCP externos em runtime. O controle em runtime pertence a um firewall de tool calls adjacente (como o **HOL Guard**, Apache-2.0, integrado em [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351) via `contributions/mcp-servers/mcp.synai.json`) ou sandbox de SO/container.
3. **Camada de Verificação Determinística (`Blood CLI`):**
   - `run_blood_check(path, mode="check"|"test")` chama `blood` via lista de argumentos (`shell=False`) e retorna `blood_not_installed` de forma previsível se ausente.
   - `parse_blood_check_output()` + `check_and_repair_loop()` alimentam um loop limitado de correção com erros estruturados.

## Status Verificado no Compilador (`blood 0.0.30`)

- **Lacuna fechada:** o job `blood-check` no GitHub Actions instala a toolchain oficial **Blood `0.0.30`**, cria um pacote real via `blood new`, copia o stub `.blood` gerado de `examples/sovereign_pipeline.synai` (com `@derive(Copy)` e guard ativo `if task.id.is_empty() { fail BridgeError {} }`) e executa **`blood check` + `blood lint` de forma estrita** (confirmado verde em [run/53194654692](https://github.com/linces/SynAI/actions/runs/53194654692)).
- **Ressalva honesta:** o Blood continua em pre-alpha (sem garantia de compatibilidade pré-1.0), então futuras versões podem exigir pequenos ajustes no gerador de stub.

## Garantias de Conformidade

- Zero cópia de código-fonte, gramática ou compilador do Blood ou do OpenCode.
- Apenas troca de dados abertos (`JSON`, `SKILL.md`, texto de stub) e execução segura de CLI via lista de argumentos (`shell=False`).
