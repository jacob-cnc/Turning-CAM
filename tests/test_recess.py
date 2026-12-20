import itertools
from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.examples import recesses
from turning.planner import generate
from turning.post import draft
from turning.recess import free_intervals
from turning.replay import replay
from turning.stock import Rejected


@pytest.mark.parametrize("internal", [False, True])
def test_intervals(internal):
    j = recesses(internal)
    r = generate(j)
    assert replay(r, draft(r)).difference_mm2 == 0
    steps = [x.key for x in r.strokes if "/level-" in x.key]
    assert steps == [
        f"recess/level-{n}/stroke-{i}" for n in range(1, 6) for i in ([1] if n == 1 else [1, 2])
    ]
    assert k.area(r.residuals[0][1]) == pytest.approx(4 * 0.4**2 * (1 - pi / 4), abs=1e-7)
    for stroke in r.strokes:
        if "/level-" not in stroke.key:
            continue
        cuts = [
            rec.command.path
            for rec in r.stock.history[stroke.first : stroke.stop]
            if rec.command.label == "cut"
        ]
        assert len(cuts) == 1 and cuts[0].a.real > cuts[0].b.real
        if "/level-1/" not in stroke.key:
            assert cuts[0].b.real >= -9 or cuts[0].a.real <= -14
    assert k.location(r.stock.shape, -11 + (6.2j if internal else 8.8j)) == "inside"


def test_blocked_bar():
    j = recesses(True)
    with pytest.raises(Rejected, match="Bar|interval"):
        generate(replace(j, tools=(replace(j.tools[0], bar_diameter=8),)))


def test_midpoint_classification():
    obstacle = k.union([k.box(-6, 0, -4, 2), k.box(-3, 0, -2, 3)])
    assert free_intervals(obstacle, 2, -7, 0) == [(0, -2), (-3, -7)]
    assert free_intervals(obstacle, 2 - 0.001, -7, 0) == [(0, -2), (-3, -4), (-6, -7)]


@pytest.mark.parametrize("internal", [False, True])
def test_radial_recess(internal):
    from turning.domain import Strategy
    from turning.post import decode

    j = recesses(internal)
    op = replace(j.operations[0], strategy=Strategy.X)
    result = generate(replace(j, operations=(op,)))
    listing = draft(result)
    assert replay(result, listing).difference_mm2 == 0
    rows = list(decode(listing.text))
    cuts = []
    for stroke in result.strokes:
        if "/x-" not in stroke.key:
            continue
        i = next(
            i
            for i in range(stroke.first, stroke.stop)
            if result.stock.history[i].command.label == "cut"
        )
        path = result.stock.history[i].command.path
        cuts.append(path)
        assert path.a.real == path.b.real
        assert (path.b.imag > path.a.imag) == internal
        back = result.stock.history[i + 1]
        assert back.command.path == path.reversed()
        assert rows[i + 1][3] == pytest.approx(op.rough.feed)
        assert not k.faces(back.removed)
    assert len(cuts) == 31
    assert cuts[0].a.real == pytest.approx(-3.527)
    assert cuts[-1].a.real == pytest.approx(-21.473)
    steps = [a.a.real - b.a.real for a, b in itertools.pairwise(cuts)]
    assert steps == pytest.approx([0.6] * 29 + [0.546])
    assert cuts[0].b.imag == pytest.approx(7.473 if internal else 7.527)
    for c in cuts:
        if -14 < c.b.real < -9:
            assert c.b.imag == pytest.approx(5.473 if internal else 9.527)
    assert k.symmetric_area(result.stock.shape, generate(j).stock.shape) < 1e-7


def test_radial_count_and_bar():
    from turning.domain import Strategy

    j = recesses(True)
    op = replace(
        j.operations[0], strategy=Strategy.X, doc=None, count=24, cleanup=False, finish=None
    )
    job = replace(j, operations=(op,))
    result = generate(job)
    cuts = [r.command.path for r in result.stock.history if r.command.label == "cut"]
    assert len(cuts) == 24
    assert [c.b.real for c in cuts] == pytest.approx([-3.527 - i * 17.946 / 23 for i in range(24)])
    with pytest.raises(Rejected, match="at least 24"):
        generate(replace(job, operations=(replace(op, count=23),)))
    with pytest.raises(Rejected, match="Bar|accessible"):
        generate(replace(job, tools=(replace(j.tools[0], bar_diameter=8),)))
    with pytest.raises(Rejected, match="Pilot"):
        generate(replace(job, stock=replace(job.stock, pilot_diameter=0)))


