"""Solver S2: per-server boolean feed matrix (architecture.md 10).

Independent of S1: no graph and no search. For every server and each of its two PSUs it evaluates
``plugged AND pdu_ok AND ups_ok`` directly from the device states, as a numpy boolean matrix of shape
(servers, 2), and classifies servers by the row sums.
"""

from __future__ import annotations

import numpy as np

from ....core.schema import DeviceState, SceneSpec
from . import HeroSolution


def feed_matrix(scene: SceneSpec, states: dict[str, DeviceState] | None = None) -> tuple[list[str], np.ndarray]:
    """Server ids (sorted) and a boolean matrix: [i, j] is True when PSU j+1 of server i is live."""
    t1 = states if states is not None else scene.timeline.t1.device_state
    ups_of = {p.id: p.ups for p in scene.power.pdus}
    servers = sorted((s for r in scene.racks for s in r.servers), key=lambda s: s.id)
    live = np.zeros((len(servers), 2), dtype=bool)
    for i, server in enumerate(servers):
        by_id = {p.id: p for p in server.psus}
        for j, psu_id in enumerate(("PSU1", "PSU2")):
            psu = by_id[psu_id]
            pdu_ok = t1.get(psu.pdu, "OK") == "OK"
            ups_ok = t1.get(ups_of[psu.pdu], "OK") == "OK"
            live[i, j] = bool(psu.plugged) and pdu_ok and ups_ok
    return [s.id for s in servers], live


def solve_s2(scene: SceneSpec, states: dict[str, DeviceState] | None = None) -> HeroSolution:
    ids, live = feed_matrix(scene, states)
    counts = live.sum(axis=1)
    offline = tuple(i for i, c in zip(ids, counts, strict=True) if c == 0)
    at_risk = tuple(i for i, c in zip(ids, counts, strict=True) if c == 1)
    return HeroSolution(offline=offline, at_risk=at_risk)


def answer_if_failed(scene: SceneSpec, device: str | None) -> HeroSolution:
    """The hero answer had `device` (or nothing, if None) been the device that failed.

    Used by the error taxonomy (`wrong_device`, `missed_change`); never to set a reference answer.
    """
    states: dict[str, DeviceState] = {d: "OK" for d in scene.timeline.t0.device_state}
    if device is not None:
        states[device] = "FAILED"
    return solve_s2(scene, states)
