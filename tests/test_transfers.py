from dataclasses import replace

import pytest

from turning import kernel as k
from turning.domain import Block, Change, Family, Point, Units
from turning.examples import center_work, journal, manual_changes, tapped_hole
from turning.manual import append_job, detach
from turning.planner import generate
from turning.post import decode, draft, verify
from turning.replay import replay
from turning.report import setup
from turning.stock import Rejected
from turning.storage import dumps, loads
from turning.transfers import route, sites


def configured():
    j = center_work()
    return replace(
        j,
        change_position=Point(12, 16),
        park=Point(18, 25),
        changes=(Change(j.operations[1].id, 1, 1, 2, Point(14, 20)),),
    )


@pytest.mark.parametrize("u", list(Units))
def test_manual_swaps(u):
    job = replace(configured(), units=u)
    result = generate(loads(dumps(job)))
    loc = list(sites(result))
    assert [(s.previous, s.incoming, s.position, s.custom) for _, s in loc] == [
        (1, 2, Point(14, 20), True),
        (2, 3, Point(12, 16), False),
    ]
    sheet = setup(result)
    assert "Change T1 → T2" in sheet and "override" in sheet and "Final park" in sheet
    listing = draft(result)
    # A separate M0 would duplicate the controller's manual-change acknowledgement.
    lines = listing.text.splitlines()
    assert not any(word in ("M0", "M00") for line in lines for word in line.split())
    changes = [i for i, line in enumerate(lines) if line.endswith(" M6")]
    assert [lines[i] for i in changes] == ["T1 M6", "T2 M6", "T3 M6"]
    for i in changes:
        assert lines[i - 2] == "M5" and lines[i - 1].startswith("(TC_TOOL ")
        assert lines[i + 1] == "G43" and lines[i + 2].startswith("(ASSUME ")
    assert replay(result, listing).difference_mm2 == 0
    records = result.stock.history
    assert len(records) == 33
    assert records[0].command.path.a == 12 + 16j and records[-1].command.path.b == 18 + 25j
    for i, site in loc:
        boundary = result.strokes[i - 1].first
        assert result.strokes[i - 1].transfer == "change in"
        assert result.strokes[i - 2].transfer == "change out"
        for cmd, p in ((records[boundary - 1].command, "b"), (records[boundary].command, "a")):
            assert getattr(cmd.path, p) + cmd.tool.control == site.position.zx
    rows = list(decode(listing.text))
    for s in result.strokes:
        if s.transfer:
            for i in range(s.first, s.stop):
                assert rows[i][2:4] == (None, None)
                c = records[i].command.path
                assert c.a.real == c.b.real or c.a.imag == c.b.imag
                assert not k.faces(records[i].removed)
    assert not k.symmetric_area(records[-1].after, generate(center_work()).stock.shape)


def test_station_stale_order_and_unreachable_change():
    job = configured()
    stale = replace(job.changes[0], previous=5)
    with pytest.raises(Rejected, match="stale"):
        generate(replace(job, changes=(stale,)))
    with pytest.raises(ValueError, match="Duplicate change"):
        dumps(replace(job, changes=job.changes * 2))
    with pytest.raises(Rejected) as error:
        generate(replace(job, changes=(replace(job.changes[0], position=Point(-8, 3)),)))
    d = error.value.diagnostic
    assert d.operation == job.operations[0].id and d.stage == "change out" and d.tool == 1
    assert d.witness and d.stock
    assert generate(job).stock.shape is not None


def test_alternate_axis_order_and_no_diagonal():
    record = generate(center_work()).stock.history[0]
    # From a centered position ahead of stock, Z-first would plunge into it.
    legs = route(record.before, record.command.tool, complex(5), complex(-8, 20), "change out")
    assert [r.command.path.b for r in legs] == [5 + 20j, -8 + 20j]
    with pytest.raises(Rejected):
        route(record.before, record.command.tool, complex(5), complex(-8, 0), "change out")


def test_same_t_no_interstage_swap_and_detach_replans():
    job = replace(journal(), change_position=Point(8, 11), park=Point(12, 14))
    r = generate(job)
    assert not list(sites(r))
    assert [s.transfer for s in r.strokes if s.transfer] == ["change in", "park"]
    d = draft(r)
    assert d.text.count(" M6") == 1
    fixed = detach(job, r, 0)
    count = sum(s.stop - s.first for s in r.strokes if not s.transfer)
    assert sum(len(o.moves) - 1 for o in fixed.operations) == count
    assert any(h.command.label == "diagonal retract" for h in r.stock.history)
    new = draft(generate(fixed))
    assert [x[1:] for x in decode(d.text)] == [x[1:] for x in decode(new.text)]


def test_replay_requires_matching_modal_events():
    r = generate(configured())
    d = draft(r)
    for original, replacement in [
        ("T2 M6", "T1 M6"),
        ("G43", "M5"),
        ("M5", "G43"),
        ("TC_TOOL T3", "TC_TOOL T5"),
        ("S500 M3", "S510 M3"),
    ]:
        with pytest.raises(ValueError, match="sequence"):
            verify(r, replace(d, text=d.text.replace(original, replacement, 1)))


def test_manual_changes_bushing():
    job = manual_changes()
    r = generate(job)
    # Seven intermediate bore returns plus both station detours are gone.
    assert len(list(sites(r))) == 5 and len(r.stock.history) == 206
    assert replay(r, draft(r)).difference_mm2 == 0
    assert "Material under blade" in setup(r)
    for i, site in sites(r):
        before, after = r.stock.history[r.strokes[i - 1].first - 1 : r.strokes[i - 1].first + 1]
        assert abs(before.command.path.b + before.command.tool.control - site.position.zx) < k.EPS
        assert abs(after.command.path.a + after.command.tool.control - site.position.zx) < k.EPS


