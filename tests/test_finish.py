from dataclasses import replace

import pytest

from turning import kernel as k
from turning.examples import bushing, journal
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected


def selected(j, op, keys):
    plan = generate(replace(j, operations=(replace(op, finish_edges=keys),)))
    assert replay(plan, draft(plan)).difference_mm2 == 0
    return plan, [r.command.path for r in plan.stock.history if r.command.label == "finish surface"]


def test_disjoint_finish():
    j = journal()
    r, arcs = selected(j, j.operations[0], ("C", "D"))
    assert len(arcs) == 2
    assert all(c.center is None for c in arcs)
    assert arcs[1].a.real == pytest.approx(-6.35)
    assert arcs[1].b.real == pytest.approx(-11.9)
    assert k.location(r.stock.shape, -3 + 3.23j) == "inside"
    assert k.location(r.stock.shape, -8 + 3.23j) == "free"
    assert k.location(r.stock.shape, -12.65 + 4.6j) == "inside"


def test_connector():
    j = journal()
    r, path = selected(j, j.operations[0], ("C", "J", "D", "E"))
    assert len(path) == 5 and path[1].center == pytest.approx(3.175j)
    assert k.symmetric_area(r.stock.shape, generate(j).stock.shape) < 1e-7


@pytest.mark.parametrize(
    "i,pilot,keys", [(1, 10, ("Through.2",)), (2, 12, ("Counterbore.3",)), (0, 0, ("Outside.5",))]
)
def test_windows(i, pilot, keys):
    j = bushing()
    _, paths = selected(
        replace(j, stock=replace(j.stock, pilot_diameter=pilot)),
        replace(j.operations[i], doc=0.6),
        keys,
    )
    assert len(paths) == 1
    if i == 2:
        assert paths[0].b.imag == pytest.approx(6)


def test_unreachable():
    j = journal()
    from turning.geometry import resolve

    a, b, _ = resolve(j.profiles[0]).zones
    with pytest.raises(Rejected, match="No reachable finish"):
        selected(j, replace(j.operations[0], zones=(a, b)), ("D",))


def test_face_zone_explicit_edge_vs_whole_face():
    from turning.geometry import resolve
    from turning.stock import Rejected

    j = journal()
    op = j.operations[0]
    owners = resolve(j.profiles[0]).contour_owners()
    face = replace(op, id="cap", zones=(owners["C"],))
    land = replace(op, zones=(owners["J"], owners["D"]), finish_edges=("J", "D"))
    with pytest.raises(Rejected, match="Disable Include face") as problem:
        generate(replace(j, operations=(land,)))
    failure = problem.value.diagnostic
    assert failure.operation == land.id and failure.mount is None and failure.witness is None
    assert k.faces(failure.stock)
    land = replace(land, face=False)
    full = generate(replace(j, operations=(face, land)))
    assert not k.faces(full.residuals[0][1])
    assert replay(full, draft(full)).difference_mm2 == 0
    partial = replace(face, finish_edges=("C",))
    r = generate(replace(j, operations=(partial,)))
    cuts = [rec.command.path for rec in r.stock.history if rec.command.label == "finish surface"]
    assert len(cuts) == 1
    assert cuts[0].a.imag == 0 and cuts[0].b.imag == pytest.approx(3.175)
    assert k.area(r.residuals[0][1]) > 0.1
    assert replay(r, draft(r)).difference_mm2 == 0
    with pytest.raises(Rejected, match="Outside stage permission"):
        generate(replace(j, operations=(partial, land)))


def finish_curves(plan, stroke):
    return [
        r.command.path
        for r in plan.stock.history[stroke.first : stroke.stop]
        if r.command.label == "finish surface"
    ]


