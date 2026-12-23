from dataclasses import replace

import pytest

from turning import kernel as k
from turning.domain import Family, Units
from turning.examples import stepped
from turning.planner import generate
from turning.post import decode, draft
from turning.stock import Rejected
from turning.storage import dumps, loads


@pytest.mark.parametrize("units", list(Units))
@pytest.mark.parametrize("peck", [5, 6])
def test_pecks(units, peck):
    j = stepped()
    pilot = next(o for o in j.operations if o.family == Family.DRILL)
    j = replace(j, operations=(replace(pilot, peck=peck),), units=units)
    assert loads(dumps(j)) == j
    r = generate(j)
    decoded = list(decode(draft(r).text))
    cuts = [c.b.real for _, _, _, f, c in decoded if f is not None]
    assert cuts == pytest.approx(
        [0.6 - i for i in range(peck, 43, peck) if i < 42.6] + [-42], abs=0.00001
    )
    assert all(c.b.imag == 0 for *_, c in decoded)
    for i in range(2, len(decoded), 3):
        assert decoded[i][-1].b.real == pytest.approx(1.87, abs=0.00001)
    assert k.area(r.stock.history[1].frame(0.5)) < k.area(r.stock.history[0].before)


def test_ream():
    j = stepped()
    op = replace(j.operations[2], family=Family.REAM, peck=0)
    t = replace(j.tools[3], tip_angle=180, width=9.9)
    j = replace(j, tools=(t,), operations=(op,), stock=replace(j.stock, pilot_diameter=9.5))
    with pytest.raises(Rejected, match="exceeds"):
        generate(j)
    # A flat end requires a matching rectangular grant.
    p = j.profiles[2]
    v = replace(p.vertices[1], point=replace(p.vertices[1].point, z=-42))
    p = replace(p, vertices=(p.vertices[0], v, *p.vertices[2:]))
    result = generate(replace(j, profiles=(p,)))
    assert list(decode(draft(result).text))[-1][3] == pytest.approx(0.08)


def test_width_and_parting():
    j = stepped()
    op = j.operations[-1]
    with pytest.raises(Rejected, match="parting last"):
        generate(replace(j, operations=(op, j.operations[0])))
    with pytest.raises(Rejected, match="too wide"):
        generate(replace(j, operations=(replace(op, rough=op.finish),)))


def test_face_grooves():
    from turning.domain import Grooving
    from turning.examples import face_groove
    from turning.replay import replay
    from turning.tooling import mount

    j = face_groove()
    t = j.tools[0]
    for q, offset in ((2, -1j), (7, 0), (3, 1j)):
        assert mount(replace(t, q=q)).control == pytest.approx(-0.2 + offset)
    outcomes = []
    for pattern in Grooving:
        op = replace(j.operations[0], grooving=pattern)
        result = generate(replace(j, operations=(op,)))
        assert replay(result, draft(result)).difference_mm2 == 0
        outcomes.append(result.stock.shape)
    for shape in outcomes:
        assert k.symmetric_area(shape, outcomes[0]) < 1e-7
    with pytest.raises(Rejected, match="lateral"):
        generate(replace(j, tools=(replace(t, lateral=False),), operations=(op,)))
    with pytest.raises(Rejected, match="reach"):
        generate(replace(j, tools=(replace(t, length=3),)))


def test_blade_spacing_and_chip_break():
    from turning.domain import Grooving
    from turning.examples import face_groove
    from turning.replay import replay

    j = face_groove()
    op = j.operations[0]
    base = generate(j)
    for params in ({"step": 1.5}, {"step_percent": 75}, {"overlap": 0.5}, {"plunges": 3}):
        candidate = replace(j, units=Units.IN, operations=(replace(op, chip_break=0.2, **params),))
        result = generate(loads(dumps(candidate)))
        assert len(result.strokes) == 6
        assert k.symmetric_area(base.stock.shape, result.stock.shape) < 1e-7
        listing = draft(result)
        assert replay(result, listing).difference_mm2 == 0
        records = result.stock.history
        rows = list(decode(listing.text))
        breaks = [i for i, r in enumerate(records) if r.command.label == "chip break"]
        # The middle finishing station has only floor leave remaining.
        assert len(breaks) == 5
        middle = result.strokes[4]
        assert not any(middle.first <= i < middle.stop for i in breaks)
        for i in breaks:
            rec = records[i]
            assert rows[i][3] is not None
            assert rec.command.allowed is None and not k.faces(rec.removed)
            assert rec.command.path.b - rec.command.path.a == pytest.approx(0.2)
            assert records[i + 1].command.label == "cut"
    for kwargs in (
        {"plunges": 2},
        {"plunges": 1},
        {"overlap": 2},
        {"step": 1, "plunges": 3},
        {"chip_break": 2},
        {"chip_break": 0.2, "grooving": Grooving.TRAVERSE},
    ):
        with pytest.raises(Rejected):
            generate(replace(j, operations=(replace(op, **kwargs),)))


