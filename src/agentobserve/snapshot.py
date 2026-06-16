from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from agentobserve.collector import AgentStat, Collector, EscalationEvent, HookStat, PolicyStat


@dataclass
class Snapshot:
    """Point-in-time snapshot of the entire agent stack."""

    agents: list[AgentStat] = field(default_factory=list)
    policies: list[PolicyStat] = field(default_factory=list)
    hooks: list[HookStat] = field(default_factory=list)
    escalations: list[EscalationEvent] = field(default_factory=list)
    captured_at: float = field(default_factory=time.time)

    @property
    def agent_count(self) -> int:
        return len(self.agents)

    @property
    def active_count(self) -> int:
        return sum(1 for a in self.agents if a.status == "active")

    @property
    def degraded_count(self) -> int:
        return sum(1 for a in self.agents if "degraded" in a.status)

    @property
    def unplugged_count(self) -> int:
        return sum(1 for a in self.agents if a.status == "unplugged")

    @property
    def total_evals(self) -> int:
        return sum(p.total_evals for p in self.policies)

    @property
    def total_blocks(self) -> int:
        return sum(p.blocks for p in self.policies)

    @property
    def block_rate(self) -> float:
        return self.total_blocks / self.total_evals if self.total_evals else 0.0

    @property
    def total_hook_executions(self) -> int:
        return sum(h.executions for h in self.hooks)

    def to_dict(self) -> dict[str, Any]:
        return {
            "captured_at": self.captured_at,
            "agents": [{"id": a.agent_id, "status": a.status, "evals": a.eval_count} for a in self.agents],
            "summary": {
                "agent_count": self.agent_count,
                "active": self.active_count,
                "degraded": self.degraded_count,
                "unplugged": self.unplugged_count,
                "total_evals": self.total_evals,
                "total_blocks": self.total_blocks,
                "block_rate": round(self.block_rate, 4),
                "hook_executions": self.total_hook_executions,
            },
        }


def take_snapshot(collector: Collector) -> Snapshot:
    return Snapshot(
        agents=collector.collect_agents(),
        policies=collector.collect_policies(),
        hooks=collector.collect_hooks(),
        escalations=collector.collect_escalations(),
    )
