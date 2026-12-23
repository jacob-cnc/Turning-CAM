"""Check the measurement tool separately from the packaged application."""

import pytest

from turning import kernel as k
from turning.examples import bushing
from turning.stock import Command, StockState
from turning.tooling import mount

from .contact import engagement


@pytest.mark.parametrize("angle", [1, -1, 1j, -1j, complex(0.6, 0.8)])
def test_contact_interval_includes_tangent_tails(angle):
    # Two strips, 2 mm and 1 mm. A disk first cuts one radius before each
    # leading end and cuts to tangency at each rear end. The gap is wider
    # than the radius, so the two intervals are disjoint.
    tool = mount(bushing().tools[0])

    def strip(a, b):
        return k.polygon(
            *(10j + angle * complex(z, r) for z, r in [(a, 4), (b, 4), (b, 6), (a, 6)])
        )

    s = k.union([strip(0, 2), strip(3, 4)])
    cmd = Command(k.Curve(10j + (5 + 5j) * angle, 10j + (-1 + 5j) * angle), tool, s, "cut")
    record = StockState(s).apply([cmd]).history[0]
    assert engagement(record) == pytest.approx((3.8, 3.8), abs=1e-6)