def test_radial_chip_breaks():
    from turning.replay import replay

    j = stepped()
    ops = tuple(
        replace(o, peck=0.1 if o.internal else 1, chip_break=0.04 if o.internal else 0.15)
        if o.family in (Family.GROOVE, Family.PART, Family.RELIEF)
        else o
        for o in j.operations
    )
    r = generate(replace(j, operations=ops))
    directions = set()
    for stroke in r.strokes:
        if stroke.settings.tool not in (3, 5):
            continue
        records = r.stock.history[stroke.first : stroke.stop]
        for i, rec in enumerate(records):
            if rec.command.label == "chip break":
                sign = -1 if stroke.settings.tool == 5 else 1
                directions.add(sign)
                assert rec.command.path.b - rec.command.path.a == pytest.approx(
                    -0.04j if sign == -1 else 0.15j
                )
                assert k.faces(records[i - 1].removed)
                assert not k.faces(rec.removed)
    assert directions == {-1, 1}
    assert replay(r, draft(r)).difference_mm2 == 0


@pytest.mark.parametrize("q,program_z", [(1, -32), (2, -34), (6, -33)])
def test_part_datum_and_web(q, program_z):
    from turning.replay import replay
    from turning.report import setup

    j = stepped()
    tool = replace(j.tools[2], q=q, width=2)
    op = replace(j.operations[-1], part_stop=12.0)
    j = replace(j, stock=replace(j.stock, pilot_diameter=10), tools=(tool,), operations=(op,))
    r = generate(loads(dumps(j)))
    listing = draft(r)
    assert len(r.strokes) == 1
    cuts = [c for _, _, _, f, c in decode(listing.text) if f]
    assert len(cuts) == 1 and cuts[0].b == pytest.approx(complex(program_z, 6))
    assert replay(r, listing).difference_mm2 == 0
    assert "Retained edge Z-32   blade center Z-33" in setup(r)
    assert "Material under blade flat 1.6 mm²" in setup(r)
    assert k.location(r.stock.shape, complex(-34.5, 10)) == "inside"
    assert k.location(r.stock.shape, complex(-33, 10)) == "free"
    assert k.location(r.stock.shape, complex(-33, 5.5)) == "inside"
    assert k.area(r.residuals[-1][1]) < 0.02
    for x in (0, 9, 40):
        with pytest.raises(Rejected, match="Stop diameter"):
            generate(replace(j, operations=(replace(op, part_stop=x),)))


def test_web_follows_actual_pilot_depth():
    from turning.report import setup

    j = stepped()
    pilot = j.profiles[2]
    operations = (replace(j.operations[2], peck=0), replace(j.operations[-1], part_stop=12))
    for shift, area in ((0, 2.6), (15, 15.6)):
        vs = tuple(
            replace(v, point=replace(v.point, z=v.point.z + shift)) if i < 2 else v
            for i, v in enumerate(pilot.vertices)
        )
        job = replace(
            j, operations=operations, profiles=(replace(pilot, vertices=vs), j.profiles[-1])
        )
        assert f"Material under blade flat {area} mm²" in setup(generate(job))


def test_two_stage_parting():
    j = stepped()
    op = j.operations[-1]
    rough = replace(j.tools[2], number=9, width=2)
    op = replace(op, rough=replace(op.finish, tool=9), leave_dia=0.4)
    result = generate(replace(j, operations=(op,), tools=(*j.tools, rough)))
    cuts = [(tool, c.b) for _, tool, _, f, c in decode(draft(result).text) if f]
    assert cuts == [(9, complex(-33.2, 5.4)), (3, complex(-33.5, 5.2))]


@pytest.mark.parametrize("units", list(Units))
def test_spot_to_blind_pilot_and_ream(units):
    from math import radians, tan
    from pathlib import Path

    from turning.replay import replay

    path = Path(__file__).resolve().parents[1] / "examples" / "center.json"
    job = replace(loads(path.read_text(encoding="utf8")), units=units)
    result = generate(job)
    listing = draft(result)
    assert replay(result, listing).difference_mm2 == 0
    assert len(result.stock.history) == 21
    assert not any(k.faces(residual) for _, residual in result.residuals)
    start = 12 * 35
    pilot = 4.75 * (24 - 4.75 / tan(radians(59)) / 2)
    assert [start - k.area(s) for _, s in result.end_stock] == pytest.approx(
        [1.5**2 / 2, pilot, pilot + 18 * 0.25], abs=1e-7
    )
    pecks = result.strokes[1]
    assert [
        rec.command.path.b.real
        for rec in result.stock.history[pecks.first : pecks.stop]
        if rec.command.label == "cut"
    ] == [-5, -10, -15, -20, -24]
    assert result.stock.history[-1].command.feed_motion
    assert result.stock.history[-1].command.label == "feed return"
    with pytest.raises(Rejected, match="pilot"):
        generate(replace(job, operations=(job.operations[-1],)))
