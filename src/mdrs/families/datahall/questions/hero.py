"""Hero template `hero_pdu_failure` (design.md 9.1).

The question names no device and no server; the example answer uses rack numbers that cannot occur
(racks run R01..R24), so nothing in the text leaks the answer (rules.md 6.1, 6.3).
"""

from __future__ import annotations

import json

from ....core.schema import Answer, SceneSpec, TrapFlags
from ..solvers import HeroSolution
from . import QuestionSpec

TEMPLATE = "hero_pdu_failure"
EXAMPLE = {"offline": ["R99-S01"], "at_risk": ["R98-S02", "R97-S03"]}

QUESTION = (
    "This image shows a data center shift handover: the status panel at 08:00 (left) and at 16:00 "
    "(right), the power topology, and the rear view of every rack. During the shift, one PDU failed. "
    "At 16:00, which servers have no live power feed (offline), and which servers are running on "
    "exactly one live power feed (at risk)? Include servers that were already on one feed before the "
    "shift. A server's ID is its rack followed by its label, for example R99-S01 for server S01 in "
    "rack R99. Answer only with JSON in exactly this format: " + json.dumps(EXAMPLE)
)


def hero_depends_on(scene: SceneSpec, sol: HeroSolution, traps: TrapFlags) -> list[str]:
    """Every element a careful reader needs, for the legibility, grounding and OCR checks."""
    deps: list[str] = []
    for device in sol.failed:
        for when in ("t0", "t1"):
            deps.append(f"status:{device}@{when}")
            deps.append(f"tilelabel:{device}@{when}")
            deps.append(f"led:{device}@{when}" if traps.A else f"badge:{device}@{when}")
        deps.append(f"topo:node:{device}")
        deps.append(f"topo:label:{device}")
        pdu = scene.pdu(device)
        for rack_id in pdu.racks:
            deps.append(f"topo:edge:{device}->{rack_id}")
            deps.append(f"topo:label:{rack_id}")
            deps.append(f"striplabel:{rack_id}:A")
            deps.append(f"striplabel:{rack_id}:B")
    for rack in scene.racks:
        deps.append(f"racktitle:{rack.id}")
        for server in rack.servers:
            for psu in server.psus:
                if not psu.plugged:
                    deps.append(f"cable:{server.id}:{psu.id}")
                    deps.append(f"psu:{server.id}:{psu.id}")
    for server_id in sol.offline + sol.at_risk:
        deps.append(f"label:{server_id}")
    if not traps.B:
        log = scene.timeline.log
        for n, entry in enumerate(log):
            if entry.device in sol.failed:
                deps.append(f"log:event:{n}")
                deps.append(f"log:device:{n}")
    return sorted(set(deps))


def hero_question(scene: SceneSpec, sol: HeroSolution, traps: TrapFlags) -> QuestionSpec:
    answer = Answer(type="set_pair", value=sol.answer())
    return QuestionSpec(
        template=TEMPLATE,
        text=QUESTION,
        example=EXAMPLE,
        answer=answer,
        depends_on=hero_depends_on(scene, sol, traps),
        trace=list(sol.trace),
    )