def test_changes_around_synchronized_tool():
    j = replace(tapped_hole(), change_position=Point(10, 20), park=Point(12, 20))
    r = generate(j)
    assert replay(r, draft(r)).tap_cycles == 1
    assert r.strokes[-1].transfer == "park"


def test_opaque_terminal_block_cannot_invent_park():
    j = configured()
    end = replace(
        j.operations[-1], family=Family.BLOCK, id="end", block=Block("M100", j.units), finish=None
    )
    with pytest.raises(Rejected, match="park"):
        generate(replace(j, operations=(*j.operations, end)))
    standard = replace(end, block=Block("M0", j.units))
    r = generate(replace(j, operations=(*j.operations, standard)))
    assert r.events[0][0] == len(r.strokes)
    assert replay(r, draft(r)).difference_mm2 == 0


def test_overrides_follow_appended_operation():
    j = configured()
    combined = append_job(j, j)
    assert combined.changes[-1].operation == combined.operations[4].id
    assert combined.changes[-1].operation != j.changes[0].operation
    with pytest.raises(ValueError, match="overrides"):
        detach(j, generate(j), 1)


def test_repeated_pair_in_early_face_rough_and_finish():
    job = journal()
    op = job.operations[0]
    op = replace(op, finish=replace(op.finish, tool=2), early_face=True)
    default, override = Point(10, 16), Point(12, 18)
    result = generate(
        replace(
            job,
            tools=(*job.tools, replace(job.tools[0], number=2)),
            operations=(op,),
            change_position=default,
            changes=(Change(op.id, 3, 1, 2, override),),
        )
    )
    assert [(s.previous, s.incoming, s.position) for _, s in sites(result)] == [
        (1, 2, default),
        (2, 1, default),
        (1, 2, override),
    ]
    assert replay(result, draft(result)).difference_mm2 == 0


@pytest.mark.parametrize("stop,invalid", [(1, False), (2, False), (2, True)])
def test_rejected_operation_retains_only_completed_stock_views(monkeypatch, stop, invalid):
    from turning import planner

    job = configured()
    expected = generate(job)
    if invalid:
        # An override in the completed portion can no longer be routed.
        job = replace(job, changes=(replace(job.changes[0], position=Point(-2, 4)),))
    original = planner._operation

    def fail_after_commit(builder, op, profiles):
        original(builder, op, profiles)
        if op == job.operations[stop]:
            raise Rejected("late rejection")

    monkeypatch.setattr(planner, "_operation", fail_after_commit)
    with pytest.raises(Rejected, match="late rejection") as caught:
        generate(job)
    d = caught.value.diagnostic
    assert d.operation == job.operations[stop].id
    if invalid:
        assert not d.completed
        return
    assert [key for key, _, _ in d.completed] == [op.id for op in job.operations[:stop]]
    for key, stock, residual in d.completed:
        assert k.symmetric_area(stock, dict(expected.end_stock)[key]) < 1e-7
        assert k.symmetric_area(residual, dict(expected.residuals)[key]) < 1e-7


@pytest.mark.parametrize(
    "stage,radius,count",
    [
        ("change out", 2, 1),
        ("change in", 0, 2),
        ("park", 6, 3),
    ],
)
def test_unreachable_transfer_retains_only_completed_operations(stage, radius, count):
    job = configured()
    expected = generate(job)
    target = Point(-8, radius)
    if stage == "park":
        job = replace(job, park=target)
    else:
        # The pilot can return from the center of its bore. The larger reamer
        # cannot start there. Off axis the pilot itself cannot reach the station.
        change = Change(job.operations[2].id, 1, 2, 3, target)
        job = replace(job, changes=(*job.changes, change))
    with pytest.raises(Rejected) as caught:
        generate(job)
    d = caught.value.diagnostic
    assert d.stage == stage and d.witness and d.stock
    assert [key for key, _, _ in d.completed] == [op.id for op in job.operations[:count]]
    for key, stock, residual in d.completed:
        assert not k.symmetric_area(stock, dict(expected.end_stock)[key])
        assert not k.symmetric_area(residual, dict(expected.residuals)[key])


def test_stale_diagnostic_distinguishes_no_swaps_from_unknown():
    j = configured()
    only = replace(j, operations=j.operations[:1])
    with pytest.raises(Rejected, match="Removed toolpath") as failure:
        generate(only)
    assert failure.value.diagnostic.change_keys == ()
    assert failure.value.diagnostic.operation == j.operations[1].id
    assert Rejected("Unrelated").diagnostic.change_keys is None


def test_switching_face_order_only_invalidates_the_repeated_swap():
    j = journal()
    op = j.operations[0]
    op = replace(op, finish=replace(op.finish, tool=2), early_face=True)
    first = Change(op.id, 1, 1, 2, Point(11, 17))
    last = Change(op.id, 3, 1, 2, Point(12, 18))
    j = replace(
        j,
        operations=(op,),
        tools=(*j.tools, replace(j.tools[0], number=2)),
        change_position=Point(10, 16),
        park=Point(13, 19),
        changes=(first, last),
    )
    assert [s.key for _, s in sites(generate(j)) if s.custom] == [first.key, last.key]
    later = replace(j, operations=(replace(op, early_face=False),))
    with pytest.raises(Rejected, match="change 3") as err:
        generate(loads(dumps(later)))
    assert err.value.diagnostic.change_keys == (first.key,)
    corrected = generate(replace(later, changes=(first,)))
    assert [(s.position, s.custom) for _, s in sites(corrected)] == [(first.position, True)]
    assert replay(corrected, draft(corrected)).difference_mm2 == 0
