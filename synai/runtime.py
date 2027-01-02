import asyncio
import re
import time
from typing import Dict, Any, Optional, List, Callable, Tuple
import os
import json
import networkx as nx
from dotenv import load_dotenv
from .circuit_breaker import CircuitBreakerTripped, ExecutionCircuitBreaker
from .interfaces import LLMProvider
from .profiles import is_profile, resolve_model, get_profile_models, MODEL_PROFILES
from .router import RouterEngine, ZERO_COST_POLICIES, FREE_BLOCKED_PROVIDERS
from .trace import TraceRecorder

load_dotenv()

# FALLBACK_CHAIN legado mantido para compatibilidade retroativa.
# Internamente o SynRuntime usa RouterEngine.get_chain(policy) agora.
# Equivale à política "balanced" (OpenRouter como hub central).
FALLBACK_CHAIN: List[str] = RouterEngine.get_chain("balanced")


def _infer_provider(model: str) -> Optional[str]:
    """
    Infere o provider correto pelo nome/slug do modelo.
    Usado pelo call_model quando 'provider' não está explícito.
    """
    m = model.lower()
    if m.startswith("nvidia/") or "nemotron" in m:
        return "nvidia"
    if "gemini" in m:       return "google"
    if "/" in m:            return "openrouter"
    if "claude" in m:       return "anthropic"
    if "gpt" in m:          return "openai"
    if "deepseek" in m:     return "deepseek"
    if "grok" in m:         return "grok"
    if "qwen" in m:         return "openrouter"
    if "mistral" in m:      return "openrouter"
    if "codestral" in m:    return "openrouter"
    if "llama" in m:        return "groq"
    if "mixtral" in m:      return "groq"
    if "gemma" in m:        return "groq"
    return None


