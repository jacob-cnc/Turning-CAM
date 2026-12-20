from dataclasses import replace

import pytest

from turning.controller import add, renumber, review, sync_diagnostic
from turning.domain import Block, Family, Motion, Point, Units
from turning.examples import journal
from turning.geometry import resolve
from turning.manual import append_job
from turning.planner import generate
from turning.post import draft
from turning.stock import Rejected
from turning.storage import dumps, loads


def test_manual():
    j = journal()
    quick = replace(
        j.operations[0],
        family=Family.QUICK,
        rough=None,
        moves=(Motion(Point(2, 5)), Motion(Point(2, 4), True), Motion(Point(0, 4))),
    )
    j = replace(j, operations=(quick,))
    r = generate(loads(dumps(j)))
    assert r.stock.history[-1].command.path.b == 0.8 + 4.8j
    with pytest.raises(Rejected, match="Travel"):
        generate(
            replace(
                j,
                operations=(
                    replace(quick, moves=(*quick.moves[:-1], replace(quick.moves[-1], rapid=True))),
                ),
            )
        )


def test_blocks():
    from turning.report import setup

    j = journal()
    o = j.operations[0]
    b = replace(o, id="b", family=Family.BLOCK, block=Block("M0", Units.IN))
    other = replace(b, id="other")
    r = generate(replace(j, operations=(b, other, o)))
    assert draft(r).text.count("; | M0") == 2
    unknown = replace(b, block=Block("G1 X0", Units.IN))
    assert generate(replace(j, operations=(unknown,))).stock.shape is None
    with pytest.raises(Rejected, match="Restore stock"):
        generate(replace(j, operations=(unknown, o)))
    with pytest.raises(Rejected, match="Inactive"):
        generate(replace(j, units=Units.MM, operations=(unknown,)))
    pose = Point(j.stock.front + 1.27, j.stock.diameter / 2 + 1.27)
    restored = replace(
        unknown,
        block=replace(
            unknown.block, restored_stock=j.stock, restored_pose=pose, modes_confirmed=True
        ),
    )
    result = generate(replace(j, operations=(restored, o)))
    assert result.stock.shape is not None
    assert "Declared work position   XØ0.475   Z0.065 in" in setup(result)
    assert "Declared envelope   Blank Ø0.375" in setup(result)
    pending = replace(restored, block=replace(restored.block, modes_confirmed=False))
    assert "Declared" not in setup(generate(replace(j, operations=(pending,))))


def test_advisories():
    j = journal()
    code = draft(generate(j)).text
    assert not review(code, Units.IN, j.tools)
    assert not review("T1 M6 (G21)", Units.IN, ())
    assert len(review(code, Units.MM, ())) == 2
    assert "T1" in review(code, Units.IN, [replace(j.tools[0], primary=4)])[0]
    assert "Mixed" in review("G20 G21", Units.IN, ())[0]
    with pytest.raises(ValueError):
        add(j.tools, j.tools[0])
    assert renumber(j.tools, 1, 7)[0].number == 7 and j.tools[0].number == 1
    assert "Reduce" in sync_diagnostic("Z", "thread", True)
    assert "Reduce" not in sync_diagnostic("X", "thread", False)


def test_append():
    j = journal()
    part = replace(
        j, operations=(replace(j.operations[0], zones=(next(iter(resolve(j.profiles[0]).zones)),)),)
    )
    result = append_job(j, part)
    assert resolve(result.profiles[-1]).select(result.operations[-1].zones)
    with pytest.raises(ValueError, match="occupied"):
        append_job(j, replace(j, tools=(replace(j.tools[0], q=1),)))


def test_same_tool_recovery_replay():
    from turning.replay import replay

    j = journal()
    op = j.operations[0]
    first = replace(
        op,
        id="prior",
        family=Family.QUICK,
        rough=None,
        moves=(Motion(Point(5, 8)), Motion(Point(4, 8), True)),
    )
    pose = Point(j.stock.front + 1.27, j.stock.diameter / 2 + 1.27)
    block = replace(
        op,
        id="restore",
        family=Family.BLOCK,
        rough=None,
        finish=None,
        block=Block("M100", j.units, pose, j.stock, True),
    )
    r = generate(replace(j, operations=(first, block, op)))
    listing = draft(r)
    assert listing.text.count("T1 M6") == 1
    assert listing.text.count("(ASSUME ") == 2
    evidence = replay(r, listing)
    assert evidence.movement_count == len(r.stock.history)
    assert "unverified" in evidence.limitation


