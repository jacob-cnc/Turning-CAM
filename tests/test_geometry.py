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


def test_explicit_finish_survives_multiple_splits_including_closing_edge():
    from turning.geometry import rebind_edges

    base = replace(journal().profiles[0], divisions=())
    for p, key in ((base, "J"), (corner(base, "C", 0.4, rounded=True), "C.break")):
        start = next(i for i, v in enumerate(p.vertices) if v.id == key)
        p = replace(p, vertices=p.vertices[start:] + p.vertices[:start])
        q = insert_vertex(insert_vertex(p, key, 0.3), key, 0.7)
        old, new = resolve(p), resolve(q)
        assert rebind_edges(old, new, (key,), None) == tuple(v.id for v in q.vertices[:3])
        changed = replace(
            q,
            vertices=tuple(
                replace(v, point=replace(v.point, r=v.point.r + 0.02)) if i == 0 else v
                for i, v in enumerate(q.vertices)
            ),
        )
        if key == "J":
            with pytest.raises(k.GeometryError, match="line"):
                rebind_edges(old, resolve(changed), (key,), None)
        else:
            with pytest.raises(k.GeometryError):
                resolve(changed)


def test_finish_rejects_retargeted_curve_or_wrong_zone():
    from turning.geometry import rebind_edges

    p = journal().profiles[0]
    old = resolve(p)
    allowed = old.contour_owners()["J"]
    other = old.contour_owners()["D"]
    new = resolve(insert_vertex(p, "J", 0.4))
    keys = rebind(old, new, (allowed,))
    assert len(rebind_edges(old, new, ("J",), keys)) == 2
    with pytest.raises(k.GeometryError, match="permission"):
        rebind_edges(old, new, ("J",), (other,))
    with pytest.raises(k.GeometryError, match="Endpoints"):
        rebind_edges(old, resolve(corner(p, "D", 0.2, rounded=False)), ("D",), None)


def test_same_area_role_and_boundary_changes_require_review():
    from turning.domain import Role

    p = journal().profiles[0]
    old = resolve(p)
    key = old.contour_owners()["J"]
    q = insert_vertex(p, "J", 0.5)
    v = tuple(
        replace(x, role=Role.BOUNDARY) if x.id not in {a.id for a in p.vertices} else x
        for x in q.vertices
    )
    with pytest.raises(k.GeometryError, match="role"):
        rebind(old, resolve(replace(q, vertices=v)), (key,))
    reverse = replace(p, vertices=tuple(reversed(p.vertices)))
    with pytest.raises(k.GeometryError, match="order"):
        rebind(old, resolve(reverse), (key,))
    moved = replace(p, vertices=p.vertices[1:] + p.vertices[:1])
    assert rebind(old, resolve(moved), (key,)) == (key,)


@pytest.mark.parametrize("key", ["J", "D", "C.break"])
def test_split_finish_stock_and_output(key):
    from turning.geometry import rebind_edges
    from turning.planner import generate
    from turning.post import draft
    from turning.replay import replay

    j = journal()
    original = replace(j.profiles[0], divisions=())
    if key == "C.break":
        original = corner(original, "C", 0.4, rounded=True)
    results = []
    for profile in (original, insert_vertex(original, key, 0.3)):
        edges = rebind_edges(resolve(original), resolve(profile), (key,), None)
        op = replace(j.operations[0], finish_edges=edges)
        result = generate(replace(j, profiles=(profile,), operations=(op,)))
        listing = draft(result)
        assert replay(result, listing).difference_mm2 == 0
        if key == "C.break":
            curves = [
                record.command.path
                for stroke in result.strokes
                if "finish" in stroke.key
                for record in result.stock.history[stroke.first : stroke.stop]
            ]
            assert sum(c.center is not None for c in curves) >= len(edges)
        results.append(result.stock.shape)
    assert not k.symmetric_area(*results)


def test_offset_at_exact_collapse_and_resolved_strip():
    strip = k.box(0, 0, 3, 1)
    assert k.area(k.offset(strip, -0.49995)) == pytest.approx(2.0001e-4)
    for distance in (-0.5, -0.50005):
        with pytest.raises(k.GeometryError, match="vanished"):
            k.offset(strip, distance)
    assert k.area(strip) == pytest.approx(3)


def test_divider_between_two_arc_vertices():
    from turning.domain import Point, Profile, Role, Vertex
    from turning.geometry import rebind_edges

    center = Point(0, 4)
    p = Profile(
        "Disc",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR, center, False, id=key)
            for key, z, r in (("E", 2, 4), ("N", 0, 6), ("W", -2, 4), ("S", 0, 2))
        ),
        id="disc",
    )
    p = insert_vertex(insert_vertex(p, "N", 0.5), "W", 0.5)
    a, b = p.vertices[1].id, p.vertices[3].id
    f = resolve(replace(p, divisions=(Division(a, b, "chord"),)))
    g = resolve(replace(p, divisions=(Division(b, a, "chord"),)))
    top = f.contour_owners()["N"]
    assert top and f.contour_owners()[b] == top
    assert f.contour_owners()[a] != top
    assert k.area(f.select((top,))) == pytest.approx(math.pi - 2)
    assert k.symmetric_area(f.section, resolve(p).section) == 0
    assert rebind(f, g, (top,)) == (top,)
    assert rebind_edges(resolve(p), g, ("N", b), (top,)) == ("N", b)
    with pytest.raises(k.GeometryError, match="permission"):
        rebind_edges(resolve(p), g, (a,), (top,))
    with pytest.raises(k.GeometryError):
        rebind(f, resolve(p), (top,))
