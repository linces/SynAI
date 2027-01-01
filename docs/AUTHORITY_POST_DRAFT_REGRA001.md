# Rascunho de Compartilhamento Tecnico (REGRA-001)

> **Status:** rascunho auditado (`Humanization Guard v1.4.3`), **nao publicado automaticamente**. Respeitar janela de revisao `REGRA-001` e regras de cada canal antes de postar.

## Versao curta (discussao tecnica em Reddit / LinkedIn / TabNews)

Separei em tres camadas um fluxo que vinha virando bagunca quando os agentes comecam a mexer em codigo real: agente de terminal (tipo OpenCode), orquestrador declarativo de modelos (SynAI) e verificacao deterministica de compilador (tipo `blood check` quando o projeto e em Blood). O truque que mais reduziu retrabalho foi exportar um manifesto JSON listando explicitamente o que cada agente pode tocar (`llm`, `fs`, `network`, `shell`) e travar ciclos no grafo antes de rodar qualquer chamada de LLM. Quando um agente so precisa revisar texto, ele nem recebe acesso a shell nem a disco.

## Como validar antes de publicar
- Rodar `audit_humanization.py --profile full` ate `erros=0 avisos=0`.
- Publicar somente em thread pertinente, sem link promocional forcado e com aprovacao humana previa.
