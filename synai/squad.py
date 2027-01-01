# -*- coding: utf-8 -*-
"""Clean-room agent identity, bounded memory, and squad routing for SynAI.

Conceptually inspired by multi-squad orchestration patterns, written from scratch
with zero private state, zero databases, and explicit declared effect boundaries.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional, Tuple


VALID_EFFECTS = ("llm", "fs", "fs:read", "fs:write", "network", "clock", "mcp", "shell")


def effect_is_allowed(effect: str, allowed_effects: Tuple[str, ...] | set[str]) -> bool:
    """Least-privilege effect check with conservative fs hierarchy.

    - ``allowed`` containing ``"fs"`` permits ``"fs"``, ``"fs:read"``, and ``"fs:write"``.
    - ``allowed`` containing only ``"fs:read"`` permits ``"fs:read"`` and denies
      both ``"fs:write"`` and coarse legacy ``"fs"``.
    """
    eff = str(effect or "").strip().lower()
    allowed = {str(x).strip().lower() for x in allowed_effects if str(x).strip()}
    if eff in allowed:
        return True
    if eff in ("fs:read", "fs:write") and "fs" in allowed:
        return True
    return False


@dataclass
class AgentIdentity:
    name: str
    squad: str
    role: str
    mission: str = ""
    capabilities: Tuple[str, ...] = ()
    needs: Tuple[str, ...] = ("llm",)
    model_profile: str = "auto"

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.squad = self.squad.strip()
        self.role = self.role.strip()
        if not self.name or not self.squad or not self.role:
            raise ValueError("name, squad, and role are required.")
        bad = [eff for eff in self.needs if eff not in VALID_EFFECTS]
        if bad:
            raise ValueError(f"Unsupported effect(s) in needs: {', '.join(bad)}")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "squad": self.squad,
            "role": self.role,
            "mission": self.mission,
            "capabilities": list(self.capabilities),
            "needs": list(self.needs),
            "model_profile": self.model_profile,
        }


class MemoryBuffer:
    """Bounded FIFO context buffer preventing unbounded prompt growth."""

    def __init__(self, max_items: int = 50) -> None:
        if max_items < 1:
            raise ValueError("max_items must be >= 1.")
        self.max_items = int(max_items)
        self._items: Deque[str] = deque(maxlen=self.max_items)

    def push(self, content: str) -> None:
        txt = str(content or "").strip()
        if txt:
            self._items.append(txt)

    def snapshot(self) -> List[str]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()

    def __len__(self) -> int:
        return len(self._items)


@dataclass
class SquadMember:
    identity: AgentIdentity
    memory: MemoryBuffer = field(default_factory=lambda: MemoryBuffer(max_items=50))
    current_task: Optional[str] = None
    active: bool = True

    def assign(self, task_label: str) -> None:
        self.current_task = str(task_label or "").strip() or None
        if self.current_task:
            self.memory.push(f"assigned: {self.current_task}")

    def release(self) -> None:
        if self.current_task:
            self.memory.push(f"completed: {self.current_task}")
        self.current_task = None


class SquadRegistry:
    """In-memory registry for routing work across heterogeneous agent squads."""

    def __init__(self) -> None:
        self._members: Dict[str, SquadMember] = {}

    def register(self, identity: AgentIdentity, *, max_memory: int = 50) -> SquadMember:
        member = SquadMember(identity=identity, memory=MemoryBuffer(max_items=max_memory))
        self._members[identity.name.lower()] = member
        return member

    def get(self, name: str) -> Optional[SquadMember]:
        return self._members.get(str(name or "").strip().lower())

    def list_members(self, *, squad: Optional[str] = None) -> List[Dict[str, Any]]:
        target = str(squad or "").strip().lower()
        out: List[Dict[str, Any]] = []
        for member in self._members.values():
            if target and member.identity.squad.lower() != target:
                continue
            out.append(
                {
                    **member.identity.to_dict(),
                    "active": member.active,
                    "current_task": member.current_task,
                    "memory_items": len(member.memory),
                }
            )
        out.sort(key=lambda item: (item["squad"].lower(), item["name"].lower()))
        return out

    def route_by_capability(
        self,
        capability: str,
        *,
        allowed_effects: Optional[Tuple[str, ...]] = None,
    ) -> List[SquadMember]:
        cap = str(capability or "").strip().lower()
        allowed = set(allowed_effects) if allowed_effects is not None else None
        matched: List[SquadMember] = []
        for member in self._members.values():
            if not member.active:
                continue
            caps_low = {c.lower() for c in member.identity.capabilities}
            if cap and cap not in caps_low:
                continue
            if allowed is not None and not all(effect_is_allowed(eff, allowed) for eff in member.identity.needs):
                continue
            matched.append(member)
        return matched
