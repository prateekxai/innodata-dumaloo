"""Scene sampling (design.md 3, architecture.md 5 steps 1-4).

A base scene is built from a base seed and the dials of a level: two UPS systems, contiguous PDU
service groups per feed, racks of 2U servers with two PSUs each, outlet wiring, one failing PDU,
hidden faults and the t0 -> t1 timeline. Degenerate scenes are rejected with a reason and resampled
from a child seed (`attempt` + 1), so every base seed still yields exactly one scene.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import cache
from typing import Any

from ...core.schema import (
    PDU,
    PSU,
    UPS,
    Dials,
    Power,
    Rack,
    SceneSpec,
    Server,
    Site,
    Switch,
)
from ...core.seeds import rng, scene_seed
from .names import HALLS, SITE_NAMES
from .solvers.s1_graph import solve_s1
from .timeline import build_timeline


class SceneRejected(RuntimeError):
    """No feasible scene within max_attempts (should not happen with the shipped configs)."""


@dataclass(frozen=True)
class Rejection:
    attempt: int
    reason: str


def scene_id_for(base_seed: int) -> str:
    return f"dh-s{base_seed:04d}"


def offline_target(base_seed: int, hidden_faults: int, max_offline: int) -> int:
    """Number of offline servers for this base seed, from a fixed pattern over the feasible counts.

    The pattern keeps offline-set sizes balanced on the pre-registered seed windows (0-9, 100-124):
    with up to 2 offline servers the period-5 pattern 1,2,0,1,2 gives 20% empty sets and 40% for
    each other size (rules.md 6.4: empty <= 30%, no size > 40%); with up to 3 the period-4 pattern
    1,2,3,0 gives 25% each (decision D-018). It never looks at any model result.
    """
    top = min(hidden_faults, max_offline)
    patterns = {0: [0], 1: [1, 1, 0], 2: [1, 2, 0, 1, 2], 3: [1, 2, 3, 0]}
    pattern = patterns.get(top, list(range(1, top + 1)) + [0])
    return pattern[base_seed % len(pattern)]


@cache
def _partitionable(n: int, lo: int, hi: int) -> bool:
    if n == 0:
        return True
    return any(_partitionable(n - s, lo, hi) for s in range(lo, min(hi, n) + 1))


def partition(n: int, lo: int, hi: int, r: random.Random, min_parts: int = 2) -> list[int]:
    """A random composition of n into contiguous group sizes in [lo, hi] with >= min_parts parts."""
    hi = max(lo, min(hi, n - lo * (min_parts - 1)))
    for _ in range(200):
        sizes: list[int] = []
        left = n
        while left:
            options = [s for s in range(lo, min(hi, left) + 1) if _partitionable(left - s, lo, hi)]
            if not options:
                break
            size = r.choice(options)
            sizes.append(size)
            left -= size
        if left == 0 and len(sizes) >= min_parts:
            return sizes
    raise SceneRejected(f"cannot split {n} racks into groups of {lo}..{hi}")


def _groups(rack_ids: list[str], sizes: list[int]) -> list[list[str]]:
    out, i = [], 0
    for size in sizes:
        out.append(rack_ids[i : i + size])
        i += size
    return out


def build_scene(
    base_seed: int, attempt: int, level: str, dials: Dials, cfg: dict[str, Any], generator_version: str
) -> SceneSpec:
    """One candidate scene (not yet checked for degeneracy)."""
    s_cfg = cfg["sampler"]
    seed = scene_seed(base_seed, attempt)
    r = rng(seed)

    site = Site(name=f"{r.choice(SITE_NAMES)} DC {r.randint(1, 4)}", hall=r.choice(HALLS))
    numbers = sorted(r.sample(range(1, 25), dials.racks))
    rack_ids = [f"R{n:02d}" for n in numbers]

    spr = dials.servers_per_rack
    outlets = int(s_cfg["pdu_outlets"])
    g_lo = int(s_cfg["pdu_group_min"])
    g_hi = max(g_lo, min(int(s_cfg["pdu_group_max"]), outlets // spr))
    sizes_a = partition(len(rack_ids), g_lo, g_hi, r)
    sizes_b = partition(len(rack_ids), g_lo, g_hi, r)
    for _ in range(20):  # the two feeds should not share every group boundary
        if sizes_b != sizes_a or len(rack_ids) <= 2 * g_lo:
            break
        sizes_b = partition(len(rack_ids), g_lo, g_hi, r)
    groups = {"A": _groups(rack_ids, sizes_a), "B": _groups(rack_ids, sizes_b)}

    pdu_of: dict[tuple[str, str], str] = {}
    pdu_racks: dict[str, list[str]] = {}
    for feed in ("A", "B"):
        for k, members in enumerate(groups[feed], start=1):
            pid = f"PDU-{feed}{k}"
            pdu_racks[pid] = members
            for rack_id in members:
                pdu_of[(rack_id, feed)] = pid

    # Servers: 2U each, at distinct slots, between min_fill * spr and spr per rack.
    height_u = int(s_cfg["rack_height_u"])
    srv_u = int(s_cfg["server_height_u"])
    slots = list(range(1, height_u - srv_u + 2, srv_u))
    n_min = max(1, math.ceil(float(s_cfg["min_fill"]) * spr))
    rack_servers: dict[str, list[int]] = {}
    for rack_id in rack_ids:
        n = r.randint(n_min, spr)
        rack_servers[rack_id] = sorted(r.sample(slots, n))

    # Outlets: sequential per PDU, its racks in order, servers top (high U) to bottom.
    next_outlet: dict[str, int] = {pid: 1 for pid in pdu_racks}
    outlet_of: dict[tuple[str, str], int] = {}
    for pid in sorted(pdu_racks):
        for rack_id in pdu_racks[pid]:
            for u in sorted(rack_servers[rack_id], reverse=True):
                outlet_of[(f"{rack_id}-S{u:02d}", pid)] = next_outlet[pid]
                next_outlet[pid] += 1

    all_pdus = sorted(pdu_racks)
    failing = r.choice(all_pdus)
    failing_feed = failing[4]
    failing_racks = set(pdu_racks[failing])

    # Hidden faults (design.md 3.1 step 6): which PSU of which server is unplugged.
    unplugged: dict[str, str] = {}  # server id -> PSU id
    k_off = offline_target(base_seed, dials.hidden_faults, int(s_cfg["max_offline"]))
    inside = [f"{rk}-S{u:02d}" for rk in rack_ids if rk in failing_racks for u in rack_servers[rk]]
    outside = [f"{rk}-S{u:02d}" for rk in rack_ids if rk not in failing_racks for u in rack_servers[rk]]
    other_psu = "PSU2" if failing_feed == "A" else "PSU1"
    same_psu = "PSU1" if failing_feed == "A" else "PSU2"
    for server in r.sample(inside, min(k_off, len(inside))):
        unplugged[server] = other_psu  # loses its only other feed: offline at 16:00
    for _ in range(dials.hidden_faults - k_off):
        if r.random() < float(s_cfg["decoy_share_of_remaining"]):
            pool = [s for s in outside if s not in unplugged]
            if pool:
                unplugged[r.choice(pool)] = r.choice(["PSU1", "PSU2"])  # pre-existing single feed
                continue
        pool = [s for s in inside if s not in unplugged]
        if pool:
            unplugged[r.choice(pool)] = same_psu  # already on one feed; the failure changes nothing

    racks: list[Rack] = []
    for rack_id in rack_ids:
        pa, pb = pdu_of[(rack_id, "A")], pdu_of[(rack_id, "B")]
        servers = []
        for u in rack_servers[rack_id]:
            sid = f"{rack_id}-S{u:02d}"
            psus = [
                PSU(id="PSU1", feed="A", pdu=pa, outlet=outlet_of[(sid, pa)], plugged=unplugged.get(sid) != "PSU1"),
                PSU(id="PSU2", feed="B", pdu=pb, outlet=outlet_of[(sid, pb)], plugged=unplugged.get(sid) != "PSU2"),
            ]
            servers.append(Server(id=sid, label=f"S{u:02d}", u=u, height_u=srv_u, psus=psus))
        racks.append(Rack(id=rack_id, height_u=height_u, pdu_a=pa, pdu_b=pb, servers=servers))

    n_switches = r.randint(*s_cfg["switches"])
    switches = [Switch(id=f"SW-{i}") for i in range(1, n_switches + 1)]
    pdus = [
        PDU(id=pid, feed=pid[4], ups=f"UPS-{pid[4]}", outlets=outlets, racks=pdu_racks[pid])  # type: ignore[arg-type]
        for pid in all_pdus
    ]
    power = Power(ups=[UPS(id="UPS-A", feed="A"), UPS(id="UPS-B", feed="B")], pdus=pdus)
    timeline, facility = build_timeline(r, failing, rack_ids, switches, power, dials, s_cfg)

    return SceneSpec(
        generator_version=generator_version,
        scene_id=scene_id_for(base_seed),
        base_seed=base_seed,
        scene_seed=seed,
        attempt=attempt,
        level=level,
        dials=dials,
        site=site,
        power=power,
        racks=racks,
        switches=switches,
        facility=facility,
        timeline=timeline,
    )


def degenerate_reason(scene: SceneSpec, cfg: dict[str, Any], base_seed: int) -> str | None:
    """Why a scene must be rejected (design.md 3.2, rules.md 6.6), or None if it is usable."""
    s_cfg = cfg["sampler"]
    sol = solve_s1(scene)
    total = len(scene.server_ids())
    if not sol.affected:
        return "no server is fed by the failed PDU"
    if len(sol.affected) >= total:
        return "every server is fed by the failed PDU"
    if len(sol.offline) > int(s_cfg["max_offline"]):
        return f"offline set has {len(sol.offline)} servers (max {s_cfg['max_offline']})"
    if len(sol.at_risk) < int(s_cfg["min_at_risk"]):
        return f"at-risk set has {len(sol.at_risk)} servers (min {s_cfg['min_at_risk']})"
    want = offline_target(base_seed, scene.dials.hidden_faults, int(s_cfg["max_offline"]))
    if len(sol.offline) != want:
        return f"offline set has {len(sol.offline)} servers, target {want}"
    return None


def sample_scene(
    base_seed: int, level: str, dials: Dials, cfg: dict[str, Any], generator_version: str
) -> tuple[SceneSpec, list[Rejection]]:
    """The first non-degenerate scene for a base seed, and the rejected attempts before it."""
    rejections: list[Rejection] = []
    for attempt in range(int(cfg["sampler"]["max_attempts"])):
        try:
            scene = build_scene(base_seed, attempt, level, dials, cfg, generator_version)
        except SceneRejected as err:
            rejections.append(Rejection(attempt, str(err)))
            continue
        reason = degenerate_reason(scene, cfg, base_seed)
        if reason is None:
            return scene, rejections
        rejections.append(Rejection(attempt, reason))
    raise SceneRejected(f"base seed {base_seed}: no feasible scene in {len(rejections)} attempts")
