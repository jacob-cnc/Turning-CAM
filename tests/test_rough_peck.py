from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.accuracy import boundary_bound
from turning.domain import Strategy
from turning.examples import journal
from turning.peck import rough_pecks
from turning.planner import generate
from turning.playback import Timeline
from turning.post import draft, verify
from turning.replay import replay
from turning.report import setup
from turning.stock import Command, Rejected
from turning.storage import dumps, loads


def test_interval_crosses_arc_and_join_without_losing_center():
    op = replace(journal().operations[0], rough_peck=1, strategy=Strategy.CONTOUR)
    line = k.Curve(-1, 0)
    arc = k.Curve.rotate(0, 1j, pi / 2)
    cmds = [Command(c, None, None, "cut") for c in (line, arc, k.Curve(arc.b, arc.b + 2))]
    steps = rough_pecks(op, "contour-1", cmds)
    assert [c.path.length for c in steps] == pytest.approx(
        [1, 1, pi / 2 - 1, 2 - pi / 2, 1, pi / 2 - 1]
    )
    assert [bool(c.dwell) for c in steps] == [True, True, False, True, True, False]
    assert all(c.path.center == 1j and c.path.sweep > 0 for c in steps[1:3])
    assert rough_pecks(op, "finish-1", cmds) == cmds
    assert rough_pecks(op, "cleanup", cmds) == cmds
    with pytest.raises(Rejected, match="Too many"):
        rough_pecks(replace(op, rough_peck=0.00001), "contour-1", cmds)


@pytest.mark.parametrize("strategy", [Strategy.Z, Strategy.X, Strategy.CONTOUR])
def test_peck_stock_time_and_program(strategy):
    j = journal()
    op = replace(j.operations[0], strategy=strategy, rough=replace(j.operations[0].rough, rpm=120))
    ref = generate(replace(j, operations=(op,)))
    assert "rough_peck" not in dumps(ref.job)
    interval = 1.0 if strategy == Strategy.X else 4.0
    job = replace(j, operations=(replace(op, rough_peck=interval),))
    assert loads(dumps(job)) == job
    r = generate(job)
    listing = draft(r)
    assert replay(r, listing).max_boundary_bound_mm <= 0.0005
    assert boundary_bound(ref.stock.shape, r.stock.shape) <= 0.0005
    pauses = [i for i, h in enumerate(r.stock.history) if h.command.dwell]
    assert len(pauses) == listing.text.count("G4 P1.25 (Chip break)") > 0
    assert any(s.first <= i < s.stop and "face-" not in s.key for i in pauses for s in r.strokes)
    assert all(
        not any(s.first <= i < s.stop for i in pauses)
        for s in r.strokes
        if "/finish-" in s.key or "/cleanup" in s.key
    )
    clock = Timeline.build(r)
    assert clock.ends[-1] - Timeline.build(ref).ends[-1] == pytest.approx(1.25 * len(pauses))
    assert f"{len(pauses)} chip pauses" in setup(r)
    for i in pauses:
        assert clock.locate(clock.arrival(i) + 0.5) == (i, 1)
        assert listing.text.splitlines()[listing.motion_lines[i]] == "G4 P1.25 (Chip break)"
    with pytest.raises(ValueError, match="Chip break"):
        verify(r, replace(listing, text=listing.text.replace("G4 P1.25", "G4 P1", 1)))


def test_detach_keeps_peck_stations_and_air_permissions():
    from turning.manual import detach
    from turning.post import decode

    j = journal()
    job = replace(j, operations=(replace(j.operations[0], rough_peck=3.5),))
    plan = generate(job)
    fixed = loads(dumps(detach(job, plan, 0)))
    assert any(m.chip_pause for op in fixed.operations for m in op.moves)
    regenerated = generate(fixed)
    a, b = draft(plan), draft(regenerated)

    def pauses(result):
        return [
            (r.command.path.b, r.command.dwell) for r in result.stock.history if r.command.dwell
        ]

    assert pauses(plan) == pauses(regenerated)
    assert [row[1:] for row in decode(a.text)] == [row[1:] for row in decode(b.text)]
    assert replay(regenerated, b).max_boundary_bound_mm < 0.0005
