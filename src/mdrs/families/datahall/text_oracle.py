"""Text-only oracle (design.md 10): the scene as structured text, holding exactly the information
visible in the image and nothing more. It never states which servers are offline or at risk."""

from __future__ import annotations

from ...core.schema import SceneSpec


def scene_text(scene: SceneSpec, include_log: bool = True) -> str:
    t0, t1 = scene.timeline.t0, scene.timeline.t1
    order = [u.id for u in scene.power.ups] + sorted(p.id for p in scene.power.pdus) + [s.id for s in scene.switches]
    lines = [f"Site: {scene.site.name}, {scene.site.hall}"]
    lines.append("Status at 08:00: " + "; ".join(f"{d} {t0.device_state[d]}" for d in order))
    lines.append("Status at 16:00: " + "; ".join(f"{d} {t1.device_state[d]}" for d in order))
    ups_line = "; ".join(
        f"{u.id} feeds {', '.join(p.id for p in scene.power.pdus if p.ups == u.id)}" for u in scene.power.ups
    )
    pdu_line = "; ".join(f"{p.id} serves racks {', '.join(p.racks)}" for p in sorted(scene.power.pdus, key=lambda p: p.id))
    lines.append(f"Power topology: {ups_line}; {pdu_line}")
    for rack in scene.racks:
        parts = []
        for server in sorted(rack.servers, key=lambda s: -s.u):
            psus = []
            for psu in server.psus:
                state = "plugged" if psu.plugged else "unplugged"
                psus.append(f"{psu.id} cable to the feed {psu.feed} strip: {state}")
            parts.append(f"server {server.id}: " + "; ".join(psus))
        lines.append(f"Rack {rack.id}: " + " | ".join(parts))
    lines.append(
        "Readings at 08:00: " + "; ".join(f"{k} {v:.1f}" for k, v in sorted(t0.readings.items()))
    )
    lines.append(
        "Readings at 16:00: " + "; ".join(f"{k} {v:.1f}" for k, v in sorted(t1.readings.items()))
    )
    if include_log:
        lines.append("Alarm log: " + "; ".join(f"{e.time} {e.device} {e.message}" for e in scene.timeline.log))
    return "\n".join(lines)
