"""Two-sided comparison of analytic material boundaries at replay checkpoints."""

from cmath import phase
from itertools import accumulate
from math import inf, isfinite, tau

from . import kernel as k

# A physical displacement bounds Z and radius, so twice the bound covers X diameter.
# This is a global comparison with the planned state, never a per-cut allowance.
MAX_BOUNDARY_MM = 0.001 / 2


def _interval(a, u, v, b, p, q):
    """Uniform upper bound on separation over a pair of full or partial edges."""
    x, y = a.point(u), b.point(p)
    ends = max(abs(x - y), abs(a.point(v) - b.point(q)))
    alpha, beta = a.sweep * (v - u), b.sweep * (q - p)
    # Linear interpolation error of a twice differentiable vector is bounded
    # by sup |f''|/8 on [0,1]. A line has zero curvature term.
    curvature = sum(
        abs(c.a - c.center) * angle**2
        for c, angle in ((a, alpha), (b, beta))
        if c.center is not None
    )
    bound = ends + curvature / 8
    if a.center is not None and b.center is not None:
        # Compare the rotating radius vectors directly for long circular spans.
        r, s = x - a.center, y - b.center
        bound = min(
            bound, abs(a.center - b.center) + abs(r - s) + max(abs(r), abs(s)) * abs(alpha - beta)
        )
    return bound


def _portion(coords, index, start, end):
    lo, hi = coords[index : index + 2]
    return (start - lo) / (hi - lo), (end - lo) / (hi - lo)


def _aligned(a, b):
    """Cover both loops in full. Split comparisons at every arclength breakpoint."""
    left = tuple(accumulate((c.length for c in a), initial=0.0))
    right = tuple(accumulate((c.length for c in b), initial=0.0))
    x = tuple(d / left[-1] for d in left)
    y = tuple(d / right[-1] for d in right)
    i = j = 0
    start = worst = 0.0
    while i < len(a) and j < len(b):
        end = min(x[i + 1], y[j + 1])
        if end <= start:
            return inf

        error = _interval(a[i], *_portion(x, i, start, end), b[j], *_portion(y, j, start, end))
        if not isfinite(error) or error > MAX_BOUNDARY_MM:
            return inf
        worst = max(worst, error)
        i += end == x[i + 1]
        j += end == y[j + 1]
        start = end
    if i != len(a) or j != len(b):
        return inf
    # Include each stored endpoint even when a circle has slight radial misclosure.
    return worst + sum(max(abs(c.point(1) - c.b) for c in loop) for loop in (a, b))


def _seams(point, loop):
    """Also handle circles with different starting angles and no shared vertex."""
    for j, c in enumerate(loop):
        if abs(c.a - point) <= MAX_BOUNDARY_MM:
            yield loop[j:] + loop[:j]
        elif c.center is not None and abs(point - c.center) > k.EPS:
            angle = phase((point - c.center) / (c.a - c.center))
            f = (angle * (1 if c.sweep > 0 else -1) % tau) / abs(c.sweep)
            if 0 < f < 1:
                p = c.point(f)
                if abs(point - p) <= MAX_BOUNDARY_MM and min(abs(p - c.a), abs(p - c.b)) > k.EPS:
                    yield (c.portion(f, 1),) + loop[j + 1 :] + loop[:j] + (c.portion(0, f),)


def _loop(a, b):
    # A kernel may reverse traversal, move the seam or subdivide a support.
    # Align a planned vertex with a replay vertex or a point on an arc.
    for i, c in enumerate(a):
        for right in _seams(c.a, b):
            left = a[i:] + a[:i]
            for oriented in (right, tuple(e.reversed() for e in reversed(right))):
                bound = _aligned(left, oriented)
                if bound <= MAX_BOUNDARY_MM:
                    # Subdivision can replace a stored terminal point by its
                    # analytic location. Retain the original closure error too.
                    return bound + max(abs(e.point(1) - e.b) for e in b)
    return inf


def _pair(planned, observed, measure):
    if len(planned) != len(observed):
        return inf
    worst = 0.0
    used = set()
    for a in planned:
        matches = []
        for j, b in enumerate(observed):
            bound = measure(a, b)
            if bound <= MAX_BOUNDARY_MM:
                matches.append((j, bound))
        if len(matches) != 1 or matches[0][0] in used:
            return inf
        j, bound = matches[0]
        used.add(j)
        worst = max(worst, bound)
    return worst


def _face(a, b):
    outer = _loop(a[0], b[0])
    if outer > MAX_BOUNDARY_MM:
        return inf
    return max(outer, _pair(a[1], b[1], _loop))


def boundary_bound(planned, observed):
    """Certify a bijection of components and holes, plus a two-way distance bound."""
    left = tuple(k.face_loops(f) for f in k.faces(planned))
    right = tuple(k.face_loops(f) for f in k.faces(observed))
    bound = _pair(left, right, _face)
    if not isfinite(bound):
        raise k.GeometryError(
            "Cannot match replay stock boundaries within 0.001 mm on X diameter and Z. Check components, holes and contour geometry."
        )
    return bound
