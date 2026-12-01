"""Step probes P1-P4 (design.md 9.2): each isolates one step of the hero reasoning chain.

P1 change detection, P2 state reading, P3 topology tracing, P4 hidden faults. Probes name the
device where needed, so a probe never depends on an earlier step being right.
"""

from __future__ import annotations

from ....core.schema import Answer, SceneSpec
from ..solvers import HeroSolution
from . import QuestionSpec

PROBES = ("P1", "P2", "P3", "P4")
STATES = ("OK", "WARNING", "FAILED", "OFF")


def probe_questions(scene: SceneSpec, sol: HeroSolution) -> list[QuestionSpec]:
    device = sol.failed[0]
    pdu = scene.pdu(device)
    served = sorted(s.id for r in scene.racks if r.id in pdu.racks for s in r.servers)
    unplugged = sorted({s.id for r in scene.racks for s in r.servers for p in s.psus if not p.plugged})
    t1_state = scene.timeline.t1.device_state[device]
    intro = (
        "This image shows a data center shift handover: the status panel at 08:00 (left) and at "
        "16:00 (right), the power topology, and the rear view of every rack. "
    )
    ids = "A server's ID is its rack followed by its label, for example R99-S01. "
    return [
        QuestionSpec(
            template="probe_P1",
            text=intro + "Which power device (UPS or PDU) changed state between 08:00 and 16:00? "
            'Answer only with JSON in exactly this format: {"device": "PDU-X9"}',
            example={"device": "PDU-X9"},
            answer=Answer(type="label", value=device),
            depends_on=[f"status:{device}@t0", f"status:{device}@t1", f"tilelabel:{device}@t1"],
            trace=[f"{device} is the only power device whose state differs between 08:00 and 16:00"],
            params={"probe": "P1"},
        ),
        QuestionSpec(
            template="probe_P2",
            text=intro + f"What is the state of {device} at 16:00? The state is one of OK, WARNING, "
            'FAILED or OFF. Answer only with JSON in exactly this format: {"state": "OFF"}',
            example={"state": "OFF"},
            answer=Answer(type="label", value=t1_state),
            depends_on=[f"status:{device}@t1", f"tilelabel:{device}@t1"],
            trace=[f"{device} is {t1_state} at 16:00"],
            params={"probe": "P2", "device": device, "options": list(STATES)},
        ),
        QuestionSpec(
            template="probe_P3",
            text=intro + ids + f"Which servers are in the racks served by {device}? "
            'Answer only with JSON in exactly this format: {"servers": ["R99-S01"]}',
            example={"servers": ["R99-S01"]},
            answer=Answer(type="set", value=served),
            depends_on=[f"topo:node:{device}"] + [f"topo:edge:{device}->{r}" for r in pdu.racks],
            trace=[f"{device} serves racks {', '.join(pdu.racks)}", f"Servers there: {', '.join(served)}"],
            params={"probe": "P3", "device": device},
        ),
        QuestionSpec(
            template="probe_P4",
            text=intro + ids + "Which servers in the hall have a power cable that is not plugged in? "
            'Answer only with JSON in exactly this format: {"servers": ["R99-S01"]}',
            example={"servers": ["R99-S01"]},
            answer=Answer(type="set", value=unplugged),
            depends_on=sorted(
                f"cable:{s.id}:{p.id}" for r in scene.racks for s in r.servers for p in s.psus if not p.plugged
            ),
            trace=[f"Unplugged power cables: {', '.join(unplugged) if unplugged else 'none'}"],
            params={"probe": "P4"},
        ),
    ]
