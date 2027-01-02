import asyncio
import re
import time
from typing import Dict, Any, Optional, List, Callable, Tuple
import os
import json
import networkx as nx
from dotenv import load_dotenv
from .circuit_breaker import CircuitBreakerTripped, ExecutionCircuitBreaker
from .interfaces import (
    AllProvidersFailedError,
    LLMProvider,
    ProviderResponse,
    ToolExecutionError,
    ToolNotRegisteredError,
)
from .profiles import is_profile, resolve_model, get_profile_models, MODEL_PROFILES
from .router import RouterEngine, ZERO_COST_POLICIES, FREE_BLOCKED_PROVIDERS
from .providers.usage import estimate_cost_usd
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
    """Parses numeric or duration-string timeouts (e.g. 60, '45s', '500ms', '2m')."""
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


def _apply_edge_transform(value: str, transform_name: str) -> str:
    """Applies safe declarative edge transforms (trim, lower, upper, lines, json)."""
    name = str(transform_name or "").strip().lower()
    if not name:
        return value
    if name in ("trim", "strip"):
        return value.strip()
    if name == "lower":
        return value.lower()
    if name == "upper":
        return value.upper()
    if name == "lines":
        lines = [ln.strip() for ln in value.splitlines() if ln.strip()]
        return json.dumps(lines, ensure_ascii=False)
    if name == "json":
        parsed = json.loads(value)
        return json.dumps(parsed, ensure_ascii=False, sort_keys=True)
    raise ValueError(f"Unsupported edge transform: '{transform_name}'.")


