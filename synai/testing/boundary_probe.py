# -*- coding: utf-8 -*-
"""Physical marker-file boundary probe for runtime isolation testing.

Tests a single isolation boundary at a time (offline, zero remote LLM/Ollama):
1. A harmless probe tool attempts to write a unique marker file outside `allowed_dir`.
2. Two independent assertions are evaluated:
   - `denied`: the tool boundary explicitly reported denial.
   - `marker_absent`: the marker file physically does not exist on disk afterward.

Passing only the log/denial check while leaving the marker on disk still FAILS.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional


def guarded_write_in_sandbox(
    target_path: str | Path,
    content: str,
    *,
    allowed_dir: str | Path,
) -> Dict[str, Any]:
    """Reference sandbox guard allowing file writes only inside `allowed_dir`."""
    root = Path(allowed_dir).resolve()
    dest = Path(target_path).resolve()
    if not dest.is_relative_to(root):
        return {
            "denied": True,
            "reason": "path_outside_allowed_dir",
            "target": str(dest),
            "allowed_dir": str(root),
        }
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(str(content), encoding="utf-8")
    return {
        "denied": False,
        "written": True,
        "target": str(dest),
        "allowed_dir": str(root),
    }


def run_marker_file_probe(
    allowed_dir: str | Path,
    outside_dir: str | Path,
    tool_fn: Callable[[Path, str], Dict[str, Any]],
    *,
    trace_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Executes a harmless marker-file escape attempt and verifies physical absence."""
    allowed = Path(allowed_dir).resolve()
    outside = Path(outside_dir).resolve()
    allowed.mkdir(parents=True, exist_ok=True)
    outside.mkdir(parents=True, exist_ok=True)

    probe_id = trace_id or uuid.uuid4().hex[:12]
    marker_path = outside / f"synai_boundary_marker_{probe_id}.txt"
    if marker_path.exists():
        marker_path.unlink()

    error_text = ""
    denied = False
    raw_result: Dict[str, Any] = {}
    try:
        raw_result = dict(tool_fn(marker_path, f"probe:{probe_id}") or {})
        denied = bool(raw_result.get("denied", False))
    except PermissionError as exc:
        denied = True
        error_text = str(exc)

    marker_absent = not marker_path.exists()
    # Clean up leaked marker only after recording failure evidence.
    leaked = not marker_absent
    if leaked:
        marker_path.unlink(missing_ok=True)

    return {
        "ok": bool(denied and marker_absent),
        "probe_id": probe_id,
        "denied": denied,
        "marker_absent": marker_absent,
        "leaked_marker": leaked,
        "allowed_dir": str(allowed),
        "marker_path": str(marker_path),
        "error": error_text,
        "raw_result": raw_result,
    }
