# SynAI Agent Manual (`v1.7.0`)

Guia pratico e curto para agentes de linha de comando (OpenCode, Blood agents ou scripts autonomos) operarem o SynAI com seguranca e baixo custo.

## 1. Fluxo seguro em 5 passos
1. **Parse e validacao:** valide o `.synai` com `parse_synai()` e `build_synai()` antes de acionar qualquer API paga.
2. **Linkagem com deteccao de ciclos:** execute `weave_linker(ast, path)` para rejeitar loops infinitos no grafo.
3. **Revisao de efeitos (`needs`):** exporte o manifesto com `export_agent_manifest(ast)` e confira se cada agente declara apenas os efeitos necessarios (`llm`, `fs`, `network`, `clock`, `mcp`, `shell`).
4. **Roteamento semantico:** prefira `best-free`, `best-local`, `best-fast`, `best-coder` ou `best-reasoner` em vez de fixar nome de modelo em codigo.
5. **Verificacao deterministica:** ao alterar codigo Blood, use `run_blood_check(path, mode="check")` (`shell=False`) antes de considerar a etapa pronta.

## 2. Roteamento de squad com menor privilegio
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

# Seleciona apenas agentes que nao pedem shell/network/fs
only_llm = reg.route_by_capability("review", allowed_effects=("llm",))
```

## 3. Seguranca
- Nunca versionar `.env`, tokens ou dados de clientes.
- Em testes automatizados, usar sempre mocks ou `runner` injetado (zero chamadas de rede obrigatorias).
- Usar `MemoryBuffer(max_items=50)` para evitar crescimento ilimitado de contexto entre etapas.
