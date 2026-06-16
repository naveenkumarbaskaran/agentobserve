from __future__ import annotations

import time
from typing import Any

from agentobserve.collector import Collector
from agentobserve.snapshot import Snapshot, take_snapshot


class ObserveDashboard:
    """Unified observability dashboard for the agent stack.

    Supports terminal (Rich) and web (FastAPI SSE) output.
    Falls back gracefully when optional deps are absent.

    Usage::

        dash = ObserveDashboard()
        dash.print_snapshot()          # one-shot terminal print

        dash = ObserveDashboard(engine=engine, hook_registry=registry)
        dash.print_snapshot()          # with live agentplane + agenthooks data
    """

    def __init__(
        self,
        collector: Collector | None = None,
        engine: Any | None = None,
        hook_registry: Any | None = None,
        refresh_s: float = 5.0,
    ) -> None:
        self._collector = collector or Collector(engine=engine, hook_registry=hook_registry)
        self._refresh_s = refresh_s

    def snapshot(self) -> Snapshot:
        return take_snapshot(self._collector)

    def print_snapshot(self) -> None:
        snap = self.snapshot()
        try:
            self._print_rich(snap)
        except ImportError:
            self._print_plain(snap)

    def _print_rich(self, snap: Snapshot) -> None:
        from rich import box
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table

        console = Console()
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snap.captured_at))

        console.print(f"\n[bold cyan]agentobserve[/] — [dim]{ts}[/]\n")

        # Summary panel
        summary = (
            f"Agents: [green]{snap.active_count} active[/] · "
            f"[yellow]{snap.degraded_count} degraded[/] · "
            f"[red]{snap.unplugged_count} unplugged[/]  |  "
            f"Evals: {snap.total_evals}  Block rate: [{'red' if snap.block_rate > 0.1 else 'green'}]{snap.block_rate:.1%}[/]  "
            f"Hook execs: {snap.total_hook_executions}"
        )
        console.print(Panel(summary, title="Stack Health", border_style="cyan"))

        # Agents table
        if snap.agents:
            t = Table(title="Agents", box=box.SIMPLE, show_header=True)
            t.add_column("Agent", style="cyan")
            t.add_column("Tenant")
            t.add_column("Status")
            t.add_column("Evals", justify="right")
            t.add_column("Blocks", justify="right")
            for a in snap.agents[:20]:
                status_color = "green" if a.status == "active" else "red" if a.status == "unplugged" else "yellow"
                t.add_row(a.agent_id, a.tenant_id or "-", f"[{status_color}]{a.status}[/]", str(a.eval_count), str(a.block_count))
            console.print(t)

        # Policies table
        if snap.policies:
            t = Table(title="Policies", box=box.SIMPLE)
            t.add_column("Policy", style="cyan")
            t.add_column("Evals", justify="right")
            t.add_column("Blocks", justify="right")
            t.add_column("Degrades", justify="right")
            t.add_column("Top Blocked Rule")
            for p in sorted(snap.policies, key=lambda x: -x.total_evals)[:10]:
                t.add_row(p.policy_id, str(p.total_evals), str(p.blocks), str(p.degrades), p.top_blocked_rule or "-")
            console.print(t)

        # Hooks table
        if snap.hooks:
            t = Table(title="Hookpoints", box=box.SIMPLE)
            t.add_column("Hookpoint", style="cyan")
            t.add_column("Execs", justify="right")
            t.add_column("Errors", justify="right")
            t.add_column("Timeouts", justify="right")
            t.add_column("Avg ms", justify="right")
            for h in sorted(snap.hooks, key=lambda x: -x.executions)[:10]:
                t.add_row(h.hookpoint, str(h.executions), str(h.errors), str(h.timeouts), f"{h.avg_duration_ms:.1f}")
            console.print(t)

    def _print_plain(self, snap: Snapshot) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snap.captured_at))
        print(f"\nagentobserve — {ts}")
        print(f"Agents: {snap.agent_count} total, {snap.active_count} active, {snap.degraded_count} degraded, {snap.unplugged_count} unplugged")
        print(f"Policy evals: {snap.total_evals}, blocks: {snap.total_blocks}, block_rate: {snap.block_rate:.1%}")
        print(f"Hook executions: {snap.total_hook_executions}")
        if snap.agents:
            print("\nAgents:")
            for a in snap.agents[:10]:
                print(f"  {a.agent_id} [{a.status}] evals={a.eval_count} blocks={a.block_count}")

    def run(self, max_iterations: int | None = None) -> None:
        """Blocking live terminal dashboard. Ctrl+C to exit."""
        import asyncio
        asyncio.run(self.run_async(max_iterations=max_iterations))

    async def run_async(self, max_iterations: int | None = None) -> None:
        import asyncio
        i = 0
        while max_iterations is None or i < max_iterations:
            self.print_snapshot()
            await asyncio.sleep(self._refresh_s)
            i += 1
