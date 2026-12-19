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
        (Strategy.CONTOUR, False, False),
    ]:
        op = replace(j.operations[0], finish=None, strategy=strategy, cleanup=cleanup)
        r = generate(replace(j, operations=(op,)), Clearance(trial_exit=trial))
        draft(r)
        runs.append(r)
        print(strategy, cleanup, trial, len(r.strokes), k.area(r.residuals[0][1]))
    assert any("exit-" in s.key for s in runs[1].strokes)
    assert k.area(runs[0].stock.shape) > k.area(runs[1].stock.shape)
    assert k.symmetric_area(runs[2].stock.shape, runs[3].stock.shape) < 1e-7
