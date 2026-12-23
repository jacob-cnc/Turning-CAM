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
    assert f"Toolpath motion   {other:.2f} s" in sheet
    assert "manual tool changes, waits and custom blocks" in sheet


def test_coordinated_rapid_uses_slowest_constraint():
    from turning.linuxcnc import Limits

    cmd = Command(k.Curve(0, -3 + 4j), mount(journal().tools[0]), None)
    settings = Cutting(1, 0.2, 600)
    base = Limits("0" * 64, "unknown", "mm", None, None, None, 1500, None)
    assert seconds(cmd, settings, base) == pytest.approx(0.2)
    assert seconds(cmd, settings, replace(base, path_mm_s=50)) == pytest.approx(0.1)
    assert seconds(cmd, settings, replace(base, path_mm_s=5)) == pytest.approx(1)
    limits = replace(base, x_mm_s=2, z_mm_s=2, path_mm_s=5)
    assert seconds(cmd, settings, limits) == pytest.approx(2)
    assert seconds(cmd, settings, replace(limits, z_mm_s=1)) == pytest.approx(3)
    assert seconds(cmd, settings, replace(base, x_mm_s=2)) == pytest.approx(2)
    for cut in (replace(cmd, label="feed return"), replace(cmd, sync=Sync(2, 180, True))):
        assert seconds(cut, settings, limits) == seconds(cut, settings)


def test_ini_estimates_survive_reload_without_motion_edits(tmp_path):
    from turning.linuxcnc import read_ini
    from turning.planner import generate
    from turning.playback import clock_text, time_basis
    from turning.post import draft
    from turning.report import setup
    from turning.storage import dumps, loads

    path = tmp_path / "shop.ini"
    path.write_text(
        "[TRAJ]\nLINEAR_UNITS=inch\nMAX_LINEAR_VELOCITY=.5\n[AXIS_X]\nMAX_VELOCITY=.25\n"
    )
    job = journal()
    original = generate(job)
    configured = generate(loads(dumps(replace(job, limits=read_ini(path), target="Bench"))))
    assert draft(original) == draft(configured)
    baseline = Timeline.build(original).ends[-1]
    total = Timeline.build(configured).ends[-1]
    extra = 0
    for step in original.stock.history:
        cmd = step.command
        if not cmd.feed_motion and not cmd.sync:
            delta = cmd.path.b - cmd.path.a
            extra += max(abs(delta) / 12.7, abs(delta.imag) / 6.35) - abs(delta) / 25
    assert extra > 0
    assert total == pytest.approx(baseline + extra)
    sheet = setup(configured)
    assert time_basis(configured.job.limits) in sheet
    assert f"Estimated motion time   {clock_text(total)}" in sheet
