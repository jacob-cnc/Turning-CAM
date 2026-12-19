from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.engagement import connected, forbidden, limiting, placements, sweep
from turning.examples import bushing, journal
from turning.tooling import Body, mount, q_shift


def test_transform():
    assert [q_shift(i, 1) for i in range(10)] == [
        0,
        1 - 1j,
        -1 - 1j,
        -1 + 1j,
        1 + 1j,
        1,
        -1j,
        -1,
        1j,
        0,
    ]
    t = bushing().tools[2]
    assert [mount(replace(t, q=q)).control for q in (2, 6, 1)] == pytest.approx(
        [-1.5 - 0.2j, -0.2j, 1.5 - 0.2j]
    )
    assert sum(
        e.curve.length for e in mount(journal().tools[0]).edges if e.role == "secondary"
    ) == pytest.approx(6)


def compare(stock, m, points):
    cs = forbidden(stock, m)
    for p in points:
        assert (k.location(cs, p) == "inside") == any(
            k.faces(s) for s in placements(stock, m, p)
        ), p


def test_step():
    part = k.polygon(-35, -35 + 16j, -18 + 16j, -18 + 10j, 10j, 0)
    m = mount(journal().tools[0])
    p = -17.2 + 10.8j
    compare(part, m, [p + i + j * 1j for i in (-0.001, 0.001, 3) for j in (-0.001, 0.001, 1)])
    d, role, _ = limiting(part, m, p)
    assert d < 1e-7 and role == "nose"


@pytest.mark.parametrize("direction", [1, -1])
def test_arc(direction):
    m = mount(journal().tools[0])
    arc = k.Curve.rotate(6, 0, direction * pi)
    shape = k.face([arc, k.Curve(-6, 6)])
    compare(
        shape,
        m,
        [x + y * 1j for x in (-11, -6.799, -2, 1, 6.801) for y in (-12, -5, 0.5, 4, 6.799)],
    )
    sw = sweep(m.insert, arc)
    assert k.tolerance(sw) < 1e-6
    assert k.area(sw) == pytest.approx(447.34630689817, abs=1e-7)
    for f in (0.1, 0.39, 0.75):
        assert k.area(k.subtract(m.insert.at(arc.point(f)), sw)) < 1e-7


def test_bar_and_pocket():
    stock = k.box(-30, 4, 0, 12)
    m = mount(replace(bushing().tools[1], bar_diameter=10))
    p = -7 + 3.5j
    assert not k.faces(placements(stock, m, p)[1])
    assert k.faces(placements(k.mirrored(stock), m, p)[1])
    compare(k.union([stock, k.mirrored(stock)]), m, [p, 1 + 0j, -22 - 3j])
    block = k.subtract(k.box(-10, -10, 10, 10), k.box(-4, -4, 4, 4))
    free = k.subtract(k.box(-20, -20, 20, 20), forbidden(block, mount(bushing().tools[0])))
    assert not connected(free, 0, 15)
    assert connected(free, 0, 2j)


def test_disk():
    for r in (0.8, 2, 3):
        shape = sweep(Body((0j,), r), k.Curve.rotate(2, 0, pi / 2))
        assert k.location(shape, 2**0.5 * (1 + 1j)) == "inside"
        assert k.area(shape) > pi * r * r


@pytest.mark.parametrize("delta", [-2e-15, 0, 2e-15, -2e-6, 2e-6])
def test_near_vertical_bar_hull(delta):
    from turning.engagement import linear_hull

    bar = Body((0.1 - 8.15j, 5.9 - 8.15j, 5.9 - 6.35j, 0.1 - 6.35j), 0.1)
    path = k.Curve(-9.873 + delta + 7j, -9.873 + 9j)
    for c in (path, path.reversed()):
        swept = linear_hull(bar, c).at(0)
        # Rounded rectangle translated along c, using projections onto both axes.
        expected = (
            5.8 * 1.8
            + 2 * 0.1 * (5.8 + 1.8)
            + pi * 0.1**2
            + 5.8 * 2
            + 1.8 * abs(delta)
            + 0.2 * c.length
        )
        assert k.area(swept) == pytest.approx(expected, abs=1e-8)
        for p in (c.a, c.b):
            assert not k.faces(k.subtract(bar.at(p), swept))
