import math
from dataclasses import replace

import pytest

from turning import kernel as k
from turning.domain import Division, Stock
from turning.examples import bushing, journal
from turning.geometry import corner, insert_vertex, rebind, resolve, stock_face


def test_journal():
    p = journal().profiles[0]
    g = resolve(p)
    assert k.area(g.section) == pytest.approx(0.0340625 * 25.4**2)
    assert sorted(map(k.area, g.zones.values())) == pytest.approx([1.8145125, 10.080625, 10.080625])
    changed = resolve(
        replace(p, divisions=tuple(Division(d.end, d.start, d.id) for d in reversed(p.divisions)))
    )
    for key in g.zones:
        assert k.symmetric_area(g.select((key,)), changed.select((key,))) == 0


def test_merge_requires_reselection():
    p = journal().profiles[0]
    old = resolve(p)
    merged = resolve(replace(p, divisions=p.divisions[:1]))
    ends = tuple(i for i, s in old.zones.items() if k.area(s) > 5)
    with pytest.raises(k.GeometryError):
        rebind(old, merged, ends[:1])
    subset = rebind(old, merged, ends)
    assert len(subset) == 1
    assert set(rebind(merged, old, subset)) == set(ends)
    assert rebind(old, merged, None) is None


def test_division_crossing():
    p = journal().profiles[0]
    for ds in [
        (Division("A", "B"),),
        (Division("B", "D"),),
        (Division("C", "K"), Division("J", "H")),
    ]:
        with pytest.raises(k.GeometryError):
            resolve(replace(p, divisions=ds))


def test_breaks_and_split_arc():
    p = replace(journal().profiles[0], divisions=())
    r = corner(p, "C", 0.4, rounded=True)
    pp = insert_vertex(r, "C.break", 0.35)
    assert k.symmetric_area(resolve(r).section, resolve(pp).section) < 1e-8
    arcs = [c for c in k.boundary(resolve(pp).section) if c.center is not None]
    assert len(arcs) == 2
    assert sum(m.length for m in arcs) == pytest.approx(0.2 * math.pi)
    c = corner(p, "C", 0.4, rounded=False)
    assert k.area(resolve(c).section) - k.area(resolve(p).section) == pytest.approx(0.08)
    with pytest.raises(k.GeometryError):
        corner(p, "C", 12, rounded=True)


def test_precision_and_classification():
    s = k.box(-4, 0, 0, 1)
    sliver = k.subtract(s, k.box(-4, 0, 0, 0.9999))
    assert k.area(sliver) == pytest.approx(0.0004)
    assert k.location(k.translated(s, 5 + 2j), 2 + 2.5j) == "inside"
    assert k.location(s, 0j) == "contact"
    assert k.area(k.offset(s, 1)) == pytest.approx(4 + 10 + math.pi)
    with pytest.raises(k.GeometryError):
        k.face([k.Curve(0, 1), k.Curve(1, 2)])
    with pytest.raises(k.GeometryError):
        k.polygon(0, 2 + 2j, 2j, 2)


def test_blank():
    assert k.area(stock_face(Stock(10, -20, 0, 4))) == pytest.approx(60)
    assert k.area(stock_face(Stock(10, -20, 0, 4, -6))) == pytest.approx(88)
    for p in bushing().profiles:
        assert k.area(resolve(p).section) > 0
