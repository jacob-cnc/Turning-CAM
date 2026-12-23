from dataclasses import replace

import pytest

from turning import kernel as k
from turning.domain import Block, Change, Family, Point, Units
from turning.examples import center_work, journal, twin_start
from turning.planner import generate, generate_cached
from turning.post import draft
from turning.replay import replay
from turning.report import setup
from turning.stock import Rejected


def compare(job, previous, expected):
    calls = []
    actual, history, count = generate_cached(
        job, previous, progress=lambda i, *args: calls.append(i)
    )
    assert count == expected
    assert calls == list(range(expected + 1, len(job.operations) + 1))
    fresh = generate(job)
    listing = draft(actual)
    assert listing == draft(fresh)
    assert setup(actual) == setup(fresh)
    assert actual.stroke_ranges == fresh.stroke_ranges
    assert actual.events == fresh.events
    assert actual.rough_skips == fresh.rough_skips
    assert actual.face_schedules == fresh.face_schedules
    assert [o for o, _ in actual.end_stock] == [o for o, _ in fresh.end_stock]
    for (_, a), (_, b) in zip(actual.end_stock, fresh.end_stock, strict=True):
        assert k.symmetric_area(a, b) < 1e-9
    assert replay(actual, listing) == replay(fresh, listing)
    return history


def test_suffix_and_boundary_metadata():
    j = center_work()
    _, old, n = generate_cached(j)
    assert not n
    a, b, c = j.operations
    edited = replace(j, operations=(a, b, replace(c, finish=replace(c.finish, rpm=432))))
    new = compare(edited, old, 2)
    assert old.raw.stock.history[0] is new.raw.stock.history[0]
    assert old.raw.stock.history[-1] is not new.raw.stock.history[-1]
    shortened = compare(replace(j, operations=(a, b)), new, 2)
    compare(j, shortened, 2)
    compare(
        replace(
            j,
            profiles=tuple(
                replace(p, name="Changed") if p.id == b.profile else p for p in j.profiles
            ),
        ),
        old,
        1,
    )
    compare(
        replace(
            j, tools=tuple(replace(t, name="Revised") if t.number == 3 else t for t in j.tools)
        ),
        old,
        2,
    )


def test_scope_edits_invalidate_from_first_use():
    j = journal()
    _, prior, _ = generate_cached(j)
    t = j.tools[0]
    for edit in (
        replace(j, units=Units.MM),
        replace(j, stock=replace(j.stock, rear=j.stock.rear - 1)),
        replace(j, clearance=replace(j.clearance, axial=2)),
        replace(j, tools=(replace(t, secondary=5.9),)),
        replace(j, profiles=(replace(j.profiles[0], divisions=()),)),
        replace(j, operations=(replace(j.operations[0], doc=1.25),)),
    ):
        assert generate_cached(edit, prior)[2] == 0
    with pytest.raises(Rejected):
        generate_cached(replace(j, tools=()), prior)
    compare(j, prior, 1)


def test_transfer_rebuilt_even_on_full_reuse():
    j = center_work()
    pos = Change(j.operations[1].id, 1, 1, 2, Point(14, 20))
    j = replace(j, changes=(pos,), change_position=Point(12, 16), park=Point(18, 25))
    routed, prior, _ = generate_cached(j)
    assert any(s.transfer for s in routed.strokes)
    assert not any(s.transfer for s in prior.raw.strokes)
    compare(replace(j, park=None, changes=()), prior, 3)
    with pytest.raises(Rejected) as err:
        generate_cached(replace(j, changes=(replace(pos, position=Point(-8, 3)),)), prior)
    assert err.value.diagnostic.stage == "change out"


def test_opaque_and_restored_pose_survive_append():
    j = journal()
    op = j.operations[0]
    custom = replace(op, id="raw", family=Family.BLOCK, block=Block("G1 X0", j.units))
    _, unknown, _ = generate_cached(replace(j, operations=(custom,)))
    with pytest.raises(Rejected, match="Restore stock"):
        generate_cached(replace(j, operations=(custom, op)), unknown)
    for gap in (0, 1):
        pose = Point(
            j.stock.front + j.clearance.axial + gap, j.stock.diameter / 2 + j.clearance.radial
        )
        restored = replace(
            custom,
            block=replace(
                custom.block, restored_pose=pose, restored_stock=j.stock, modes_confirmed=True
            ),
        )
        _, history, reuse = generate_cached(replace(j, operations=(restored,)), unknown)
        assert reuse == 0
        full = replace(j, operations=(restored, op))
        if gap:
            with pytest.raises(Rejected, match="pose"):
                generate_cached(full, history)
        else:
            compare(full, history, 1)


def test_thread_prefix_preserves_nominal_stock():
    j = twin_start()
    _, prior, _ = generate_cached(j)
    compare(j, prior, 1)


def test_changed_face_permission_keeps_prior_cut_only():
    from turning.geometry import resolve

    j = journal()
    op = j.operations[0]
    zones = resolve(j.profiles[0]).contour_owners()
    cap = replace(op, id="cap", zones=(zones["C"],))
    land = replace(op, face=False, zones=(zones["J"], zones["D"]), finish_edges=("J", "D"))
    full = replace(j, operations=(cap, land))
    _, cached, _ = generate_cached(full)
    # A changed first operation must never inherit the completed face stock.
    partial = replace(cap, finish_edges=("C",))
    invalid = replace(j, operations=(partial, land))
    with pytest.raises(Rejected, match="Outside stage permission") as first:
        generate_cached(invalid, cached)
    # The partially faced part on its own is valid. Resume it and reject the same cut.
    _, partial_history, _ = generate_cached(replace(j, operations=(partial,)))
    with pytest.raises(Rejected, match="Outside stage permission") as resumed:
        generate_cached(invalid, partial_history)
    d = resumed.value.diagnostic
    expected = first.value.diagnostic
    assert d.operation == land.id and d.curve == expected.curve and d.tool == expected.tool
    assert [key for key, _, _ in d.completed] == ["cap"]
    assert k.symmetric_area(expected.stock, d.stock) < 1e-9
    assert k.symmetric_area(expected.witness, d.witness) < 1e-9
    compare(full, cached, 2)


def test_reordering_identical_operator_events_stops_at_first_different_id():
    j = journal()
    op = j.operations[0]
    stop = replace(op, id="pause", family=Family.BLOCK, block=Block("M0", j.units))
    other = replace(stop, id="again")
    end = replace(stop, id="last")
    _, cached, _ = generate_cached(replace(j, operations=(op, stop, other, end)))
    compare(replace(j, operations=(op, other, stop, end)), cached, 1)
