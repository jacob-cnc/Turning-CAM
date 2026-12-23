"""The preferred roughing DOC is measured in the same units as each schedule."""

from dataclasses import replace
from itertools import pairwise

import pytest

from turning import kernel as k
from turning.domain import Strategy
from turning.examples import journal, recesses
from turning.planner import Builder, feature_stations, levels, schedule, straight_z_levels
from turning.recess import radial_grid
from turning.stock import Rejected


@pytest.mark.parametrize("strategy", list(Strategy))
@pytest.mark.parametrize(
    "span,expected",
    [
        (0.35, (0.35,)),
        (1.0, (1.0,)),
        (1.25, (0.625, 1.25)),
        (2.01, (1, 1.505, 2.01)),
        (2.49, (1, 1.745, 2.49)),
        (2.5, (1, 2, 2.5)),
        (2.75, (1, 2, 2.75)),
    ],
)
def test_preferred_depth(strategy, span, expected):
    j = journal()
    for doc in (0.1, 0.5, 1, 2.54):
        op = replace(j.operations[0], strategy=strategy, doc=doc)
        depths = schedule(span * doc, op, j.tools[0])
        assert depths == pytest.approx([n * doc for n in expected])
        assert depths[-1] == span * doc
        assert all(0 < b - a <= doc + k.EPS for a, b in pairwise((0, *depths)))


def test_fixed_stations_counts_and_non_profile_levels():
    j = journal()
    op = replace(j.operations[0], doc=1)
    tool = j.tools[0]
    chamfer = k.Curve(-1 + 4j, -2 + 3j)
    assert schedule(2.1, op, tool, fixed=feature_stations([chamfer], 5, 1j)) == (1, 2, 2.1)
    assert schedule(2.1, op, tool, fixed=feature_stations([chamfer], 0, 1)) == (1, 2, 2.1)
    assert schedule(2.1, op, tool, floors=(1.9,)) == (1, 1.9, 2, 2.1)
    assert schedule(3.1, op, tool, floors=(1.1,)) == pytest.approx((0.55, 1.1, 2, 2.55, 3.1))
    counted = replace(op, count=3, doc=None, cleanup=True)
    assert straight_z_levels(2.1, counted, tool) == levels(2.1, count=3)[:-1]
    assert levels(2.1, doc=1) == (1, 2, 2.1)


@pytest.mark.parametrize("internal", [True, False])
def test_button_spacing_and_fixed_recess_walls(internal):
    j = recesses(internal)
    t = j.tools[0]
    op = replace(j.operations[0], doc=0.5)
    positions, spacing = radial_grid(k.box(-2, 1, 0, 2), op, t, -2, 0, 0.45)
    assert positions == pytest.approx((-0.45, -0.95, -1.25, -1.55))
    assert spacing == 0.5
    with pytest.raises(Rejected, match="Button spacing"):
        schedule(0.95, replace(op, doc=0.9), t)


def test_face_schedule_keeps_target():
    j = journal()
    b = Builder(j)
    positions = []
    b.rough_face(
        replace(j.operations[0], doc=1),
        k.box(-4, 0, 0, 5),
        -2.2,
        lambda z, key: positions.append(z - j.tools[0].nose),
    )
    assert positions == pytest.approx([-1, -1.6, -2.2])
