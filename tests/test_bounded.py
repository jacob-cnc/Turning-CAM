from dataclasses import replace

import pytest

from turning.desktop.corners import BreakError, authored, expand
from turning.desktop.profile_check import explain
from turning.domain import CornerBreak, Division, Point, Profile, Vertex
from turning.geometry import bounded_arcs, bounded_radius_min, resolve


@pytest.mark.parametrize(
    "delta",
    [0.03 + 0.025j, 0.03 - 0.025j, -0.03 + 0.025j, -0.03 - 0.025j, 0.025 + 0.03j, 0.03 + 0.03j],
)
def test_endpoint_limits(delta):
    a = 1j
    b = a + delta
    minimum = bounded_radius_min(a, b)
    assert minimum == pytest.approx(0.03 if abs(delta.real) == abs(delta.imag) else 0.0305)
    with pytest.raises(ValueError):
        bounded_arcs(a, b, 0.029)
    for r in (minimum, 0.05, 1):
        cw, ccw = bounded_arcs(a, b, r)
        assert cw.sweep < 0 < ccw.sweep
        for edge in (cw, ccw):
            for i in range(101):
                p = edge.point(i / 100) - a
                assert -1e-10 <= p.real / delta.real <= 1 + 1e-10
                assert -1e-10 <= p.imag / delta.imag <= 1 + 1e-10
    with pytest.raises(ValueError):
        bounded_radius_min(a, a + 1)


def polygon():
    return Profile(
        "Demo",
        tuple(
            Vertex(Point(z, r), id=str(i))
            for i, (z, r) in enumerate([(0, 1), (5, 1), (5, 6), (0, 6)])
        ),
    )


def test_identify_bad_geometry():
    p = polygon()
    a, b, c, d = p.vertices
    for trial, indices in [
        (replace(p, vertices=(a, c, b, d)), {1, 3}),
        (replace(p, vertices=(a, replace(b, center=Point(0, 4)), c, d)), {1}),
    ]:
        with pytest.raises(ValueError) as failure:
            resolve(trial)
        assert set(explain(trial, failure.value).edges) == indices
    for end in ("1", "absent"):
        q = replace(p, divisions=(Division("0", end),))
        assert explain(q, "").divisions == (0,)


def test_adjacent_breaks_and_closing_edge():
    p = polygon()
    specs = {
        i: (f"end{i}", CornerBreak(v.point, 0.4, bool(i % 2))) for i, v in enumerate(p.vertices)
    }
    q = expand(p, specs)
    resolve(q)
    assert authored(q) == (p, specs)
    assert len(q.vertices) == 8
    with pytest.raises(BreakError, match="Row 2"):
        expand(
            p,
            {
                0: ("x", CornerBreak(p.vertices[0].point, 3, False)),
                1: ("y", CornerBreak(p.vertices[1].point, 3, False)),
            },
        )
