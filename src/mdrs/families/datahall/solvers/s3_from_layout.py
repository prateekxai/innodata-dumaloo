"""Solver S3: the answer read back from the rendered drawing only (architecture.md 10).

Inputs are the browser's layout record and the PNG pixels; the scene JSON is never read. Element
ids are used only to tell element types apart (their prefix: "topo:edge:", "cable:"); every name
comes from visible label text and every state from pixel colors:

1. Device states: each status tile's device name is the label text inside it; its state is the
   palette color nearest to the pixels of its LED (trap A on) or state icon (trap A off).
2. Topology: each edge joins the two nodes its end points fall in; node names are their label text.
   A PDU's feed is the feed of the UPS it hangs from.
3. Racks: a rack's name is the title text above its frame; a strip's feed is the letter above it;
   a server's id is the rack name plus the label text inside the server box.
4. Cables: each socket is joined to the strip on its side by the cable that starts on that strip at
   the socket's height. The socket is plugged when its center pixel is the cable color, and empty
   when it is white.
Then the per-server feed logic of S2 is applied to what was read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from PIL import Image

from ....core.geometry import center, inside
from ....core.schema import LayoutElement, LayoutRecord
from . import HeroSolution

STATE_COLORS = {"OK": "#2E9E5B", "WARNING": "#D99A1E", "FAILED": "#D63B3B", "OFF": "#8A8F98"}
DEVICE_RE = re.compile(r"^(UPS-[AB]|PDU-[AB]\d+|SW-\d+)$")
SERVER_RE = re.compile(r"^S\d{2}$")
RACK_RE = re.compile(r"^R\d{2}$")


class S3Error(RuntimeError):
    """The drawing could not be read back (a rendering defect; the task must be rejected)."""


def _rgb(hex_color: str) -> np.ndarray:
    h = hex_color.lstrip("#")
    return np.array([int(h[i : i + 2], 16) for i in (0, 2, 4)], dtype=float)


def nearest_state(pixel: np.ndarray, max_dist: float = 60.0) -> str | None:
    best, dist = None, max_dist
    for state, color in STATE_COLORS.items():
        d = float(np.linalg.norm(pixel - _rgb(color)))
        if d < dist:
            best, dist = state, d
    return best


def _pixel(img: np.ndarray, x: float, y: float) -> np.ndarray:
    xi = min(max(int(x), 0), img.shape[1] - 1)
    yi = min(max(int(y), 0), img.shape[0] - 1)
    return img[yi, xi].astype(float)


def _patch(img: np.ndarray, x: float, y: float, r: int = 1) -> np.ndarray:
    xi, yi = int(x), int(y)
    patch = img[max(yi - r, 0) : yi + r + 1, max(xi - r, 0) : xi + r + 1].reshape(-1, 3).astype(float)
    return np.median(patch, axis=0)


@dataclass(frozen=True)
class Reading:
    states_t1: dict[str, str]
    pdu_of_rack: dict[tuple[str, str], str]  # (rack, feed) -> pdu
    ups_of_pdu: dict[str, str]
    feeds: dict[str, list[tuple[str, bool]]]  # server -> [(feed, plugged), ...]


def _texts_inside(texts: list[LayoutElement], box: tuple[float, float, float, float], tol: float = 1.0) -> list[LayoutElement]:
    return [t for t in texts if inside(center(t.bbox), box, tol)]


def read_drawing(layout: LayoutRecord, image: Image.Image) -> Reading:
    img = np.asarray(image.convert("RGB"))
    els = [e for e in layout.elements if e.visible]
    texts = [e for e in els if e.kind == "text" and e.text]

    # 1. States at 16:00: tiles under the "Status at 16:00" title.
    titles = [t for t in texts if t.text == "Status at 16:00"]
    if not titles:
        raise S3Error("no 16:00 status panel title")
    tx = titles[0].bbox[0]
    states: dict[str, str] = {}
    for tile in (e for e in els if e.kind == "tile"):
        if not (tx - 2 <= tile.bbox[0] <= tx + 770):
            continue
        names = [t.text for t in _texts_inside(texts, tile.bbox) if t.text and DEVICE_RE.match(t.text)]
        if len(names) != 1:
            raise S3Error(f"tile at {tile.bbox[:2]} has {len(names)} device labels")
        cue = [e for e in els if e.kind in ("led", "icon") and inside(center(e.bbox), tile.bbox)]
        if len(cue) != 1:
            raise S3Error(f"tile {names[0]} has {len(cue)} state cues")
        x, y, w, h = cue[0].bbox
        pixel = _patch(img, x + w / 2, y + h / 2) if cue[0].kind == "led" else _pixel(img, x + 1.8, y + h / 2)
        state = nearest_state(pixel)
        if state is None:
            raise S3Error(f"tile {names[0]}: color {pixel.tolist()} is not a state color")
        states[str(names[0])] = state

    # 2. Topology from edge geometry.
    nodes = []
    for node in (e for e in els if e.kind == "node"):
        labels = _texts_inside(texts, node.bbox)
        if len(labels) != 1:
            raise S3Error(f"topology node at {node.bbox[:2]} has {len(labels)} labels")
        nodes.append((str(labels[0].text), node.bbox))

    def node_at(p: tuple[float, float]) -> str | None:
        hits = [name for name, box in nodes if inside(p, box, tol=2.0)]
        return hits[0] if len(hits) == 1 else None

    ups_of_pdu: dict[str, str] = {}
    racks_of_pdu: dict[str, list[str]] = {}
    for edge in (e for e in els if e.data_id.startswith("topo:edge:")):
        if not edge.points or len(edge.points) < 2:
            raise S3Error("topology edge without points")
        a, b = node_at(edge.points[0]), node_at(edge.points[-1])
        if a is None or b is None:
            raise S3Error(f"topology edge end not on a node: {edge.points[0]} {edge.points[-1]}")
        ends = sorted([a, b], key=lambda n: (not n.startswith("UPS-"), not n.startswith("PDU-")))
        src, dst = ends
        if src.startswith("UPS-") and dst.startswith("PDU-"):
            ups_of_pdu[dst] = src
        elif src.startswith("PDU-") and RACK_RE.match(dst):
            racks_of_pdu.setdefault(src, []).append(dst)
        else:
            raise S3Error(f"unexpected topology edge {src} - {dst}")
    pdu_of_rack: dict[tuple[str, str], str] = {}
    for pdu, racks in racks_of_pdu.items():
        ups = ups_of_pdu.get(pdu)
        if ups is None:
            raise S3Error(f"{pdu} hangs from no UPS")
        feed = ups[-1]
        for rack in racks:
            if (rack, feed) in pdu_of_rack:
                raise S3Error(f"rack {rack} has two feed-{feed} PDUs")
            pdu_of_rack[(rack, feed)] = pdu

    # 3-4. Racks, strips, servers, sockets, cables.
    cables = [e for e in els if e.data_id.startswith("cable:") and e.points]
    feeds: dict[str, list[tuple[str, bool]]] = {}
    for frame in (e for e in els if e.kind == "rack"):
        fx, fy, fw, fh = frame.bbox
        above = (fx, fy - 22, fw, 22)
        rack_names = [t.text for t in _texts_inside(texts, above) if t.text and RACK_RE.match(t.text)]
        if len(rack_names) != 1:
            raise S3Error(f"rack frame at {frame.bbox[:2]} has {len(rack_names)} titles")
        rack = str(rack_names[0])
        strips: list[tuple[str, tuple[float, float, float, float]]] = []
        for strip in (e for e in els if e.kind == "strip" and inside(center(e.bbox), frame.bbox)):
            sx, sy, sw, _ = strip.bbox
            letter_box = (sx - 6, sy - 16, sw + 12, 16)
            letters = [t.text for t in _texts_inside(texts, letter_box) if t.text in ("A", "B")]
            if len(letters) != 1:
                raise S3Error(f"strip in {rack} has {len(letters)} feed letters")
            strips.append((str(letters[0]), strip.bbox))
        if sorted(f for f, _ in strips) != ["A", "B"]:
            raise S3Error(f"rack {rack} does not have one A and one B strip")
        for server in (e for e in els if e.kind == "server" and inside(center(e.bbox), frame.bbox)):
            labels = [t.text for t in _texts_inside(texts, server.bbox) if t.text and SERVER_RE.match(t.text)]
            if len(labels) != 1:
                raise S3Error(f"server box in {rack} has {len(labels)} labels")
            server_id = f"{rack}-{labels[0]}"
            sockets = [e for e in els if e.kind == "socket" and inside(center(e.bbox), server.bbox)]
            if len(sockets) != 2:
                raise S3Error(f"{server_id} has {len(sockets)} sockets")
            result: list[tuple[str, bool]] = []
            for sock in sockets:
                scx, scy = center(sock.bbox)
                feed, sbox = min(strips, key=lambda s: abs(center(s[1])[0] - scx))
                joined = [
                    c for c in cables
                    if c.points and inside(c.points[0], sbox, tol=2.0) and abs(c.points[0][1] - scy) <= 3.0
                ]
                if len(joined) != 1:
                    raise S3Error(f"{server_id}: {len(joined)} cables reach the socket at {scx:.0f},{scy:.0f}")
                pixel = _patch(img, scx, scy)
                is_white = bool(np.all(pixel > 235))
                end_in = inside(joined[0].points[-1], sock.bbox, tol=1.5) if joined[0].points else False
                plugged = (not is_white) and end_in
                if (not is_white) != end_in:
                    raise S3Error(f"{server_id}: socket pixels and cable end disagree")
                result.append((feed, plugged))
            if sorted(f for f, _ in result) != ["A", "B"]:
                raise S3Error(f"{server_id}: sockets do not reach one A and one B strip")
            feeds[server_id] = result
    return Reading(states_t1=states, pdu_of_rack=pdu_of_rack, ups_of_pdu=ups_of_pdu, feeds=feeds)


def solve_s3(layout: LayoutRecord, image: Image.Image) -> HeroSolution:
    reading = read_drawing(layout, image)
    offline, at_risk = [], []
    for server_id in sorted(reading.feeds):
        rack = server_id.split("-")[0]
        live = 0
        for feed, plugged in reading.feeds[server_id]:
            pdu = reading.pdu_of_rack.get((rack, feed))
            if pdu is None:
                raise S3Error(f"no feed-{feed} PDU drawn for rack {rack}")
            ups = reading.ups_of_pdu[pdu]
            ok = reading.states_t1.get(pdu) == "OK" and reading.states_t1.get(ups) == "OK"
            live += int(plugged and ok)
        if live == 0:
            offline.append(server_id)
        elif live == 1:
            at_risk.append(server_id)
    failed = sorted(d for d, s in reading.states_t1.items() if s == "FAILED")
    return HeroSolution(offline=tuple(offline), at_risk=tuple(at_risk), failed=tuple(failed))
