from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class AgentStat:
    agent_id: str
    tenant_id: str | None = None
    status: str = "active"
    policy_count: int = 0
    last_eval: str = ""
    eval_count: int = 0
    block_count: int = 0


@dataclass
class PolicyStat:
    policy_id: str
    version: int = 1
    total_evals: int = 0
    blocks: int = 0
    degrades: int = 0
    top_blocked_rule: str = ""


@dataclass
class HookStat:
    hookpoint: str
    executions: int = 0
    errors: int = 0
    timeouts: int = 0
    avg_duration_ms: float = 0.0


@dataclass
class EscalationEvent:
    agent_id: str
    level: int
    trigger: str
    action: str
    timestamp: float = field(default_factory=time.time)


class Collector:
    """Collects observability data from agentplane/agenthooks audit files and in-process APIs.

    Works standalone — gracefully shows 'not connected' when components absent.
    Reads JSONL audit files from agentplane and agenthooks by default.
    """

    def __init__(
        self,
        agentplane_audit: str | None = None,
        agenthooks_audit: str | None = None,
        engine: Any | None = None,
        hook_registry: Any | None = None,
    ) -> None:
        import os
        self._agentplane_audit = Path(agentplane_audit or os.path.expanduser("~/.agentplane/audit.jsonl"))
        self._agenthooks_audit = Path(agenthooks_audit or os.path.expanduser("~/.agenthooks/audit.jsonl"))
        self._engine = engine
        self._hook_registry = hook_registry

    def collect_agents(self) -> list[AgentStat]:
        stats: dict[str, AgentStat] = {}
        for entry in self._read_audit(self._agentplane_audit, limit=500):
            aid = entry.get("agent_id", "unknown")
            if aid not in stats:
                stats[aid] = AgentStat(
                    agent_id=aid,
                    tenant_id=entry.get("tenant_id"),
                )
            stats[aid].eval_count += 1
            if entry.get("policy.status") == "block":
                stats[aid].block_count += 1
                stats[aid].status = "blocked"
            stats[aid].last_eval = entry.get("policy.status", "")

        if self._engine:
            try:
                degraded = self._engine._degradation.all_degraded()
                for aid, cfg in degraded.items():
                    if aid not in stats:
                        stats[aid] = AgentStat(agent_id=aid)
                    stats[aid].status = f"degraded:{cfg.mode.value}"
                plug_board = getattr(self._engine, "_plug_board", None)
                if plug_board:
                    for slot in plug_board.list_unplugged():
                        if slot.agent_id not in stats:
                            stats[slot.agent_id] = AgentStat(agent_id=slot.agent_id)
                        stats[slot.agent_id].status = "unplugged"
            except Exception:
                pass

        return list(stats.values())

    def collect_policies(self) -> list[PolicyStat]:
        stats: dict[str, PolicyStat] = {}
        for entry in self._read_audit(self._agentplane_audit, limit=500):
            pid = entry.get("policy.id", "unknown")
            if pid not in stats:
                stats[pid] = PolicyStat(policy_id=pid)
            stats[pid].total_evals += 1
            if entry.get("policy.status") == "block":
                stats[pid].blocks += 1
                stats[pid].top_blocked_rule = entry.get("policy.rule", "")
            elif entry.get("policy.status") == "degrade":
                stats[pid].degrades += 1
        return list(stats.values())

    def collect_hooks(self) -> list[HookStat]:
        stats: dict[str, HookStat] = {}
        for entry in self._read_audit(self._agenthooks_audit, limit=500):
            hp = entry.get("hook.name", "unknown")
            if hp not in stats:
                stats[hp] = HookStat(hookpoint=hp)
            stats[hp].executions += 1
            status = entry.get("hook.status", "ok")
            if status == "error":
                stats[hp].errors += 1
            elif status == "timeout":
                stats[hp].timeouts += 1
            dur = entry.get("hook.duration_ms", 0.0)
            n = stats[hp].executions
            stats[hp].avg_duration_ms = ((stats[hp].avg_duration_ms * (n - 1)) + dur) / n
        return list(stats.values())

    def collect_escalations(self, limit: int = 20) -> list[EscalationEvent]:
        events = []
        for entry in self._read_audit(self._agentplane_audit, limit=200):
            if "escalat" in entry.get("policy.status", "") or entry.get("policy.rule", "") == "chain":
                events.append(EscalationEvent(
                    agent_id=entry.get("agent_id", "unknown"),
                    level=entry.get("escalation.level", 1),
                    trigger=entry.get("policy.reason", ""),
                    action=entry.get("policy.status", ""),
                    timestamp=entry.get("ts", time.time()),
                ))
        return events[-limit:]

    def _read_audit(self, path: Path, limit: int = 100) -> list[dict[str, Any]]:
        if not path.exists():
            return []
        try:
            lines = path.read_text(encoding="utf-8").strip().splitlines()
            entries = []
            for line in lines[-limit:]:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
            return entries
        except OSError:
            return []