def _apply_edge_filter(value: str, filter_expr: str) -> bool:
    """Evaluates safe declarative edge filters (non_empty, contains:..., not_contains:..., regex:...)."""
    expr = str(filter_expr or "").strip()
    if not expr:
        return True
    low = expr.lower()
    if low == "non_empty":
        return bool(value.strip())
    if low.startswith("contains:"):
        return expr[9:] in value
    if low.startswith("not_contains:"):
        return expr[13:] not in value
    if low.startswith("regex:"):
        return bool(re.search(expr[6:], value))
    raise ValueError(f"Unsupported edge filter: '{filter_expr}'.")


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
        pricing_table: Optional[Dict[str, Tuple[float, float]]] = None,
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
        self.pricing_table = pricing_table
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
        tokens: Optional[int] = None,
        input_tokens: Optional[int] = None,
        output_tokens: Optional[int] = None,
        cost_usd: Optional[float] = None,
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
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            payload=payload,
            metadata=metadata,
        )

    async def _invoke_provider_attempt(
        self,
        *,
        alias: str,
        driver: LLMProvider,
        model_label: str,
        api_slug: str,
        prompt: str,
        max_tokens: int,
        routing_kind: str,
        friendly_name: Optional[str] = None,
    ) -> str:
        """Single unified governance path for both call_model() and _call_profile()."""
        if self.circuit_breaker is not None:
            self.circuit_breaker.check_and_reserve(node_id=f"{alias}:{api_slug}", estimated_cost_usd=0.0)

        try_payload: Dict[str, Any] = {"model": model_label, "provider": alias, "slug": api_slug, "type": routing_kind}
        if friendly_name:
            try_payload["friendly_name"] = friendly_name
        self._dispatch_event("routing_try", try_payload)

        t0 = time.perf_counter()
        try:
            if hasattr(driver, "generate_response"):
                raw_result = await driver.generate_response(prompt=prompt, model=api_slug, max_tokens=max_tokens)
            else:
                raw_result = await driver.generate(prompt=prompt, model=api_slug, max_tokens=max_tokens)
            measured_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            if isinstance(raw_result, ProviderResponse):
                content = str(raw_result.content)
                lat_ms = float(raw_result.duration_ms) if raw_result.duration_ms is not None else measured_ms
                in_tok = raw_result.input_tokens
                out_tok = raw_result.output_tokens
                eff_provider = raw_result.provider or alias
                eff_model = raw_result.model or api_slug
                cost_usd = raw_result.cost_usd
                if cost_usd is None:
                    cost_usd = estimate_cost_usd(
                        provider=eff_provider,
                        model=eff_model,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        pricing_table=self.pricing_table,
                    )
                call_id = raw_result.call_id
            else:
                content = str(raw_result)
                lat_ms = measured_ms
                in_tok = None
                out_tok = None
                cost_usd = None
                eff_provider = alias
                eff_model = api_slug
                call_id = ""

            if cost_usd is not None and self.circuit_breaker is not None:
                self.circuit_breaker.record_actual_cost(cost_usd)

            self._record_provider_outcome(alias, ok=True, latency_ms=lat_ms)
            self._record_trace(
                node_id=f"{eff_provider}:{eff_model}",
                event="llm_call",
                verdict="allow",
                effect_checked="llm",
                latency_ms=lat_ms,
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=cost_usd,
                payload=content,
                metadata={"provider": eff_provider, "model": eff_model, "routing_kind": routing_kind, "call_id": call_id},
            )
            ok_payload: Dict[str, Any] = {
                "model": model_label,
                "provider": eff_provider,
                "slug": eff_model,
                "latency_ms": lat_ms,
                "cost_usd": cost_usd,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "response": content[:150] + "..." if len(content) > 150 else content,
            }
            if friendly_name:
                ok_payload["friendly_name"] = friendly_name
            self._dispatch_event("routing_success", ok_payload)
            return content
        except CircuitBreakerTripped:
            raise
        except Exception as exc:
            lat_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            err_txt = f"{type(exc).__name__}: {exc}"
            self._record_provider_outcome(alias, ok=False, latency_ms=lat_ms, error=err_txt)
            self._record_trace(
                node_id=f"{alias}:{api_slug}",
                event="llm_call",
                verdict="fail",
                effect_checked="llm",
                latency_ms=lat_ms,
                payload=err_txt,
                metadata={"provider": alias, "model": api_slug, "routing_kind": routing_kind},
            )
            fail_payload: Dict[str, Any] = {
                "model": model_label,
                "provider": alias,
                "latency_ms": lat_ms,
                "error": err_txt,
            }
            if friendly_name:
                fail_payload["friendly_name"] = friendly_name
            self._dispatch_event("routing_fail", fail_payload)
            raise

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
        node_states: Dict[str, str] = {nid: "pending" for nid in graph.nodes}
        sem = asyncio.Semaphore(self.max_concurrency)
        wf_start = time.perf_counter()

        async def _execute_node(agent_id: str, wave_idx: int) -> Dict[str, Any]:
            stmt = intents_by_agent.get(agent_id)
            agent_cfg = self._get_agent_config(orch, agent_id)
            if not agent_cfg:
                msg = f"Agent '{agent_id}' not found in orchestrator '{orch_name}'."
                node_states[agent_id] = "skipped"
                skipped_nodes.append(agent_id)
                self._record_trace(node_id=agent_id, event="node_skip", verdict="skipped", metadata={"reason": msg})
                return {"agent": agent_id, "intent": stmt.get("name") if stmt else None, "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": msg}

            if not stmt:
                node_states[agent_id] = "skipped"
                skipped_nodes.append(agent_id)
                return {"agent": agent_id, "intent": None, "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": None}

            # Propagate failed, skipped, or cancelled state across the full DAG (A -> B -> C).
            preds = list(graph.predecessors(agent_id))
            bad_preds = [p for p in preds if node_states.get(p) in ("failed", "skipped", "cancelled")]
            if bad_preds:
                node_states[agent_id] = "skipped"
                skipped_nodes.append(agent_id)
                reason = f"Upstream unavailable ({', '.join(f'{p}={node_states.get(p)}' for p in bad_preds)})"
                self._record_trace(node_id=agent_id, event="node_skip", verdict="skipped", metadata={"upstream": bad_preds, "reason": reason})
                return {"agent": agent_id, "intent": stmt["name"], "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": reason}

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
            input_str = str(input_data)

            # Apply declarative edge filter/transform before invoking the node.
            try:
                if opts.get("filter") and not _apply_edge_filter(input_str, str(opts["filter"])):
                    node_states[agent_id] = "skipped"
                    skipped_nodes.append(agent_id)
                    reason = f"Edge filter did not match: {opts['filter']}"
                    self._record_trace(node_id=agent_id, event="node_filter_skip", verdict="skipped", metadata={"filter": opts["filter"]})
                    return {"agent": agent_id, "intent": stmt["name"], "wave": wave_idx, "status": "skipped", "attempts": 0, "duration_ms": 0.0, "output": None, "error": reason}
                if opts.get("transform"):
                    input_str = _apply_edge_transform(input_str, str(opts["transform"]))
            except Exception as opt_exc:
                err_txt = f"{type(opt_exc).__name__}: {opt_exc}"
                node_states[agent_id] = "failed"
                failed_nodes[agent_id] = err_txt
                self._record_trace(node_id=agent_id, event="node_fail", verdict="fail", payload=err_txt)
                return {"agent": agent_id, "intent": stmt["name"], "wave": wave_idx, "status": "failed", "attempts": 0, "duration_ms": 0.0, "output": None, "error": err_txt}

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
            node_states[agent_id] = "running"
            async with sem:
                for attempt in range(max_retries + 1):
                    attempts = attempt + 1
                    try:
                        if self.circuit_breaker is not None:
                            self.circuit_breaker.check_and_reserve(node_id=agent_id, estimated_cost_usd=0.0)
                        if mock and ag_type == "LLM" and not self.llm_providers:
                            coro = asyncio.sleep(0, result=f"mock_result_{stmt['name']}({input_str})")
                        else:
                            coro = self._dispatch_to_adapter(agent_cfg, stmt, input_str)
                        if timeout_s is not None:
                            output = await asyncio.wait_for(coro, timeout=timeout_s)
                        else:
                            output = await coro
                        dur_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                        node_states[agent_id] = "completed"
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
                    except asyncio.CancelledError:
                        node_states[agent_id] = "cancelled"
                        raise
                    except (CircuitBreakerTripped, ToolNotRegisteredError) as fatal_exc:
                        last_error = f"{type(fatal_exc).__name__}: {fatal_exc}"
                        break
                    except asyncio.TimeoutError:
                        last_error = f"TimeoutError: exceeded {timeout_s}s"
                    except Exception as exc:
                        last_error = f"{type(exc).__name__}: {exc}"
                    if attempt < max_retries:
                        backoff_s = min(0.5, 0.05 * (2 ** attempt))
                        await asyncio.sleep(backoff_s)

            dur_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            node_states[agent_id] = "failed"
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
                for p_idx, pending_wave in enumerate(waves[wave_idx + 1:], start=wave_idx + 1):
                    for pending_id in pending_wave:
                        node_states[pending_id] = "skipped"
                        skipped_nodes.append(pending_id)
                        results.append({
                            "intent": intents_by_agent[pending_id]["name"] if pending_id in intents_by_agent else None,
                            "agent": pending_id,
                            "wave": p_idx,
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
            "node_states": node_states,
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
        """Executes registered Python tools cleanly with typed errors and non-blocking sync execution."""
        res_func = config.get('properties', {}).get('function', intent['name'])
        tool_name = str(res_func).replace('"', '')

        if tool_name not in self.tools:
            raise ToolNotRegisteredError(f"Tool '{tool_name}' is not registered in runtime.")

        try:
            func = self.tools[tool_name]
            if asyncio.iscoroutinefunction(func):
                result = await func(input_data)
            else:
                result = await asyncio.to_thread(func, input_data)
            return str(result)
        except ToolNotRegisteredError:
            raise
        except Exception as exc:
            raise ToolExecutionError(f"Tool '{tool_name}' failed: {type(exc).__name__}: {exc}") from exc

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

        attempted_providers: List[str] = []
        for alias in candidates:
            driver = self.llm_providers.get(alias)
            if not driver or (hasattr(driver, 'is_available') and not driver.is_available()):
                self._dispatch_event("routing_skip", {
                    "model": model,
                    "provider": alias,
                    "reason": "Driver not registered" if not driver else "Missing API key"
                })
                continue

            attempted_providers.append(alias)
            try:
                return await self._invoke_provider_attempt(
                    alias=alias,
                    driver=driver,
                    model_label=model,
                    api_slug=real_model,
                    prompt=prompt,
                    max_tokens=max_tokens,
                    routing_kind="single",
                )
            except CircuitBreakerTripped:
                raise
            except Exception as e:
                print(f"   FAIL '{alias}' falhou: {type(e).__name__}: {e}. Proximo...")

        self._dispatch_event("routing_failed_all", {"model": model, "attempted": attempted_providers})
        if not self.real and not attempted_providers:
            return f"MOCK_RESPONSE({model}): {prompt[:40]}..."
        raise AllProvidersFailedError(f"All providers failed for model '{model}' (attempted: {attempted_providers}).")

    # ─────────────────────────────────────────────────────────────────────────
    # CALL PROFILE — Roteamento por Perfil Semântico (mesma governança)
    # ─────────────────────────────────────────────────────────────────────────
    async def _call_profile(
        self,
        profile: str,
        prompt: str,
        max_tokens: int = 1024,
    ) -> str:
        """Executes semantic profiles through the exact same governance path as call_model()."""
        model_list = get_profile_models(profile)
        self._dispatch_event("routing_start", {
            "model": profile,
            "type": "profile",
            "policy": self.policy,
            "prompt": prompt[:150] + "..." if len(prompt) > 150 else prompt
        })

        resolved_pairs: List[Tuple[str, str, str]] = []
        for friendly_name in model_list:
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
                continue
            if not self._is_allowed_by_policy(provider_alias):
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "reason": f"Blocked by policy '{self.policy}'"
                })
                continue
            resolved_pairs.append((friendly_name, provider_alias, api_slug))

        # Reorder candidates by provider health while preserving intra-provider priority.
        healthy_pairs = [p for p in resolved_pairs if self.provider_health.get(p[1], {}).get("consecutive_failures", 0) < 3]
        degraded_pairs = [p for p in resolved_pairs if self.provider_health.get(p[1], {}).get("consecutive_failures", 0) >= 3]
        ordered_pairs = healthy_pairs + degraded_pairs

        attempted_models: List[str] = []
        for friendly_name, provider_alias, api_slug in ordered_pairs:
            driver = self.llm_providers.get(provider_alias)
            if not driver:
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "reason": "Driver not registered"
                })
                continue
            if hasattr(driver, 'is_available') and not driver.is_available():
                self._dispatch_event("routing_skip", {
                    "model": profile,
                    "friendly_name": friendly_name,
                    "provider": provider_alias,
                    "reason": "Missing API key"
                })
                continue

            attempted_models.append(f"{provider_alias}:{api_slug}")
            try:
                return await self._invoke_provider_attempt(
                    alias=provider_alias,
                    driver=driver,
                    model_label=profile,
                    api_slug=api_slug,
                    prompt=prompt,
                    max_tokens=max_tokens,
                    routing_kind="profile",
                    friendly_name=friendly_name,
                )
            except CircuitBreakerTripped:
                raise
            except Exception as e:
                print(f"   [PROFILE] '{friendly_name}' falhou: {type(e).__name__}: {e}. Proximo...")

        self._dispatch_event("routing_failed_all", {"model": profile, "attempted": attempted_models})
        if not self.real and not attempted_models:
            return f"MOCK_PROFILE({profile}): {prompt[:40]}..."
        raise AllProvidersFailedError(f"All models in profile '{profile}' failed (attempted: {attempted_models}).")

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
