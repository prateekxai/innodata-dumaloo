"""The only bridge between our code and the reused vtf code (rules.md 3.3, architecture.md 6.4).

Converts our browser layout records and task records into vtf's formats so vtf's checks run on our
tasks unchanged. vtf APIs used (read from src/vtf, upstream commit eda34629):

- `vtf.core.schema.LayoutManifest(width, height, items, meta)` and
  `LayoutItem(element_id, kind in {text, mark, occluder}, bbox=BBox(x0, y0, x1, y1), text, font_px)`
- `vtf.core.family.Candidate(scene, layout, question, solution, image_key, image_hash)` with
  `Question(template, skill, text, params, depends_on)` and `Solution(answer, trace, margins)`
- `vtf.validators.grounding.GroundingGate(min_font_px, min_mark_px, overlap_tol_px, clean_text).check`
- `vtf.validators.dedup.dhash(image)` and `DedupGate(max_hamming)`
- `vtf.evidence.ocr.read_label(image, item)`, `matches(expected, got)`, `tesseract_path()`, `tesseract_version()`
- `vtf.evidence.audit.wilson(k, n)`
- `vtf.core.capture.photograph(image, layout, capture)` and `sample_capture(rng, cfg)` (photo mode)
"""

from __future__ import annotations

import random
from typing import Any

from PIL import Image

from vtf.core.capture import photograph, sample_capture
from vtf.core.family import Candidate, Question, Solution
from vtf.core.schema import Answer as VtfAnswer
from vtf.core.schema import BBox, LayoutItem, LayoutManifest
from vtf.evidence.audit import wilson
from vtf.evidence.ocr import matches, read_label, tesseract_path, tesseract_version
from vtf.validators.dedup import DedupGate, dhash
from vtf.validators.grounding import GroundingGate

from .schema import CheckResult, LayoutElement, LayoutRecord

# Our element kinds that vtf should treat as data marks (everything that is not text).
TEXT_KINDS = {"text"}

__all__ = [
    "DedupGate",
    "dhash",
    "grounding_check",
    "item_for",
    "manifest_from_layout",
    "ocr_label",
    "photo_twin",
    "tesseract_available",
    "tesseract_version",
    "wilson",
]


def item_for(el: LayoutElement) -> LayoutItem:
    x, y, w, h = el.bbox
    kind = "text" if el.kind in TEXT_KINDS else "mark"
    return LayoutItem(
        element_id=el.data_id,
        kind=kind,  # type: ignore[arg-type]
        bbox=BBox(x0=x, y0=y, x1=x + w, y1=y + h),
        text=el.text if kind == "text" else None,
        font_px=el.font_px if kind == "text" else None,
    )


def manifest_from_layout(layout: LayoutRecord, visible_only: bool = True) -> LayoutManifest:
    """vtf's layout manifest for our layout record. Hidden elements are left out: not drawn."""
    items = [item_for(e) for e in layout.elements if e.visible or not visible_only]
    return LayoutManifest(width=layout.viewport.width, height=layout.viewport.height, items=items, meta={})


def _vtf_answer(answer_names: list[str]) -> VtfAnswer:
    return VtfAnswer(value=", ".join(answer_names) if answer_names else "none", type="set")


def grounding_check(
    layout: LayoutRecord,
    depends_on: list[str],
    answer_labels: list[str],
    question_text: str,
    min_font_px: float,
    min_mark_px: float,
    overlap_tol_px: float = 1.0,
    clean_text: bool = True,
) -> CheckResult:
    """vtf's GroundingGate on our task: every element a question depends on is drawn, inside the
    image, large enough and not covered by text; with clean_text, no two texts collide anywhere.

    `answer_labels` are the visible label texts of the answer (e.g. "S12"); vtf requires each to be
    legible text in the image.
    """
    manifest = manifest_from_layout(layout)
    question = Question(template="adapter", skill="adapter", text=question_text, params={}, depends_on=list(depends_on))
    solution = Solution(answer=_vtf_answer(sorted(set(answer_labels))), trace=[])
    candidate = Candidate(scene=None, layout=manifest, question=question, solution=solution, image_key="", image_hash=0)
    gate = GroundingGate(min_font_px, min_mark_px, overlap_tol_px, clean_text)
    result = gate.check(candidate)
    return CheckResult(status=result.status if result.status in ("pass", "fail", "skip") else "fail", code=result.code, reason=result.reason)  # type: ignore[arg-type]


def tesseract_available() -> bool:
    return tesseract_path() is not None


# Characters Tesseract returns for a small monospace "S" (decision D-038); vtf's own folding
# (`evidence/ocr.py::normalize`) covers o/0, l/1, s/5 and similar, but not these.
EXTRA_CONFUSABLES = str.maketrans({"$": "S", "§": "S"})


def ocr_label(image: Image.Image, el: LayoutElement) -> tuple[str, bool]:
    """vtf's OCR read-back of one text element: (text read, matched). A miss is compared once more
    after folding EXTRA_CONFUSABLES, with vtf's own `matches`."""
    got, attempt, _ = read_label(image.convert("RGB"), item_for(el))
    if attempt > 0:
        return got, True
    return got, matches(el.text or "", got.translate(EXTRA_CONFUSABLES))


def photo_twin(image: Image.Image, layout: LayoutRecord, seed: int, cfg: dict[str, Any] | None = None) -> tuple[Image.Image, LayoutManifest, dict[str, Any]]:
    """vtf photo mode: the image re-shot as a phone photo, with the layout mapped onto it."""
    capture = sample_capture(random.Random(seed), cfg)
    photo, mapped = photograph(image.convert("RGB"), manifest_from_layout(layout), capture)
    return photo, mapped, capture
