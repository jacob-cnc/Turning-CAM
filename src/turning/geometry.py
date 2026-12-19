"""Resolve immutable authored geometry into physical sections and machining authority."""

import json
from collections import Counter
from dataclasses import dataclass, replace
from math import acos, tan

from . import kernel as k
from .domain import Point, Profile, Role, Stock, Vertex


def stock_face(s: Stock) -> k.Shape:
    if not 0 <= s.pilot_diameter < s.diameter:
        raise k.GeometryError("Invalid pilot")
    r = s.diameter / 2
    if s.pilot_bottom is None:
        return k.box(s.rear, s.pilot_diameter / 2, s.front, r)
    if not s.rear <= s.pilot_bottom < s.front or not s.pilot_diameter:
        raise k.GeometryError("Pilot depth outside stock")
    return k.subtract(
        k.box(s.rear, 0, s.front, r), k.box(s.pilot_bottom, 0, s.front, s.pilot_diameter / 2)
    )


def incoming(p: Profile, i: int) -> k.Curve:
    a, b = p.vertices[i - 1].point.zx, p.vertices[i].point.zx
    v = p.vertices[i]
    if v.center is None:
        return k.Curve(a, b)
    edge = k.Curve.arc(a, b, v.center.zx, v.clockwise)
    # Check the lower extremum of the actual arc in physical section coordinates.
    if edge.center.imag < abs(a - edge.center):
        import cmath
        from math import pi

        q = (cmath.phase(-1j / (a - edge.center)) * (1 if edge.sweep > 0 else -1)) % (2 * pi)
        if q <= abs(edge.sweep):
            raise k.GeometryError("Arc crosses the axis")
    return edge


@dataclass(frozen=True)
class Region:
    profile: Profile
    section: k.Shape
    zones: dict[str, k.Shape]

    def contour_owners(self):
        """Valid dividers terminate at authored vertices. Use open-edge midpoints for display."""
        result = {}
        for i, v in enumerate(self.profile.vertices):
            if v.role == Role.CONTOUR:
                middle = incoming(self.profile, i).point(0.5)
                cells = [
                    key
                    for key, shape in self.zones.items()
                    if k.location(shape, middle) == "contact"
                ]
                result[v.id] = cells[0] if len(cells) == 1 else None
        return result

    def select(self, keys: tuple[str, ...] | None):
        if keys is None:
            return self.section
        if not keys or len(set(keys)) != len(keys) or set(keys) - self.zones.keys():
            raise k.GeometryError("Reconfirm selected zones")
        return k.union(self.zones[key] for key in keys)


def resolve(p: Profile) -> Region:
    points = {v.id: v.point.zx for v in p.vertices}
    if (
        len(points) != len(p.vertices)
        or len(set(points.values())) != len(points)
        or any(x.imag < 0 for x in points.values())
    ):
        raise k.GeometryError("Invalid or coincident vertices")
    edges = [incoming(p, i) for i in range(len(p.vertices))]
    f = k.face(edges)
    ds = {}
    for d in p.divisions:
        if d.id in ds or not {d.start, d.end} <= points.keys():
            raise k.GeometryError("Invalid divider references")
        first, last = sorted([d.start, d.end])
        c = k.Curve(points[first], points[last])
        if k.location(f, c.point(0.5)) != "inside":
            raise k.GeometryError("Division must be internal")
        ds[d.id] = c
    result = k.split_region(f, ds)
    appearances = Counter(side for _, sides in result for side in sides)
    if appearances != Counter((name, b) for name in ds for b in [True, False]):
        raise k.GeometryError("Crossing, overlapping or dangling line")
    zones = {json.dumps([p.id, sides], separators=(",", ":")): s for s, sides in result}
    if len(zones) != len(result) or abs(sum(map(k.area, zones.values())) - k.area(f)) > 1e-8:
        raise k.GeometryError("Partition lost coverage")
    return Region(p, f, zones)