@pytest.mark.parametrize("strategy", ["Z", "X", "CONTOUR"])
def test_selected_face_before_od_and_transition_after(strategy):
    from turning.domain import Strategy
    from turning.transfers import sites

    j = journal()
    op = j.operations[0]
    finish = replace(op.finish, tool=2)
    j = replace(j, tools=(*j.tools, replace(j.tools[0], number=2)))
    r, cuts = selected(
        j, replace(op, strategy=Strategy[strategy], early_face=True, finish=finish), ("J", "C")
    )
    assert r.strokes[0].key == "turn/face-rough-1"
    assert r.strokes[1].key == "turn/face-finish-1/span-1"
    assert [(s.previous, s.incoming) for _, s in sites(r)] == [(1, 2), (2, 1), (1, 2)]
    face, join, land = cuts
    assert finish_curves(r, r.strokes[1]) == [face]
    assert finish_curves(r, r.strokes[-1]) == [join, land]
    assert face.a == pytest.approx(0.8 + 0j)
    assert face.b == pytest.approx(join.a) and join.center == pytest.approx(3.175j)
    assert join.b == pytest.approx(land.a)
    assert land.b == pytest.approx(-6.35 + 3.975j)
    stock = r.stock.history[r.strokes[1].stop - 1].after
    assert k.location(stock, 0.06 + 1j) == "free"
    assert k.location(stock, -3 + 3.3j) == "inside"
    assert k.location(r.stock.shape, -3 + 3.23j) == "free"
    assert k.location(r.stock.shape, -9 + 3.23j) == "inside"


def test_selected_split_face_keeps_center_and_spring():
    from turning.geometry import insert_vertex

    j = journal()
    p = insert_vertex(j.profiles[0], "C", 0.5)
    op = replace(j.operations[0], early_face=True, finish_passes=2, spring=1)
    r, cuts = selected(replace(j, profiles=(p,)), op, ("C", "J"))
    assert [c.a for c in cuts[:3]] == pytest.approx(
        [0.8635 + 1.5875j, 0.8 + 1.5875j, 0.8 + 1.5875j]
    )
    assert k.location(r.stock.shape, 0.06 + 0.6j) == "inside"
    assert k.location(r.stock.shape, 0.06 + 2.3j) == "free"
    assert len([c for c in cuts if c.center is not None]) == 3
    for s in [r.strokes[3], r.strokes[-1]]:
        assert all(not k.faces(rec.removed) for rec in r.stock.history[s.first : s.stop])


def test_early_od_only_runs_requested_surfaces():
    j = journal()
    op = j.operations[0]
    early = replace(op, early_face=True)
    r, cuts = selected(j, early, ("C", "D"))
    assert len(cuts) == 2 and all(c.center is None for c in cuts)
    assert k.location(r.stock.shape, -3 + 3.23j) == "inside"
    r, _ = selected(j, early, ("J",))
    plain, _ = selected(j, op, ("J",))
    assert k.location(r.stock.shape, 0.06 + 1j) == "inside"
    assert [rec.command.path for rec in r.stock.history] == [
        rec.command.path for rec in plain.stock.history
    ]


@pytest.mark.parametrize("inside", [False, True])
def test_whole_early_face_preserves_requested_passes(inside):
    from turning.examples import faced_bore

    j = faced_bore() if inside else journal()
    op = replace(j.operations[0], early_face=True, finish_passes=2, spring=1)
    r = generate(replace(j, operations=(op,)))
    early = [s for s in r.strokes if "/face-finish" in s.key]
    late = [s for s in r.strokes if "/finish-" in s.key]
    assert len(early) == len(late) == 3
    depths = [
        next(
            m.command.path.a.real
            for m in r.stock.history[s.first : s.stop]
            if m.command.label == "cut"
        )
        for s in early
    ]
    nose = j.tools[0].nose
    assert depths == pytest.approx([nose + 0.0635, nose, nose])
    for s in [early[-1], late[-1]]:
        assert all(not k.faces(rec.removed) for rec in r.stock.history[s.first : s.stop])
    assert replay(r, draft(r)).difference_mm2 == 0
