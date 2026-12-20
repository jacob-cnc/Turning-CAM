from dataclasses import replace
from math import pi, sqrt

import pytest

from turning import kernel as k
from turning.domain import Kind, Point, Profile, Role, Strategy, Vertex
from turning.examples import bushing
from turning.geometry import corner
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected


def make(inside, rounded, delta, strategy=Strategy.Z):
    j = bushing()
    side = -1 if inside else 1
    r = 9 if inside else 16
    rim = 6 if inside else 20
    job = replace(j, stock=replace(j.stock, front=0, pilot_diameter=12 if inside else 0))
    points = [(2, rim), (2, r - side * 2), (delta, r - side * 2), (delta, r), (-10, r), (-10, rim)]
    p = Profile(
        "Opening",
        tuple(
            Vertex(Point(z, y), Role.CONTOUR if i in (2, 3, 4, 5) else Role.BOUNDARY, id=str(i))
            for i, (z, y) in enumerate(points)
        ),
        id="open",
    )
    p = corner(p, "3", 1.0, rounded=rounded)
    op = replace(
        j.operations[0],
        profile=p.id,
        internal=inside,
        doc=None,
        count=6,
        allow_corrections=True,
        strategy=strategy,
    )
    return replace(
        job,
        tools=(
            replace(
                j.tools[0],
                kind=Kind.ID_BUTTON if inside else Kind.BUTTON,
                bar_diameter=6,
                length=40,
                projection=1,
            ),
        ),
        profiles=(p,),
        operations=(op,),
    )


@pytest.mark.parametrize("inside", [True, False])
@pytest.mark.parametrize("rounded", [True, False])
@pytest.mark.parametrize("delta", [0.0, 0.35, 1.5])
def test_stock_clips_entry(inside, rounded, delta):
    job = make(inside, rounded, delta)
    result = generate(job)
    keys = [s.key.split("/")[-1] for s in result.strokes]
    assert [key for key in keys if key.startswith("z-")] == [f"z-{i}" for i in range(1, 6)]
    assert keys.count("cleanup") == 1
    ev = replay(result, draft(result))
    assert ev.max_boundary_bound_mm <= 0.001
    side = -1 if inside else 1
    wall = 9 if inside else 16
    for z in (-0.1, -2.0):
        depth = max(0, 1 - delta + z)
        extension = 1 - sqrt(1 - depth**2) if rounded else depth
        pt = complex(z, wall - side * extension)
        assert k.location(result.stock.shape, pt + side * 0.001j) == "free"
        assert k.location(result.stock.shape, pt - side * 0.001j) == "inside"
    assert k.area(result.residuals[0][1]) == pytest.approx(job.tools[0].nose ** 2 * (1 - pi / 4))
    if delta < 1:
        arcs = [
            rec.command.path
            for rec in result.stock.history[result.strokes[-1].first :]
            if rec.command.path.center is not None
        ]
        if rounded:
            assert any(abs(c.center - complex(delta - 1, wall - side)) < k.EPS for c in arcs)
        else:
            assert any(abs(c.center - complex(delta - 1, wall)) < k.EPS for c in arcs)


def test_no_silent_facing_fallback():
    job = make(True, False, 0.35)
    with pytest.raises(Rejected, match="Turn off Include face"):
        generate(replace(job, operations=(replace(job.operations[0], face=True),)))


@pytest.mark.parametrize("rounded", [False, True])
def test_radial_bore_roughing_with_crossing(rounded):
    job = make(True, rounded, 0.35, Strategy.X)
    op = replace(job.operations[0], count=15)
    result = generate(replace(job, operations=(op,)))
    assert replay(result, draft(result)).max_boundary_bound_mm <= 0.001
    assert k.area(result.residuals[0][1]) == pytest.approx(job.tools[0].nose ** 2 * (1 - pi / 4))


def test_radial_link_replaces_only_intermediate_center_returns(monkeypatch):
    from turning import longitudinal
    from turning.playback import Timeline

    job = make(True, True, 0.35)
    linked = generate(job)
    monkeypatch.setattr(longitudinal, "link_bore_passes", lambda *_: None)
    reference = generate(job)
    a, b = linked.stock.history, reference.stock.history
    assert len(a) == len(b) - len(linked.strokes) + 1
    assert a[0].command == b[0].command
    assert a[-1].command == b[-1].command

    def feeds(history):
        return [
            (r.command.path, r.command.label, r.command.tool)
            for r in history
            if r.command.feed_motion
        ]

    assert feeds(a) == feeds(b)
    for prev, nxt in zip(linked.strokes, linked.strokes[1:]):
        assert prev.stop == nxt.first
        withdraw = a[prev.stop - 1].command
        link = a[nxt.first].command
        assert withdraw.label == "withdraw" and withdraw.path.b == link.path.a
        assert not link.feed_motion and link.path.a.real == link.path.b.real
        assert min(link.path.a.imag, link.path.b.imag) > 0
        assert not k.faces(a[nxt.first].removed)
    assert Timeline.build(linked).ends[-1] < Timeline.build(reference).ends[-1]
    assert k.symmetric_area(linked.stock.shape, reference.stock.shape) == 0
    assert replay(linked, draft(linked)).difference_mm2 == 0


