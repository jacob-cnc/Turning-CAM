"""Resolve immutable authored geometry into physical sections and machining authority."""

import json
from collections import Counter
from dataclasses import dataclass, replace
from math import acos, isfinite, tan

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
    if len(p.vertices) >= 3 and p.vertices[0].point == p.vertices[-1].point:
        raise k.GeometryError(
            "Last row repeats the first. Row 1 closes the profile. Set its incoming role, then remove the duplicate last row."
        )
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
        raise k.GeometryError(
            "A divider endpoint, vertex or edge role changed. Reselect the machining area."
        )
    # A rotated start row is harmless. Reordering old vertices or assigning
    # a new surface role to part of a split edge requires fresh consent.
    order = [v.id for v in new.profile.vertices if v.id in av]
    start = order.index(old.profile.vertices[0].id)
    if order[start:] + order[:start] != list(av):
        raise k.GeometryError("Boundary order changed. Reselect.")
    role = av[order[0]]
    for v in reversed(new.profile.vertices):
        if v.id in av:
            role = av[v.id]
        elif v.role != role:
            raise k.GeometryError("Split surface role changed. Reselect.")
    chosen = tuple(name for name, s in new.zones.items() if k.faces(k.common(s, original)))
    if not chosen:
        raise k.GeometryError("No edited zone overlaps the original selection.")
    proposed = new.select(chosen)
    if k.faces(k.subtract(proposed, original)):
        raise k.GeometryError("An edited zone extends outside the original selection.")
    if k.faces(k.subtract(original, proposed)):
        raise k.GeometryError("The edited zones no longer cover the full original selection.")
    return chosen


def rebind_edges(old: Region, new: Region, edges, zones, *, edge_name=str):
    """Follow the same directed curve through a chain of added vertices."""
    if edges is None:
        return None
    if old.profile.id != new.profile.id:
        raise k.GeometryError("Different profiles")
    old_indices = {v.id: i for i, v in enumerate(old.profile.vertices)}
    vertices = new.profile.vertices
    indices = {v.id: i for i, v in enumerate(vertices)}
    owners = new.contour_owners()
    result = []
    for key in edges:
        label = edge_name(key)
        if key not in old_indices or key not in indices:
            raise k.GeometryError(f"Finish edge {label} was removed. Reselect.")
        i = old_indices[key]
        original = incoming(old.profile, i)
        start = old.profile.vertices[i - 1]
        j = indices[key]
        pieces = [j]
        while vertices[j - 1].id not in old_indices:
            j = (j - 1) % len(vertices)
            pieces.append(j)
        if (
            vertices[j - 1].id != start.id
            or vertices[j - 1].point != start.point
            or vertices[indices[key]].point != old.profile.vertices[i].point
        ):
            raise k.GeometryError(f"Endpoints of finish edge {label} changed. Reselect.")
        sweep = 0.0
        for index in reversed(pieces):
            child = vertices[index]
            owner = owners.get(child.id)
            if owner is None or (zones is not None and owner not in zones):
                raise k.GeometryError(f"Finish edge {label} lost zone permission. Reselect.")
            piece = incoming(new.profile, index)
            if piece.center != original.center:
                raise k.GeometryError(f"Finish curve {label} changed. Reselect.")
            if piece.center is None:
                direction = (original.b - original.a) / original.length
                extent = (piece.b - original.a) * direction.conjugate()
                if (
                    abs(extent.imag) > k.EPS
                    or ((piece.b - piece.a) * direction.conjugate()).real <= 0
                ):
                    raise k.GeometryError(f"Finish line {label} changed. Reselect.")
            else:
                radius = abs(original.a - original.center)
                if (
                    piece.sweep * original.sweep <= 0
                    or abs(abs(piece.b - piece.center) - radius) > k.EPS
                ):
                    raise k.GeometryError(f"Finish arc {label} changed. Reselect.")
                sweep += piece.sweep
            result.append(child.id)
        if abs(sweep - original.sweep) > 1e-9:
            raise k.GeometryError(f"Finish arc span {label} changed. Reselect.")
    return tuple(result)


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
    """Chamfer uses equal distances along each edge. A round uses physical radius."""
    if not isfinite(size) or size <= k.EPS:
        raise k.GeometryError("Select a positive size")
    if any(key in (d.start, d.end) for d in p.divisions):
        raise k.GeometryError("Reassign attached divider before trimming")
    i = next(i for i, v in enumerate(p.vertices) if v.id == key)
    j = (i + 1) % len(p.vertices)
    used = {p.id, *(v.id for v in p.vertices), *(d.id for d in p.divisions)}
    pair = corner_vertices(
        p.vertices[i - 1], p.vertices[i], p.vertices[j], size, rounded=rounded, used=used
    )
    out = replace(p, vertices=p.vertices[:i] + pair + p.vertices[i + 1 :])
    resolve(out)
    return out


