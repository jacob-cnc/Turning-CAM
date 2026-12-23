"""Level-first roughing of recessed OD and ID sections with one or more lands."""

from dataclasses import replace
from itertools import pairwise
from math import ceil

from . import kernel as k
from .domain import Kind, Strategy
from .engagement import forbidden
from .finish import finish_levels, restricted
from .longitudinal import extrema, limits
from .peck import rough_pecks
from .planner import ordered_intervals, cleanup, contour_levels, crossings, feature_stations, schedule, straight_z_levels
from .stock import Command, Rejected, StockState
from .tooling import mount


def free_intervals(obstacle, r, rear, front):
    """Split at all true events, not just alternating boundary intersections."""
    cuts = {rear, front}
    for e in k.boundary(obstacle):
        cuts.update(z for z in crossings(e, r) if rear < z < front)
    spans = []
    for a, b in pairwise(sorted(cuts, reverse=True)):
        if a - b <= k.EPS:
            continue
        if k.location(obstacle, complex((a + b) / 2, r)) == "inside":
            continue
        if spans and abs(spans[-1][1] - a) < k.EPS:
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((a, b))
    return spans


def escape_stations(obstacle, end, start, r, clear, cushion):
    """Rank radial openings along an already cut Z interval, nearest exit first.

    Project each connected obstacle over the entire radial return, including
    circular extrema. These are only candidates. The stage obstacle excludes
    roughable stock, so the transaction must still check actual remaining stock.
    """
    if start - end > 2 * cushion and abs(clear - r) > k.EPS:
        try:
            strip = k.box(end, min(r, clear), start, max(r, clear))
            blocked = sorted(limits(f, 1)[:2] for f in k.faces(k.common(obstacle, strip)))
        except (k.GeometryError, RuntimeError):
            blocked = [(end, start)]
        cursor = end
        for lo, hi in [*blocked, (start, start)]:
            if lo - cursor >= 2 * cushion:
                yield cursor + cushion
            cursor = max(cursor, hi)
    # Recheck even this exact reversal. Reachability is never assumed.
    yield start


def radial_stop(obstacle, rotated, z, clear, limit, sign):
    """First reachable boundary from clearance, measured in physical radius."""
    top = sign * clear
    if top <= limit + k.EPS:
        return None
    levels = {top, limit}
    for e in rotated:
        levels.update(-sign * x for x in crossings(e, z) if limit < -sign * x < top)
    # Touching a flank or isolated tangent does not block the ray.
    for a, b in pairwise(sorted(levels, reverse=True)):
        if a - b <= k.EPS:
            continue
        if k.location(obstacle, complex(z, sign * (a + b) / 2)) == "inside":
            return None if top - a <= k.EPS else sign * a
    return sign * limit


def radial_grid(eligible, op, t, rear, front, extra, edges=()):
    """Anchor the opening plunge and advance toward the back wall."""
    lo, hi, _ = limits(eligible, 1)
    start = min(front - extra, hi + t.nose)
    end = max(rear + extra, lo - t.nose)
    span = start - end
    if span < -k.EPS:
        raise Rejected("Nose and allowance do not fit between recess walls")
    if span <= k.EPS:
        if op.count and op.count != 1:
            raise Rejected("Single-track recess requires one pass")
        return ((start + end) / 2,), op.doc or 2 * t.nose
    if op.count == 1:
        raise Rejected("Choose at least two X passes between recess walls")
    if op.count and t.kind in (Kind.BUTTON, Kind.ID_BUTTON):
        minimum = 1 + ceil(span / (2 * t.nose) - 1e-12)
        if op.count < minimum:
            raise Rejected(
                f"Button spacing leaves uncut strips. Increase X pass count to at least {minimum} including the opening plunge."
            )
    grid = replace(op, count=op.count - 1) if op.count else op
    offsets = schedule(span, grid, t, fixed=feature_stations(edges, start, 1))
    return (start, *(start - d for d in offsets[:-1]), end), op.doc or span / len(offsets)