def test_distinct_tool_keeps_bore_return():
    job = make(True, False, 0.35)
    op = job.operations[0]
    tool = replace(job.tools[0], number=91)
    op = replace(op, finish=replace(op.finish, tool=tool.number))
    result = generate(replace(job, tools=(*job.tools, tool), operations=(op,)))
    finish = result.strokes[-1]
    history = result.stock.history
    assert history[finish.first - 1].command.path.b.imag == 0
    assert history[finish.first].command.path.a.imag == 0
    assert replay(result, draft(result)).difference_mm2 == 0


@pytest.mark.parametrize("entry,park", [(True, True), (True, False), (False, True)])
def test_bore_station_skips_axis_only_at_specified_ends(entry, park):
    from turning.post import decode, verify

    j = make(True, False, 0.35)
    op = j.operations[0]
    op = replace(op, rough=replace(op.rough, feed=0.22), finish=replace(op.finish, feed=0.07))
    station = Point(30, 7)
    job = replace(
        j,
        operations=(op,),
        change_position=station if entry else None,
        park=station if park else None,
    )
    result = generate(job)
    h = result.stock.history
    assert all(rec.command.path.b.imag > 0 for rec in h[:-1])
    first, last = h[0].command, h[-1].command
    if entry:
        assert first.path.a + first.tool.control == pytest.approx(station.zx)
        assert first.path.b.real == station.z - first.tool.control.real
    else:
        assert first.path.a.imag == 0
    if park:
        assert last.path.b + last.tool.control == pytest.approx(station.zx)
        assert last.path.a.real == station.z - last.tool.control.real
    else:
        assert last.path.b.imag == 0
    assert all(
        rec.command.path.a.real == rec.command.path.b.real
        or rec.command.path.a.imag == rec.command.path.b.imag
        for rec in h
        if not rec.command.feed_motion
    )
    out = draft(result)
    assert "Rough pass 1 along Z" in out.text and "Finish pass 1" in out.text
    assert [
        word
        for line in out.text.splitlines()
        if line.startswith(("G1 ", "G2 ", "G3 "))
        for word in line.partition(" (")[0].split()
        if word.startswith("F")
    ] == ["F0.22", "F0.07"]
    assert {row[3] for row in decode(out.text)} == {None, 0.22, 0.07}
    assert replay(result, out).difference_mm2 == 0
    for token in [" F0.22", " F0.07", " (Approach)"]:
        assert token in out.text
        with pytest.raises(ValueError):
            verify(result, replace(out, text=out.text.replace(token, "", 1)))


@pytest.mark.parametrize("inside", [True, False])
def test_contour_clips_air_without_changing_rough_stock(inside, monkeypatch):
    from turning import longitudinal
    from turning.accuracy import boundary_bound
    from turning.playback import Timeline

    job = make(inside, True, 0.35, Strategy.CONTOUR)
    if inside:
        job = replace(job, tools=(replace(job.tools[0], projection=4.0),))
    job = replace(job, clearance=replace(job.clearance, cushion=0.32))
    result = generate(job)
    assert replay(result, draft(result)).max_boundary_bound_mm < 0.001
    nose = job.tools[0].nose
    side = -1 if inside else 1
    rim = 6 if inside else 20
    arcs = 0
    for stroke in result.strokes:
        if "/finish-" in stroke.key:
            continue
        moves = result.stock.history[stroke.first : stroke.stop]
        feeds = [h.command.path for h in moves if h.command.feed_motion]
        if not feeds:
            continue
        assert feeds[0].a.real - nose == pytest.approx(job.clearance.approach)
        assert (
            max(p.real for c in feeds[1:] for p in k.curve_extrema(c))
            <= nose + job.clearance.cushion + k.EPS
        )
        assert side * (feeds[-1].b.imag - rim) == pytest.approx(nose)
        arcs += sum(c.center is not None for c in feeds)
        assert all(not k.faces(h.removed) for h in moves if not h.command.feed_motion)
    assert arcs
    monkeypatch.setattr(longitudinal, "trim_front", lambda path, plane: path)
    reference = generate(job)

    def before_finish(r):
        first = next(s.first for s in r.strokes if "/finish-" in s.key)
        return r.stock.history[first].before

    assert boundary_bound(before_finish(reference), before_finish(result)) < 1e-7
    assert Timeline.build(result).ends[-1] < Timeline.build(reference).ends[-1]
