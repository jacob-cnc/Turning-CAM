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
