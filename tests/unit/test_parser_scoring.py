from mdrs.core.dials import level_dials
from mdrs.core.schema import Answer, ModelReply, ReplyStatus, Task, TrapFlags
from mdrs.evaluation.parser import parse_reply
from mdrs.evaluation.scoring import hero_labels, score_reply
from mdrs.families.datahall.questions.hero import EXAMPLE, hero_question
from mdrs.families.datahall.sampler import sample_scene
from mdrs.families.datahall.solvers.s1_graph import solve_s1
from mdrs.families.datahall.solvers.s2_feeds import answer_if_failed

EX = {"offline": ["R99-S01"], "at_risk": ["R98-S02"]}


def test_parser_accepts_prose_and_fences():
    reply = 'I compared both panels.\n```json\n{"offline": ["r03-s12"], "at_risk": []}\n```'
    p = parse_reply(reply, EX)
    assert p.status == "ok" and p.value == {"offline": ["R03-S12"], "at_risk": []}


def test_parser_takes_last_object():
    reply = 'Draft {"offline": [], "at_risk": ["R01-S01"]} final {"offline": ["R02-S03"], "at_risk": []}'
    assert parse_reply(reply, EX).value == {"offline": ["R02-S03"], "at_risk": []}


def test_parser_lenient_trailing_comma_is_recorded():
    p = parse_reply('{"offline": ["R01-S01",], "at_risk": [],}', EX)
    assert p.status == "lenient" and p.value == {"offline": ["R01-S01"], "at_risk": []}


def test_parser_rejects_wrong_keys_and_non_json():
    assert parse_reply('{"offline": [], "risky": []}', EX).status == "format_error"
    assert parse_reply("The answer is R01-S01.", EX).status == "format_error"
    assert parse_reply('{"offline": "R01-S01", "at_risk": []}', EX).status == "format_error"


def test_parser_normalizes_dashes_and_duplicates():
    p = parse_reply('{"offline": ["R01–S01", "R01-S01"], "at_risk": []}', EX)
    assert p.value == {"offline": ["R01-S01"], "at_risk": []}


def _hero_task(cfgs, seed=5):
    scene, _ = sample_scene(seed, "L2", level_dials("L2", cfgs.datahall), cfgs.datahall, cfgs.generator_version)
    sol = solve_s1(scene)
    q = hero_question(scene, sol, TrapFlags(A=0, B=0, C=0))
    task = Task(
        id="t", template=q.template, generator_version="x", base_seed=seed, scene_id=scene.scene_id,
        scene_hash="h", level="L2", dials=scene.dials, variant=TrapFlags(A=0, B=0, C=0), cell="A0B0C0",
        presentation="composite", images=[], image_hashes=[], pixel_hashes=[], layouts=[], question=q.text,
        answer_format_example=EXAMPLE, answer=q.answer, depends_on=[], trace=[],
    )
    return scene, sol, task


def _reply(text: str, status: ReplyStatus = "ok") -> ModelReply:
    return ModelReply(model="m", provider="mock", condition="image", task_id="t", raw=text, status=status, cache_key="k")


def test_hero_exact_match_scoring(cfgs):
    import json

    scene, sol, task = _hero_task(cfgs)
    good = score_reply(task, _reply(json.dumps(sol.answer())), scene)
    assert good.correct is True and not good.error_labels
    bad = score_reply(task, _reply(json.dumps({"offline": [], "at_risk": []})), scene)
    assert bad.correct is False and bad.primary_error is not None


def test_excluded_replies_are_never_wrong(cfgs):
    scene, _, task = _hero_task(cfgs)
    cases: list[tuple[ReplyStatus, str]] = [("truncated", "truncated"), ("api_error", "api_failure"), ("refusal", "refusal")]
    for status, label in cases:
        s = score_reply(task, _reply("", status), scene)
        assert s.correct is None and s.excluded == label


def test_hidden_fault_miss_label(cfgs):
    # seed 3: one offline fault and one pre-existing single-feed decoy (seed % 3 == 0 -> offline 0)
    for seed in range(3, 30, 3):
        scene, sol, _ = _hero_task(cfgs, seed)
        truth = sol.answer()
        pre = set(answer_if_failed(scene, None).at_risk) & set(truth["at_risk"])
        if pre:
            labels = hero_labels(scene, truth, {"offline": truth["offline"], "at_risk": sorted(set(truth["at_risk"]) - pre)})
            assert "hidden_fault_miss" in labels
            return
    raise AssertionError("no scene with a pre-existing single-feed server found")


def test_error_labels(cfgs):
    scene, sol, _ = _hero_task(cfgs)
    truth = sol.answer()
    none = answer_if_failed(scene, None)
    assert "missed_change" in hero_labels(scene, truth, {"offline": list(none.offline), "at_risk": list(none.at_risk)})
    other = next(p.id for p in scene.power.pdus if p.id not in sol.failed)
    alt = answer_if_failed(scene, other)
    assert "wrong_device" in hero_labels(scene, truth, {"offline": list(alt.offline), "at_risk": list(alt.at_risk)})
    pre = set(none.at_risk) & set(truth["at_risk"])
    if pre:
        labels = hero_labels(scene, truth, {"offline": truth["offline"], "at_risk": sorted(set(truth["at_risk"]) - pre)})
        assert "hidden_fault_miss" in labels
    if truth["offline"]:
        moved = truth["offline"][0]
        swapped = {"offline": truth["offline"][1:], "at_risk": sorted(truth["at_risk"] + [moved])}
        assert "redundancy_error" in hero_labels(scene, truth, swapped)


def test_typed_scoring_for_numbers_points_sets():
    from mdrs.evaluation.scoring import _correct

    t = Task.model_construct(answer_format_example={"factor": 1.0})
    ok, _ = _correct(Answer(type="number", value=1.5, tolerance=0.05), {"factor": 1.53}, t)
    assert ok
    bad, _ = _correct(Answer(type="number", value=1.5, tolerance=0.05), {"factor": 1.6}, t)
    assert not bad
    tp = Task.model_construct(answer_format_example={"x": 0, "y": 0})
    inside, _ = _correct(Answer(type="point", value={"x": 5, "y": 5}, box=(0, 0, 10, 10)), {"x": 9.0, "y": 1.0}, tp)
    assert inside
