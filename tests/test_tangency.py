from dataclasses import replace
from math import pi, sqrt

import pytest

from turning import kernel as k
from turning.domain import Point, Profile, Role, Units, Vertex
from turning.examples import journal
from turning.geometry import corner, incoming, resolve, tangent_solutions, with_arc
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.storage import dumps, loads


def section(points, arcs=None):
    arcs = arcs or {}
    return Profile(
        "Blend",
        tuple(
            Vertex(
                Point(z, r),
                Role.CONTOUR,
                Point(*arcs[i][:2]) if i in arcs else None,
                arcs[i][2] if i in arcs else False,
                id=f"V{i}",
            )
            for i, (z, r) in enumerate(points)
        ),
        id="profile",
    )


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("z", [1, -1])
def test_kernel_tangent_preserves_direction_and_major_arc(z, sign):
    c = k.tangent_arc(0, complex(z, sign), 1)
    assert c.center == pytest.approx(sign * 1j)
    assert c.tangent(0) == pytest.approx(1)
    assert c.sweep == pytest.approx(sign * (pi / 2 if z == 1 else 3 * pi / 2))
    with pytest.raises(ValueError, match="collinear"):
        k.tangent_arc(0, z, 1)


def test_two_solutions_and_both_sides():
    p = section([(0, 1), (0, 5), (-2, 8), (-6, 8), (-6, 1)])
    choices = tangent_solutions(p, 2)
    assert [name for name, c in choices] == ["Previous", "Next"]
    prev, nxt = [c for name, c in choices]
    assert prev.center == pytest.approx(-3.25 + 5j)
    assert nxt.center == pytest.approx(complex(-2, 8 - 13 / 6))
    for c in (prev, nxt):
        q = with_arc(p, 2, c)
        assert [(v.id, v.point, v.role) for v in q.vertices] == [
            (v.id, v.point, v.role) for v in p.vertices
        ]
        assert incoming(q, 2).sweep == pytest.approx(c.sweep)
    with pytest.raises(k.GeometryError, match="endpoints"):
        with_arc(p, 1, nxt)
    p = section([(0, 1), (0, 5), (-2, 7), (-6, 7), (-6, 1)])
    ((name, c),) = tangent_solutions(p, 2)
    assert name == "Both" and c.center == pytest.approx(-2 + 5j)
    # The same incoming edge may close from the last row to the first.
    wrapped = replace(p, vertices=p.vertices[2:] + p.vertices[:2])
    assert tangent_solutions(wrapped, 0) == ((name, c),)


@pytest.mark.parametrize("both", [True, False])
@pytest.mark.parametrize("rounded", [True, False])
def test_arc_corner_preserves_parent_supports(both, rounded):
    arcs = {1: (0, 6, False)}
    if both:
        arcs[2] = (5, 1, True)
    p = section([(-5, 6), (0, 1), (5 if both else 0, 6), (-5, 10)], arcs)
    resolve(p)
    a, b = incoming(p, 1), incoming(p, 2)
    q = corner(p, "V1", 0.5, rounded=rounded)
    first, blend, last = [incoming(q, i) for i in (1, 2, 3)]
    assert first.center == a.center and last.center == b.center
    assert q.vertices[2].id == "V1.break"
    assert first.a == a.a and last.b == b.b
    if rounded:
        assert abs(blend.a - blend.center) == pytest.approx(0.5)
        assert first.tangent(1) == pytest.approx(blend.tangent(0))
        assert blend.tangent(1) == pytest.approx(last.tangent(0))
        if not both:
            assert blend.center == pytest.approx(complex(-0.5, 6 - sqrt(20)))
        backward = k.curved_fillet(b.reversed(), a.reversed(), 0.5)
        assert backward.center == pytest.approx(blend.center)
        assert backward.sweep == pytest.approx(-blend.sweep)
    else:
        assert blend.center is None
        assert a.length - first.length == pytest.approx(0.5)
        assert b.length - last.length == pytest.approx(0.5)
    with pytest.raises(k.GeometryError):
        corner(p, "V1", 20, rounded=rounded)


def test_chamfer_to_tangent_journal_preserves_native_motion():
    j = journal()
    base = replace(j.profiles[0], divisions=())
    p = corner(base, "C", 0.4, rounded=False)
    ((label, arc),) = tangent_solutions(p, 3)
    assert label == "Both"
    q = with_arc(p, 3, arc)
    expected = corner(base, "C", 0.4, rounded=True)
    assert k.symmetric_area(resolve(q).section, resolve(expected).section) == 0
    for u in Units:
        job = replace(j, units=u, profiles=(q,))
        r = generate(loads(dumps(job)))
        listing = draft(r)
        assert listing.text.count("G3 ") >= 2
        assert replay(r, listing).difference_mm2 == 0


def test_open_tangent_does_not_invent_a_closing_support():
    p = section([(0, 1), (0, 5), (-2, 8)])
    with pytest.raises(ValueError, match="existing segment"):
        tangent_solutions(p, 0, open_wire=True)
    assert [name for name, _ in tangent_solutions(p, 2, open_wire=True)] == ["Previous"]
    assert [
        name
        for name, _ in tangent_solutions(replace(p, vertices=p.vertices[::-1]), 1, open_wire=True)
    ] == ["Next"]
