"""Blade profiles in station/depth coordinates. Only stock transactions remove material."""

from dataclasses import dataclass
from math import ceil, pi

from . import kernel as k
from .cycles import blade_stages, plunge_count
from .domain import GrooveFinish, Grooving
from .engagement import forbidden, sweep
from .finish import _fraction
from .longitudinal import extrema, limits
from .planner import crossings, levels
from .stock import Command, Rejected
from .tooling import mount


@dataclass(frozen=True)
class Frame:
    """Self-inverse map. Station increases across the groove, height toward air."""

    face: bool
    inside: bool

    def point(self, p):
        if self.face:
            return complex(p.imag, p.real)
        return p.conjugate() if self.inside else p

    def edge(self, e):
        return k.Curve(
            self.point(e.a),
            self.point(e.b),
            None if e.center is None else self.point(e.center),
            -e.sweep if self.inside or self.face else e.sweep,
        )

    def box(self, a, b, low, high):
        if b <= a or high <= low:
            raise Rejected("Groove has no open span")
        return k.polygon(
            *(self.point(complex(u, v)) for u, v in ((a, low), (b, low), (b, high), (a, high)))
        )


def rim_chain(frame, shape, rim):
    """Remove the one open rim from a closed section. Refuse ambiguous openings."""
    loops = list(k.loops(shape))
    if len(loops) != 1:
        raise Rejected("Blade needs one connected opening. Select one groove zone.")
    edges = [frame.edge(e) for e in loops[0]]
    cap = [
        e.center is None and max(abs(e.a.imag - rim), abs(e.b.imag - rim)) <= k.EPS for e in edges
    ]
    starts = [i for i in range(len(edges)) if cap[i - 1] and not cap[i]]
    if len(starts) != 1:
        raise Rejected("Close the groove across a single straight opening")
    i = starts[0]
    path = []
    while not cap[i]:
        path.append(edges[i])
        i = (i + 1) % len(edges)
    if path[0].a.real > path[-1].b.real:
        path = [e.reversed() for e in reversed(path)]
    return path


def opening(frame, zone, m, leave, style, shared):
    pts = [frame.point(p) for p in extrema(zone)]
    a, b = min(p.real for p in pts), max(p.real for p in pts)
    bottom, rim = min(p.imag for p in pts), max(p.imag for p in pts)
    authored = rim_chain(frame, zone, rim)
    # Extend the protected flanks past the aperture. This defines permission
    # even when a previous operation removed one of the surrounding lands.
    pad = (
        m.insert.support(1)
        + m.insert.support(-1)
        + m.insert.support(1j)
        + m.insert.support(-1j)
        + leave
    )
    kept = k.subtract(frame.box(a - pad, b + pad, bottom - pad, rim), zone)
    protected = k.offset(kept, leave)
    if style == GrooveFinish.WALLS:
        floor_parts(authored)
        if shared > leave:
            protected = k.union([protected, frame.box(a, b, bottom - pad, bottom + shared)])
    mask = k.subtract(zone, protected)
    if not k.faces(mask):
        raise Rejected("Leave consumes the groove")
    obstacle = forbidden(protected, m)
    top = rim + m.insert.radius + leave
    free = k.subtract(frame.box(a, b, bottom, top), obstacle)
    if max(k.tolerance(x) for x in (protected, obstacle, free)) > 0.0001:
        raise Rejected("Blade offset exceeds the geometry tolerance budget")
    path = rim_chain(frame, free, top)
    # A station must have a single line of withdrawal for plunge planning.
    for c in path:
        n = max(1, ceil(abs(c.sweep) / (pi / 2)))
        if any(c.tangent(i / n).real < -k.EPS for i in range(n + 1)):
            raise Rejected("Re-entrant blade path needs a separate groove window")
    if style == GrooveFinish.FLOOR:
        _, base, _ = floor_parts(authored)
        left = base[0].a.real + shared
        right = base[-1].b.real - shared
        lo = left + m.insert.support(frame.point(-1))
        hi = right - m.insert.support(frame.point(1))
        if hi - lo <= k.EPS:
            raise Rejected("Need a wider flat for floor-only traverse")
        mask = k.common(mask, frame.box(left, right, bottom, rim))
        path = [
            k.Curve(
                complex(lo, bottom + leave + m.insert.radius),
                complex(hi, bottom + leave + m.insert.radius),
            )
        ]
    lowest = min(frame.point(v).imag for v in extrema(free))
    return mask, path, rim, lowest, kept


