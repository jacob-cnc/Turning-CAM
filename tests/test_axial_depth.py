"""Program dimensions must stay distinct from the stock actually removed."""

from dataclasses import replace
from math import radians, tan

import pytest

from turning.center import axial_depths
from turning.domain import Point, Units
from turning.examples import center_work
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.report import setup


@pytest.mark.parametrize("units", list(Units))
@pytest.mark.parametrize("cycle", [False, True])
def test_spot_drill_ream_depths(units, cycle):
    j = center_work()
    s, d, f = j.operations
    job = replace(
        j, units=units, operations=(s, replace(d, cycle83=cycle), f), change_position=Point(12, 16)
    )
    r = generate(job)
    depths = axial_depths(r)
    spot, pilot, ream = [depths[o.id][0] for o in job.operations]
    assert spot.tip_z == -1.5 and spot.full_z == pytest.approx(1.5)
    assert pilot.tip_z == -24 and pilot.full_z == pytest.approx(-24 + 4.75 / tan(radians(59)))
    assert pilot.first_z == pytest.approx(-4.365 if cycle else -5)
    assert pilot.feeds == pilot.engaged == 5 and pilot.cycle == cycle
    assert ream.tip_z == ream.full_z == -18
    assert pilot.point_edge().a == complex(-24)
    assert pilot.point_edge().b == complex(pilot.full_z, 4.75)
    evidence = replay(r, draft(r))
    report = setup(r, evidence)
    for stage in (spot, pilot, ream):
        assert report.count(stage.description(job)) == 1
    assert f"Tip Z{units.display(-24):.9g}" in report
    assert f"at Z{units.display(pilot.full_z):.9g} {units.value}" in report
    assert evidence.difference_mm2 == 0


@pytest.mark.parametrize(
    "rear,expected",
    [(-23, "Only the point reaches blank rear"), (-21, "Full diameter reaches blank rear")],
)
def test_breakthrough_of_point_and_diameter(rear, expected):
    j = center_work()
    result = generate(replace(j, stock=replace(j.stock, rear=rear), operations=(j.operations[1],)))
    assert expected in setup(result)


def test_repeat_and_partial_pilot_engagement():
    j = center_work()
    d = j.operations[1]
    job = replace(
        j,
        stock=replace(j.stock, pilot_diameter=9.5, pilot_bottom=-11),
        operations=(d, replace(d, id="second")),
    )
    r = generate(job)
    stages = axial_depths(r)
    assert stages[d.id][0].engaged == 3
    assert stages["second"][0].engaged == 0
    assert "3/5 feeds removed stock" in setup(r)
    assert "0/5 feeds removed stock" in setup(r) and "No stock removed" in setup(r)
    assert len(r.strokes) == 2 and replay(r, draft(r)).difference_mm2 == 0