def test_radial_first_obstacle_only():
    from turning.recess import radial_stop

    obstacle = k.union([k.box(-3, 2, -1, 3), k.box(-3, 5, -1, 6)])
    rotated = [c.quarter_turn() for c in k.boundary(obstacle)]
    assert radial_stop(obstacle, rotated, -2, 8, 0, 1) == 6
    assert radial_stop(obstacle, rotated, -2, 0, -8, -1) == 2
    assert radial_stop(obstacle, rotated, -2, 5.5, 0, 1) is None
    assert radial_stop(obstacle, rotated, -3, 8, 0, 1) == 0


def test_radial_arc_tangent_and_thin_land():
    from turning.recess import radial_stop
    from turning.tooling import Body

    disk = Body((0j,), 2).at(-3 + 4j)
    arcs = [c.quarter_turn() for c in k.boundary(disk)]
    assert radial_stop(disk, arcs, -2, 8, 0, 1) == pytest.approx(4 + 3**0.5)
    assert radial_stop(disk, arcs, -2, 0, -8, -1) == pytest.approx(4 - 3**0.5)
    assert radial_stop(disk, arcs, -1, 8, 0, 1) == 0
    land = k.box(-5, 1, -1, 1.0001)
    edges = [c.quarter_turn() for c in k.boundary(land)]
    assert radial_stop(land, edges, -3, 8, 0, 1) == pytest.approx(1.0001)


@pytest.mark.parametrize("internal", [False, True])
def test_contour_recess(internal):
    from turning.domain import Strategy
    from turning.geometry import resolve, stock_face
    from turning.report import setup

    j = recesses(internal)
    op = replace(j.operations[0], strategy=Strategy.CONTOUR)
    r = generate(replace(j, operations=(op,)))
    listing = draft(r)
    assert replay(r, listing).difference_mm2 == 0
    assert "Extra corrective cut" in setup(r)
    kept = k.subtract(stock_face(j.stock), resolve(j.profiles[0]).section)
    contours = []
    arcs = 0
    last = 0
    for stroke in r.strokes:
        assert stroke.first == last
        last = stroke.stop
        name = stroke.key.split("/")[1]
        if name.startswith("finish"):
            continue
        records = r.stock.history[stroke.first : stroke.stop]
        paths = [rec.command.path for rec in records if rec.command.label == "contour surface"]
        arcs += sum(c.center is not None for c in paths)
        if name.startswith("contour"):
            contours.append(name)
            # Before cleanup, depths reference the programmed main levels.
            floor = max(0.127, 3 - int(name.split("-")[1]) * 0.6)
            removed = k.subtract(records[0].before, records[-1].after)
            assert not k.faces(k.common(removed, k.offset(kept, floor)))
            assert not k.faces(k.subtract(removed, k.offset(kept, floor + 0.6)))
    assert contours[:2] == ["contour-1", "contour-1"]
    assert set(contours) == {f"contour-{i}" for i in range(1, 6)}
    assert arcs > 4 and last == len(r.stock.history)
    assert k.symmetric_area(r.stock.shape, generate(j).stock.shape) < 1e-7


def test_contour_correction_consent():
    from turning.domain import Strategy
    from turning.storage import dumps, loads

    j = recesses()
    op = replace(j.operations[0], strategy=Strategy.CONTOUR, doc=None, count=5)
    job = replace(j, operations=(op,))
    from turning.report import corrective_strokes, setup

    for cleanup, legacy in ((False, False), (True, False), (True, True)):
        job = replace(j, operations=(replace(op, cleanup=cleanup, allow_corrections=legacy),))
        r = generate(loads(dumps(job)))
        main = {s.key.split("/")[1] for s in r.strokes if "/contour-" in s.key}
        assert len(main) == 5
        assert not list(corrective_strokes(r))
        assert any(s.engagement and "/contour-2" in s.key for s in r.strokes)
        assert "Possible increased engagement" in setup(r)
    with pytest.raises(Rejected, match="Rough cleanup"):
        generate(
            replace(
                j, operations=(replace(j.operations[0], strategy=Strategy.CONTOUR, cleanup=False),)
            )
        )


