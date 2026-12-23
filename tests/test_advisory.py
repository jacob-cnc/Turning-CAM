from dataclasses import replace
from math import pi

import pytest

from turning.advisory import CHUCK_MARGIN, chuck_approaches, chuck_notes, minimum_z, rear_extent
from turning.domain import Block, Family, Motion, Point, Units
from turning.examples import center_work, journal
from turning.kernel import Curve
from turning.manual import append_job
from turning.planner import generate
from turning.post import draft
from turning.report import setup
from turning.storage import dumps, loads
from turning.tooling import Body, mount


def test_work_face_is_optional_and_does_not_modify_motion():
    job = journal()
    base = generate(job)
    assert not chuck_approaches(base) and "chuck" not in setup(base).lower()
    for z, near in ((-0.626, False), (-0.625, False), (-0.624, True), (0, True)):
        j = replace(job, chuck_z=job.units.mm(z))
        result = generate(loads(dumps(j)))
        assert draft(result) == draft(base)
        (a,) = chuck_approaches(result)
        assert a.z == pytest.approx(-12.7) and a.near == near
        assert ("Check chuck" in setup(result)) == near
        assert "0.125 in" in setup(result)
        assert append_job(job, j).chuck_z is None
        assert append_job(j, job).chuck_z == j.chuck_z


def test_short_and_long_arcs_use_interior_extrema_in_both_directions():
    for sweep in (pi, 1.75 * pi):
        c = Curve.rotate(3 + 4j, 3 + 2j, sweep)
        assert minimum_z(c) == pytest.approx(1)
        assert minimum_z(c.reversed()) == pytest.approx(1)
    c = Curve.rotate(3 + 4j, 3 + 2j, -pi)
    assert minimum_z(c) == pytest.approx(3)
    assert minimum_z(c.reversed()) == pytest.approx(3)


def test_drill_tips_and_bar_projection():
    result = generate(replace(center_work(), chuck_z=-21))
    pilot, ream, spot = chuck_approaches(result)
    assert (pilot.tool, pilot.feature, pilot.z, pilot.gap) == (2, "tip", -24, -3)
    assert ream.near and not spot.near
    assert setup(result).count("Check chuck") == 2
    assert "3.175 mm" in setup(result)
    tool = replace(mount(journal().tools[0]), holder=Body((-10 + 2j,), 1.5))
    assert rear_extent(tool) == (-11.5, "bar")


def test_air_motion_and_unknown_blocks():
    j = journal()
    op = j.operations[0]
    move = replace(
        op,
        family=Family.QUICK,
        rough=None,
        moves=(Motion(Point(3, 17)), Motion(Point(-12, 17), True)),
    )
    opaque = replace(op, id="text", family=Family.BLOCK, block=Block("G0 Z-30", Units.IN))
    result = generate(replace(j, chuck_z=-12 - CHUCK_MARGIN / 2, operations=(move, opaque)))
    (a,) = chuck_approaches(result)
    assert a.near and a.move == 1
    assert "excluded" in " ".join(chuck_notes(result))
    only = generate(replace(j, chuck_z=0, operations=(opaque,)))
    assert not chuck_approaches(only)
    assert "excluded" in setup(only)