def detached_pair(job, index):
    from turning import kernel as k
    from turning.manual import detach
    from turning.post import decode
    from turning.replay import replay

    source = generate(job)
    fixed = loads(dumps(detach(job, source, index)))
    result = generate(fixed)
    before, after = draft(source), draft(result)
    for old, new in zip(decode(before.text), decode(after.text), strict=True):
        assert old[1:4] == new[1:4]
        a, b = old[4], new[4]
        # Native peck expansion uses repeated subtraction instead of explicit decimals.
        assert abs(a.a - b.a) < 1e-10 and abs(a.b - b.b) < 1e-10
        assert a.center == b.center and a.sweep == b.sweep
    assert replay(result, after).difference_mm2 == 0
    assert not k.faces(k.subtract(source.stock.shape, result.stock.shape))
    assert not k.faces(k.subtract(result.stock.shape, source.stock.shape))
    return fixed, result


@pytest.mark.parametrize("side", ["OD", "ID", "face"])
def test_fixed_blade_path(side):
    from turning.examples import profile_groove

    job = profile_groove(side)
    fixed, result = detached_pair(job, len(job.operations) - 1)
    moves = [m for op in fixed.operations for m in op.moves]
    assert sum(m.center is not None for m in moves) == 12
    assert sum(m.air_only for m in moves) == 7
    assert all(
        rec.command.feed_motion
        for rec in result.stock.history
        if rec.command.label == "feed return"
    )


def test_fixed_profile_stages():
    from turning.manual import detach
    from turning.report import setup

    job = journal()
    fixed, result = detached_pair(job, 0)
    a, b = fixed.operations
    assert a.finish == job.operations[0].rough and b.finish == job.operations[0].finish
    assert draft(result).text.count("T1 M6") == 1
    assert "fixed moves" in setup(result)
    with pytest.raises(ValueError, match="current job"):
        detach(job, result, 0)
    with pytest.raises(ValueError, match="original form"):
        detach(fixed, result, 0)
    row = next(i + 1 for i, r in enumerate(result.stock.history) if r.command.feed_motion)
    bad = replace(
        a, moves=tuple(replace(m, air_only=True) if i == row else m for i, m in enumerate(a.moves))
    )
    with pytest.raises(Rejected, match="Travel"):
        generate(replace(fixed, operations=(bad, b)))


def test_fixed_center_pecks_and_restrictions():
    from pathlib import Path

    from turning.manual import detach

    job = loads((Path(__file__).resolve().parents[1] / "examples" / "center.json").read_text())
    spot, pilot, ream = job.operations
    job = replace(job, operations=(spot, replace(pilot, cycle83=True), ream))
    assert "G83 " in draft(generate(job)).text
    fixed, result = detached_pair(job, 1)
    assert "G83 " not in draft(result).text
    assert fixed.operations[0] == spot and fixed.operations[-1] == ream
    with pytest.raises(ValueError, match="original form"):
        detach(fixed, result, 2)
    op = fixed.operations[1]
    for point, message in [(Point(-2, 1), "center"), (Point(-999, 0), "reach")]:
        bad = replace(op, moves=(op.moves[0], Motion(point)))
        with pytest.raises(Rejected, match=message):
            generate(replace(fixed, operations=(spot, bad)))


def test_fixed_partial_profile_keeps_its_zone_and_neighbor():
    job = journal()
    op = job.operations[0]
    owners = resolve(job.profiles[0]).contour_owners()
    cap = replace(op, id="cap", zones=(owners["C"],))
    land = replace(
        op, id="cap/land", face=False, zones=(owners["J"], owners["D"]), finish_edges=("J", "D")
    )
    job = replace(job, operations=(cap, land))
    fixed, _ = detached_pair(job, 1)
    assert fixed.operations[0] == cap
    assert all(o.zones == land.zones for o in fixed.operations[1:])
    with pytest.raises(Rejected, match="permission"):
        generate(
            replace(
                fixed,
                operations=(cap, *(replace(o, zones=cap.zones) for o in fixed.operations[1:])),
            )
        )


