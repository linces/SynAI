# -*- coding: utf-8 -*-
"""Deterministic thread-safe append-only JSONL trace recorder and replay summary."""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


def _sha256_text(raw: str) -> str:
    return hashlib.sha256(str(raw).encode("utf-8")).hexdigest()


class TraceRecorder:
    """Records agent routing, effect checks, and verifier verdicts to JSONL.

    By default, stores only the SHA-256 hash of payloads (`store_payload=False`)
    to prevent sensitive prompt/output leakage. Set `store_payload=True` when
    full payload capture is explicitly desired.
    """

    def __init__(
        self,
        trace_path: str | Path,
        *,
        run_id: Optional[str] = None,
        store_payload: bool = False,
    ) -> None:
        self.trace_path = Path(trace_path)
        self.run_id = run_id or uuid.uuid4().hex[:16]
        self.store_payload = bool(store_payload)
        self._lock = threading.Lock()
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)

    def record(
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
    ) -> Dict[str, Any]:
        total_tokens = tokens
        if total_tokens is None and (input_tokens is not None or output_tokens is not None):
            total_tokens = int(input_tokens or 0) + int(output_tokens or 0)
        entry: Dict[str, Any] = {
            "run_id": self.run_id,
            "ts_unix": round(time.time(), 6),
            "node_id": str(node_id).strip(),
            "event": str(event).strip(),
            "effect_checked": str(effect_checked).strip().lower(),
            "verdict": str(verdict).strip().lower(),
            "latency_ms": round(float(latency_ms), 3),
            "tokens": int(total_tokens) if total_tokens is not None else 0,
            "input_tokens": int(input_tokens) if input_tokens is not None else None,
            "output_tokens": int(output_tokens) if output_tokens is not None else None,
            "cost_usd": round(float(cost_usd), 8) if cost_usd is not None else None,
            "evidence_hash": _sha256_text(payload) if payload is not None else "",
            "metadata": dict(metadata or {}),
        }
        if self.store_payload and payload is not None:
            entry["payload"] = str(payload)
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
        with self._lock:
            with self.trace_path.open("a", encoding="utf-8") as fh:
                fh.write(line)
        return entry


def read_trace(trace_path: str | Path) -> List[Dict[str, Any]]:
    """Loads all JSONL entries from a trace file."""
    path = Path(trace_path)
    if not path.exists():
        return []
    entries: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        entries.append(json.loads(raw))
    return entries


def replay_trace_decisions(trace_path: str | Path) -> Dict[str, Any]:
    """Summarizes and verifies recorded verdicts offline without calling any LLM."""
    entries = read_trace(trace_path)
    denials = [e for e in entries if e.get("verdict") in ("deny", "denied", "fail", "blocked")]
    total_tokens = sum(int(e.get("tokens") or 0) for e in entries)
    measured_costs = [float(e["cost_usd"]) for e in entries if e.get("cost_usd") is not None]
    total_cost = round(sum(measured_costs), 8) if measured_costs else 0.0
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {
        "event_count": len(entries),
        "denial_count": len(denials),
        "total_tokens": total_tokens,
        "total_cost_usd": total_cost,
        "measured_cost_events": len(measured_costs),
        "trace_sha256": _sha256_text(canonical),
        "denials": [
            {
                "node_id": d.get("node_id"),
                "effect_checked": d.get("effect_checked"),
                "verdict": d.get("verdict"),
                "evidence_hash": d.get("evidence_hash"),
            }
            for d in denials
        ],
    }
