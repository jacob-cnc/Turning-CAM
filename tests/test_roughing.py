from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Point, Role, Strategy, Vertex
from turning.engagement import sweep
from turning.examples import journal
from turning.planner import Clearance, generate, levels
from turning.post import draft
from turning.tooling import Body


@pytest.mark.parametrize("strategy", [Strategy.X, Strategy.CONTOUR])
def test_small_step(strategy):
    j = journal()
    r = generate(replace(j, operations=(replace(j.operations[0], strategy=strategy, doc=0.5),)))
    assert k.area(r.residuals[0][1]) == pytest.approx(0.8**2 * (1 - pi / 4), abs=1e-7)
    assert "G3 " in draft(r).text


def test_trim():
    center = -18 + 10j
    arc = k.Curve.rotate(-18 + 16j, center, -pi / 2)
    kept = k.face(
        [
            k.Curve(-32, -32 + 16j),
            k.Curve(-32 + 16j, arc.a),
            arc,
            k.Curve(arc.b, 10j),
            k.Curve(10j, 0),
            k.Curve(0, -32),
        ]
    )
    for d in levels(0.137 * 25.4, 0.05 * 25.4):
        left = 0.137 * 25.4 - d
        contour = k.offset(kept, 2 + left)
        c = next(
            c
            for c in k.boundary(contour)
            if c.center is not None and abs(c.center - center) < k.EPS
        )
        assert abs(c.a - center) == pytest.approx(8 + left)
        assert min(c.a.imag, c.b.imag) == pytest.approx(12 + left)
        assert k.area(k.common(k.offset(kept, left), sweep(Body((0j,), 2), c))) < 1e-7


def taper():
    j = journal()

    def v(z, r, name, cut=True):
        return Vertex(Point(z, r), Role.CONTOUR if cut else Role.BOUNDARY, id=name)

    p = replace(
        j.profiles[0],
        divisions=(),
        vertices=(
            v(0.4, 0, "A", False),
            v(0, 0, "B", False),
            v(0, 10, "C"),
            v(-6.35, 10, "D"),
            v(-15, 12.1625, "E"),
            v(-15, 13.6068, "F"),
            v(0.4, 13.6068, "G", False),
        ),
    )
    return replace(j, profiles=(p,), stock=replace(j.stock, diameter=27.2136, front=0.4))


def test_trial():
    j = taper()
    runs = []
    for strategy, cleanup, trial in [
        (Strategy.Z, False, False),
        (Strategy.Z, False, True),
        (Strategy.Z, True, False),
        (Strategy.CONTOUR, True, False),
    ]:
        op = replace(j.operations[0], finish=None, strategy=strategy, cleanup=cleanup)
        r = generate(replace(j, operations=(op,)), Clearance(trial_exit=trial))
        draft(r)
        runs.append(r)
        print(strategy, cleanup, trial, len(r.strokes), k.area(r.residuals[0][1]))
    assert [s.key for s in runs[3].strokes if "/correction-" in s.key] == [
        "turn/correction-1-1",
        "turn/correction-2-1",
    ]
    assert any("exit-" in s.key for s in runs[1].strokes)
    assert k.area(runs[0].stock.shape) > k.area(runs[1].stock.shape)
    assert k.symmetric_area(runs[2].stock.shape, runs[3].stock.shape) < 1e-7


@pytest.mark.parametrize("interrupt", [False, True])
def test_cleanup_rollback_discards_every_failed_span(interrupt):
    from types import SimpleNamespace

    from turning.planner import cleanup
    from turning.stock import StockState

    op = journal().operations[0]
    kept = k.box(0, 0, 1, 1)
    original = StockState(k.box(0, 0, 4, 1))
    b = SimpleNamespace(state=original, strokes=["prior"], barrier=True, pose=2j)

    def trace_at(extra):
        def trace(_key, _optional):
            if b.state is original:
                assert b.barrier and b.pose == 2j
            else:
                assert not b.barrier and b.pose is None
            b.barrier, b.pose = False, None
            b.state = StockState(k.box(0, 0, 1 + extra, 1))
            b.strokes.extend([(extra, 1), (extra, 2)])
            if interrupt and len(b.strokes) > 3:
                raise RuntimeError("Interrupted after correction")

        return trace

    if interrupt:
        with pytest.raises(RuntimeError, match="Interrupted after correction"):
            cleanup(b, op, kept, 0, 1, trace_at)
        assert b.state is original and b.barrier and b.pose == 2j
        assert b.strokes == ["prior"]
        return
    cleanup(b, op, kept, 0, 1, trace_at)
    assert not b.barrier and b.pose is None
    assert b.strokes == ["prior", (2, 1), (2, 2), (1, 1), (1, 2), (0, 1), (0, 2)]
    assert k.symmetric_area(b.state.shape, kept) == 0


