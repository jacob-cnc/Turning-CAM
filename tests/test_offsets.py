"""Positive allowance topology near tangency, closure and hole collapse."""

from math import pi

import pytest

from turning import kernel as k


def frame():
    return k.subtract(k.box(-5, -5, 5, 5), k.box(-3, -3, 3, 3))


@pytest.mark.parametrize("r", [0.5, 2.9999, 3, 3.0001])
def test_inner_boundary_shrinks(r):
    ring = k.subtract(k.disk(0j, 5), k.disk(0j, 3))
    for shape, expected in (
        (ring, pi * ((5 + r) ** 2 - max(0, 3 - r) ** 2)),
        (frame(), 100 + 40 * r + pi * r**2 - max(0, 6 - 2 * r) ** 2),
    ):
        result = k.offset(shape, r)
        assert k.area(result) == pytest.approx(expected, abs=1e-7)
        assert len(list(k.loops(result))) == (2 if r < 3 else 1)
        assert k.location(result, 0j) == ("free" if r < 3 else "inside")


@pytest.mark.parametrize("r", [0.9999, 1, 1.0001])
def test_bridge_and_new_hole(r):
    pair = k.union([k.box(-4, -3, -1, 3), k.box(1, -3, 4, 3)])
    joined = k.offset(pair, r)
    assert len(k.faces(joined)) == (2 if r < 1 else 1)
    assert k.location(joined, 0j) == ("free" if r < 1 else "inside")
    slot = k.subtract(frame(), k.box(2, -1, 6, 1))
    closed = k.offset(slot, r)
    assert len(list(k.loops(closed))) == (1 if r < 1 else 2)
    assert k.location(closed, 0j) == "free"
    assert k.symmetric_area(closed, k.dilate(slot, r)) < 1e-7
    assert k.symmetric_area(closed, k.offset(k.offset(slot, 0.5), r - 0.5)) < 1e-7


def test_unresolved_offset_rejected():
    s = frame()
    assert k.offset(s, 0) is s
    for value in (k.EPS / 2, float("nan"), float("inf"), -1):
        with pytest.raises(k.GeometryError):
            k.offset(s, value)


@pytest.mark.parametrize("growth", [0.9999, 1.0, 1.0001])
@pytest.mark.parametrize("side", [-1, 1])
def test_two_holes_at_independent_collapse_and_fixed_zone(growth, side):
    """Compare two offset stages with the analytic stock, then reapply a fixed limit."""
    from turning.accuracy import boundary_bound

    center = side * 10j
    first, second = center - 3, center + 3
    blank = k.box(-8, center.imag - 5, 8, center.imag + 5)
    stock = k.subtract(k.subtract(blank, k.disk(first, 1)), k.disk(second, 2))
    direct = k.offset(stock, growth)
    staged = k.offset(k.offset(stock, 0.4), growth - 0.4)
    expected = 160 + 52 * growth + pi * growth**2
    expected -= pi * (max(0, 1 - growth) ** 2 + (2 - growth) ** 2)
    for shape in (direct, staged):
        assert k.area(shape) == pytest.approx(expected, abs=1e-7)
        assert len(list(k.loops(shape))) == (3 if growth < 1 else 2)
        assert k.location(shape, first) == ("free" if growth < 1 else "inside")
        assert k.location(shape, second) == "free"
        assert k.location(shape, second + (2 - growth - 0.0001)) == "free"
        assert k.location(shape, second + (2 - growth + 0.0001)) == "inside"
    assert boundary_bound(direct, staged) < 1e-7
    limit = k.box(0, center.imag - 8, 12, center.imag + 8)
    clipped = k.common(direct, limit)
    assert k.location(clipped, center - 0.0001) == "free"
    assert k.location(clipped, center + 0.0001) == "inside"
    assert boundary_bound(clipped, k.common(staged, limit)) < 1e-7
