from dataclasses import replace

import pytest

from turning.catalog import advisories, decode, encode
from turning.controller import signature
from turning.domain import Units
from turning.examples import face_groove, journal, paired_grooves, profile_groove
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.report import setup
from turning.stock import Rejected
from turning.storage import dumps, loads


def bounded(job, low, high, **settings):
    tool = replace(job.tools[0], first_cut_min=low, first_cut_max=high, **settings)
    return replace(job, tools=(tool,))


@pytest.mark.parametrize("q", [2, 3, 7])
def test_first_face_entry_uses_physical_blade_center(q):
    job = bounded(face_groove(), 14.254, 14.254, q=q)
    result = generate(job)
    assert [s.face_entry for s in result.strokes if s.face_entry] == [(1, 14.254, 14.254)]
    assert replay(result, draft(result)).difference_mm2 == 0
    assert "First removal at blade center Ø14.254 mm" in setup(result)
    assert "Verify shank curvature separately" in setup(result)
    for low, high in [(14, 14.252), (14.256, 17)]:
        with pytest.raises(Rejected, match="first cut at blade center") as caught:
            generate(bounded(job, low, high, q=q))
        d = caught.value.diagnostic
        assert d.tool == 7 and d.operation == "ring" and d.stage == "ring/rough-1"
        assert d.curve and d.stock and d.witness and d.mount


def test_profile_entry_and_each_separate_opening():
    r = generate(bounded(profile_groove("face"), 14.254, 15))
    assert r.strokes[0].face_entry == pytest.approx((1, 14.254, 14.254))
    job = paired_grooves("face")
    with pytest.raises(Rejected, match="opening 2") as caught:
        generate(bounded(job, 38, 39))
    assert "opening-2" in caught.value.diagnostic.stage
    accepted = generate(bounded(job, 12, 39))
    assert [s.face_entry for s in accepted.strokes if s.face_entry] == [
        (1, 38.254, 38.254),
        (2, 12.254, 12.254),
    ]


def test_first_material_removal_per_tool_and_no_contact_repeat():
    j = bounded(face_groove(), 14.25, 14.26)
    (t,) = j.tools
    (op,) = j.operations
    finished = replace(op, finish=replace(op.finish, tool=8))
    repeat = replace(op, id="repeat", rough=None)
    j = replace(j, tools=(t, replace(t, number=8)), operations=(finished, repeat))
    with pytest.raises(Rejected, match="T8 opening 1"):
        generate(j)
    r = generate(replace(j, tools=(t, replace(t, number=8, first_cut_min=14, first_cut_max=14))))
    assert [(s.settings.tool, s.face_entry) for s in r.strokes if s.face_entry] == [
        (7, (1, 14.254, 14.254)),
        (8, (1, 14, 14)),
    ]
    assert all(s.face_entry is None for s in r.strokes[r.stroke_ranges[-1][0] :])


def test_optional_tool_limits_in_job_and_snapshot():
    old = face_groove()
    assert "first_cut" not in dumps(old) and "first_cut" not in encode(old.tools)
    new = bounded(old, 12, 42)
    assert loads(dumps(new)) == new and decode(encode(new.tools)) == new.tools
    assert signature(old.tools[0]) != signature(new.tools[0])
    assert "first cut min" in advisories(new, old.tools)[7]
    for low, high in [(None, 14), (11, None), (9, 8), (1, 2)]:
        with pytest.raises(ValueError, match="FIRST_CUT"):
            dumps(bounded(old, low, high))
    with pytest.raises(ValueError, match="FIRST_CUT"):
        dumps(bounded(journal(), 12, 42))
    inch = replace(bounded(old, 25.4, 50.8), units=Units.IN)
    with pytest.raises(Rejected, match="Ø1 to 2 in"):
        generate(inch)


def test_widening_after_a_pilot_uses_the_first_engaged_side_feed():
    from turning.domain import GrooveFinish

    j = face_groove()
    p = j.profiles[0]
    # The first operation opens exactly one blade width, radii 6 to 8.
    slot = replace(
        p,
        id="narrow",
        vertices=tuple(
            replace(v, id=f"n{i}", point=replace(v.point, r=min(v.point.r, 8)))
            for i, v in enumerate(p.vertices)
        ),
    )
    op = replace(j.operations[0], rough=None, peck=0, groove_finish=GrooveFinish.CONTINUOUS)
    first = replace(op, id="pilot", profile=slot.id)
    j = replace(j, profiles=(slot, p), operations=(first, op))
    r = generate(bounded(j, 14, 20))
    assert [s.face_entry for s in r.strokes] == [(1, 14, 14), (1, 14, 20)]
    assert replay(r, draft(r)).difference_mm2 == 0
    with pytest.raises(Rejected, match="Ø14 to 20") as e:
        generate(bounded(j, 14, 19))
    assert e.value.diagnostic.operation == op.id
    assert e.value.curve.a.real == pytest.approx(e.value.curve.b.real)
