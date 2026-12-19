"""Combined face and ID. Check physical contacts, not only move counts."""

from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Point, Role, Strategy
from turning.examples import blended_bore, faced_bore
from turning.geometry import corner, resolve
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected
from turning.storage import dumps, loads


def broken(rounded):
    job = faced_bore()
    return replace(job, profiles=(corner(job.profiles[0], "v2", 1, rounded=rounded),))


def plan(job, **options):
    j = replace(job, operations=(replace(job.operations[0], **options),))
    return generate(loads(dumps(j)))


@pytest.mark.parametrize("rounded", [False, True])
@pytest.mark.parametrize("strategy", list(Strategy))
def test_entrance_before_wall(rounded, strategy):
    r = plan(broken(rounded), strategy=strategy, early_face=strategy == Strategy.X)
    cuts = [
        rec.command.path
        for rec in r.stock.history[r.strokes[-1].first :]
        if rec.command.label == "cut"
    ]
    arcs = [c for c in cuts if c.center is not None]
    if rounded:
        (arc,) = arcs
        assert arc.center == pytest.approx(-1 + 10j)
        assert arc.sweep == pytest.approx(-pi / 2)
        assert abs(arc.center - arc.a) == pytest.approx(1.4)
    else:
        a, b = arcs
        assert [a.center, b.center] == pytest.approx([10j, -1 + 9j])
        assert [a.sweep, b.sweep] == pytest.approx([-pi / 4, -pi / 4])
        chamfer = cuts[cuts.index(a) + 1]
        assert chamfer.center is None and chamfer.length == pytest.approx(2**0.5)
        assert a.b == pytest.approx(chamfer.a)
        assert b.a == pytest.approx(chamfer.b)
    wall = cuts[cuts.index(arcs[-1]) + 1]
    assert wall.a == pytest.approx(-1 + 8.6j) and wall.b == pytest.approx(-11.6 + 8.6j)
    # Plain bushing minus counterbore, entry and plus the R.4 floor remnant.
    entry = 1 - pi / 4 if rounded else 0.5
    leftover = 0.4**2 * (1 - pi / 4)
    assert k.area(r.stock.shape) == pytest.approx(46 * 15 - 12 * 4 - entry + leftover, abs=1e-7)
    assert k.area(r.residuals[0][1]) == pytest.approx(leftover, abs=1e-7)
    assert all(not k.faces(rec.removed) for rec in r.stock.history if rec.command.allowed is None)
    assert replay(r, draft(r)).difference_mm2 == 0


@pytest.mark.parametrize("job", [faced_bore(), broken(True), broken(False)])
def test_exact_depth_reaches_shoulder_with_cleanup_off(job):
    r = plan(job, doc=0.25, leave_dia=0, finish=None, cleanup=False)
    stroke = next(s for s in r.strokes if s.key == "bore/z-16")
    axial = next(
        rec.command.path
        for rec in r.stock.history[stroke.first : stroke.stop]
        if rec.command.label == "cut"
    )
    assert axial.b == pytest.approx(-11.6 + 8.6j)
    assert k.location(r.stock.shape, -6 + 8.999j) == "free"
    assert k.location(r.stock.shape, -6 + 9.001j) == "inside"
    assert k.location(r.stock.shape, -12.001 + 7j) == "inside"
    assert replay(r, draft(r)).difference_mm2 == 0


def test_trim_both_ends_and_select_only_compound_entrance():
    job = blended_bore()
    keys = ("v2.break2", "v2.break", "v2.break.break")
    assert tuple(v.id for v in job.profiles[0].vertices[3:6]) == keys
    r = plan(job, finish_edges=keys, early_face=True)
    assert not any("face-finish" in s.key for s in r.strokes)
    a, line, b = [
        rec.command.path for rec in r.stock.history if rec.command.label == "finish surface"
    ]
    assert a.b == pytest.approx(line.a) and line.b == pytest.approx(b.a)
    assert line.center is None and a.tangent(1) == pytest.approx(line.tangent(0))
    assert line.tangent(1) == pytest.approx(b.tangent(0))
    assert all(abs(c.center - c.a) == pytest.approx(0.75) for c in (a, b))
    for pt in (0.06 + 14j, -6 + 8.94j, -11.94 + 7j):
        assert k.location(r.stock.shape, pt) == "inside"
    assert replay(r, draft(r)).difference_mm2 == 0


@pytest.mark.parametrize("reverse", [False, True])
def test_reject_unauthorized_or_concave_entry(reverse):
    job = broken(True)
    p = job.profiles[0]
    vs = list(p.vertices)
    vs[3] = (
        replace(vs[3], center=Point(0, 9), clockwise=False)
        if reverse
        else replace(vs[3], role=Role.BOUNDARY)
    )
    p = replace(p, vertices=tuple(vs))
    resolve(p)
    with pytest.raises(Rejected, match="convex entrance"):
        plan(replace(job, profiles=(p,)))