def rebind(old: Region, new: Region, keys: tuple[str, ...] | None):
    """Preserve whole intent. Transfer subdivisions only on proven equivalent coverage."""
    if old.profile.id != new.profile.id:
        raise k.GeometryError("Different profiles")
    if keys is None:
        return None
    original = old.select(keys)
    if old.profile == new.profile:
        return keys

    # A retargeted endpoint or changed surface role can change intent at equal area.
    def topology(p):
        return {d.id: frozenset([d.start, d.end]) for d in p.divisions}

    a, b = topology(old.profile), topology(new.profile)
    av = {v.id: v.role for v in old.profile.vertices}
    bv = {v.id: v.role for v in new.profile.vertices}
    if (
        any(a[i] != b[i] for i in a.keys() & b.keys())
        or not av.keys() <= bv.keys()
        or any(av[i] != bv[i] for i in av)
    ):
        raise k.GeometryError("Authored references changed. Reselect.")
    chosen = tuple(name for name, s in new.zones.items() if k.faces(k.common(s, original)))
    if not chosen:
        raise k.GeometryError("No corresponding material")
    proposed = new.select(chosen)
    if k.faces(k.subtract(proposed, original)) or k.faces(k.subtract(original, proposed)):
        raise k.GeometryError("Authority changed. Review selection.")
    return chosen


def insert_vertex(p: Profile, edge_id: str, fraction: float) -> Profile:
    i = next(i for i, v in enumerate(p.vertices) if v.id == edge_id)
    c = incoming(p, i)
    w = c.portion(0, fraction).b
    c.portion(fraction, 1)
    end = p.vertices[i]
    added = Vertex(Point(w.real, w.imag), end.role, end.center, end.clockwise)
    new = replace(p, vertices=p.vertices[:i] + (added,) + p.vertices[i:])
    resolve(new)
    return new


def corner(p: Profile, key: str, size: float, *, rounded: bool) -> Profile:
    """Explicit line-line trim. Chamfer size is equal physical setback, fillet size is radius."""
    if size <= 0:
        raise k.GeometryError("Select a positive size")
    if any(key in (d.start, d.end) for d in p.divisions):
        raise k.GeometryError("Reassign attached divider before trimming")
    i = next(i for i, v in enumerate(p.vertices) if v.id == key)
    j = (i + 1) % len(p.vertices)
    a, b = incoming(p, i), incoming(p, j)
    if a.center is not None or b.center is not None:
        raise k.GeometryError("Corner requires straight neighbors")
    u, v = a.tangent(1), b.tangent(0)
    turn = u.conjugate() * v
    if abs(turn.imag) < 1e-10:
        raise k.GeometryError("No distinct corner")
    trim = size * tan(acos(max(-1.0, min(1.0, turn.real))) / 2) if rounded else size
    if trim >= min(a.length, b.length) - k.EPS:
        raise k.GeometryError("Break exceeds available edge")
    x, y = a.b - u * trim, b.a + v * trim
    center = x + u * 1j * (size if turn.imag > 0 else -size)
    end = replace(p.vertices[i], point=Point(x.real, x.imag))
    arc = Vertex(
        Point(y.real, y.imag),
        p.vertices[j].role,
        Point(center.real, center.imag) if rounded else None,
        rounded and turn.imag < 0,
        id=key + ".break",
    )
    out = replace(p, vertices=p.vertices[:i] + (end, arc) + p.vertices[i + 1 :])
    resolve(out)
    return out


def arc_solutions(a, b, radius):
    """All radius-defined arcs between distinct points, ordered short before long."""
    from math import sqrt

    d = b - a
    if abs(d) <= k.EPS or radius < abs(d) / 2:
        raise k.GeometryError("Radius must be at least half the physical chord")
    h = sqrt(max(0, (radius - abs(d) / 2) * (radius + abs(d) / 2)))
    centers = (
        ((a + b) / 2,)
        if h < k.EPS
        else tuple((a + b) / 2 + sign * 1j * d / abs(d) * h for sign in (1, -1))
    )
    curves = [k.Curve.arc(a, b, c, cw) for c in centers for cw in (False, True)]
    return tuple(sorted(curves, key=lambda e: (abs(e.sweep), e.sweep)))