def test_pre_consent_documents_never_opt_in():
    import json

    from turning.storage import dumps, loads

    j = journal()
    document = json.loads(dumps(j))
    del document["operations"][0]["allow_corrections"]
    assert loads(json.dumps(document)) == j
    del document["operations"][0]["cleanup"]
    with pytest.raises(ValueError, match="schema"):
        loads(json.dumps(document))


@pytest.mark.parametrize("reverse", [False, True])
def test_taper_without_a_cylindrical_land(reverse):
    from turning.examples import face_taper
    from turning.replay import replay
    from turning.stock import Rejected

    j = face_taper(reverse)
    r = generate(j)
    assert replay(r, draft(r)).difference_mm2 == 0
    op = j.operations[0]
    if reverse:
        assert any("/x-" in s.key for s in r.strokes)
        with pytest.raises(Rejected, match="Outside stage permission") as err:
            generate(replace(j, operations=(replace(op, strategy=Strategy.Z),)))
        assert err.value.witness is not None
        return
    # Projection of the normal offset onto the radial axis, using drawing dimensions.
    slope = (0.330 - 0.100) / 2 / 0.500
    floor = 0.050 * 25.4 + (0.4 + 0.127) / (1 + slope**2) ** 0.5
    radii = [
        rec.command.path.b.imag
        for s in r.strokes
        if "/rough-" in s.key
        for rec in r.stock.history[s.first : s.stop]
        if rec.command.label == "cut"
    ]
    assert radii == pytest.approx(
        [0.375 * 12.7 + 0.4 - i * 0.7 for i in range(1, 5)] + [floor], abs=k.EPS
    )


def test_profile_floor_detects_arc_interior_and_reports_collapsed_wall():
    from turning.planner import profile_floor
    from turning.stock import Rejected

    face = k.Curve(0, 5j)
    blend = k.Curve.rotate(5j, -1 + 5j, pi / 2)
    with pytest.raises(Rejected, match="No axial wall"):
        profile_floor((face, blend))
    wall = k.Curve.rotate(blend.b, -3 + 6j, -pi)
    assert profile_floor((face, blend, wall)) == pytest.approx(4)


@pytest.mark.parametrize("inside", [True, False])
def test_contour_after_facing_uses_live_front_and_skips_face_retrace(inside):
    from turning.examples import faced_bore
    from turning.longitudinal import limits
    from turning.replay import replay

    j = faced_bore() if inside else journal()
    op = replace(j.operations[0], strategy=Strategy.CONTOUR)
    result = generate(replace(j, operations=(op,)))
    assert replay(result, draft(result)).max_boundary_bound_mm < 0.001
    checked = 0
    for stroke in result.strokes:
        if "/contour-" not in stroke.key and "/correction-" not in stroke.key:
            continue
        history = result.stock.history[stroke.first : stroke.stop]
        stock_front = limits(history[0].before, 1)[1]
        assert stock_front < j.stock.front
        feed = [h.command for h in history if h.command.feed_motion]
        contact = stock_front + feed[0].tool.insert.support(-1)
        assert feed[0].path.a.real == pytest.approx(contact + j.clearance.approach)
        assert feed[0].path.b.real <= contact + j.clearance.cushion + k.EPS
        assert all(
            c.path.center is not None
            or c.path.a.real < contact - k.EPS
            or c.path.a.imag == pytest.approx(c.path.b.imag)
            for c in feed
        )
        assert all(not k.faces(h.removed) for h in history if not h.command.feed_motion)
        checked += 1
    assert checked


@pytest.mark.parametrize("strategy", [Strategy.X, Strategy.Z])
@pytest.mark.parametrize("unavailable", [False, True])
def test_counted_cleanup_is_one_trace(strategy, unavailable, monkeypatch):
    from types import SimpleNamespace

    from turning.planner import Stroke, cleanup
    from turning.stock import StockState

    job = journal()
    op = replace(job.operations[0], strategy=strategy, doc=None, count=2)
    kept = k.box(0, 0, 1, 1)
    b = SimpleNamespace(state=StockState(k.box(0, 0, 4, 1)), strokes=[], barrier=False, pose=None)

    def trace_at(extra):
        def trace(key, optional):
            assert extra == 0 and key == "cleanup" and optional
            b.strokes.append(Stroke(key, op.rough, 0, 1))
            b.state = StockState(kept)

        return trace

    if unavailable:

        def fail(*args):
            raise k.GeometryError("Cannot measure")

        monkeypatch.setattr(k, "offset", fail)
    cleanup(b, op, kept, 0, 1, trace_at)
    assert len(b.strokes) == 1
    if unavailable:
        assert b.strokes[0].engagement is None
    else:
        assert b.strokes[0].engagement[0] == pytest.approx((2, 4, 0, 1))
    assert b.state.shape is kept