def divide(path, station):
    """Trim a line or native arc at a handoff station without a chordal fit."""
    for i, c in enumerate(path):
        if abs(c.a.real - station) <= k.EPS:
            return path[:i], path[i:]
        if c.a.real < station < c.b.real - k.EPS:
            for x in crossings(c.quarter_turn(), station):
                f = _fraction(c, complex(station, -x))
                if f is not None and 0 < f < 1:
                    return path[:i] + [c.portion(0, f)], [c.portion(f, 1)] + path[i + 1 :]
    raise Rejected("Cannot locate a split on the compensated groove")


def reverse(path):
    return [e.reversed() for e in reversed(path)]


def floor_parts(path):
    flat = [i for i, c in enumerate(path) if c.center is None and abs(c.a.imag - c.b.imag) <= k.EPS]
    if not flat or flat != list(range(flat[0], flat[-1] + 1)):
        raise Rejected("Choose continuous or split for a groove without one flat floor")
    a, b = flat[0], flat[-1] + 1
    if not a or b == len(path) or any(c.a.imag < path[a].a.imag - k.EPS for c in path):
        raise Rejected("No distinct floor between groove walls")
    return path[:a], path[a:b], reverse(path[b:])


def finish_runs(style, path):
    if style in (GrooveFinish.CONTINUOUS, GrooveFinish.FLOOR):
        return [path]
    if style == GrooveFinish.SPLIT:
        left, right = divide(path, (path[0].a.real + path[-1].b.real) / 2)
        return [left, reverse(right)]
    if style in (GrooveFinish.SEPARATE, GrooveFinish.WALLS):
        left, base, right = floor_parts(path)
        return [left, right, base] if style == GrooveFinish.SEPARATE else [left, right]
    raise Rejected("Use continuous, split or separate finishing for a profiled groove")


def stations(path, op, tool, leave):
    inset = tool.nose + leave
    first, last = path[0].a.real + inset, path[-1].b.real - inset
    if last < first - k.EPS:
        raise Rejected("Blade does not fit the opening with this leave")
    n = plunge_count(op, tool, last - first) - 1
    grid = [first + (last - first) * i / n for i in range(n + 1)] if n else [(first + last) / 2]
    if op.grooving == Grooving.STAGGER:
        grid = grid[::2] + grid[1::2]
    rotated = [e.quarter_turn() for e in path]
    for u in grid:
        hits = [-v for e in rotated for v in crossings(e, u)]
        if not hits:
            raise Rejected("Cannot establish blade stop at a plunge station")
        yield complex(u, min(hits))


def layers(path, top, bottom, peck):
    """Cut reachable cross sections, then follow the actual boundary."""
    if peck:
        for d in levels(top - bottom, peck)[:-1]:
            height = top - d
            hits = []
            for c in path:
                for u in crossings(c, height):
                    if not any(abs(u - v) <= k.EPS for v in hits):
                        hits.append(u)
            if len(hits) != 2:
                raise Rejected("Traverse crosses an interrupted opening. Choose plunge roughing.")
            yield [k.Curve(complex(min(hits), height), complex(max(hits), height))]
    yield path


