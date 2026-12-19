"""Analytic occupancy and configuration obstacles for fixed-orientation translation."""

import itertools
from cmath import phase
from math import ceil, pi

from . import kernel as k
from .tooling import Body, Edge, Mount, dot, unit


def _hull(values):
    points = sorted(set(values), key=lambda p: (p.real, p.imag))

    def half(pts):
        h = []
        for p in pts:
            while len(h) >= 2 and dot(p - h[-1], 1j * unit(h[-1] - h[-2])) <= k.EPS:
                h.pop()
            h.append(p)
        return h[:-1]

    hull = half(points) + half(reversed(points))
    if len(hull) < 3:
        raise k.GeometryError("Degenerate swept hull")
    return tuple(hull)


def _round_sweep(c: k.Curve, r: float):
    if c.center is None:
        side = 1j * r * c.tangent(0)
        return k.face(
            [
                c.translate(-side),
                k.Curve.rotate(c.b - side, c.b, pi),
                c.translate(side).reversed(),
                k.Curve.rotate(c.a + side, c.a, pi),
            ]
        )
    if abs(c.sweep) > pi + 1e-12:
        return k.union(_round_sweep(c.portion(a, b), r) for a, b in [(0, 0.5), (0.5, 1)])
    z = c.center
    v = unit(c.a - z)
    left = k.Curve.rotate(c.a + r * v, z, c.sweep)
    if abs(c.a - z) <= r + k.EPS:
        return k.union(
            [
                k.face([left, k.Curve(left.b, z), k.Curve(z, left.a)]),
                Body((0j,), r).at(c.a),
                Body((0j,), r).at(c.b),
            ]
        )
    right = k.Curve.rotate(c.a - r * v, z, c.sweep).reversed()
    angle = pi if c.sweep > 0 else -pi
    return k.face(
        [left, k.Curve.rotate(left.b, c.b, angle), right, k.Curve.rotate(right.b, c.a, angle)]
    )


def _stations(c, side):
    # Break when velocity becomes parallel to the side. Each resulting ribbon is simple.
    out = [0.0, 1.0]
    angle = phase(side / c.tangent(0))
    for n in range(-3, 4):
        t = (angle + n * pi) / c.sweep
        if k.EPS / c.length < t < 1 - k.EPS / c.length:
            out.append(t)
    return sorted(out)


def sweep(body: Body, c: k.Curve):
    if len(body.core) == 1:
        return _round_sweep(c.translate(body.core[0]), body.radius)
    if c.center is None:
        # The sum of a convex polygon and a segment is their endpoint hull.
        corners = [v + p for v in body.core for p in (c.a, c.b)]
        return Body(_hull(corners), body.radius).at(0)
    # Dilation distributes over unions. Long arcs get exact quarter-turn
    # subarcs so the swept core stays simple before rounding. No chordal fit.
    n = ceil(abs(c.sweep) / (pi / 2))
    return k.union(_arc_patch(body, c.portion(i / n, (i + 1) / n)) for i in range(n))


def _arc_patch(body, c):
    pieces = [k.polygon(*(v + p for v in body.core)) for p in (c.a, c.b)]
    for u, v in itertools.pairwise(body.core + body.core[:1]):
        e = k.Curve(u, v)
        ts = _stations(c, e.b - e.a)
        for a, b in itertools.pairwise(ts):
            part = c.portion(a, b)
            pieces.append(
                k.face(
                    [
                        e.translate(part.a),
                        part.translate(e.b),
                        e.translate(part.b).reversed(),
                        part.translate(e.a).reversed(),
                    ]
                )
            )
    return k.offset(k.union(pieces), body.radius)


def forbidden(protected, tool: Mount):
    patches = []
    for f in k.faces(protected):
        for body in tool.components:
            inv = body.reflected()
            patches.append(k.translated(f, inv.core[0]))
            patches.extend(sweep(inv, c) for c in k.boundary(f))
    return k.union(patches)


def connected(free, a, b):
    return any(k.location(f, a) == "inside" and k.location(f, b) == "inside" for f in k.faces(free))


def limiting(protected, tool, anchor):
    """Measure closest boundary, retaining the responsible mounted feature."""
    return min(
        (k.clearance(protected, e.curve.translate(anchor)), e.role, i)
        for i, e in enumerate(
            tool.edges
            + (() if tool.holder is None else tuple(Edge("bar", v) for v in tool.holder.outline()))
        )
    )


def placements(stock, tool: Mount, anchor):
    return tuple(k.common(stock, b.at(anchor)) for b in tool.components)
