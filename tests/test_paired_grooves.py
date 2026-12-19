from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.cycles import groove_windows
from turning.domain import Family, GrooveFinish, Units
from turning.examples import paired_grooves
from turning.geometry import resolve, stock_face
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected
from turning.storage import dumps, loads
from turning.transfers import sites


@pytest.mark.parametrize("side", ["OD", "ID", "face"])
def test_paired_grooves(side):
    j = paired_grooves(side)
    op = j.operations[0]
    region = resolve(j.profiles[0])
    zone = region.select(op.zones)
    stock = stock_face(j.stock)
    j = replace(j, units=Units.IN, operations=(replace(op, zones=tuple(reversed(op.zones))),))
    r = generate(loads(dumps(j)))
    # Two windows 6 and 8 wide, 3 deep. Two R1 fillets and two R.2 tool corners.
    expected = 42 - 2 * (1 - pi / 4) * (1 + 0.2**2)
    assert k.area(stock) - k.area(r.stock.shape) == pytest.approx(expected, abs=1.0e-7)
    assert len(r.residuals) == 1
    assert k.area(r.residuals[0][1]) == pytest.approx(2 * (1 - pi / 4) * 0.2**2, abs=1.0e-7)
    assert not k.faces(k.subtract(k.subtract(stock, r.stock.shape), zone))
    assert not k.faces(k.subtract(k.subtract(region.section, zone), r.stock.shape))
    assert r.strokes[0].key.startswith("slot/opening-1/rough")
    assert [s.key for s in r.strokes[-3:]] == [
        "slot/opening-2/cleanup",
        "slot/opening-1/finish-1-1",
        "slot/opening-2/finish-1-1",
    ]
    assert not list(sites(r))
    assert len(r.stock.history) == 87
    for a, b in zip(r.stock.history, r.stock.history[1:], strict=False):
        assert a.after is b.before
        assert abs(a.command.path.b - b.command.path.a) < k.EPS
    assert all(not k.faces(rec.removed) for rec in r.stock.history if rec.command.allowed is None)
    assert sum(rec.command.path.center is not None for rec in r.stock.history) >= 4
    assert replay(r, draft(r)).difference_mm2 == 0


def test_stage_order_and_prior_work():
    j = paired_grooves()
    o = j.operations[0]
    earlier = replace(o, zones=o.zones[:1], id="first")
    tool = replace(j.tools[0], number=8)
    follow = replace(o, family=Family.RELIEF, finish=replace(o.finish, tool=8), spring=1)
    r = generate(replace(j, tools=(*j.tools, tool), operations=(earlier, follow)))
    assert not any(s.key.startswith("slot/opening-1/rough") for s in r.strokes)
    assert any(s.key.startswith("slot/opening-2/rough") for s in r.strokes)
    assert [(s.previous, s.incoming) for _, s in sites(r)] == [(7, 8)]
    assert [s.key for s in r.strokes[-2:]] == [
        "slot/opening-1/finish-2-1",
        "slot/opening-2/finish-2-1",
    ]
    assert all(not k.faces(rec.removed) for rec in r.stock.history[r.strokes[-2].first :])
    assert k.symmetric_area(r.stock.shape, generate(j).stock.shape) == 0
    assert replay(r, draft(r)).difference_mm2 == 0


def test_ambiguous_windows_and_parting():
    zone = k.union([k.box(-5, 0, -2, 3), k.box(-4, 4, -1, 6)])
    with pytest.raises(Rejected, match="overlap"):
        groove_windows(zone, False)
    assert len(groove_windows(zone, True)) == 2
    j = paired_grooves()
    o = replace(j.operations[0], family=Family.PART, rough=None, groove_finish=GrooveFinish.PATTERN)
    with pytest.raises(Rejected, match="rectangular"):
        generate(replace(j, operations=(o,)))


def test_second_window_failure_identifies_stage():
    j = paired_grooves()
    t = replace(j.tools[0], lateral=False)
    with pytest.raises(Rejected, match="lateral") as error:
        generate(replace(j, tools=(t,)))
    assert error.value.diagnostic.stage == "slot/opening-2/rough"
    assert error.value.diagnostic.tool == t.number
    assert k.area(error.value.diagnostic.stock) < k.area(stock_face(j.stock))
