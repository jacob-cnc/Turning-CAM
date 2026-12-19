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
    assert generate(replace(j, operations=(restored, o))).stock.shape is not None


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
