from dataclasses import replace

import pytest

from turning import kernel as k
from turning.examples import bushing, journal
from turning.stock import Command, Rejected, StockState
from turning.tooling import Body, mount

disk = mount(bushing().tools[0])
block = k.box(-10, 0, 0, 10)


def test_trailing_holder():
    tool = replace(disk, holder=Body((1 + 0j,), 0.2))
    s = StockState(block)
    forward = Command(k.Curve(2 + 6j, -12 + 6j), tool, block)
    after = s.apply([forward])
    assert k.area(after.shape) == pytest.approx(92)
    with pytest.raises(Rejected, match="Bar"):
        s.apply([replace(forward, path=forward.path.reversed())])
    assert k.area(s.shape) == pytest.approx(100)


def test_rollback():
    s = StockState(block)
    a = Command(k.Curve(2 + 6j, -12 + 6j), disk, block)
    b = replace(a, path=a.path.translate(2j), allowed=k.box(-9, 5, 0, 9))
    with pytest.raises(Rejected, match="permission") as err:
        s.apply([a, b])
    assert k.area(err.value.witness) == pytest.approx(0.8)
    assert not s.history
    with pytest.raises(Rejected, match="Unknown"):
        s.unknown().apply([a])
    with pytest.raises(Rejected, match="Travel"):
        s.apply([replace(a, allowed=None)])
    result = s.apply([a, a])
    assert k.area(result.history[0].frame(0.5)) == pytest.approx(100 - 4 - 0.08 * 3.14159265)
    assert not k.faces(result.history[1].removed)


def test_lengths_and_secondary():
    t = journal().tools[0]
    cmd = Command(k.Curve(2 + 8j, -6 + 8j), mount(t), block)
    s = StockState(block)
    s.apply([cmd])
    with pytest.raises(Rejected, match="Nonproductive"):
        s.apply([replace(cmd, tool=mount(replace(t, primary=0.2)))])
    face = Command(k.Curve(-1 + 12j, -1 + 0j), mount(t), block)
    s.apply([face])
    with pytest.raises(Rejected, match="Nonproductive"):
        s.apply([replace(face, tool=mount(replace(t, secondary=0.1)))])