@pytest.mark.parametrize("internal", [False, True])
@pytest.mark.parametrize("strategy", ["Z", "X", "CONTOUR"])
def test_separated_pockets(internal, strategy):
    from turning.domain import Strategy
    from turning.examples import divided_recesses
    from turning.geometry import resolve

    job = divided_recesses(internal)
    op = replace(job.operations[0], strategy=Strategy[strategy])
    region = resolve(job.profiles[0])
    land = region.zones[region.contour_owners()["V4"]]
    assert k.area(land) == pytest.approx(5)
    result = generate(replace(job, operations=(op,)))
    assert not k.faces(k.subtract(land, result.stock.shape))
    assert k.area(result.residuals[0][1]) == pytest.approx(0.34001890253, abs=1e-7)
    assert replay(result, draft(result)).difference_mm2 == 0


def test_reject_finish_on_reserved_land():
    from turning.examples import divided_recesses

    job = divided_recesses()
    op = replace(job.operations[0], finish_edges=("V4",))
    with pytest.raises(Rejected, match="outside selected recess zones"):
        generate(replace(job, operations=(op,)))


@pytest.mark.parametrize("internal", [False, True])
@pytest.mark.parametrize("radius", [0.4, 0.2])
def test_rest_plunge_respects_existing_pocket_corners(internal, radius):
    from turning.domain import Strategy
    from turning.transfers import sites

    job = recesses(internal)
    first = job.operations[0]
    spare = replace(job.tools[0], number=4, nose=radius)
    second = replace(
        first,
        id="repeat",
        strategy=Strategy.X,
        leave_dia=0,
        rough=replace(first.rough, tool=4),
        doc=0.25,
        finish=first.finish if radius == 0.4 else None,
    )
    r = generate(replace(job, operations=(first, second), tools=(*job.tools, spare)))
    start, stop = r.stroke_ranges[1]
    assert k.area(r.residuals[-1][1]) == pytest.approx(4 * (1 - pi / 4) * radius**2)
    if radius == 0.4:
        assert len(r.rough_skips) == 1 and "button" in r.rough_skips[0][1]
        assert not list(sites(r))
        assert stop - start == 1 and "finish" in r.strokes[start].key
    else:
        assert not r.rough_skips and len(list(sites(r))) == 1
        assert any("/x-" in s.key for s in r.strokes[start:stop])
    assert replay(r, draft(r)).difference_mm2 < 1e-7


def test_button_reach_does_not_hide_submicron_stock():
    from turning.geometry import resolve
    from turning.planner import Builder

    job = recesses()
    b = Builder(job)
    b.state = generate(job).stock
    zone = resolve(job.profiles[0]).section
    kept = k.subtract(b.blank, zone)
    for radius in (0.401, 0.4, 0.399, 0.3995, 0.3999):
        t = replace(job.tools[0], nose=radius)
        eligible = b.rough_remaining(job.operations[0], zone, t, k.offset(kept, radius))
        assert (eligible is None) == (radius >= 0.4)


def overhang(internal=False):
    job = recesses(internal)
    p = job.profiles[0]
    rear = p.vertices[-1]
    wall = replace(rear, point=replace(rear.point, z=-19))
    slope = replace(p, vertices=(*p.vertices[:-1], wall))
    return replace(job, profiles=(slope,))


