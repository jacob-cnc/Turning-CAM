"""Rest facing starts from the remaining section, while rapid clearance stays stock based."""

from dataclasses import replace

import pytest

from turning import kernel as k
from turning.domain import Units
from turning.examples import faced_bore, journal
from turning.geometry import resolve
from turning.longitudinal import limits
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.report import setup
from turning.transfers import sites


@pytest.mark.parametrize("factory", [journal, faced_bore])
@pytest.mark.parametrize("count", [None, 8])
def test_rest_face_uses_incoming_material_and_one_fixed_grid(factory, count):
    j = factory()
    op = j.operations[0]
    pre = replace(op, id="pre", finish=None, leave_dia=0.4)
    rest = replace(op, id="rest", leave_dia=0.1, doc=None if count else 0.12, count=count)
    r = generate(replace(j, operations=(pre, rest), units=Units.MM))
    start, stop = r.stroke_ranges[1]
    strokes = [s for s in r.strokes[start:stop] if s.key.startswith("rest/face-rough-")]
    expected = [0.20 - i * 0.15 / 8 for i in range(1, 9)] if count else [0.08, 0.05]
    assert len(strokes) == len(expected)
    assert r.face_schedules[1].front == pytest.approx(0.2)
    assert (
        f"Face roughing   Z0.2 to Z0.05 mm   Cuts {len(expected)}   Levels {len(expected)}"
        in setup(r)
    )
    for stroke, z in zip(strokes, expected, strict=True):
        records = r.stock.history[stroke.first : stroke.stop]
        cut = next(rec for rec in records if rec.command.label == "cut")
        assert k.faces(cut.removed)
        assert cut.command.path.b.real - j.tools[0].nose == pytest.approx(z)
        assert limits(records[-1].after, 1)[1] == pytest.approx(z)
        assert records[0].command.path.a.real > j.stock.front
    assert replay(r, draft(r)).difference_mm2 == 0


def test_skipping_empty_face_does_not_change_tool_but_preserves_finish_repeats():
    j = journal()
    face = next(
        key for key, shape in resolve(j.profiles[0]).zones.items() if limits(shape, 1)[0] == 0
    )
    op = replace(j.operations[0], zones=(face,))
    spare = replace(j.tools[0], number=7)
    empty = replace(op, id="empty", rough=replace(op.rough, tool=7), finish=None)
    spring = replace(op, id="again", rough=None, spring=1)
    r = generate(replace(j, tools=(*j.tools, spare), operations=(op, empty, spring)))
    start, stop = r.stroke_ranges[1]
    assert start == stop and not list(sites(r))
    assert r.face_schedules[-1].cuts == 0
    assert "Face roughing skipped" in setup(r)
    assert "T7 M6" not in draft(r).text
    assert [s.key for s in r.strokes[stop:]] == ["again/face-finish-1", "again/face-finish-2"]
    assert all(not k.faces(rec.removed) for rec in r.stock.history[r.strokes[stop].first :])
    assert replay(r, draft(r)).difference_mm2 == 0


def test_independent_face_region_and_thin_remainder():
    j = journal()
    p = j.profiles[0]
    # An independent rectangle faces the entire blank without turning the OD.
    a, b, c, *_, h, f = p.vertices
    rectangle = (a, b, replace(h, role=c.role), f)
    other = replace(
        p, id="prep", divisions=(), vertices=tuple(replace(v, id="p" + v.id) for v in rectangle)
    )
    op = j.operations[0]
    pre = replace(op, id="pre", profile=other.id, finish=None, leave_dia=0.402)
    face = next(key for key, shape in resolve(p).zones.items() if limits(shape, 1)[0] == 0)
    rest = replace(op, zones=(face,), finish=None, leave_dia=0.2, doc=0.1)
    r = generate(replace(j, profiles=(other, p), operations=(pre, rest)))
    start, stop = r.stroke_ranges[1]
    assert stop - start == 2
    areas = [
        sum(k.area(rec.removed) for rec in r.stock.history[s.first : s.stop])
        for s in r.strokes[start:stop]
    ]
    assert areas == pytest.approx([j.stock.diameter / 2 * d for d in (0.1, 0.001)], abs=1e-8)
    assert replay(r, draft(r)).difference_mm2 == 0


@pytest.mark.parametrize("early", [False, True])
def test_x_plunge_spacing_from_actual_face_and_terminal_shoulder(early):
    from turning.domain import Strategy

    j = journal()
    op = replace(j.operations[0], strategy=Strategy.X, doc=1.27, early_face=early, cleanup=False)
    r = generate(replace(j, operations=(op,)))
    cuts = [
        next(rec for rec in r.stock.history[s.first : s.stop] if rec.command.label == "cut")
        for s in r.strokes
        if "/x-" in s.key
    ]
    assert len(cuts) == 10
    front = 0 if early else 0.127
    assert limits(cuts[0].removed, 1)[:2] == pytest.approx((front - 1.27, front))
    # Compare station depths, not the Z extent of the entire insert sweep.
    actual = [c.command.path.a.real - 0.8 for c in cuts]
    assert actual == pytest.approx([front - 1.27 * i for i in range(1, 10)] + [-12.573])
    assert cuts[-1].command.path.b == pytest.approx(-11.773 + 4.102j)
    assert replay(r, draft(r)).difference_mm2 == 0


