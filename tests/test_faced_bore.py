from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Role, Strategy
from turning.examples import faced_bore
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected
from turning.storage import dumps, loads
from turning.transfers import sites


@pytest.mark.parametrize("strategy", list(Strategy))
@pytest.mark.parametrize("early", [False, True])
def test_annulus_rough_order_and_compensated_join(strategy, early):
    j = loads(dumps(faced_bore()))
    op = replace(j.operations[0], strategy=strategy, early_face=early)
    r = generate(replace(j, operations=(op,)))
    records = r.stock.history
    keys = [s.key for s in r.strokes]
    assert keys[:2] == ["bore/face-rough-1", "bore/face-rough-2"]
    assert ("bore/face-finish" in keys) == early
    if early:
        assert keys[2] == "bore/face-finish"
    cap = records[r.strokes[2].first].before
    assert k.location(cap, 0.126 + 14j) == "inside"
    assert k.location(cap, 0.128 + 14j) == "free"
    finish = r.strokes[-1]
    assert finish.key == "bore/finish-1"
    cuts = [rec.command.path for rec in records[finish.first :] if rec.command.label == "cut"]
    assert cuts[0].b == pytest.approx(0.4 + 9j)
    assert (cuts[0].a.imag > 20) == (not early)
    assert cuts[1].center == pytest.approx(9j)
    assert cuts[1].sweep == pytest.approx(-pi / 2)
    assert cuts[1].b == pytest.approx(cuts[2].a)
    assert cuts[2].b == pytest.approx(-11.6 + 8.6j)
    assert all(not k.faces(rec.removed) for rec in records if rec.command.allowed is None)
    assert k.area(r.residuals[0][1]) == pytest.approx(0.4**2 * (1 - pi / 4), abs=1e-8)
    assert k.area(r.stock.shape) == pytest.approx(
        46 * 15 - 12 * 4 + 0.4**2 * (1 - pi / 4), abs=1e-8
    )
    assert replay(r, draft(r)).difference_mm2 == 0


def test_separate_face_and_bore_finish_tool_and_spring():
    j = faced_bore()
    op = j.operations[0]
    t = replace(j.tools[0], number=7)
    op = replace(op, finish=replace(op.finish, tool=7), early_face=True, spring=1)
    r = generate(replace(j, operations=(op,), tools=(*j.tools, t)))
    assert [(s.previous, s.incoming) for _, s in sites(r)] == [(2, 7), (7, 2), (2, 7)]
    assert r.strokes[-1].key == "bore/finish-2"
    assert all(not k.faces(rec.removed) for rec in r.stock.history[r.strokes[-1].first :])


def test_reject_blocked_bar_missing_pilot_and_partial_authority():
    j = faced_bore()
    op = j.operations[0]
    with pytest.raises(Rejected, match="Bar reaches material") as err:
        generate(replace(j, operations=(replace(op, doc=0.6),)))
    assert err.value.diagnostic.stage == "bore/face-rough-1"
    assert err.value.witness is not None
    with pytest.raises(Rejected, match="Pilot required"):
        generate(replace(j, stock=replace(j.stock, pilot_diameter=0)))
    with pytest.raises(Rejected, match="full finish"):
        generate(replace(j, operations=(replace(op, finish_edges=("v3",)),)))
    p = j.profiles[0]
    for idx, msg in [(2, "radial face"), (3, "axial bore")]:
        v = list(p.vertices)
        v[idx] = replace(v[idx], role=Role.BOUNDARY)
        with pytest.raises(Rejected, match=msg):
            generate(replace(j, profiles=(replace(p, vertices=tuple(v)),)))


@pytest.mark.parametrize("mode", ["separate", "count", "zero"])
def test_stage_variations(mode):
    j = faced_bore()
    op = j.operations[0]
    ops = {
        "separate": (replace(op, finish=None, id="rough"), replace(op, rough=None)),
        "count": (replace(op, doc=None, count=8),),
        "zero": (replace(op, leave_dia=0),),
    }[mode]
    r = generate(replace(j, operations=ops))
    if mode == "count":
        assert sum("/face-rough-" in s.key for s in r.strokes) == 8
        assert sum("/z-" in s.key for s in r.strokes) == 8
    assert k.area(r.residuals[-1][1]) == pytest.approx(0.4**2 * (1 - pi / 4), abs=1e-8)
    assert replay(r, draft(r)).difference_mm2 == 0
