from dataclasses import replace
from math import hypot

import pytest

from turning import kernel as k
from turning.domain import FormType
from turning.examples import twin_start
from turning.geometry import stock_face
from turning.planner import generate
from turning.post import draft, verify
from turning.stock import Rejected, Sync
from turning.threading import contour, depths


def test_twin():
    j = twin_start()
    op = j.operations[0]
    j = replace(j, operations=(replace(op, thread=replace(op.thread, entry=7)),))
    r = generate(j)
    assert k.symmetric_area(r.stock.shape, stock_face(j.stock)) < 1e-7
    passes = [rec.command for rec in r.stock.history if rec.command.label == "thread"]
    assert len(passes) == 14
    for i, c in enumerate(passes):
        assert c.path.a.real == 7 and c.path.b.real == -25.4
        assert (c.sync.phase + 360 * 7 / c.sync.lead) % 360 == pytest.approx(180 * (i // 7))
    listing = draft(r)
    assert listing.text.count("(SYNC ") == 28
    with pytest.raises(ValueError):
        verify(r, replace(listing, text=listing.text.replace("K0.125", "K0.126")))


@pytest.mark.parametrize("form", list(FormType))
def test_forms(form):
    t = replace(
        twin_start().operations[0].thread,
        form=form,
        taper=1 / 16 if form == FormType.NPT else 0,
        angle={FormType.ACME: 29, FormType.TRAPEZOID: 30}.get(form, 60),
    )
    edges = contour(t, False)
    assert abs(edges[-1].b.imag - (10 + t.taper * 12.7)) < 1e-7
    assert depths(t, 1)[-2:] == (0.9, 0.9)
    assert depths(replace(t, equal_depth=True))[0] == pytest.approx(0.15)
    with pytest.raises(Rejected):
        contour(replace(t, pitch_diameter=t.diameter + 1), False)
    assert Sync(2, 0, False).distance(k.Curve(0, -1 + 1j / 32)) == pytest.approx(
        2 * hypot(1, 1 / 32)
    )


@pytest.mark.parametrize("internal", [False, True])
def test_nominal_thread_preparation(internal):
    from turning.examples import bore_thread

    j = bore_thread() if internal else twin_start()
    for dia, reason in (
        (19.9, "Prepare" if internal else "Missing material"),
        (20.1, "Missing material" if internal else "Prepare"),
    ):
        blank = replace(j.stock, **{"pilot_diameter" if internal else "diameter": dia})
        with pytest.raises(Rejected, match=reason) as issue:
            generate(replace(j, stock=blank))
        assert k.faces(issue.value.witness)
    op = j.operations[0]
    with pytest.raises(Rejected, match="selected zone"):
        generate(replace(j, operations=(replace(op, thread=replace(op.thread, depth=1.02)),)))


def test_partial_pitch_and_preview_limit():
    t = twin_start().operations[0].thread
    t = replace(t, z_end=-1.5 * t.pitch)
    edges = contour(t, False)
    assert edges[-1].b == pytest.approx(complex(t.z_end, t.diameter / 2 - t.depth))
    assert all(e.a.real > e.b.real >= t.z_end for e in edges)
    with pytest.raises(Rejected, match="pitches"):
        contour(replace(t, z_end=-10001 * t.pitch), False)


@pytest.mark.parametrize("form", list(FormType))
def test_all_forms_posted_and_reswept(form):
    from turning.domain import Units
    from turning.examples import bore_thread, tapered_thread
    from turning.replay import replay

    j = tapered_thread() if form == FormType.NPT else bore_thread()
    op = j.operations[-1]
    t = j.tools[-1]
    angle = {FormType.ACME: 29, FormType.TRAPEZOID: 30, FormType.CUSTOM: 54}.get(form, 60)
    thread = replace(op.thread, form=form, starts=3, passes=2, angle=angle, entry=7)
    op = replace(op, thread=thread, spring=1)
    tool = replace(t, included=angle, mount=90 - angle / 2)
    j = replace(j, tools=(*j.tools[:-1], tool), operations=(*j.operations[:-1], op))
    result = generate(j)
    records = result.stock.history
    for unit in Units:
        plan = replace(result, job=replace(j, units=unit))
        evidence = replay(plan, draft(plan))
        assert evidence.sync_segments == 18
        assert evidence.max_registration_error_mm < 1e-7
        assert evidence.max_thread_depth_error_mm < 1e-7
        assert evidence.difference_mm2 is None
    if form == FormType.NPT:
        # The preparation stroke runs before the nominal thread feature.
        assert k.area(result.stock.shape) < k.area(stock_face(j.stock))
        assert k.symmetric_area(result.stock.shape, result.end_stock[0][1]) == 0
        assert result.strokes[0].first == 0
        assert k.faces(records[0].removed)
        root = records[-3].command.path
        slope = thread.taper / 2
        radius = thread.diameter / 2 - thread.depth - thread.z_end * slope
        assert (root.b.imag - radius) / hypot(1, slope) == pytest.approx(tool.nose)
    else:
        assert k.symmetric_area(result.stock.shape, stock_face(j.stock)) == 0
    if form == FormType.ACME:
        with pytest.raises(Rejected, match="opposite-wall"):
            generate(replace(j, tools=(replace(tool, ic=6.35, primary=4, secondary=4),)))


def test_registration_rejects_consistent_but_wrong_planner_phase():
    from turning.replay import replay

    j = twin_start()
    plan = generate(j)
    records = list(plan.stock.history)
    cut = records[1].command
    records[1] = replace(records[1], command=replace(cut, sync=replace(cut.sync, phase=90)))
    bad = replace(plan, stock=replace(plan.stock, history=tuple(records)))
    # Draft and internal motion agree with one another, but fail the job datum.
    with pytest.raises(k.GeometryError, match="phase|Phase"):
        replay(bad, draft(bad))


def test_replay_does_not_skip_work_after_threads():
    from turning.domain import Family, Motion, Point
    from turning.replay import replay

    j = twin_start()
    op = j.operations[0]
    thread = replace(op, thread=replace(op.thread, starts=1, passes=1), spring=0)
    pose = Point(
        thread.thread.entry + thread.thread.z_start, thread.thread.diameter / 2 + j.clearance.radial
    )
    next_move = replace(
        op,
        id="after",
        family=Family.QUICK,
        thread=None,
        spring=0,
        moves=(Motion(pose), Motion(Point(pose.z + 2, pose.r), True)),
    )
    r = generate(replace(j, operations=(thread, next_move)))
    assert replay(r, draft(r)).sync_segments == 2
    # Even with correct commands, a fictitious valley in the final stock
    # must make end-to-end replay fail.
    broken = replace(
        r, stock=replace(r.stock, shape=k.subtract(r.stock.shape, k.box(-5, 9.5, -4, 11)))
    )
    with pytest.raises(k.GeometryError, match="final stock"):
        replay(broken, draft(broken))


@pytest.mark.parametrize("fault", ["shallow", "entry", "end", "spring", "rpm", "insert"])
def test_replay_measures_thread_depth_independently_of_the_planned_path(fault):
    from turning.replay import replay
    from turning.report import setup

    job = twin_start()
    op = job.operations[0]
    op = replace(op, thread=replace(op.thread, passes=2, equal_depth=True), spring=1)
    plan = generate(replace(job, operations=(op,)))
    if fault == "shallow":
        proof = replay(plan, draft(plan))
        assert proof.max_thread_depth_error_mm < 1e-7
        assert "Maximum radial thread depth error" in setup(plan, proof)
    if fault == "rpm":
        stroke = plan.strokes[0]
        change = replace(stroke, settings=replace(stroke.settings, rpm=stroke.settings.rpm + 1))
        bad = replace(plan, strokes=(change, *plan.strokes[1:]))
    elif fault == "insert":
        tools = tuple(replace(tool, nose=tool.nose + 0.001) for tool in job.tools)
        bad = replace(plan, job=replace(plan.job, tools=tools))
    else:
        records = list(plan.stock.history)
        start = plan.strokes[-1 if fault == "spring" else 0].first
        # Make adjacent legs agree. Program and path now describe the same wrong cut.
        a = 0 if fault == "end" else 0.02j
        b = 0 if fault == "entry" else 0.02j
        for i, (da, db) in enumerate(((0, a), (a, b), (b, 0)), start):
            rec = records[i]
            original = rec.command.path
            path = replace(original, a=original.a + da, b=original.b + db)
            records[i] = replace(rec, command=replace(rec.command, path=path))
        bad = replace(plan, stock=replace(plan.stock, history=tuple(records)))
    listing = draft(bad)
    reason = "tool or speed" if fault in ("insert", "rpm") else "radial depth differs"
    with pytest.raises(k.GeometryError, match=reason):
        replay(bad, listing)


def test_sync_ownership_comes_from_authored_operation_ranges():
    from turning.examples import tapered_thread
    from turning.replay import replay

    plan = generate(tapered_thread())
    assert len(plan.stroke_ranges) == 2
    (_, end), (_, stop) = plan.stroke_ranges
    # The display keys still name the thread. Its first stroke was assigned to preparation.
    wrong = replace(plan, stroke_ranges=((0, end + 1), (end + 1, stop)))
    with pytest.raises(k.GeometryError, match="Unexpected synchronized operation"):
        replay(wrong, draft(wrong))
    gap = replace(plan, stroke_ranges=((0, end), (end + 1, stop)))
    with pytest.raises(k.GeometryError, match="Invalid operation stroke range"):
        replay(gap, draft(gap))


@pytest.mark.parametrize("left", [False, True])
def test_thread_spindle_matches_hand_including_infeed(left):
    from turning.examples import bore_thread
    from turning.replay import replay
    from turning.report import setup

    j = bore_thread()
    op = j.operations[0]
    op = replace(op, thread=replace(op.thread, left=left))
    r = generate(replace(j, operations=(op,)))
    listing = draft(r)
    expected, other = ("M4", "M3") if left else ("M3", "M4")
    assert listing.text.count(f"S180 {expected}") == len(r.strokes)
    assert f"Draft assumes {expected}" in setup(r)
    assert replay(r, listing).sync_segments == 2 * len(r.strokes)
    with pytest.raises(ValueError, match="spindle sequence"):
        verify(r, replace(listing, text=listing.text.replace(expected, other, 1)))

    # Even if the emitted drive and pullout agree with one another, the
    # authored hand must be checked separately.
    records = list(r.stock.history)
    for i, rec in enumerate(records):
        cmd = rec.command
        if cmd.sync:
            records[i] = replace(rec, command=replace(cmd, sync=replace(cmd.sync, left=not left)))
    with pytest.raises(ValueError, match="spindle sequence"):
        draft(replace(r, stock=replace(r.stock, history=tuple(records))))