def corner_vertices(previous, tip, following, size, *, rounded, used):
    """Local construction for a draft. Full profile validation still runs on acceptance."""
    if not isfinite(size) or size <= k.EPS:
        raise k.GeometryError("Select a positive size")
    p = Profile("Corner", (previous, tip, following), id="draft")
    key = tip.id
    a, b = incoming(p, 1), incoming(p, 2)
    u, v = a.tangent(1), b.tangent(0)
    turn = u.conjugate() * v
    if abs(turn.imag) < 1e-10:
        raise k.GeometryError("No distinct corner")
    curved = a.center is not None or b.center is not None
    if curved and rounded:
        fillet = k.curved_fillet(a, b, size)
        x, y, center = fillet.a, fillet.b, fillet.center
    else:
        trim = size * tan(acos(max(-1.0, min(1.0, turn.real))) / 2) if rounded else size
        if trim >= min(a.length, b.length) - k.EPS:
            raise k.GeometryError("Break exceeds available edge")
        if curved:
            x, y = a.point(1 - trim / a.length), b.point(trim / b.length)
        else:
            x, y = a.b - u * trim, b.a + v * trim
        center = x + u * 1j * (size if turn.imag > 0 else -size)
    end = replace(tip, point=Point(x.real, x.imag))
    # A second trim at the same incoming edge must preserve the earlier
    # break's identity, even when the new edge precedes it in wire order.
    name = key + ".break"
    suffix = 2
    while name in used:
        name = f"{key}.break{suffix}"
        suffix += 1
    arc = Vertex(
        Point(y.real, y.imag),
        following.role,
        Point(center.real, center.imag) if rounded else None,
        rounded and turn.imag < 0,
        id=name,
    )
    return end, arc


def with_arc(p, i, arc):
    """Change only the incoming support, preserving both endpoints and vertex roles."""
    v = p.vertices[i]
    if (
        arc.center is None
        or abs(arc.a - p.vertices[i - 1].point.zx) > k.EPS
        or abs(arc.b - v.point.zx) > k.EPS
    ):
        raise k.GeometryError("Arc does not join the selected endpoints")
    replacement = replace(
        v, center=Point(arc.center.real, arc.center.imag), clockwise=arc.sweep < 0
    )
    out = replace(p, vertices=p.vertices[:i] + (replacement,) + p.vertices[i + 1 :])
    resolve(out)
    return out


def tangent_solutions(p, i, *, open_wire=False):
    """Fixed endpoints, tangent to either adjoining edge, no automatic trims."""
    if open_wire and not 0 < i < len(p.vertices):
        raise k.GeometryError("Choose an existing segment of the open wire.")
    a, b = p.vertices[i - 1].point.zx, p.vertices[i].point.zx
    previous = None if open_wire and i == 1 else incoming(p, (i - 1) % len(p.vertices))
    following = (
        None if open_wire and i == len(p.vertices) - 1 else incoming(p, (i + 1) % len(p.vertices))
    )
    choices = []
    errors = []
    for title, build in (
        ("Previous", lambda: k.tangent_arc(a, b, previous.tangent(1))),
        ("Next", lambda: k.tangent_arc(b, a, -following.tangent(0)).reversed()),
    ):
        if (title == "Previous" and not previous) or (title == "Next" and not following):
            continue
        try:
            arc = build()
            if not open_wire:
                with_arc(p, i, arc)
        except (ValueError, RuntimeError) as exc:
            errors.append(f"{title} edge · {exc}")
            continue
        if (
            choices
            and abs(choices[0][1].center - arc.center) <= k.EPS
            and choices[0][1].sweep * arc.sweep > 0
        ):
            choices[0] = ("Both", choices[0][1])
        else:
            choices.append((title, arc))
    if not choices:
        raise k.GeometryError("\n".join(errors))
    return tuple(choices)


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


def bounded_radius_min(a, b):
    """Smallest circle whose minor arc is monotone in both Z and radius."""
    d = b - a
    short = min(abs(d.real), abs(d.imag))
    if not isfinite(abs(d)) or short <= k.EPS:
        raise k.GeometryError(
            "A bounded arc needs a change in both X and Z. Use a line or add a vertex at the turning point."
        )
    # At the limit the center aligns with one endpoint along the shorter
    # coordinate. Equating squared radii gives 2 R short = |chord|².
    return (d.real**2 + d.imag**2) / (2 * short)


def inside_endpoint_box(c):
    """Test the whole sweep, including every interior cardinal point."""
    z0, z1 = sorted((c.a.real, c.b.real))
    r0, r1 = sorted((c.a.imag, c.b.imag))
    return all(
        z0 - k.EPS <= p.real <= z1 + k.EPS and r0 - k.EPS <= p.imag <= r1 + k.EPS
        for p in k.curve_extrema(c)
    )


def bounded_arcs(a, b, radius):
    """Both bulges between fixed vertices. No major or overhanging alternative."""
    minimum = bounded_radius_min(a, b)
    if not isfinite(radius) or radius < minimum - k.EPS:
        raise k.GeometryError("Radius too small for these X and Z limits.")
    curves = tuple(c for c in arc_solutions(a, b, max(radius, minimum)) if inside_endpoint_box(c))
    if len(curves) != 2:
        raise k.GeometryError(
            "Cannot resolve both bounded arcs at this radius. Check the dimensions."
        )
    return tuple(sorted(curves, key=lambda c: c.sweep))
