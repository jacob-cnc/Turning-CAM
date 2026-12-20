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
        assert sum("/z-" in s.key for s in r.strokes) == 7
        assert sum(s.key.endswith("/cleanup") for s in r.strokes) == 1
    assert k.area(r.residuals[-1][1]) == pytest.approx(0.4**2 * (1 - pi / 4), abs=1e-8)
    assert replay(r, draft(r)).difference_mm2 == 0


def surfaces(result, stroke):
    return [
        r.command.path
        for r in result.stock.history[stroke.first : stroke.stop]
        if r.command.label == "finish surface"
    ]


@pytest.mark.parametrize(
    "edges",
    [("v2",), ("v3",), ("v4",), ("v2", "v3"), ("v2", "v4"), ("v3", "v4"), ("v2", "v3", "v4")],
)
def test_annulus_partial_finish_ownership(edges):
    j = faced_bore()
    op = replace(j.operations[0], finish_edges=edges)
    r = generate(replace(j, operations=(op,)))
    runs = [surfaces(r, s) for s in r.strokes if "finish-" in s.key]
    assert len(runs) == (2 if edges == ("v2", "v4") else 1)
    join = "v2" in edges and "v3" in edges
    cuts = [c for run in runs for c in run]
    assert len(cuts) == len(edges) + int(join)
    assert [c.center for c in cuts if c.center is not None] == ([9j] if join else [])
    for key, point in (("v2", 0.06 + 14j), ("v3", -6 + 8.94j), ("v4", -11.94 + 7j)):
        assert k.location(r.stock.shape, point) == ("free" if key in edges else "inside")
    assert all(not k.faces(t.removed) for t in r.stock.history if t.command.allowed is None)
    assert replay(r, draft(r)).difference_mm2 == 0


@pytest.mark.parametrize("strategy", list(Strategy))
def test_early_selected_face_and_late_connector(strategy):
    j = faced_bore()
    t = replace(j.tools[0], number=7)
    op = j.operations[0]
    op = replace(
        op,
        finish_edges=("v3", "v2"),
        early_face=True,
        finish=replace(op.finish, tool=7),
        strategy=strategy,
    )
    r = generate(replace(j, tools=(*j.tools, t), operations=(op,)))
    assert [(s.previous, s.incoming) for _, s in sites(r)] == [(2, 7), (7, 2), (2, 7)]
    early = r.strokes[2]
    assert early.key == "bore/face-finish-1/span-1"
    (face,) = surfaces(r, early)
    assert face.a == pytest.approx(0.4 + 20j) and face.b == pytest.approx(0.4 + 9j)
    connector, wall = surfaces(r, r.strokes[-1])
    assert connector.center == pytest.approx(9j)
    assert connector.a == pytest.approx(face.b)
    assert connector.b == pytest.approx(wall.a)
    assert k.location(r.stock.shape, -11.94 + 7j) == "inside"
    assert replay(r, draft(r)).difference_mm2 == 0


def test_early_split_face_and_bore_with_spring():
    from turning.geometry import insert_vertex

    j = faced_bore()
    p = insert_vertex(insert_vertex(j.profiles[0], "v2", 0.5), "v3", 0.5)
    # Select the inner half of the face and the front half of the bore.
    op = replace(
        j.operations[0],
        finish_edges=("v2", p.vertices[4].id),
        early_face=True,
        finish_passes=2,
        spring=1,
    )
    r = generate(replace(j, profiles=(p,), operations=(op,)))
    early = [s for s in r.strokes if "face-finish" in s.key]
    late = [s for s in r.strokes if "/finish-" in s.key]
    assert len(early) == len(late) == 3
    assert [surfaces(r, s)[0].a for s in early] == pytest.approx(
        [0.4635 + 14.5j, 0.4 + 14.5j, 0.4 + 14.5j]
    )
    for s in (early[-1], late[-1]):
        assert all(not k.faces(m.removed) for m in r.stock.history[s.first : s.stop])
    assert surfaces(r, late[-1])[-1].b == pytest.approx(-6 + 8.6j)
    for pt in (0.06 + 17j, -9 + 8.94j):
        assert k.location(r.stock.shape, pt) == "inside"
    for pt in (0.06 + 11j, -3 + 8.94j):
        assert k.location(r.stock.shape, pt) == "free"
    assert replay(r, draft(r)).difference_mm2 == 0


def test_early_checkbox_without_face_selection_has_no_effect():
    j = faced_bore()
    op = replace(j.operations[0], strategy=Strategy.X, finish_edges=("v3",))
    plans = [
        generate(replace(j, operations=(replace(op, early_face=flag),))) for flag in (False, True)
    ]
    assert [s.key for s in plans[0].strokes] == [s.key for s in plans[1].strokes]
    assert [m.command.path for m in plans[0].stock.history] == [
        m.command.path for m in plans[1].stock.history
    ]


def test_bore_finish_cannot_enter_through_raw_cap():
    j = faced_bore()
    op = replace(j.operations[0], rough=None, finish_edges=("v3",))
    with pytest.raises(Rejected, match="No verified entry") as err:
        generate(replace(j, operations=(op,)))
    assert err.value.witness is not None
    assert err.value.diagnostic.stage == "bore/finish-1/span-1"
    rough = replace(j.operations[0], id="prep", finish=None)
    r = generate(replace(j, operations=(rough, op)))
    assert k.location(r.stock.shape, -6 + 8.94j) == "free"
    assert k.location(r.stock.shape, 0.06 + 14j) == "inside"
    assert replay(r, draft(r)).difference_mm2 == 0
