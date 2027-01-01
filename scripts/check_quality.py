#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self-contained quality, anti-vibe, secret-leak, and humanization gate for SynAI.

Auto-discovers repository files and runs identically locally and in GitHub Actions CI.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[1]

SCAN_EXTS = {".py", ".md", ".synai", ".blood"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".venv", "venv", "out", "build", "dist", "node_modules", "archive"}

SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\bnvapi-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\bgsk_[A-Za-z0-9]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
)

EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]"
)

BANNED_DRAFT_PATTERNS = (
    (r"^\s*(great question|good point|nice post|bom ponto|parab[eé]ns|decis[aã]o acertada)\b", "Banned praising opener"),
    (r"\b(game[- ]changer|muda o jogo|vale ouro|vale confirmar)\b", "Banned LLM cliche"),
)


def _discover_files() -> List[Path]:
    files: List[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in SCAN_EXTS:
            continue
        rel_parts = set(path.relative_to(ROOT).parts)
        if rel_parts & SKIP_DIRS:
            continue
        if any(p.endswith(".egg-info") for p in rel_parts):
            continue
        if path.name.startswith(".env") and path.name != ".env.example":
            continue
        if path.name == "roadmap.md":
            continue
        files.append(path)
    return sorted(files)


def main() -> int:
    errors: List[str] = []
    files = _discover_files()

    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(ROOT).as_posix()

        if path.name == "check_quality.py":
            continue

        for pat in SECRET_PATTERNS:
            if pat.search(text):
                errors.append(f"[SECRET] Potential key pattern in {rel}")

        if EMOJI_RE.search(text) and not rel.startswith("tests/"):
            errors.append(f"[ANTI-VIBE] Unicode emoji detected in {rel}")

        if "co-authored-by:" in text.lower() and path.name != "CONTRIBUTING.md":
            errors.append(f"[ANTI-VIBE] Co-Authored-By trailer detected in {rel}")

        if rel.startswith("synai/") and path.suffix == ".py" and "shell=True" in text:
            errors.append(f"[SECURITY] Disallowed shell=True in {rel}")

    draft = ROOT / "docs" / "AUTHORITY_POST_DRAFT_REGRA001.md"
    if draft.is_file():
        d_text = draft.read_text(encoding="utf-8", errors="replace")
        for line in d_text.splitlines():
            for pat, label in BANNED_DRAFT_PATTERNS:
                if re.search(pat, line, re.IGNORECASE):
                    errors.append(f"[HUMANIZATION] {label} in AUTHORITY_POST_DRAFT_REGRA001.md: {line[:80]}")

    if errors:
        print(f"QUALITY CHECK FAILED ({len(errors)} issue(s)):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"QUALITY CHECK OK: {len(files)} files clean (secrets=0, emojis=0, shell=True=0, humanization=0).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