def test_standard_events_and_untrusted_coolant():
    from turning.domain import Event
    from turning.replay import replay
    from turning.report import setup

    j = journal()
    op = j.operations[0]
    events = tuple(
        replace(
            op,
            id=event.value,
            name=event.title,
            family=Family.BLOCK,
            rough=None,
            finish=None,
            block=Block(event.value, Units.IN, event=event),
        )
        for event in Event
    )
    job = replace(j, units=Units.MM, operations=(*events, op, replace(events[-1], id="second")))
    result = generate(loads(dumps(job)))
    listing = draft(result)
    assert len(result.events) == 6 and listing.text.count("; | M9") == 2
    assert replay(result, listing).difference_mm2 == 0
    assert "Flood on (M8)" in setup(result)
    assert not any(line.startswith(("M7", "M8", "M9")) for line in listing.text.splitlines())
    raw = replace(events[3], block=Block("M8", Units.IN))
    with pytest.raises(Rejected, match="Restore stock"):
        generate(replace(j, operations=(raw, op)))
    with pytest.raises(Rejected, match="Inactive"):
        generate(replace(j, units=Units.MM, operations=(raw, op)))
    for text in ("M8 G0 Z0", "M9"):
        bad = replace(raw, block=Block(text, Units.IN, event=Event.FLOOD_ON))
        with pytest.raises(ValueError, match="EVENT"):
            dumps(replace(j, operations=(bad, op)))


def test_retain_incoming_after_removal_only_declaration():
    from turning.manual import detach
    from turning.replay import replay
    from turning.report import setup

    j = journal()
    fixed = detach(j, generate(j), 0)
    first, last = fixed.operations
    pose = last.moves[0].end
    assert first.moves[-1].end == pose
    routine = replace(
        j.operations[0],
        id="call",
        name="Deburr",
        family=Family.BLOCK,
        rough=None,
        finish=None,
        block=Block("o<deburr> call", j.units, pose, modes_confirmed=True, keep_incoming=True),
    )
    job = replace(fixed, operations=(first, routine, replace(routine, id="repeat"), last))
    result = generate(loads(dumps(job)))
    idx = result.strokes[1].first
    assert result.stock.history[idx - 1].after is result.stock.history[idx].before
    assert setup(result).count("incoming stock retained") == 2
    assert setup(result).count("Declared work position") == 2
    assert "Declared envelope" not in setup(result)
    assert "unverified" in replay(result, draft(result)).limitation
    bad = replace(routine, block=replace(routine.block, restored_pose=Point(0, 1)))
    with pytest.raises(Rejected, match="pose"):
        generate(replace(job, operations=(first, bad, last)))
    unknown = replace(routine, id="opaque", block=routine.block.unconfirmed())
    with pytest.raises(Rejected, match="known incoming"):
        generate(replace(job, operations=(unknown, routine, last)))
    with pytest.raises(ValueError, match="RECOVERY"):
        dumps(
            replace(
                job,
                operations=(replace(routine, block=replace(routine.block, modes_confirmed=False)),),
            )
        )


@pytest.mark.parametrize("text", ["(py, example)", ";pyrun, example", "(pyreload)"])
def test_active_comment_requires_recovery(text):
    job = journal()
    op = job.operations[0]
    raw = replace(
        op, id="raw", family=Family.BLOCK, rough=None, finish=None, block=Block(text, job.units)
    )
    with pytest.raises(Rejected, match="Restore stock"):
        generate(replace(job, operations=(raw, op)))


def test_fixed_group_removal_after_pecks_transfers_and_recovery():
    from turning import kernel as k
    from turning.domain import Operation
    from turning.manual import detach
    from turning.remaining import changes
    from turning.report import setup

    job = journal()
    job = replace(
        job,
        change_position=Point(8, 11),
        park=Point(12, 14),
        operations=(replace(job.operations[0], rough_peck=2),),
    )
    original = generate(job)
    fixed = detach(job, original, 0)
    rough, finish = fixed.operations
    routine = Operation(
        "Check",
        "journal",
        None,
        None,
        family=Family.BLOCK,
        block=Block(
            "o<deburr> call",
            job.units,
            finish.moves[0].end,
            modes_confirmed=True,
            keep_incoming=True,
        ),
    )
    result = generate(replace(fixed, operations=(rough, routine, finish)))
    assert [s.transfer for s in result.strokes if s.transfer] == ["change in", "park"]
    views = changes(result)
    assert routine.id not in views
    total = 0
    sheet = setup(result)
    for op, n in [(rough, 21), (finish, 5)]:
        v = views[op.id].quick
        assert len(v.cuts) == n
        assert v.feeds == sum(not m.rapid for m in op.moves[1:])
        assert v.message(job.units, True).splitlines()[-1] in sheet
        for row, shape in v.cuts:
            move = op.moves[row - 1]
            assert not move.rapid and not move.air_only
            assert not k.faces(k.subtract(shape, v.zone))
            total += k.area(shape)
    assert "4–7, 12–19, 23–30, 38" in sheet and "4–8" in sheet
    assert total == pytest.approx(
        k.area(original.stock.history[0].before) - k.area(result.stock.shape)
    )
    assert "0.03041748 in²" in sheet
    assert "19.62" in views[rough.id].quick.message(Units.MM, False)