@pytest.mark.parametrize("internal", [False, True])
def test_rear_overhang_returns_along_the_cut_without_removing_stock(internal):
    from turning.geometry import resolve, stock_face
    from turning.report import setup

    job = overhang(internal)
    r = generate(job)
    t = job.tools[0]
    z = -19 + t.nose + job.operations[0].leave_dia / 2 + job.clearance.cushion
    backouts = 0
    for stroke in r.strokes:
        if "/level-" not in stroke.key:
            continue
        records = r.stock.history[stroke.first : stroke.stop]
        returns = [rec for rec in records if rec.command.label == "feed return"]
        if not returns:
            continue
        backouts += 1
        along, out = returns
        cut = next(rec.command.path for rec in records if rec.command.label == "cut")
        assert cut.b == along.command.path.a
        assert cut.b.real < z < cut.a.real
        assert along.command.path.b == pytest.approx(complex(z, cut.b.imag))
        assert out.command.path.b.real == pytest.approx(z)
        assert all(
            rec.command.feed_motion and rec.command.allowed is None and not k.faces(rec.removed)
            for rec in returns
        )
    assert backouts == 5
    assert setup(r).count("Feed return along cut to programmed Z") == backouts
    protected = k.subtract(stock_face(job.stock), resolve(job.profiles[0]).section)
    assert not k.faces(k.subtract(protected, r.stock.shape))
    assert replay(r, draft(r)).difference_mm2 < 1e-7


def test_escape_station_projection_uses_arc_extrema_and_all_obstructions():
    from turning.recess import escape_stations

    obstacle = k.union([k.disk(-8 + 4j, 1), k.box(-5, 3, -4, 4), k.box(-5.5, 5, -4.5, 6)])
    assert list(escape_stations(obstacle, -10, -2, 3, 6, 0.25)) == pytest.approx(
        [-9.75, -6.75, -3.75, -2]
    )
    assert list(escape_stations(obstacle, -5, -4, 6, 3, 0.6)) == [-4]


def test_rejected_escape_retries_from_unchanged_entry(monkeypatch):
    from turning.planner import Builder

    job = overhang()
    original = Builder.commit
    seen = []

    def block(self, key, settings, commands, *args, **kwargs):
        if key == "recess/level-1/stroke-1":
            seen.append((self.state, len(self.strokes)))
            if any(c.label == "feed return" for c in commands):
                raise Rejected("injected obstruction")
        return original(self, key, settings, commands, *args, **kwargs)

    monkeypatch.setattr(Builder, "commit", block)
    with pytest.raises(Rejected, match="Outside stage permission") as error:
        generate(job)
    assert error.value.diagnostic.movement == "withdraw"
    assert len(seen) == 3 and all(s is seen[0][0] and count == 0 for s, count in seen)
    assert not seen[0][0].history


def test_full_retrace_when_no_shorter_exit_is_available(monkeypatch):
    from turning import recess

    job = overhang()

    def entry_only(obstacle, end, start, r, clear, cushion):
        yield start

    monkeypatch.setattr(recess, "escape_stations", entry_only)
    result = generate(job)
    stroke = result.strokes[0]
    moves = [
        rec.command
        for rec in result.stock.history[stroke.first : stroke.stop]
        if rec.command.feed_motion
    ]
    assert [cmd.label for cmd in moves] == ["entry", "cut", "feed return", "feed return"]
    for a, b in zip(moves[:2], reversed(moves[2:]), strict=True):
        assert a.path.reversed() == b.path and b.allowed is None
    assert replay(result, draft(result)).difference_mm2 < 1e-7


@pytest.mark.parametrize("internal", [False, True])
@pytest.mark.parametrize("rounded", [False, True])
@pytest.mark.parametrize("strategy", ["Z", "X", "CONTOUR"])
def test_taper_and_round_enter_a_closed_recess(internal, rounded, strategy):
    from math import atan2, tan

    from turning.domain import Point, Strategy
    from turning.geometry import resolve, stock_face
    from turning.longitudinal import has_front_wall

    j = recesses(internal)
    p = j.profiles[0]
    v, w = p.vertices[:2]
    v = replace(v, point=Point(-1 if rounded else -1.5, v.point.r))
    if rounded:
        w = replace(
            w, point=Point(-4, w.point.r), center=Point(-4, v.point.r), clockwise=not internal
        )
    profile = replace(p, vertices=(v, w, *p.vertices[2:]))
    zone = resolve(profile).section
    side = -1 if internal else 1
    assert has_front_wall(profile, zone, v.point.z, side)
    assert not has_front_wall(profile, zone, v.point.z, -side)
    op = replace(j.operations[0], strategy=Strategy[strategy])
    result = generate(replace(j, profiles=(profile,), operations=(op,)))
    protected = k.subtract(stock_face(j.stock), zone)
    assert not k.faces(k.subtract(protected, result.stock.shape))
    # Three square internal corners plus the fourth at the end of the taper.
    # A tangent quarter-circle contributes no corner stock.
    half_turn = atan2(3, 1.5) / 2
    corner = 0 if rounded else tan(half_turn) - half_turn
    expected = (3 * (1 - pi / 4) + corner) * j.tools[0].nose ** 2
    assert k.area(result.residuals[0][1]) == pytest.approx(expected, abs=1e-7)
    if rounded:
        assert any(
            c.center is not None and abs(c.center - w.center.zx) < k.EPS
            for c in k.boundary(result.stock.shape)
        )
    assert replay(result, draft(result)).difference_mm2 < 1e-7


