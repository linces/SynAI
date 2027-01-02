# Manual de Agentes do SynAI (`v1.10.0`)

[English](AGENT_MANUAL.md) | **Português (BR)**

Guia operacional para agentes de linha de comando (OpenCode, Blood agents ou scripts próprios) integrarem com o SynAI com segurança e baixo custo.

## 1. Fluxo Seguro em 5 Passos

1. **Validar sintaxe e ciclos no DAG:** execute `synai check <arquivo.synai>` (ou a tool MCP `synai_check_graph`) antes de acionar qualquer LLM paga.
2. **Exportar manifesto portável:** execute `synai export-manifest <arquivo.synai> --project <nome>` para gerar `synai-agent-manifest/v1`.
3. **Aplicar menor privilégio de efeitos (e gate verificador opcional):** execute `synai validate-effects <arquivo.synai> --allow llm,fs:read` (libere `fs:write`, `network`, `clock`, `mcp` ou `shell` apenas quando necessário; o `fs` legado é negado de forma conservadora se só `fs:read` for permitido). Use `--require-verifier-before fs:write,shell` para exigir um predecessor explícito `VERIFIER`/`AUDITOR` (ou capability `verify`/`review`/`audit`) no DAG antes de nós de escrita/execução.
4. **Rotear por perfil semântico:** prefira `best-free`, `best-local`, `best-fast`, `best-coder` ou `best-reasoner` em vez de fixar nome de modelo.
5. **Fechar o ciclo com verificação determinística:** ao mexer em módulos Blood, gere o stub de contrato (`synai export-blood-stub`) e use `check_and_repair_loop()` com teto curto (`max_retries=2`).

## 2. Referência da CLI

| Comando | Finalidade | Rede / Chaves |
| :--- | :--- | :--- |
| `synai parse <arquivo.synai> [-o ast.json]` | Converte DSL para AST JSON | Não |
| `synai build <arquivo.synai> [-o val.synx]` | Valida schema do AST | Não |
| `synai link <val.synx>` | Linka o DAG e rejeita ciclos (`edges="links"`) | Não |
| `synai check <arquivo.synai\|.synx>` | Parse + validação + ciclos em 1 comando | Não |
| `synai export-manifest <arquivo> [--project] [-o]` | Exporta `synai-agent-manifest/v1` JSON | Não |
| `synai validate-effects <arquivo> --allow llm,fs:read [--require-verifier-before fs:write,shell]` | Sai com código `1` se exceder `needs` ou faltar nó verificador | Não |
| `synai export-blood-stub <arquivo> [--project] [-o]` | Gera stub clean-room `.blood` | Não |
| `synai run <val.synx> [--real] [--policy free] [--api-key] [--xai-key] [--google-key]` | Executa workflow (ordem topológica, event loop único, mock por padrão) | Só com `--real` |
| `synai-mcp` | Inicia servidor MCP stdio (transporte JSON-RPC stdlib; pacote `synai` instala deps via `pyproject.toml`) | Não |

## 3. Servidor MCP Stdio (`synai-mcp`)

Execute `python -m synai.mcp_server` (ou `synai-mcp`) com JSON-RPC 2.0 delimitado por quebra de linha em stdin/stdout.

| Tool | Entradas | Retorno |
| :--- | :--- | :--- |
| `synai_export_manifest` | `source`, `project_name?` | Manifesto `synai-agent-manifest/v1` (em memória) |
| `synai_check_graph` | `source` | `ok`, `nodes`, `edges`, `version`, `summary` (grava arquivos temporários via `TemporaryDirectory()`) |
| `synai_route_profile` | `profile?` | Cadeia resolvida + perfis disponíveis |
| `synai_blood_check` | `target_path`, `mode?` (`check`\|`test`) | Resultado estruturado (`shell=False`) |
| `synai_generate_opencode_config` | `schema_version` (`v2`/`v1`), `enabled` | `opencode.jsonc` pronto (padrão V2 `mcp.servers.synai`; legado V1 opcional) |
| `synai_validate_effects` | `source`, `allowed_effects?`, `require_verifier_before?` | `ok`, `checked_agents`, `violations[]`, `verifier_violations[]` |
| `synai_export_blood_stub` | `source`, `project_name?` | Esqueleto clean-room `.blood` |

## 4. Instalação Rápida no OpenCode

```python
from synai import export_opencode_skill_file

written = export_opencode_skill_file(".", project_name="MeuProjeto")
print(written)  # .opencode/skills/synai/SKILL.md + opencode.jsonc
```

## 5. Squads e Memória Limitada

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

## 6. Regras de Segurança

- Nunca versione `.env`, chaves de API ou bancos `.db` locais.
- Mantenha `run_blood_check` sempre em lista de argumentos (`shell=False`).
- Teste sempre offline com `runner` / `check_fn` simulado antes de usar chaves reais.
- Agentes `TOOL` não recebem o efeito `"llm"` automaticamente.
- Rode `python scripts/check_quality.py` antes de abrir um PR.
- Use `MemoryBuffer(max_items=50)` para evitar crescimento ilimitado de contexto.
- **Fronteira estático x runtime:** `synai_validate_effects` valida os `needs` declarados antes da execução e não faz sandbox de tools MCP externas em runtime. Combine `synai-mcp` com um firewall de runtime (como o **HOL Guard**, integrado em [hashgraph-online/hol-guard#11351](https://github.com/hashgraph-online/hol-guard/pull/11351)) ou isolamento de SO/container para tools não confiáveis.
