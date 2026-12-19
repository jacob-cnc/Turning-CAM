import itertools
from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.examples import recesses
from turning.planner import generate
from turning.post import draft
from turning.recess import free_intervals
from turning.replay import replay
from turning.stock import Rejected


@pytest.mark.parametrize("internal", [False, True])
def test_intervals(internal):
    j = recesses(internal)
    r = generate(j)
    assert replay(r, draft(r)).difference_mm2 == 0
    steps = [x.key for x in r.strokes if "/level-" in x.key]
    assert steps == [
        f"recess/level-{n}/stroke-{i}" for n in range(1, 6) for i in ([1] if n == 1 else [1, 2])
    ]
    assert k.area(r.residuals[0][1]) == pytest.approx(4 * 0.4**2 * (1 - pi / 4), abs=1e-7)
    for stroke in r.strokes:
        if "/level-" not in stroke.key:
            continue
        cuts = [
            rec.command.path
            for rec in r.stock.history[stroke.first : stroke.stop]
            if rec.command.label == "cut"
        ]
        assert len(cuts) == 1 and cuts[0].a.real > cuts[0].b.real
        if "/level-1/" not in stroke.key:
            assert cuts[0].b.real >= -9 or cuts[0].a.real <= -14
    assert k.location(r.stock.shape, -11 + (6.2j if internal else 8.8j)) == "inside"


def test_blocked_bar():
    j = recesses(True)
    with pytest.raises(Rejected, match="Bar|interval"):
        generate(replace(j, tools=(replace(j.tools[0], bar_diameter=8),)))


def test_midpoint_classification():
    obstacle = k.union([k.box(-6, 0, -4, 2), k.box(-3, 0, -2, 3)])
    assert free_intervals(obstacle, 2, -7, 0) == [(0, -2), (-3, -7)]
    assert free_intervals(obstacle, 2 - 0.001, -7, 0) == [(0, -2), (-3, -4), (-6, -7)]


@pytest.mark.parametrize("internal", [False, True])
def test_radial_recess(internal):
    from turning.domain import Strategy
    from turning.post import decode

    j = recesses(internal)
    op = replace(j.operations[0], strategy=Strategy.X)
    result = generate(replace(j, operations=(op,)))
    listing = draft(result)
    assert replay(result, listing).difference_mm2 == 0
    rows = list(decode(listing.text))
    cuts = []
    for stroke in result.strokes:
        if "/x-" not in stroke.key:
            continue
        i = next(
            i
            for i in range(stroke.first, stroke.stop)
            if result.stock.history[i].command.label == "cut"
        )
        path = result.stock.history[i].command.path
        cuts.append(path)
        assert path.a.real == path.b.real
        assert (path.b.imag > path.a.imag) == internal
        back = result.stock.history[i + 1]
        assert back.command.path == path.reversed()
        assert rows[i + 1][3] == pytest.approx(op.rough.feed)
        assert not k.faces(back.removed)
    assert len(cuts) == 31
    assert cuts[0].a.real == pytest.approx(-3.527)
    assert cuts[-1].a.real == pytest.approx(-21.473)
    steps = [a.a.real - b.a.real for a, b in itertools.pairwise(cuts)]
    assert steps == pytest.approx([0.6] * 29 + [0.546])
    assert cuts[0].b.imag == pytest.approx(7.473 if internal else 7.527)
    for c in cuts:
        if -14 < c.b.real < -9:
            assert c.b.imag == pytest.approx(5.473 if internal else 9.527)
    assert k.symmetric_area(result.stock.shape, generate(j).stock.shape) < 1e-7


def test_radial_count_and_bar():
    from turning.domain import Strategy

    j = recesses(True)
    op = replace(
        j.operations[0], strategy=Strategy.X, doc=None, count=24, cleanup=False, finish=None
    )
    job = replace(j, operations=(op,))
    result = generate(job)
    cuts = [r.command.path for r in result.stock.history if r.command.label == "cut"]
    assert len(cuts) == 24
    assert [c.b.real for c in cuts] == pytest.approx([-3.527 - i * 17.946 / 23 for i in range(24)])
    with pytest.raises(Rejected, match="at least 24"):
        generate(replace(job, operations=(replace(op, count=23),)))
    with pytest.raises(Rejected, match="Bar|accessible"):
        generate(replace(job, tools=(replace(j.tools[0], bar_diameter=8),)))
    with pytest.raises(Rejected, match="Pilot"):
        generate(replace(job, stock=replace(job.stock, pilot_diameter=0)))


def test_radial_first_obstacle_only():
    from turning.recess import radial_stop

    obstacle = k.union([k.box(-3, 2, -1, 3), k.box(-3, 5, -1, 6)])
    rotated = [c.quarter_turn() for c in k.boundary(obstacle)]
    assert radial_stop(obstacle, rotated, -2, 8, 0, 1) == 6
    assert radial_stop(obstacle, rotated, -2, 0, -8, -1) == 2
    assert radial_stop(obstacle, rotated, -2, 5.5, 0, 1) is None
    assert radial_stop(obstacle, rotated, -3, 8, 0, 1) == 0


def test_radial_arc_tangent_and_thin_land():
    from turning.recess import radial_stop
    from turning.tooling import Body

    disk = Body((0j,), 2).at(-3 + 4j)
    arcs = [c.quarter_turn() for c in k.boundary(disk)]
    assert radial_stop(disk, arcs, -2, 8, 0, 1) == pytest.approx(4 + 3**0.5)
    assert radial_stop(disk, arcs, -2, 0, -8, -1) == pytest.approx(4 - 3**0.5)
    assert radial_stop(disk, arcs, -1, 8, 0, 1) == 0
    land = k.box(-5, 1, -1, 1.0001)
    edges = [c.quarter_turn() for c in k.boundary(land)]
    assert radial_stop(land, edges, -3, 8, 0, 1) == pytest.approx(1.0001)
