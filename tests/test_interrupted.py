from math import pi, sqrt

import pytest

from turning import kernel as k
from turning.domain import GrooveFinish
from turning.examples import interrupted_groove
from turning.geometry import resolve
from turning.groove_profile import Frame, opening
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.tooling import mount


def test_clip_keeps_probe_direction_and_gaps():
    region = k.subtract(k.box(-5, -3, 5, 3), k.disk(0j, 1))
    assert k.clip_line(region, k.Curve(7, -4)) == (k.Curve(5, 1), k.Curve(-1, -4))
    assert not k.clip_line(region, k.Curve(-5 + 4j, 5 + 4j))
    assert not k.clip_line(region, k.Curve(-0.9, 0.9))
    with pytest.raises(k.GeometryError, match="straight"):
        k.clip_line(region, k.Curve(1, 1j, 0j, pi / 2))


def test_land_tangent_and_sub_micron_depth_changes():
    j = interrupted_groove()
    *_, free = opening(
        Frame(False, False),
        resolve(j.profiles[0]).section,
        mount(j.tools[0]),
        0.127,
        GrooveFinish.PATTERN,
        0.127,
    )
    for dh in [0.0001, 0, -0.0001]:
        h = 9.327 + dh
        spans = k.clip_line(free, k.Curve(-23 + h * 1j, -2 + h * 1j))
        assert spans[0].a.real == pytest.approx(-20.873, abs=k.EPS)
        assert spans[-1].b.real == pytest.approx(-4.127, abs=k.EPS)
        if dh >= 0:
            assert len(spans) == 1
        else:
            assert len(spans) == 2
            dx = sqrt(0.327**2 - (0.327 + dh) ** 2)
            assert spans[0].b.real == pytest.approx(-14.8 - dx, abs=k.EPS)
            assert spans[1].a.real == pytest.approx(-8.2 + dx, abs=k.EPS)


@pytest.mark.parametrize("side,rim,station", [("OD", 10, 0), ("ID", -5, 0), ("face", 0, 27)])
def test_traverse_crosses_shelf_only_at_or_above_allowance(side, rim, station):
    j = interrupted_groove(side)
    op = j.operations[0]
    frame = Frame(op.face, op.internal)
    r = generate(j)
    records = r.stock.history
    assert len(r.strokes) == 10 and len(records) == 94
    assert all(not k.faces(rec.removed) for rec in records if rec.command.allowed is None)
    runs = [
        [
            frame.edge(rec.command.path)
            for rec in records[s.first : s.stop]
            if rec.command.label == "cut"
        ]
        for s in r.strokes
    ]
    for i, depth in enumerate([0.5, 1, 1.5, 1.5, 2, 2, 2.5, 2.5]):
        traverse = runs[i][-1]
        assert traverse.a.imag == pytest.approx(rim + 0.327 - depth, abs=k.EPS)
        assert traverse.b.imag == pytest.approx(traverse.a.imag, abs=k.EPS)
        a, b = traverse.a.real - station, traverse.b.real - station
        assert a < b
        if i < 2:
            assert a < -15 and b > -8
        elif i % 2 == 0:
            assert a > -8
        else:
            assert b < -15
    for contour in runs[-2:]:
        assert any(c.center is not None for c in contour)
    for shape, leave in [(records[r.strokes[-1].first].before, 0.127), (r.stock.shape, 0)]:
        for delta, state in [(-0.001, "inside"), (0.001, "free")]:
            point = frame.point(complex(station - 11, rim - 1 + leave + delta))
            assert k.location(shape, point) == state
    assert k.area(r.residuals[0][1]) == pytest.approx(2 * (1 - pi / 4) * 0.2**2, abs=1e-9)
    assert replay(r, draft(r)).difference_mm2 == 0