@pytest.mark.parametrize("count", [None, 3])
def test_z_levels_start_at_previous_od_not_original_stock(count):
    j = journal()
    p = j.profiles[0]
    o = j.operations[0]
    # Previous profile Ø7.62 mm extends behind the new Ø6.35 shoulder.
    vs = tuple(
        replace(
            v,
            id="p" + v.id,
            point=replace(
                v.point,
                r=3.81 if v.id in ("C", "J", "D") else v.point.r,
                z=-15.875 if v.id in ("D", "E") else v.point.z,
            ),
        )
        for v in p.vertices
    )
    p2 = replace(p, id="pre", divisions=(), vertices=vs)
    op2 = replace(o, id="preturn", profile="pre")
    rest = replace(
        o, leave_dia=0, finish=None, cleanup=False, doc=None if count else 0.25, count=count
    )
    r = generate(replace(j, operations=(op2, rest), profiles=(p2, p)))
    start, end = r.stroke_ranges[1]
    cuts = [
        next(rec for rec in r.stock.history[s.first : s.stop] if rec.command.label == "cut")
        for s in r.strokes[start:end]
    ]
    radii = [c.command.path.a.imag - 0.8 for c in cuts]
    expected = [3.81 - i * 0.635 / 3 for i in range(1, 4)] if count else [3.56, 3.31, 3.175]
    assert radii == pytest.approx(expected)
    assert replay(r, draft(r)).difference_mm2 == 0


def test_terminal_x_pass_stops_at_blend_not_cylinder():
    from turning.domain import Strategy
    from turning.geometry import corner

    j = journal()
    p = corner(replace(j.profiles[0], divisions=()), "D", 1.15, rounded=True)
    op = replace(j.operations[0], strategy=Strategy.X, doc=1.27, cleanup=False, finish=None)
    plan = generate(replace(j, profiles=(p,), operations=(op,)))
    last = plan.strokes[-1]
    cut = next(
        rec.command
        for rec in plan.stock.history[last.first : last.stop]
        if rec.command.label == "cut"
    )
    # Shoulder plane offset by nose and leave. Radial tangency is at the fillet center.
    assert cut.path.b == pytest.approx(complex(-12.7 + 0.8 + 0.127, 3.175 + 1.15))
    assert replay(plan, draft(plan)).difference_mm2 == 0


@pytest.mark.parametrize("strategy", ["X", "Z"])
@pytest.mark.parametrize("nose", [0.4, 0.2])
def test_repeated_blended_bore_remnant_by_button_size(strategy, nose):
    from math import pi

    from turning.domain import Strategy
    from turning.examples import blended_bore

    job = blended_bore()
    first = job.operations[0]
    spare = replace(job.tools[0], number=3, nose=nose)
    again = replace(
        first,
        id="again",
        strategy=Strategy(strategy),
        rough=replace(first.rough, tool=3),
        doc=None,
        count=1,
        leave_dia=0,
        finish=first.finish if nose == 0.4 else None,
    )
    r = generate(replace(job, operations=(first, again), tools=(*job.tools, spare)))
    start, stop = r.stroke_ranges[1]
    strokes = r.strokes[start:stop]
    assert k.area(r.residuals[0][1]) == pytest.approx((1 - pi / 4) * 0.4**2)
    assert k.area(r.residuals[1][1]) == pytest.approx((1 - pi / 4) * nose**2)
    if nose == 0.4:
        assert [s.key for s in strokes] == ["again/finish-1"]
        assert "remaining stock beyond button reach" in setup(r)
        assert not list(sites(r))
    else:
        assert strokes[0].key == ("again/cleanup" if strategy == "Z" else "again/x-1")
        assert not r.rough_skips
        assert len(list(sites(r))) == 1
    assert replay(r, draft(r)).difference_mm2 < 1e-7


def test_roughing_skip_needs_positive_proof(monkeypatch):
    from turning.examples import blended_bore
    from turning.planner import Builder

    j = blended_bore()
    first = j.operations[0]
    again = replace(first, id="again", count=1, doc=None, leave_dia=0)

    attempted = []
    original = Builder.commit

    def record(self, key, *args, **kwargs):
        attempted.append(key)
        return original(self, key, *args, **kwargs)

    def failed(*args):
        attempted.append("unresolved")
        raise k.GeometryError("unresolved button sweep")

    monkeypatch.setattr(k, "dilate", failed)
    monkeypatch.setattr(Builder, "commit", record)
    result = generate(replace(j, operations=(first, again)))
    assert attempted.index("unresolved") < attempted.index("again/cleanup")
    assert not result.rough_skips
    assert result.strokes[-1].key == "again/finish-1"


def test_early_finished_face_clips_last_id_station_at_allowance_arc():
    from math import sqrt

    from turning.geometry import corner

    j = faced_bore()
    op = replace(j.operations[0], early_face=True)
    p = corner(j.profiles[0], "v2", 1, rounded=True)
    r = generate(replace(j, operations=(op,), profiles=(p,)))
    # R1 centered at Z-1, radius 10. The early finish removed the cap to Z0.
    limit = 10 - sqrt((1 + op.leave_dia / 2) ** 2 - 1)
    levels = [
        r.stock.history[s.first].command.path.b.imag + j.tools[0].nose
        for s in r.strokes
        if s.key.startswith("bore/z-")
    ]
    assert levels == pytest.approx([5 + i * op.doc for i in range(1, 13)] + [limit])
    assert 0 < levels[-1] - levels[-2] < op.doc
    assert replay(r, draft(r)).difference_mm2 < 1e-7
