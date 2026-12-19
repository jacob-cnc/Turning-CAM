from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Cutting
from turning.examples import journal
from turning.playback import Timeline, seconds
from turning.stock import Command, Sync
from turning.tooling import mount


def test_feed_arc_rapid_and_tapered_sync_clock():
    settings = Cutting(1, 0.2, 600)
    cmd = Command(k.Curve(0, -3 + 4j), mount(journal().tools[0]), None)
    assert seconds(cmd, settings) == pytest.approx(0.2)
    assert seconds(replace(cmd, label="feed return"), settings) == pytest.approx(2.5)
    assert seconds(replace(cmd, allowed=k.box(-1, 0, 1, 2)), settings) == pytest.approx(2.5)
    assert seconds(replace(cmd, path=k.Curve.rotate(2, 0, pi / 2)), settings) == pytest.approx(
        pi / 2
    )
    # Three mm axial travel at two mm lead. The taper adds radial travel.
    assert seconds(replace(cmd, sync=Sync(2, 180, True)), settings) == pytest.approx(0.15)


def test_timeline_boundaries_and_final_pose():
    t = Timeline((2, 5, 6), (1, 1, 3))
    assert t.locate(0) == (0, 0)
    assert t.locate(2) == (1, 0)
    assert t.locate(3.5) == (1, 0.5)
    assert t.locate(5) == (2, 0)
    assert t.locate(6) == (2, 1)


def test_estimated_clock():
    from turning.playback import clock_text

    assert clock_text(0) == "00:00:00"
    assert clock_text(59.99) == "00:00:59"
    assert clock_text(3661.2) == "01:01:01"


def test_setup_includes_travel_once_and_uses_playback_clock():
    from turning.domain import Point
    from turning.planner import generate
    from turning.playback import clock_text
    from turning.report import setup

    job = replace(journal(), change_position=Point(25, 18), park=Point(16, 22))
    result = generate(job)
    clock = Timeline.build(result)
    travel = sum(clock.duration(s) for s in result.strokes if s.transfer)
    other = sum(clock.duration(s) for s in result.strokes if not s.transfer)
    assert travel > 0 and other > 0
    assert travel + other == pytest.approx(clock.ends[-1])
    sheet = setup(result)
    assert f"Estimated motion time   {clock_text(clock.ends[-1])}" in sheet
    assert f"Includes {travel:.2f} s" in sheet
    assert f"Operation motion   {other:.2f} s" in sheet
    assert "manual tool changes, waits and custom blocks" in sheet
