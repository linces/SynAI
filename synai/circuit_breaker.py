# -*- coding: utf-8 -*-
"""Thread-safe local cost, call-rate, and retry circuit breaker for SynAI."""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict


class CircuitBreakerTripped(RuntimeError):
    """Raised when a configured execution ceiling is exceeded."""

    def __init__(self, dimension: str, current: float, limit: float) -> None:
        self.dimension = dimension
        self.current = current
        self.limit = limit
        super().__init__(f"Circuit breaker tripped on '{dimension}': {current} >= {limit}")


class ExecutionCircuitBreaker:
    """Enforces call count, cost, sliding-window rate, and per-node retry caps."""

    def __init__(
        self,
        *,
        max_calls: int = 40,
        max_cost_usd: float = 0.35,
        max_calls_per_minute: int = 12,
        max_retries_per_node: int = 2,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_calls = int(max_calls)
        self.max_cost_usd = float(max_cost_usd)
        self.max_calls_per_minute = int(max_calls_per_minute)
        self.max_retries_per_node = int(max_retries_per_node)
        self._clock = clock
        self._lock = threading.Lock()
        self._total_calls = 0
        self._total_cost_usd = 0.0
        self._window: Deque[float] = deque()
        self._node_attempts: Dict[str, int] = {}

    def _prune_window(self, now: float) -> None:
        cutoff = now - 60.0
        while self._window and self._window[0] <= cutoff:
            self._window.popleft()

    def check_and_reserve(
        self,
        *,
        node_id: str = "default",
        estimated_cost_usd: float = 0.0,
    ) -> Dict[str, Any]:
        """Atomically checks all limits before issuing an external call."""
        with self._lock:
            now = self._clock()
            self._prune_window(now)

            if self._total_calls >= self.max_calls:
                raise CircuitBreakerTripped("max_calls", self._total_calls, self.max_calls)
            if len(self._window) >= self.max_calls_per_minute:
                raise CircuitBreakerTripped("max_calls_per_minute", len(self._window), self.max_calls_per_minute)
            projected = self._total_cost_usd + max(0.0, float(estimated_cost_usd))
            if projected > self.max_cost_usd:
                raise CircuitBreakerTripped("max_cost_usd", round(projected, 6), self.max_cost_usd)
            key = str(node_id or "default").strip().lower()
            attempts = self._node_attempts.get(key, 0)
            if attempts > self.max_retries_per_node:
                raise CircuitBreakerTripped("max_retries_per_node", attempts, self.max_retries_per_node)

            self._total_calls += 1
            self._window.append(now)
            self._node_attempts[key] = attempts + 1
            return {
                "allowed": True,
                "total_calls": self._total_calls,
                "window_calls": len(self._window),
                "node_attempts": self._node_attempts[key],
            }

    def record_actual_cost(self, cost_usd: float) -> None:
        with self._lock:
            self._total_cost_usd += max(0.0, float(cost_usd))

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            self._prune_window(self._clock())
            return {
                "total_calls": self._total_calls,
                "total_cost_usd": round(self._total_cost_usd, 8),
                "window_calls_60s": len(self._window),
                "node_attempts": dict(self._node_attempts),
                "limits": {
                    "max_calls": self.max_calls,
                    "max_cost_usd": self.max_cost_usd,
                    "max_calls_per_minute": self.max_calls_per_minute,
                    "max_retries_per_node": self.max_retries_per_node,
                },
            }
