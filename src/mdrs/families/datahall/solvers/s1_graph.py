"""Solver S1: graph search (architecture.md 10).

Builds a directed graph UPS -> PDU -> PSU -> server from the scene JSON, removes devices that are
not OK at t1 and edges whose cable is unplugged, then runs a breadth-first search from every live
UPS. A server's live feeds are its PSUs reached by the search: 0 means offline, exactly 1 at risk.
"""

from __future__ import annotations

from collections import deque

from ....core.schema import DeviceState, SceneSpec
from . import HeroSolution


def solve_s1(scene: SceneSpec, states: dict[str, DeviceState] | None = None) -> HeroSolution:
    """Reference hero answer; `states` overrides the t1 device states (used for what-if answers)."""
    t0 = scene.timeline.t0.device_state
    t1 = states if states is not None else scene.timeline.t1.device_state

    edges: dict[str, list[str]] = {}

    def add(a: str, b: str) -> None:
        edges.setdefault(a, []).append(b)

    for pdu in scene.power.pdus:
        add(pdu.ups, pdu.id)
    for rack in scene.racks:
        for server in rack.servers:
            for psu in server.psus:
                node = f"psu:{server.id}:{psu.id}"
                if psu.plugged:
                    add(psu.pdu, node)
                add(node, f"server:{server.id}")

    def alive(node: str) -> bool:
        return t1.get(node, "OK") == "OK"

    reached: set[str] = set()
    queue = deque(u.id for u in scene.power.ups if alive(u.id))
    reached.update(queue)
    while queue:
        node = queue.popleft()
        for nxt in edges.get(node, []):
            if nxt in reached or not alive(nxt):
                continue
            reached.add(nxt)
            if not nxt.startswith("server:"):
                queue.append(nxt)

    offline, at_risk = [], []
    for rack in scene.racks:
        for server in rack.servers:
            live = sum(f"psu:{server.id}:{p.id}" in reached for p in server.psus)
            if live == 0:
                offline.append(server.id)
            elif live == 1:
                at_risk.append(server.id)

    failed = sorted(d for d, s in t1.items() if s == "FAILED" and (d.startswith("PDU-") or d.startswith("UPS-")))
    affected = sorted(
        server.id
        for rack in scene.racks
        for server in rack.servers
        if any(p.pdu in failed for p in server.psus)
    )
    trace = _trace(scene, t0, t1, failed, affected, sorted(offline), sorted(at_risk))
    return HeroSolution(
        offline=tuple(sorted(offline)),
        at_risk=tuple(sorted(at_risk)),
        failed=tuple(failed),
        affected=tuple(affected),
        trace=tuple(trace),
    )


def _trace(
    scene: SceneSpec,
    t0: dict[str, DeviceState],
    t1: dict[str, DeviceState],
    failed: list[str],
    affected: list[str],
    offline: list[str],
    at_risk: list[str],
) -> list[str]:
    steps: list[str] = []
    for device in failed:
        steps.append(f"{device} changed from {t0.get(device, 'OK')} at 08:00 to {t1[device]} at 16:00")
        pdu = next((p for p in scene.power.pdus if p.id == device), None)
        if pdu is not None:
            steps.append(f"{device} (feed {pdu.feed}) serves racks {', '.join(pdu.racks)}")
    if affected:
        steps.append(f"Servers fed by the failed device: {', '.join(affected)}")
    unplugged = sorted(
        f"{s.id} {p.id} (feed {p.feed})"
        for rack in scene.racks
        for s in rack.servers
        for p in s.psus
        if not p.plugged
    )
    if unplugged:
        steps.append(f"Cables already unplugged before the shift: {', '.join(unplugged)}")
    steps.append(f"Offline (no live feed): {', '.join(offline) if offline else 'none'}")
    steps.append(f"At risk (exactly one live feed): {', '.join(at_risk) if at_risk else 'none'}")
    return steps
