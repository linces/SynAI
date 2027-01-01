# Technical Sharing Draft

**English** | Português (BR) below

> **Status:** audited draft (`scripts/check_quality.py` + `Humanization Guard v1.4.3`), **not auto-published**. Post only in relevant threads under each channel's rules and after human review.

## English (Primary)

I split my agent workflow into three layers after watching multi-agent runs get messy on real code: a terminal coding agent (like OpenCode), a declarative model router/orchestrator (SynAI), and a deterministic compiler gate (like `blood check` for Blood packages). Exporting a JSON manifest that explicitly lists what each agent may touch (`llm`, `fs`, `network`, `shell`) and rejecting DAG cycles before the first model call cut most of the rework. A review-only agent never gets shell or disk access.

## Português (BR)

Separei em tres camadas um fluxo que vinha virando bagunca quando os agentes comecam a mexer em codigo real: agente de terminal (tipo OpenCode), orquestrador declarativo de modelos (SynAI) e verificacao deterministica de compilador (tipo `blood check` quando o projeto e em Blood). O truque que mais reduziu retrabalho foi exportar um manifesto JSON listando explicitamente o que cada agente pode tocar (`llm`, `fs`, `network`, `shell`) e travar ciclos no grafo antes de rodar qualquer chamada de LLM. Quando um agente so precisa revisar texto, ele nem recebe acesso a shell nem a disco.
