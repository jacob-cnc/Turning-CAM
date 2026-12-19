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
