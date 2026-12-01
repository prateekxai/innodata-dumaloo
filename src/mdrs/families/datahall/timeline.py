"""The t0 (08:00) -> t1 (16:00) shift: one PDU fails, plus distractor changes (design.md 3.1 step 7).

Distractor changes only ever touch readings (inlet temperatures, switch throughput) and at most one
network switch tile going to WARNING. They never touch a power device's status (rules.md 6.7); the
`change_visibility` check enforces this on every task.
"""

from __future__ import annotations

import random
from typing import Any

from ...core.schema import (
    DeviceState,
    Dials,
    DistractorChange,
    Event,
    FacilityReading,
    LogEntry,
    Power,
    Snapshot,
    Switch,
    Timeline,
)
from .names import INFO_MESSAGES, RACK_INFO


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def power_devices(power: Power) -> list[str]:
    return [u.id for u in power.ups] + [p.id for p in power.pdus]


def build_timeline(
    r: random.Random,
    failing: str,
    rack_ids: list[str],
    switches: list[Switch],
    power: Power,
    dials: Dials,
    s_cfg: dict[str, Any],
) -> tuple[Timeline, list[FacilityReading]]:
    devices = power_devices(power) + [s.id for s in switches]
    t0_state: dict[str, DeviceState] = {d: "OK" for d in devices}
    t1_state: dict[str, DeviceState] = dict(t0_state)
    t1_state[failing] = "FAILED"

    lo, hi = s_cfg["inlet_c"]
    g_lo, g_hi = s_cfg["switch_gbps"]
    t0_read: dict[str, float] = {}
    for rack_id in rack_ids:
        t0_read[f"{rack_id}.inlet_c"] = round(r.uniform(lo, hi), 1)
    for sw in switches:
        t0_read[f"{sw.id}.gbps"] = round(r.uniform(g_lo, g_hi), 1)
    t1_read = dict(t0_read)

    changes: list[DistractorChange] = []
    budget = dials.distractors
    if budget >= int(s_cfg["switch_warning_min_distractors"]) and switches:
        sw = r.choice(switches)
        t1_state[sw.id] = "WARNING"
        changes.append(DistractorChange(element=f"status:{sw.id}", from_value="OK", to_value="WARNING"))
        budget -= 1
    keys = sorted(t0_read)
    d_lo, d_hi = s_cfg["distractor_delta_c"]
    for key in sorted(r.sample(keys, min(budget, len(keys)))):
        if key.endswith(".inlet_c"):
            delta = r.uniform(d_lo, d_hi) * r.choice([-1, 1])
            new = round(min(31.5, max(17.0, t0_read[key] + delta)), 1)
            if abs(new - t0_read[key]) < 0.5:
                new = round(t0_read[key] + (d_lo if t0_read[key] < 30 else -d_lo), 1)
        else:
            delta = r.uniform(2.0, 12.0) * r.choice([-1, 1])
            new = round(min(40.0, max(0.5, t0_read[key] + delta)), 1)
            if abs(new - t0_read[key]) < 1.0:
                new = round(t0_read[key] + 2.0, 1)
        t1_read[key] = new
        changes.append(DistractorChange(element=f"reading:{key}", from_value=t0_read[key], to_value=new))
    changes.sort(key=lambda c: c.element)

    w_lo, w_hi = (_minutes(t) for t in s_cfg["event_window"])
    event_min = r.randrange(w_lo, w_hi + 1)
    event_time = _clock(event_min)
    events = [Event(time=event_time, device=failing, from_state="OK", to_state="FAILED")]

    n_info = r.randint(*s_cfg["info_log_entries"])
    used = {event_min}
    log: list[LogEntry] = []
    pool = list(INFO_MESSAGES)
    r.shuffle(pool)
    for i in range(n_info):
        minute = r.randrange(_minutes("08:05"), _minutes("15:55"))
        while minute in used:
            minute += 1
        used.add(minute)
        if i == 0 and r.random() < 0.5:
            rack = r.choice(rack_ids)
            message = r.choice(RACK_INFO).format(badge=r.randint(1000, 9999))
            log.append(LogEntry(time=_clock(minute), device=rack, message=message, severity="info"))
        else:
            device, message = pool[i % len(pool)]
            log.append(LogEntry(time=_clock(minute), device=device, message=message, severity="info"))
    log.append(
        LogEntry(time=event_time, device=failing, message="State changed OK → FAILED", severity="critical")
    )
    log.sort(key=lambda e: (_minutes(e.time), e.device))

    facility = [
        FacilityReading(label="Supply air", value=f"{r.uniform(16.5, 19.5):.1f} °C"),
        FacilityReading(label="Return air", value=f"{r.uniform(26.0, 31.0):.1f} °C"),
        FacilityReading(label="Humidity", value=f"{r.randint(38, 55)} %"),
        FacilityReading(label="IT load", value=f"{r.randint(180, 640)} kW"),
        FacilityReading(label="Generator", value="Standby"),
    ]
    timeline = Timeline(
        t0=Snapshot(label="08:00", device_state=t0_state, readings=t0_read),
        t1=Snapshot(label="16:00", device_state=t1_state, readings=t1_read),
        events=events,
        log=log,
        distractor_changes=changes,
    )
    return timeline, facility
