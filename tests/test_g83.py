from dataclasses import replace

import pytest

from turning.domain import Units
from turning.examples import stepped
from turning.planner import generate
from turning.post import decode, draft, verify
from turning.replay import replay
from turning.stock import Rejected


def pilot(units, step):
    j = stepped()
    return replace(j, units=units, operations=(replace(j.operations[2], cycle83=True, peck=step),))


@pytest.mark.parametrize("units", list(Units))
@pytest.mark.parametrize("step", [5, 6])
def test_peck_children(units, step):
    j = pilot(units, step)
    r = generate(j)
    listing = draft(r)
    assert "G17 G98\nG83" in listing.text
    assert "G80 G18" in listing.text
    rows = list(decode(listing.text))
    assert listing.children(rows[0][0]) == tuple(range(len(rows)))
    assert replay(r, listing).difference_mm2 == 0
    cuts = [c.b.real for _, _, _, f, c in rows if f]
    assert cuts == pytest.approx([1.235 - n for n in range(step, 44, step)] + [-42], abs=1e-8)
    for i in range(1, len(rows) - 2, 3):
        assert rows[i + 1][-1].b.real == pytest.approx(1.235, abs=1e-8)
        assert rows[i + 2][-1].b.real == pytest.approx(rows[i][-1].b.real + 0.254, abs=1e-8)
    assert rows[-1][-1].b.real == pytest.approx(1.87, abs=1e-8)
    with pytest.raises(ValueError):
        verify(r, replace(listing, text=listing.text.replace("G80 G18", "G80 G17")))


def test_rounding():
    r = generate(pilot(Units.IN, 5))
    listing = draft(r)
    old = replace(listing, text=listing.text.replace("Q0.196850393701", "Q0.1969"))
    assert (
        max(
            abs(a[-1].b - b[-1].b)
            for a, b in zip(decode(listing.text), decode(old.text), strict=True)
        )
        > 0.005
    )
    with pytest.raises(ValueError):
        verify(r, old)


def test_clearance():
    j = pilot(Units.MM, 5)
    with pytest.raises(Rejected, match="explicit pecks"):
        generate(replace(j, clearance=replace(j.clearance, cushion=0.3)))