def plan(builder, op, region, zone, *, permission=None, grid=(), rising=False):
    partial = permission is not None
    p = region.profile
    owners = region.contour_owners()
    selected = region.zones if op.zones is None else op.zones
    targets = tuple(key for key, owner in owners.items() if owner in selected)
    if any(owner is None for owner in owners.values()):
        raise Rejected("Cannot identify the zone owning a recess edge")
    if op.finish_edges and not set(op.finish_edges) <= set(targets):
        raise Rejected("Finish edge outside selected recess zones")
    if op.face:
        raise Rejected("Separate facing from recessed profile work")
    blank = builder.blank
    cl = builder.clearance
    material = builder.state.shape
    sign = -1 if op.internal else 1
    kept = k.subtract(blank, zone)
    stock = builder.job.stock
    rear, front, _ = limits(zone, sign)
    rim = stock.diameter / 2
    if op.internal:
        entry = k.common(material, k.box(rear, 0, stock.front, stock.diameter / 2))
        rim = limits(entry, -1)[2]
        if rim >= -k.EPS:
            raise Rejected("Pilot required to reach the recess")

    def stage(settings, leave):
        t = builder.tools[settings.tool]
        if t.kind not in ((Kind.ID_BUTTON, Kind.BORE) if op.internal else (Kind.BUTTON, Kind.TURN)):
            raise Rejected("Incompatible recess tool")
        m = mount(t)
        zsafe = stock.front + m.insert.support(-1) + cl.axial
        rsafe = sign * (rim + t.nose + (cl.approach if op.internal else cl.radial))
        home = complex(zsafe, 0 if op.internal else rsafe)
        allowed = permission if partial else k.subtract(zone, k.offset(kept, leave))
        owned = k.common(zone, allowed) if partial else allowed
        extra = t.nose + leave

        def trace(key, optional, *, intermediate=False, outer=None):
            offset = k.offset(kept, extra)
            chain = k.boundary(offset)
            if op.internal:
                chain = tuple(c.reversed() for c in reversed(chain))
            edges = op.finish_edges if not optional else None
            if edges is None:
                edges = targets
            if not edges:
                raise Rejected("No contour edges in the selected recess zones")
            restricted(
                builder,
                replace(op, finish_edges=edges),
                p,
                settings,
                m,
                chain,
                allowed,
                extra,
                home,
                rsafe,
                key,
                optional,
                intermediate=intermediate,
                outer=outer,
            )

        def rough():
            exclusion = None
            if builder.state.history and t.kind in (Kind.BUTTON, Kind.ID_BUTTON):
                # Do not hide an inaccessible, untouched opening behind a rest check.
                try:
                    if k.faces(k.subtract(k.common(blank, allowed), material)):
                        exclusion = k.offset(kept, extra)
                except (k.GeometryError, RuntimeError):
                    # The optional shortcut must not replace the normal access test.
                    exclusion = None
            eligible = builder.rough_remaining(op, owned, t, exclusion)
            if eligible is None:
                return
            # Earlier zones are available for approach and withdrawal, but
            # leftover material there must not set the next zone's depth grid.
            if partial and len(selected) > 1 and op.strategy == Strategy.Z:
                eligible = k.common(eligible, region.zones[selected[-1]])
                if not k.faces(eligible):
                    return
            outer = limits(eligible, sign)[2]
            if grid:
                # Include stock left above an interior divider in the DOC
                # budget when opening the pocket below it.
                target = region.zones[selected[-1]]
                lo, hi, _ = limits(target, sign)
                band = k.common(k.common(material, allowed), k.box(lo, 0, hi, rim))
                if k.faces(band):
                    outer = max(outer, limits(band, sign)[2])
            floor = min(sign * v.imag for v in extrema(eligible))
            span = outer - floor
            if op.strategy == Strategy.CONTOUR:
                envelope = outer + m.insert.support(-sign * 1j)

                def follow(gap, key):
                    stage(settings, leave + gap)[1](
                        key, True, intermediate=partial or gap > k.EPS, outer=envelope
                    )

                contour_levels(builder, op, kept, leave, t, span, follow)
                return
            hard = k.subtract(material, allowed)
            # Mirror the original opposite wall conservatively for bar access.
            if op.internal:
                hard = k.union((hard, k.mirrored(material)))
            obstacle = forbidden(hard, m)
            # A shared edge permits nose overlap, not a plunge through a
            # buried zone. Check access above each scheduled depth against
            # live material in later zones, without granting it a cutting move.
            later = k.subtract(allowed, zone) if partial and op.strategy == Strategy.Z else None

            def stroke(key, points):
                cmds = []
                cur = home
                for dst, label in [
                    (complex(zsafe, rsafe), "position"),
                    *points,
                    (complex(zsafe, rsafe), "return"),
                    (home, "return"),
                ]:
                    if abs(dst - cur) <= k.EPS:
                        continue
                    grant = allowed if label in ("entry", "cut", "withdraw") else None
                    cmds.append(Command(k.Curve(cur, dst), m, grant, label))
                    cur = dst
                builder.commit(f"{op.id}/{key}", settings, rough_pecks(op, key, cmds), True)

            if op.strategy == Strategy.X:
                # Protected material and the clearance datum stay fixed for
                # this stage. StockState checks each sweep against live stock.
                edges = tuple(k.boundary(obstacle))
                if op.doc and len(k.faces(zone)) > 1:
                    spacing = op.doc
                    stations = []
                    for pocket in k.faces(zone):
                        remaining = k.common(eligible, pocket)
                        if k.faces(remaining):
                            lo, hi, _ = limits(pocket, sign)
                            stations.extend(radial_grid(remaining, op, t, lo, hi, extra, edges)[0])
                    stations.sort(reverse=True)
                else:
                    stations, spacing = radial_grid(eligible, op, t, rear, front, extra, edges)
                rotated = tuple(c.quarter_turn() for c in edges)
                before = builder.state
                for i, z in enumerate(stations, 1):
                    r = radial_stop(obstacle, rotated, z, rsafe, floor + t.nose, sign)
                    if r is None or sign * r >= outer + t.nose - k.EPS:
                        continue
                    point = complex(z, rsafe)
                    stroke(
                        f"x-{i}",
                        [(point, "position"), (complex(z, r), "cut"), (point, "feed return")],
                    )
                if builder.state is before:
                    raise Rejected(
                        "No accessible X plunge reaches stock. Check insert, bar and pilot."
                    )
            else:
                fixed = feature_stations(k.boundary(obstacle), outer + t.nose, sign * 1j)
                if not grid:
                    depths = straight_z_levels(span, op, t, fixed=fixed)
                else:
                    fixed = tuple(fixed)
                    # Clip the common grid to this stage. Keep the local floor
                    # and subdivide any gap larger than the allowed radial DOC.
                    top = outer + t.nose
                    if rising and len(selected) > 1 and min(v.imag for v in extrema(owned)) + t.nose <= grid[-1] + k.EPS:
                        span = max(span, top - grid[-1])
                    if min(v.imag for v in extrema(target)) <= k.EPS and grid[-1] < top-span:
                        # Use the compensated nose blend level at the face.
                        span = top - grid[-1]
                    stops = [top - r for r in grid if k.EPS < top - r < span - k.EPS]
                    # A sloping division can block the deepest level across
                    # most of the zone. Also clear to its shallow end.
                    for edge in k.boundary(target):
                        if edge.center or abs(edge.a.real-edge.b.real) <= k.EPS:
                            continue
                        if abs(edge.a.imag-edge.b.imag) <= k.EPS:
                            continue
                        if k.location(region.section, edge.point(.5)) != "inside":
                            continue
                        depth = outer - max(edge.a.imag, edge.b.imag) - leave
                        if k.EPS < depth < span-k.EPS and all(abs(d-depth)>k.EPS for d in stops):
                            stops.append(depth)
                    stops.sort()
                    depths = []
                    last = 0
                    for stop in stops + [span]:
                        steps = schedule(stop-last, op, t, fixed=(x-last for x in fixed))
                        depths.extend(last + d for d in steps)
                        last = stop

                # Bound the axial stroke by the nominal division at the
                # cutting radius. Only the true obstacle constrains the
                # insert and holder. The nose can straddle a shared edge.
                staged = partial and len(selected) > 1
                if staged:
                    lo, hi, _ = limits(region.zones[selected[-1]], sign)

                def candidates():
                    for i, d in enumerate(depths, 1):
                        r = sign * (outer + t.nose - d)
                        intervals = free_intervals(obstacle, r, rear, front)
                        if not intervals:
                            raise Rejected(f"No anchor interval at recess level {i}")
                        if partial:
                            guides = free_intervals(kept, r - sign*t.nose, rear, front)
                            intervals = [(min(a, x), max(b, y)) for a, b in intervals
                                         for x, y in guides if min(a, x) > max(b, y) + k.EPS]
                        for j, (a, b) in enumerate(intervals, 1):
                            if staged and (a <= lo + k.EPS or b >= hi + t.nose - k.EPS):
                                continue
                            yield a, b, r, f"level-{i}/stroke-{j}"

                for a, b, r, key in ordered_intervals(candidates(), op):
                    approach = complex(a, rsafe)
                    start = complex(a, r)
                    if later is not None:
                        step = op.doc or span / op.count
                        above = start + sign * step * 1j
                        if sign * (rsafe - above.imag) > k.EPS:
                            stock = k.common(builder.state.shape, later)
                            if k.faces(stock):
                                check = Command(k.Curve(approach, above), m, None, "approach")
                                StockState(stock).apply([check])
                    cut = [(approach, "position"), (start, "entry"), (complex(b, r), "cut")]
                    try:
                        stroke(key, [*cut, (complex(b, rsafe), "withdraw")])
                    except Rejected as first:
                        if first.diagnostic.movement not in ("withdraw", "return"):
                            raise
                        # The first transaction made no changes. Re-evaluate
                        # the whole stroke, backing out with no cutting grant.
                        for z in escape_stations(obstacle, b, a, r, rsafe, cl.cushion):
                            try:
                                stroke(
                                    key,
                                    [
                                        *cut,
                                        (complex(z, r), "feed return"),
                                        (complex(z, rsafe), "feed return"),
                                    ],
                                )
                                break
                            except Rejected:
                                continue
                        else:
                            raise
                spacing = op.doc or span / op.count
            if op.cleanup:
                cleanup(
                    builder,
                    op,
                    kept,
                    leave,
                    spacing,
                    lambda x: stage(settings, x)[1],
                )

        return rough, trace

    leave = op.leave_dia / 2
    if op.rough:
        from .planner import zone_passes
        if not partial:
            zone_passes(builder, op, region)
            material = builder.state.shape
        stage(op.rough, leave)[0]()
    if partial:
        return
    if op.finish:
        for index, left in finish_levels(op):
            stage(op.finish, left)[1](f"finish-{index}", False)
    builder.residuals.append((op.id, k.common(builder.state.shape, zone)))