@pytest.mark.parametrize("internal", [True, False])
def test_counted_z_recess_cleanup_replaces_final_level_across_pockets(internal):
    job = recesses(internal)
    op = replace(job.operations[0], count=5, doc=None, cleanup=True)
    result = generate(replace(job, operations=(op,)))
    keys = [s.key for s in result.strokes]
    assert [key for key in keys if "/level-" in key] == [
        f"recess/level-{n}/stroke-{i}" for n in range(1, 5) for i in ([1] if n == 1 else [1, 2])
    ]
    assert keys[-2:] == ["recess/cleanup/span-1", "recess/finish-1/span-1"]
    listing = draft(result)
    assert "Rough pass 5 - Rough cleanup" in listing.text
    assert replay(result, listing).max_boundary_bound_mm < 0.0005


@pytest.mark.parametrize("internal", [False, True])
@pytest.mark.parametrize("radial", [False, True])
def test_clearance_links_keep_recess_cuts_and_fallback(internal, radial, monkeypatch):
    from turning import profile_links
    from turning.accuracy import boundary_bound
    from turning.domain import Strategy
    from turning.playback import Timeline
    from turning.stock import StockState

    job = recesses(internal)
    op = replace(
        job.operations[0],
        strategy=Strategy.X if radial else Strategy.Z,
        doc=None,
        count=25 if radial else 5,
        rough_peck=3.0,
    )
    job = replace(job, operations=(op,))
    linked = generate(job)
    history = linked.stock.history
    stages = [s for s in linked.strokes if "/x-" in s.key or "/level-" in s.key]
    assert len(stages) == (25 if radial else 7)
    for left, right in itertools.pairwise(stages):
        rec = history[right.first]
        c = rec.command
        assert c.label == "link" and c.allowed is None and not c.feed_motion
        assert c.path.a == history[left.stop - 1].command.path.b
        assert c.path.b == history[right.first + 1].command.path.a
        assert c.path.a.imag == c.path.b.imag > 0
        assert max(c.path.a.real, c.path.b.real) < job.stock.front
        assert rec.before is rec.after
    assert history[stages[-1].stop - 1].command.label == "return"
    assert replay(linked, draft(linked)).max_boundary_bound_mm <= 0.0005

    original = StockState.apply
    attempts = []

    def deny_link(self, cmds):
        if cmds[0].label == "link":
            attempts.append(cmds[0])
            raise Rejected("Synthetic obstruction")
        return original(self, cmds)

    monkeypatch.setattr(StockState, "apply", deny_link)
    fallback = generate(job)
    assert len(attempts) == len(stages) - 1
    assert not any(h.command.label == "link" for h in fallback.stock.history)

    def feeds(plan):
        return [
            (c.path, c.label, c.dwell) for h in plan.stock.history if (c := h.command).feed_motion
        ]

    assert feeds(linked) == feeds(fallback)
    assert boundary_bound(linked.stock.shape, fallback.stock.shape) < 1e-7
    assert Timeline.build(linked).ends[-1] < Timeline.build(fallback).ends[-1]
    monkeypatch.setattr(profile_links, "_link", lambda *_: None)
    assert draft(fallback) == draft(generate(job))
