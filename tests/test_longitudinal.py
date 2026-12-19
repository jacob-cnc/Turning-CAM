from dataclasses import replace
from itertools import pairwise
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Strategy
from turning.examples import bushing, journal
from turning.geometry import resolve
from turning.planner import generate
from turning.post import draft
from turning.stock import Rejected


def case(i, pilot, strategy=Strategy.Z, doc=0.6):
    j = bushing()
    return replace(
        j,
        stock=replace(j.stock, pilot_diameter=pilot),
        operations=(replace(j.operations[i], strategy=strategy, doc=doc),),
    )


@pytest.mark.parametrize(
    "idx,pilot,direction,doc",
    [
        (0, 0, Strategy.Z, 0.6),
        (0, 0, Strategy.X, 0.75),
        (1, 10, Strategy.Z, 0.6),
        (2, 12, Strategy.X, 2),
    ],
)
def test_sides(idx, pilot, direction, doc):
    r = generate(case(idx, pilot, direction, doc))
    assert k.area(r.residuals[0][1]) == pytest.approx(
        (2 if idx == 0 else 1) * (0.4**2) * (1 - pi / 4), abs=1e-7
    )
    draft(r)


def test_guard():
    with pytest.raises(Rejected, match="Pilot"):
        generate(case(1, 0))
    with pytest.raises(Rejected, match="Bar"):
        generate(case(1, 8, Strategy.X, 2))
    j = case(0, 0)
    with pytest.raises(Rejected, match="increase count"):
        generate(replace(j, operations=(replace(j.operations[0], doc=None, count=4),)))


def test_divided_journal():
    j = journal()
    a, b, c = resolve(j.profiles[0]).zones
    face = replace(j.operations[0], zones=(a,), id="face-only")
    land = replace(j.operations[0], zones=(b, c), face=False)
    r = generate(replace(j, operations=(face, land)))
    assert k.symmetric_area(r.stock.shape, generate(j).stock.shape) < 1e-7
    with pytest.raises(Rejected, match="permission"):
        generate(replace(j, operations=(replace(face, zones=(a, b)), replace(land, zones=(c,)))))


def test_counterbore_x_passes_share_front_position():
    from turning.replay import replay

    result = generate(case(2, 12, Strategy.X, 2))
    h = result.stock.history
    passes = [s for s in result.strokes if "/x-" in s.key]
    assert len(passes) == 7
    for left, right in pairwise(passes):
        end = h[left.stop - 1].command
        start = h[right.first].command
        assert end.label == "return" and start.label == "approach"
        assert end.path.b == start.path.a
        assert end.path.a.imag == end.path.b.imag == start.path.b.imag > 0
        assert end.path.b.real > result.job.stock.front
    assert replay(result, draft(result)).difference_mm2 == 0
