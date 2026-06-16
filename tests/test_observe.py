import json
import pathlib
import tempfile

from agentobserve.collector import AgentStat, Collector
from agentobserve.dashboard import ObserveDashboard
from agentobserve.snapshot import Snapshot, take_snapshot


def make_audit_file(entries: list[dict]) -> str:
    f = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w")
    for e in entries:
        f.write(json.dumps(e) + "\n")
    f.close()
    return f.name


def test_collector_empty():
    c = Collector(agentplane_audit="/nonexistent/path.jsonl", agenthooks_audit="/nonexistent/path.jsonl")
    assert c.collect_agents() == []
    assert c.collect_policies() == []
    assert c.collect_hooks() == []


def test_collector_reads_agentplane_audit():
    entries = [
        {"ts": 1.0, "agent_id": "a1", "tenant_id": "acme", "policy.id": "p1", "policy.status": "allow", "policy.rule": "allowlist", "hook.name": "", "hook.status": ""},
        {"ts": 2.0, "agent_id": "a1", "tenant_id": "acme", "policy.id": "p1", "policy.status": "block", "policy.rule": "rate_limit", "hook.name": "", "hook.status": ""},
        {"ts": 3.0, "agent_id": "a2", "tenant_id": "siemens", "policy.id": "p2", "policy.status": "allow", "policy.rule": "allowlist", "hook.name": "", "hook.status": ""},
    ]
    path = make_audit_file(entries)
    c = Collector(agentplane_audit=path, agenthooks_audit="/nonexistent")
    agents = c.collect_agents()
    assert len(agents) == 2
    a1 = next(a for a in agents if a.agent_id == "a1")
    assert a1.block_count == 1
    assert a1.eval_count == 2
    pathlib.Path(path).unlink()


def test_collector_reads_hooks_audit():
    entries = [
        {"hook.name": "before_tool_call", "hook.status": "ok", "hook.duration_ms": 10.0},
        {"hook.name": "before_tool_call", "hook.status": "error", "hook.duration_ms": 5.0},
        {"hook.name": "after_llm_response", "hook.status": "ok", "hook.duration_ms": 3.0},
    ]
    path = make_audit_file(entries)
    c = Collector(agentplane_audit="/nonexistent", agenthooks_audit=path)
    hooks = c.collect_hooks()
    hp = next(h for h in hooks if h.hookpoint == "before_tool_call")
    assert hp.executions == 2
    assert hp.errors == 1
    pathlib.Path(path).unlink()


def test_snapshot_summary():
    snap = Snapshot(
        agents=[
            AgentStat("a1", status="active", eval_count=10, block_count=1),
            AgentStat("a2", status="degraded:read_only", eval_count=5, block_count=0),
            AgentStat("a3", status="unplugged", eval_count=0, block_count=0),
        ]
    )
    assert snap.agent_count == 3
    assert snap.active_count == 1
    assert snap.degraded_count == 1
    assert snap.unplugged_count == 1


def test_snapshot_block_rate():
    from agentobserve.collector import PolicyStat
    from agentobserve.snapshot import Snapshot
    snap = Snapshot(policies=[
        PolicyStat("p1", total_evals=10, blocks=2),
        PolicyStat("p2", total_evals=10, blocks=0),
    ])
    assert snap.total_evals == 20
    assert snap.total_blocks == 2
    assert abs(snap.block_rate - 0.1) < 1e-9


def test_snapshot_to_dict():
    snap = Snapshot()
    d = snap.to_dict()
    assert "summary" in d
    assert "agents" in d


def test_dashboard_print_snapshot_no_rich():
    c = Collector(agentplane_audit="/nonexistent", agenthooks_audit="/nonexistent")
    dash = ObserveDashboard(collector=c)
    dash._print_plain(Snapshot())


def test_take_snapshot():
    c = Collector(agentplane_audit="/nonexistent", agenthooks_audit="/nonexistent")
    snap = take_snapshot(c)
    assert isinstance(snap, Snapshot)
