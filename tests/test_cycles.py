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
