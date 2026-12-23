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
            while len(h) >= 2 and dot(p - h[-1], 1j * (h[-1] - h[-2])) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]

    hull = half(points) + half(reversed(points))
    # Sort and orient before applying tolerance. Nearly equal Z coordinates
    # can interleave the top and bottom of an otherwise vertical side.
    while len(hull) > 3:
        for i, p in enumerate(hull):
            a, b = hull[i - 1], hull[(i + 1) % len(hull)]
            if abs(b - a) <= k.EPS:
                continue
            d = unit(b - a)
            if (
                abs(p - a) <= k.EPS
                or abs(p - b) <= k.EPS
                or abs(dot(p - a, 1j * d)) <= k.EPS
                and 0 <= dot(p - a, d) <= abs(b - a)
            ):
                hull.pop(i)
                break
        else:
            break
    if len(hull) < 3:
        raise k.GeometryError("Degenerate swept hull")
    for a, b in itertools.pairwise(hull + hull[:1]):
        normal = 1j * unit(b - a)
        if any(dot(p - a, normal) < -k.EPS for p in points):
            raise k.GeometryError("Swept hull lost an endpoint")
    return tuple(hull)


def _stations(c, side):
    # Break when velocity becomes parallel to the side. Each resulting ribbon is simple.
    out = [0.0, 1.0]
    angle = phase(side / c.tangent(0))
    for n in range(-3, 4):
        t = (angle + n * pi) / c.sweep
        if k.EPS / c.length < t < 1 - k.EPS / c.length:
            out.append(t)
    return sorted(out)


def linear_hull(body: Body, c: k.Curve):
    """Rounded hull of a polygonal core translated along a line."""
    corners = [v + p for v in body.core for p in (c.a, c.b)]
    return Body(_hull(corners), body.radius)


def sweep(body: Body, c: k.Curve):
    if len(body.core) == 1:
        return k.disk_sweep(c.translate(body.core[0]), body.radius)
    if c.center is None:
        # The sum of a convex polygon and a segment is their endpoint hull.
        return linear_hull(body, c).at(0)
    # Dilation distributes over unions. Long arcs get exact quarter-turn
    # subarcs so the swept core stays simple before rounding. No chordal fit.
    n = ceil(abs(c.sweep) / (pi / 2))
    return k.union(_arc_patch(body, c.portion(i / n, (i + 1) / n)) for i in range(n))


def _arc_patch(body, c):
    pieces = [k.polygon(*(v + p for v in body.core)) for p in (c.a, c.b)]
    pieces.extend(k.face(edges) for edges in arc_ribbons(body, c))
    return k.offset(k.union(pieces), body.radius)


def arc_ribbons(body, c):
    """Simple swept core-edge boundaries shared with the transient display."""
    for u, v in itertools.pairwise(body.core + body.core[:1]):
        yield from edge_ribbons(k.Curve(u, v), c)


def edge_ribbons(e, c):
    ts = _stations(c, e.b - e.a)
    for a, b in itertools.pairwise(ts):
        part = c.portion(a, b)
        yield [
            e.translate(part.a),
            part.translate(e.b),
            e.translate(part.b).reversed(),
            part.translate(e.a).reversed(),
        ]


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