def _parse_timeout_seconds(raw: Any) -> Optional[float]:
    """Parses numeric or duration-string timeouts (e.g. 60, '45s', '500ms')."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val if val > 0 else None
    text = str(raw).strip().lower().strip('"').strip("'")
    if not text:
        return None
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*(ms|s|m)?", text)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2) or "s"
    if unit == "ms":
        return amount / 1000.0
    if unit == "m":
        return amount * 60.0
    return amount


class SynRuntime:
    """
    Núcleo de execução do SynAI (Versão Agnóstica Multi-Provider).

    Gerencia o registry de providers, a cadeia de fallback automática,
    a execução de workflows DSL dirigida pelo DAG (topological_generations),
    circuit breaker, trace JSONL e saúde por provedor/modelo.
    """

    def __init__(
        self,
        real: bool = False,
        policy: str = "balanced",
        *,
        circuit_breaker: Optional[ExecutionCircuitBreaker] = None,
        trace_recorder: Optional[TraceRecorder] = None,
        max_concurrency: int = 4,
        default_timeout: Optional[float] = None,
        default_retries: int = 0,
    ):
        self.real = real
        self.policy = RouterEngine.validate_policy(policy) or "balanced"
        self.adapters = {
            'LLM': self._llm_adapter,
            'TOOL': self._tool_adapter,
        }
        self.tools: Dict[str, Any] = {}
        self.llm_providers: Dict[str, LLMProvider] = {}
        self.default_provider: Optional[str] = None
        self.event_listeners: List[Callable[[str, Dict[str, Any]], None]] = []
        self.circuit_breaker = circuit_breaker
        self.trace_recorder = trace_recorder
        self.max_concurrency = max(1, int(max_concurrency))
        self.default_timeout = _parse_timeout_seconds(default_timeout)
        self.default_retries = max(0, int(default_retries))
        self.provider_health: Dict[str, Dict[str, Any]] = {}

        print(f"[SynAI] Politica de roteamento: '{self.policy}' - {RouterEngine.describe_policy(self.policy)}")

        if real:
            # Auto-registra todos os 9 drivers padrão do SynAI
            from synai.providers import (
                DeepSeekDriver, OpenRouterDriver, GroqDriver, NvidiaDriver, OllamaDriver,
                GrokDriver, GoogleDriver, OpenAIDriver, AnthropicDriver
            )
            # Ativar prefer_free no OpenRouter quando a política for zero-cost
            prefer_free = self.policy in ZERO_COST_POLICIES
            self.register_llm_provider("deepseek", DeepSeekDriver())
            self.register_llm_provider("openrouter", OpenRouterDriver(prefer_free=prefer_free))
            self.register_llm_provider("groq", GroqDriver())
            self.register_llm_provider("nvidia", NvidiaDriver())
            self.register_llm_provider("ollama", OllamaDriver())
            self.register_llm_provider("grok", GrokDriver())
            self.register_llm_provider("google", GoogleDriver())
            self.register_llm_provider("openai", OpenAIDriver())
            self.register_llm_provider("anthropic", AnthropicDriver())

    def add_event_listener(self, callback: Callable[[str, Dict[str, Any]], None]):
        """Registra um callback para telemetria de roteamento."""
        self.event_listeners.append(callback)

    def _dispatch_event(self, event_name: str, payload: Dict[str, Any]):
        """Dispara um evento de telemetria para todos os listeners."""
        for listener in self.event_listeners:
            try:
                listener(event_name, payload)
            except Exception as e:
                print(f"[SynAI][Telemetry] Erro ao disparar evento '{event_name}': {e}")

    def set_policy(self, policy: str) -> bool:
        """
        Altera a política de roteamento em tempo de execução.

        Args:
            policy: Nome da nova política ("free", "balanced", "premium", etc.)

        Returns:
            True se a política foi aceita, False se inválida.
        """
        validated = RouterEngine.validate_policy(policy)
        if not validated:
            print(f"[SynAI] Politica '{policy}' invalida. Mantendo '{self.policy}'.")
            return False
        self.policy = validated
        print(f"[SynAI] Politica alterada para '{self.policy}' - {RouterEngine.describe_policy(self.policy)}")
        # Atualizar prefer_free no driver OpenRouter se registrado
        or_driver = self.llm_providers.get("openrouter")
        if or_driver and hasattr(or_driver, 'prefer_free'):
            or_driver.prefer_free = self.policy in ZERO_COST_POLICIES
        return True

    def _is_allowed_by_policy(self, provider: str) -> bool:
        """Verifica se o provider é permitido pela política ativa."""
        return RouterEngine.is_provider_allowed(provider, self.policy)

    def _build_candidate_chain(
        self,
        preferred_provider: Optional[str] = None,
        inferred: Optional[str] = None,
    ) -> List[str]:
        """
        Monta a lista final de providers candidatos para uma chamada.

        Ordem:
            1. Provider explícito (respeitado mesmo sendo premium, exceto em zero-cost)
            2. Provider inferido pelo modelo
            3. Provider padrão
            4. Cadeia completa da política ativa

        Em políticas zero-cost (free/cheapest/local), providers pagos são
        removidos da lista mesmo se especificados explicitamente.
        """
        seen: set = set()
        candidates: List[str] = []

        def _add(alias: Optional[str]):
            if alias and alias not in seen and self._is_allowed_by_policy(alias):
                seen.add(alias)
                candidates.append(alias)

        _add(preferred_provider)
        _add(inferred)
        _add(self.default_provider)
        for p in RouterEngine.get_chain(self.policy):
            _add(p)

        return candidates


    # ─────────────────────────────────────────────────────────────────────────
    # REGISTRO DE PROVIDERS
    # ─────────────────────────────────────────────────────────────────────────
    def register_llm_provider(self, alias: str, provider: LLMProvider, set_default: bool = False):
        """
        Registra um driver de LLM pelo alias (ex: 'deepseek', 'openrouter').

        Args:
            alias:       Identificador usado no registry e no fallback chain.
            provider:    Instância do driver (deve implementar LLMProvider).
            set_default: Se True, este provider vira o padrão para call_model.
        """
        self.llm_providers[alias] = provider
        if set_default or not self.default_provider:
            self.default_provider = alias
        print(f"[SynAI][LLM] Driver registrado: {alias}")

    # ─────────────────────────────────────────────────────────────────────────
    # REGISTRO DE FERRAMENTAS
    # ─────────────────────────────────────────────────────────────────────────
    def register_tool(self, name: str, func: Any):
        """Registra uma função Python como ferramenta executável."""
        self.tools[name] = func
        print(f"[SynAI][TOOL] Ferramenta registrada: {name}")

    def register_toolkit(self, toolkit: Dict[str, Any]):
        """Registra um dicionário inteiro de ferramentas de uma vez."""
        for name, func in toolkit.items():
            self.register_tool(name, func)

    def _record_provider_outcome(self, alias: str, *, ok: bool, latency_ms: float, error: str = "") -> None:
        stats = self.provider_health.setdefault(
            alias,
            {"successes": 0, "failures": 0, "consecutive_failures": 0, "avg_latency_ms": 0.0, "last_error": ""},
        )
        total = stats["successes"] + stats["failures"]
        stats["avg_latency_ms"] = round(((stats["avg_latency_ms"] * total) + latency_ms) / (total + 1), 3)
        if ok:
            stats["successes"] += 1
            stats["consecutive_failures"] = 0
            stats["last_error"] = ""
        else:
            stats["failures"] += 1
            stats["consecutive_failures"] += 1
            stats["last_error"] = error[:240]

    def _prioritize_by_health(self, candidates: List[str]) -> List[str]:
        """Deprioritizes providers with >=3 consecutive failures while keeping them as last resort."""
        healthy: List[str] = []
        degraded: List[str] = []
        for alias in candidates:
            stats = self.provider_health.get(alias)
            if stats and stats.get("consecutive_failures", 0) >= 3:
                degraded.append(alias)
            else:
                healthy.append(alias)
        return healthy + degraded

    def _record_trace(
        self,
        *,
        node_id: str,
        event: str,
        verdict: str,
        effect_checked: str = "",
        latency_ms: float = 0.0,
        tokens: int = 0,
        cost_usd: float = 0.0,
        payload: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        if self.trace_recorder is None:
            return
        self.trace_recorder.record(
            node_id=node_id,
            event=event,
            verdict=verdict,
            effect_checked=effect_checked,
            latency_ms=latency_ms,
            tokens=tokens,
            cost_usd=cost_usd,
            payload=payload,
            metadata=metadata,
        )

    def _build_execution_plan(
        self,
        wf: Dict[str, Any],
    ) -> Tuple[nx.DiGraph, Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]], List[List[str]]]:
        """Builds a cycle-checked DAG and computes parallel execution waves."""
        graph = nx.DiGraph()
        intents_by_agent: Dict[str, Dict[str, Any]] = {}
        node_opts: Dict[str, Dict[str, Any]] = {}

        for stmt in wf.get('statements') or []:
            stype = stmt.get('type')
            if stype == 'Intent':
                ag_id = str(stmt.get('agent') or '').strip()
                if not ag_id:
                    continue
                graph.add_node(ag_id)
                intents_by_agent[ag_id] = stmt
                # Allow intent-level options if present
                if stmt.get('options'):
                    node_opts.setdefault(ag_id, {}).update(dict(stmt.get('options') or {}))
            elif stype == 'Connect':
                src = str(stmt.get('from') or '').strip()
                dst = str(stmt.get('to') or '').strip()
                if not src or not dst:
                    continue
                graph.add_edge(src, dst)
                opts = dict(stmt.get('options') or {})
                if opts:
                    node_opts.setdefault(dst, {}).update(opts)

        cycles = list(nx.simple_cycles(graph))
        if cycles:
            cycle_str = " -> ".join(cycles[0] + [cycles[0][0]])
            raise ValueError(f"Workflow graph contains a cycle: {cycle_str}")

        waves = [sorted(gen) for gen in nx.topological_generations(graph)]
        return graph, intents_by_agent, node_opts, waves

    # ─────────────────────────────────────────────────────────────────────────
    # EXECUÇÃO DE WORKFLOW DSL (DIRIGIDA PELO DAG)
    # ─────────────────────────────────────────────────────────────────────────
    async def execute_workflow(
        self,
        ast: Dict[str, Any],
        run_decl: Dict[str, Any],
        mock: bool = True,
        *,
        fail_fast: bool = True,
    ) -> Dict[str, Any]:
        """Executes a SynAI workflow using topological DAG waves with real timeout, retry, and concurrency."""
        orch_name = run_decl['orchestrator']
        wf_name = run_decl['workflow']

        orch = next((d for d in ast['declarations']
                     if d['type'] == 'Orchestrator' and d['name'] == orch_name), None)
        if not orch:
            raise ValueError(f"Orchestrator '{orch_name}' not found in AST.")

        wf = next((b for b in orch['blocks']
                   if b['type'] == 'Workflow' and b['name'] == wf_name), None)
        if not wf:
            raise ValueError(f"Workflow '{wf_name}' not found in Orchestrator '{orch_name}'.")

        graph, intents_by_agent, node_opts, waves = self._build_execution_plan(wf)
        data_flow: Dict[str, Any] = {}
        results: List[Dict[str, Any]] = []
        failed_nodes: Dict[str, str] = {}
        skipped_nodes: List[str] = []
        sem = asyncio.Semaphore(self.max_concurrency)
        wf_start = time.perf_counter()

        async def _execute_node(agent_id: str, wave_idx: int) -> Dict[str, Any]:
            stmt = intents_by_agent.get(agent_id)
            agent_cfg = self._get_agent_config(orch, agent_id)
            if not agent_cfg:
                msg = f"Agent '{agent_id}' not found in orchestrator '{orch_name}'."
                self._record_trace(node_id=agent_id, event="node_skip", verdict="skipped", metadata={"reason": msg})
                return {"agent": agent_id, "intent": stmt.get("name") if stmt else None, "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": msg}

            if not stmt:
                return {"agent": agent_id, "intent": None, "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": None}

            # Skip nodes whose upstream dependencies failed when fail_fast is False
            preds = list(graph.predecessors(agent_id))
            bad_preds = [p for p in preds if p in failed_nodes]
            if bad_preds:
                skipped_nodes.append(agent_id)
                self._record_trace(node_id=agent_id, event="node_skip", verdict="skipped", metadata={"failed_predecessors": bad_preds})
                return {"agent": agent_id, "intent": stmt["name"], "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": f"Upstream failed: {', '.join(bad_preds)}"}

            # Resolve input from DSL literal, named flow ref, or upstream connected outputs
            dsl_input = stmt.get('input', 'N/A')
            if dsl_input in data_flow:
                input_data = data_flow[dsl_input]
            elif dsl_input != 'N/A' and dsl_input != agent_id:
                input_data = self._resolve_input(dsl_input, data_flow)
            elif len(preds) == 1:
                input_data = data_flow.get(f"{preds[0]}_output", dsl_input)
            elif len(preds) > 1:
                merged = {p: data_flow.get(f"{p}_output") for p in preds}
                input_data = json.dumps(merged, ensure_ascii=False)
            else:
                input_data = dsl_input

            opts = node_opts.get(agent_id, {})
            timeout_s = _parse_timeout_seconds(opts.get("timeout"))
            if timeout_s is None:
                timeout_s = self.default_timeout
            raw_retry = opts.get("retry")
            max_retries = max(0, int(raw_retry)) if raw_retry is not None else self.default_retries

            res_type = agent_cfg.get('properties', {}).get('agent_type', agent_cfg.get('agent_type', 'LLM'))
            ag_type = str(res_type).replace('"', '').upper()
            eff = "llm" if ag_type == "LLM" else "tool"

            t0 = time.perf_counter()
            last_error = ""
            attempts = 0
            async with sem:
                for attempt in range(max_retries + 1):
                    attempts = attempt + 1
                    try:
                        if self.circuit_breaker is not None:
                            self.circuit_breaker.check_and_reserve(node_id=agent_id, estimated_cost_usd=0.0)
                        if mock and ag_type == "LLM" and not self.llm_providers:
                            coro = asyncio.sleep(0, result=f"mock_result_{stmt['name']}({input_data})")
                        else:
                            coro = self._dispatch_to_adapter(agent_cfg, stmt, str(input_data))
                        if timeout_s is not None:
                            output = await asyncio.wait_for(coro, timeout=timeout_s)
                        else:
                            output = await coro
                        dur_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                        data_flow[f"{agent_id}_output"] = output
                        if stmt.get("output"):
                            data_flow[stmt["output"]] = output
                        self._record_trace(
                            node_id=agent_id,
                            event="node_complete",
                            verdict="allow",
                            effect_checked=eff,
                            latency_ms=dur_ms,
                            payload=str(output),
                            metadata={"intent": stmt["name"], "wave": wave_idx, "attempts": attempts, "timeout_s": timeout_s},
                        )
                        self._dispatch_event("node_complete", {"agent": agent_id, "intent": stmt["name"], "wave": wave_idx, "attempts": attempts, "duration_ms": dur_ms})
                        return {
                            "intent": stmt["name"],
                            "agent": agent_id,
                            "agent_type": ag_type,
                            "wave": wave_idx,
                            "status": "completed",
                            "attempts": attempts,
                            "duration_ms": dur_ms,
                            "timeout_s": timeout_s,
                            "output": output,
                            "error": None,
                        }
                    except CircuitBreakerTripped as cb_exc:
                        last_error = str(cb_exc)
                        break
                    except asyncio.TimeoutError:
                        last_error = f"TimeoutError: exceeded {timeout_s}s"
                    except Exception as exc:
                        last_error = f"{type(exc).__name__}: {exc}"
                    if attempt < max_retries:
                        backoff_s = min(0.5, 0.05 * (2 ** attempt))
                        await asyncio.sleep(backoff_s)

            dur_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            failed_nodes[agent_id] = last_error
            self._record_trace(
                node_id=agent_id,
                event="node_fail",
                verdict="fail",
                effect_checked=eff,
                latency_ms=dur_ms,
                payload=last_error,
                metadata={"intent": stmt["name"], "wave": wave_idx, "attempts": attempts, "timeout_s": timeout_s},
            )
            self._dispatch_event("node_fail", {"agent": agent_id, "intent": stmt["name"], "wave": wave_idx, "attempts": attempts, "error": last_error})
            return {
                "intent": stmt["name"],
                "agent": agent_id,
                "agent_type": ag_type,
                "wave": wave_idx,
                "status": "failed",
                "attempts": attempts,
                "duration_ms": dur_ms,
                "timeout_s": timeout_s,
                "output": None,
                "error": last_error,
            }

        for wave_idx, wave_nodes in enumerate(waves):
            wave_results = await asyncio.gather(*(_execute_node(nid, wave_idx) for nid in wave_nodes))
            results.extend(wave_results)
            if fail_fast and any(r["status"] == "failed" for r in wave_results):
                for pending_wave in waves[wave_idx + 1:]:
                    for pending_id in pending_wave:
                        skipped_nodes.append(pending_id)
                        results.append({
                            "intent": intents_by_agent[pending_id]["name"] if pending_id in intents_by_agent else None,
                            "agent": pending_id,
                            "wave": wave_idx + 1,
                            "status": "skipped",
                            "attempts": 0,
                            "duration_ms": 0.0,
                            "output": None,
                            "error": "Skipped due to fail_fast after upstream failure.",
                        })
                break

        total_ms = round((time.perf_counter() - wf_start) * 1000.0, 3)
        status = "failed" if failed_nodes else "completed"
        return {
            "status": status,
            "orchestrator": orch_name,
            "workflow": wf_name,
            "waves": waves,
            "duration_ms": total_ms,
            "results": results,
            "failed_nodes": failed_nodes,
            "skipped_nodes": skipped_nodes,
            "flow": data_flow,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # HELPERS INTERNOS
    # ─────────────────────────────────────────────────────────────────────────
    def _get_agent_config(self, orch: Dict[str, Any], agent_id: str) -> Optional[Dict[str, Any]]:
        """Retorna a configuração de um agente pelo ID dentro do Orchestrator."""
        for block in orch.get('blocks', []):
            if block['type'] == 'AgentsBlock':
                for agent in block['agents']:
                    if agent['id'] == agent_id:
                        return agent
        return None

    def _resolve_input(self, raw_input: Any, data_flow: Dict[str, Any]) -> str:
        """Resolve referências de result('IntentName') para o valor real no flow."""
        if isinstance(raw_input, str) and raw_input.startswith("result(") and raw_input.endswith(")"):
            target = raw_input[7:-1].replace('"', '').replace("'", "")
            return data_flow.get(target, f"(resultado de {target} não encontrado)")
        return str(raw_input)

    async def _dispatch_to_adapter(self, agent_cfg: Dict[str, Any], intent: Dict[str, Any], input_data: str) -> str:
        """Encaminha execução ao adapter correto (LLM ou TOOL) com base no agent_type."""
        res_type = agent_cfg['properties'].get('agent_type', agent_cfg.get('agent_type', 'LLM'))
        agent_type = str(res_type).replace('"', '').upper()
        adapter = self.adapters.get(agent_type)
        if not adapter:
            print(f"️  Adapter '{agent_type}' não implementado — mock.")
            return f"mock_result_{intent['name']}({input_data})"
        return await adapter(agent_cfg, intent, input_data)

    # ─────────────────────────────────────────────────────────────────────────
    # ADAPTER: TOOL
    # ─────────────────────────────────────────────────────────────────────────
    async def _tool_adapter(self, config: Dict[str, Any], intent: Dict[str, Any], input_data: str) -> str:
        """Adapter para execução de ferramentas Python registradas."""
        res_func = config.get('properties', {}).get('function', intent['name'])
        tool_name = str(res_func).replace('"', '')

        print(f"️  Tool: {tool_name}({input_data[:60]}...)")

        if tool_name not in self.tools:
            msg = f"Aviso: Ferramenta '{tool_name}' não registrada no runtime."
            print(f"️  [SynAI] {msg}")
            return msg

        try:
            func = self.tools[tool_name]
            if asyncio.iscoroutinefunction(func):
                result = await func(input_data)
            else:
                result = func(input_data)
            return str(result)
        except Exception as e:
            msg = f"Erro na ferramenta '{tool_name}': {e}"
            print(f" [SynAI] {msg}")
            return msg

    # ─────────────────────────────────────────────────────────────────────────
    # ADAPTER: LLM
    # ─────────────────────────────────────────────────────────────────────────
    async def _llm_adapter(self, config: Dict[str, Any], intent: Dict[str, Any], input_data: str) -> str:
        """Adapter LLM — delega ao call_model com fallback automático."""
        model = config['properties'].get('model', 'unknown')
        preferred = config['properties'].get('provider', None)
        prompt = (
            f"Tarefa: {intent['name']}\n"
            f"Input: {input_data}\n"
            f"Formato de saída: {intent.get('output', 'texto')}."
        )
        return await self.call_model(model, prompt, preferred_provider=preferred)

    # ─────────────────────────────────────────────────────────────────────────
    # CALL MODEL — API Pública com Fallback Chain
    # ─────────────────────────────────────────────────────────────────────────
    async def call_model(
        self,
        model: str,
        prompt: str,
        max_tokens: int = 1024,
        endpoint: str = "",
        preferred_provider: Optional[str] = None,
    ) -> str:
        """
        Invoca um LLM diretamente, com fallback automático em cadeia.

        Ordem de tentativa:
            1. provider explícito (preferred_provider ou config do agente DSL)
            2. provider inferido pelo nome do modelo
            3. provider padrão (default_provider)
            4. toda a FALLBACK_CHAIN na ordem definida

        Args:
            model:              Slug do modelo (ex: 'deepseek-chat', 'gpt-4o').
            prompt:             Texto de entrada.
            max_tokens:         Limite de tokens na resposta.
            endpoint:           Endpoint customizado (legado, não recomendado).
            preferred_provider: Alias do provider preferencial.

        Returns:
            Resposta gerada pelo primeiro provider bem-sucedido.
        """
        print(f"[SynAI] call_model: '{model}'")

        # ── Detecção de perfil: 'best-coder', 'auto', etc. ──────────────────
        if is_profile(model):
            return await self._call_profile(model, prompt, max_tokens)

        self._dispatch_event("routing_start", {
            "model": model,
            "type": "single",
            "prompt": prompt[:150] + "..." if len(prompt) > 150 else prompt
        })

        # Resolver nome amigavel do registry para real slug
        registry_entry = resolve_model(model)
        if registry_entry:
            inferred, real_model = registry_entry
        else:
            inferred = _infer_provider(model)
            real_model = model

        # ── Option B: policy FREE sempre prevalece ──────────────────────────
        # Se o provider nativo do modelo e bloqueado pela policy, substitui
        # o slug pelo melhor modelo gratuito equivalente.
        if inferred and not self._is_allowed_by_policy(inferred):
            if self.policy in {"local", "sovereign"}:
                # Local: usa Ollama com llama3 como fallback soberano
                real_model = "llama3"
                inferred = "ollama"
                print(f"   [POLICY:{self.policy}] '{model}' bloqueado. Usando 'llama3' (ollama).")
            else:
                # Free/cheapest: substitui pelo melhor modelo OpenRouter :free
                real_model = RouterEngine.get_free_model("geral")
                inferred = "openrouter"
                print(f"   [POLICY:{self.policy}] '{model}' bloqueado. Usando '{real_model}' (openrouter:free).")
            self._dispatch_event("routing_policy_override", {
                "original_model": model,
                "policy": self.policy,
                "substituted_model": real_model,
                "substituted_provider": inferred,
            })

        # Montar lista de candidatos via RouterEngine (respeita a policy ativa + saude)
        candidates = self._prioritize_by_health(self._build_candidate_chain(preferred_provider, inferred))

        for alias in candidates:
            driver = self.llm_providers.get(alias)
            if not driver or (hasattr(driver, 'is_available') and not driver.is_available()):
                self._dispatch_event("routing_skip", {
                    "model": model,
                    "provider": alias,
                    "reason": "Driver not registered" if not driver else "Missing API key"
                })
                if driver:
                     print(f"   [SKIP] '{alias}' sem API key - pulando.")
                continue

            call_t0 = time.perf_counter()
            try:
                self._dispatch_event("routing_try", {
                    "model": model,
                    "provider": alias,
                    "slug": real_model
                })
                print(f"   >> Tentando '{alias}' (slug: '{real_model}')...")
                result = await driver.generate(prompt=prompt, model=real_model, max_tokens=max_tokens)
                lat_ms = round((time.perf_counter() - call_t0) * 1000.0, 3)
                self._record_provider_outcome(alias, ok=True, latency_ms=lat_ms)
                self._record_trace(
                    node_id=f"{alias}:{real_model}",
                    event="llm_call",
                    verdict="allow",
                    effect_checked="llm",
                    latency_ms=lat_ms,
                    payload=result,
                    metadata={"provider": alias, "model": real_model},
                )
                self._dispatch_event("routing_success", {
                    "model": model,
                    "provider": alias,
                    "latency_ms": lat_ms,
                    "response": result[:150] + "..." if len(result) > 150 else result
                })
                print(f"   OK Resposta via '{alias}'.")
                return result
            except Exception as e:
                lat_ms = round((time.perf_counter() - call_t0) * 1000.0, 3)
                err_txt = f"{type(e).__name__}: {e}"
                self._record_provider_outcome(alias, ok=False, latency_ms=lat_ms, error=err_txt)
                self._record_trace(
                    node_id=f"{alias}:{real_model}",
                    event="llm_call",
                    verdict="fail",
                    effect_checked="llm",
                    latency_ms=lat_ms,
                    payload=err_txt,
                    metadata={"provider": alias, "model": real_model},
                )
                self._dispatch_event("routing_fail", {
                    "model": model,
                    "provider": alias,
                    "latency_ms": lat_ms,
                    "error": err_txt
                })
                print(f"   FAIL '{alias}' falhou: {err_txt}. Proximo...")

        # Todos os providers falharam
        self._dispatch_event("routing_failed_all", {"model": model})
        if not self.real:
            return f"MOCK_RESPONSE({model}): {prompt[:40]}..."
        return f"All providers failed for model '{model}'."

    # ─────────────────────────────────────────────────────────────────────────
    # CALL PROFILE — Roteamento por Perfil Semântico
    # ─────────────────────────────────────────────────────────────────────────
    async def _call_profile(
        self,
        profile: str,
        prompt: str,
        max_tokens: int = 1024,
    ) -> str:
        """
        Itera pelos modelos de um perfil (ex: 'best-coder') em ordem de prioridade,
        tentando cada um até obter resposta bem-sucedida.

        Para cada modelo da lista:
            1. Resolve o nome amigável → (provider_alias, api_slug) via MODEL_REGISTRY
            2. Se não estiver no registry, trata como slug direto e infere o provider
            3. Verifica se o driver está disponível (API key configurada)
            4. Tenta gerar; em falha, avança para o próximo
        """
        model_list = get_profile_models(profile)
        print(f"[SynAI][PROFILE] '{profile}' -> {len(model_list)} modelos candidatos (policy='{self.policy}')")

        self._dispatch_event("routing_start", {
            "model": profile,
            "type": "profile",
            "policy": self.policy,
            "prompt": prompt[:150] + "..." if len(prompt) > 150 else prompt
        })

        for friendly_name in model_list:
            # Resolver: nome amigavel ou slug direto
            registry_entry = resolve_model(friendly_name)
            if registry_entry:
                provider_alias, api_slug = registry_entry
            else:
                api_slug = friendly_name
                provider_alias = _infer_provider(friendly_name)

            if not provider_alias:
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": "unknown",
                    "reason": "No provider inferred"
                })
                print(f"   [PROFILE] '{friendly_name}' sem provider inferido — pulando.")
                continue

            # ── Option B: policy FREE sempre prevalece ──────────────────────
            if not self._is_allowed_by_policy(provider_alias):
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "reason": f"Blocked by policy '{self.policy}'"
                })
                print(f"   [PROFILE][POLICY:{self.policy}] '{friendly_name}' ({provider_alias}) bloqueado — pulando.")
                continue

            driver = self.llm_providers.get(provider_alias)
            if not driver:
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "reason": "Driver not registered"
                })
                print(f"   [PROFILE] Provider '{provider_alias}' nao registrado — pulando '{friendly_name}'.")
                continue

            if hasattr(driver, 'is_available') and not driver.is_available():
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "reason": "Missing API key"
                })
                print(f"   [PROFILE] '{provider_alias}' sem API key — pulando '{friendly_name}'.")
                continue

            try:
                self._dispatch_event("routing_try", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "slug": api_slug
                })
                print(f"   [PROFILE] Tentando '{friendly_name}' via '{provider_alias}' (slug: {api_slug})...")
                result = await driver.generate(prompt=prompt, model=api_slug, max_tokens=max_tokens)
                self._dispatch_event("routing_success", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "response": result[:150] + "..." if len(result) > 150 else result
                })
                print(f"   [PROFILE] OK via '{friendly_name}' ({provider_alias}).")
                return result
            except Exception as e:
                self._dispatch_event("routing_fail", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "error": f"{type(e).__name__}: {e}"
                })
                print(f"   [PROFILE] '{friendly_name}' falhou: {type(e).__name__}: {e}. Proximo...")

        # Todos os modelos do perfil falharam
        self._dispatch_event("routing_failed_all", {"model": profile})
        if not self.real:
            return f"MOCK_PROFILE({profile}): {prompt[:40]}..."
        return f"All models in profile '{profile}' failed."

    # ─────────────────────────────────────────────────────────────────────────
    # EMBEDDINGS — RAG Support
    # ─────────────────────────────────────────────────────────────────────────
    async def get_embedding(self, text: str, model: str = "models/gemini-embedding-001") -> Optional[list]:
        """
        Gera vetor de embedding via drivers disponíveis.
        Preferência: google → ollama → qualquer driver com get_embedding.
        """
        preferred_for_embed = ["google", "ollama"]

        for alias in preferred_for_embed:
            driver = self.llm_providers.get(alias)
            if driver and hasattr(driver, 'get_embedding'):
                try:
                    emb = await driver.get_embedding(text)
                    if emb:
                        return emb
                except Exception as e:
                    print(f"️ Embedding via '{alias}' falhou: {e}")

        # Fallback: qualquer outro driver que suporte embeddings
        for alias, driver in self.llm_providers.items():
            if alias in preferred_for_embed:
                continue
            if hasattr(driver, 'get_embedding'):
                try:
                    emb = await driver.get_embedding(text)
                    if emb:
                        return emb
                except Exception:
                    continue

        print(" Nenhum driver de embedding encontrado.")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# EXECUÇÃO DIRETA (CLI / Debug)
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        path = sys.argv[1]
        if not os.path.exists(path):
            print(f" Arquivo {path} não encontrado.")
            exit(1)
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        runtime = SynRuntime(real=True)
        result = asyncio.run(runtime.execute_workflow(
            data['validated_ast'],
            next(d for d in data['validated_ast']['declarations'] if d['type'] == 'Run'),
            mock=False
        ))
        print(json.dumps(result, indent=2, ensure_ascii=False))