def plan(builder, op, zone, axis):
    frame = Frame(op.face, op.internal)
    stock = builder.job.stock
    cl = builder.clearance
    entry = stock.front if op.face else stock.diameter / 2
    if op.internal:
        rear = limits(zone, 1)[0]
        section = k.common(builder.state.shape, k.box(rear, 0, stock.front, stock.diameter / 2))
        entry = limits(section, -1)[2]
        if entry >= -k.EPS:
            raise Rejected("Prepare a pilot before an ID groove")
    for name, settings, leave in blade_stages(op):
        tool = builder.tools[settings.tool]
        if tool.kind != axis:
            raise Rejected("Select a blade for the chosen side")
        m = mount(tool)
        style = GrooveFinish.PATTERN if name == "rough" else op.groove_finish
        mask, path, rim, lowest, kept = opening(frame, zone, m, leave, style, op.leave_dia / 2)
        trace = style != GrooveFinish.PATTERN or op.grooving == Grooving.TRAVERSE
        cleanup = name == "rough" and not trace and op.cleanup
        if cleanup and not tool.lateral:
            raise Rejected(
                "Rough cleanup needs lateral cutting capability. Disable cleanup or choose a side-cutting blade."
            )
        if trace and not tool.lateral:
            raise Rejected("Profile following needs lateral cutting capability")
        first = (
            stock.diameter / 2 + cl.radial if op.face else stock.front + cl.axial
        ) + tool.width / 2
        safe = 0 if op.internal else entry + tool.nose + (cl.axial if op.face else cl.radial)
        home = complex(first, safe)
        clear = max(entry, rim + leave) + tool.nose + cl.approach
        if op.internal and clear > 0:
            raise Rejected("Insufficient pilot clearance for the blade")
        existing = k.common(builder.state.shape, mask)
        if k.faces(existing):
            outer = max(frame.point(v).imag for v in extrema(existing))
            if outer - min(frame.point(v).imag for v in extrema(mask)) > tool.length + k.EPS:
                raise Rejected("Blade reach is shorter than the groove depth")
        if trace:
            if style == GrooveFinish.PATTERN:
                runs = layers(path, rim + tool.nose + leave, lowest, op.peck)
            else:
                runs = finish_runs(style, path)
            tracks = [(edges[0].a, edges) for edges in runs]
        else:
            tracks = [(point, []) for point in stations(path, op, tool, leave)]
        if cleanup:
            tracks.append((path[0].a, path))
        for index, (point, edges) in enumerate(tracks, 1):
            cmds = []
            cur = home

            def line(end, label, cmds=cmds, m=m, mask=mask):
                nonlocal cur
                if abs(end - cur) > k.EPS:
                    c = k.Curve(frame.point(cur), frame.point(end))
                    cmds.append(Command(c, m, mask if label == "cut" else None, label))
                    cur = end

            line(complex(first, clear), "position")
            line(complex(point.real, clear), "approach")
            if edges:
                line(point, "cut")
                for e in edges:
                    cmds.append(Command(frame.edge(e), m, mask, "cut"))
                    cur = e.b
            else:
                route = k.Curve(frame.point(cur), frame.point(point))
                local = k.common(builder.state.shape, sweep(m.insert, route))
                outer = max((frame.point(v).imag for v in extrema(local)), default=None)
                if outer is None and name == "rough":
                    continue
                start = (outer if outer is not None else entry) + tool.nose
                depth = start - point.imag
                if depth <= k.EPS:
                    continue
                for d in levels(depth, op.peck or depth):
                    bottom = complex(point.real, start - d)
                    line(bottom, "cut")
                    if d < depth:
                        if op.chip_break:
                            line(bottom + op.chip_break * 1j, "chip break")
                        else:
                            line(complex(point.real, clear), "return")
                            line(bottom + cl.approach * 1j, "approach")
            line(complex(cur.real, clear), "feed return")
            line(complex(first, clear), "return")
            line(home, "return")
            if cleanup and edges:
                before = builder.state
                builder.commit(f"{op.id}/cleanup", settings, cmds, True)
                if op.peck and builder.state is not before:
                    removed = k.subtract(before.shape, builder.state.shape)
                    excess = k.subtract(removed, k.offset(kept, leave + op.peck))
                    if k.faces(excess):
                        builder.state = before
                        builder.strokes.pop()
                        raise Rejected(
                            "Cleanup stock exceeds the peck depth. Reduce plunge spacing or use traverse roughing.",
                            excess,
                        )
            else:
                builder.commit(f"{op.id}/{name}-{index}", settings, cmds, name == "rough")
    builder.residuals.append((op.id, k.common(builder.state.shape, zone)))