@pytest.mark.parametrize("n", [1, 2, 3])
def test_counted_z_cleanup_replaces_last_straight_only(n):
    from turning.replay import replay

    j = journal()
    op = replace(j.operations[0], doc=None, count=n, cleanup=True)
    on = generate(replace(j, operations=(op,)))
    off = generate(replace(j, operations=(replace(op, cleanup=False),)))

    def straight(r):
        return [r.stock.history[s.first].command.path.b for s in r.strokes if "/rough-" in s.key]

    assert len(straight(off)) == n
    assert straight(on) == straight(off)[:-1]
    assert [s.key for s in on.strokes][-2:] == ["turn/cleanup", "turn/finish-1"]
    assert on.face_schedules == off.face_schedules
    listing = draft(on)
    assert f"Rough pass {n} - Rough cleanup" in listing.text
    assert replay(on, listing).max_boundary_bound_mm < 0.0005


def test_opt_in_shorter_cleanup_checks_exit_and_preserves_stock(monkeypatch):
    from turning import profile_links
    from turning.playback import Timeline
    from turning.replay import replay
    from turning.storage import dumps, loads

    j = journal()
    assert "trim_cleanup" not in dumps(j)
    changed = replace(j, operations=(replace(j.operations[0], trim_cleanup=True),))
    assert loads(dumps(changed)) == changed
    full = generate(j)
    fast = generate(changed)
    assert Timeline.build(full).ends[-1] - Timeline.build(fast).ends[-1] > 9
    assert k.symmetric_area(full.stock.shape, fast.stock.shape) < 1e-7
    assert replay(fast, draft(fast)).difference_mm2 < 1e-7
    stroke = next(s for s in full.strokes if s.key.endswith("/cleanup"))
    part = full.stock.history[stroke.first : stroke.stop]

    def obstruct(*args):
        raise k.GeometryError("transfer obstructed")

    monkeypatch.setattr(profile_links.StockState, "apply", obstruct)
    assert profile_links._trim_cleanup(part, 0.254) is part


@pytest.mark.parametrize(
    "depth,surfaces",
    [
        (0.5, (1.3375, 1.0875, 0.8375, 0.5875, 0.35725, 0.127)),
        (0.75, (1.2125, 0.8375, 0.48225, 0.127)),
    ],
)
def test_journal_corner_removal_fits_independent_normal_band(depth, surfaces):
    from math import hypot

    from turning.stock import Rejected

    # The journal drawing is the union of a long cylinder and the larger
    # shoulder behind Z-12.7. Inside the blank the distance to their union
    # increases monotonically in both Z and radius. Maxima occur on a boundary.
    def distance(p):
        shoulder = max(0, p.real + 12.7)
        land = hypot(max(0, p.real), max(0, p.imag - 3.175))
        return min(shoulder, land)

    def bound(edge, limit, start=0.0, end=1.0):
        # Distance to a fixed closed set changes by at most distance traveled.
        # Enclose the complete interval from its midpoint, including on arcs.
        middle = (start + end) / 2
        value = distance(edge.point(middle))
        assert value <= limit
        if value + (end - start) * edge.length / 2 <= limit:
            return
        assert end - start > 1e-9, "unresolved corner band"
        bound(edge, limit, start, middle)
        bound(edge, limit, middle, end)

    job = journal()
    op = replace(job.operations[0], strategy=Strategy.CONTOUR, doc=depth)
    result = generate(replace(job, operations=(op,)))
    cuts = [s for s in result.strokes if s.key.startswith(("turn/correction-", "turn/contour-"))]
    for stroke, offset in zip(cuts, surfaces, strict=True):
        records = result.stock.history[stroke.first : stroke.stop]
        (section,) = k.clip_line(records[-1].after, k.Curve(-5, -5 + 6j))
        assert section.b.imag == pytest.approx(3.175 + offset, abs=1e-7, rel=0)
        for record in records:
            for edge in k.boundary(record.removed):
                bound(edge, offset + depth)

    # Removing the first correction must expose material outside the band.
    with pytest.raises(Rejected) as caught:
        generate(replace(job, operations=(replace(op, cleanup=False),)))
    points = [edge.point(0.5) for edge in k.boundary(caught.value.witness)]
    assert max(map(distance, points)) > surfaces[1] + depth
