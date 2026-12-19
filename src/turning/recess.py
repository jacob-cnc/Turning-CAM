"""Level-first roughing of recessed OD and ID sections with one or more lands."""

from dataclasses import replace
from itertools import pairwise
from math import ceil

from . import kernel as k
from .domain import Kind, Strategy
from .engagement import forbidden
from .finish import restricted
from .longitudinal import extrema, limits
from .planner import cleanup, crossings, schedule
from .stock import Command, Rejected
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


def radial_grid(eligible, op, t, rear, front, extra):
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
    offsets = schedule(span, grid, t)
    return (start, *(start - d for d in offsets[:-1]), end), op.doc or span / len(offsets)


def plan(builder, op, region, zone):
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
        allowed = k.subtract(zone, k.offset(kept, leave))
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
            eligible = k.common(material, allowed)
            if not k.faces(eligible):
                return
            outer = limits(eligible, sign)[2]
            floor = min(sign * v.imag for v in extrema(eligible))
            span = outer - floor
            if op.strategy == Strategy.CONTOUR:
                spacing = op.doc or span / op.count
                envelope = outer + m.insert.support(-sign * 1j)

                def level(gap, key):
                    before = builder.state
                    index = len(builder.strokes)
                    stage(settings, leave + gap)[1](
                        key, True, intermediate=gap > k.EPS, outer=envelope
                    )
                    if before is builder.state:
                        return None
                    removed = k.subtract(before.shape, builder.state.shape)
                    excess = k.subtract(removed, k.offset(kept, leave + gap + spacing))
                    if not k.faces(excess):
                        return None
                    builder.state = before
                    del builder.strokes[index:]
                    return excess

                previous = span
                for i, d in enumerate(schedule(span, op, t), 1):
                    gap = span - d
                    excess = level(gap, f"contour-{i}")
                    for n in range(1, 5):
                        if excess is None:
                            break
                        if not op.cleanup or (op.count and not op.allow_corrections):
                            message = (
                                "Enable Rough cleanup"
                                if not op.cleanup
                                else "Enable Allow corrective layers beyond count"
                            )
                            error = Rejected(
                                f"Contour level {i} needs a corrective layer. {message} or plan separate rest work.",
                                excess,
                            )
                            error.describe(
                                stock=builder.state.shape,
                                stage=f"{op.id}/contour-{i}",
                                tool=t.number,
                            )
                            raise error
                        mid = gap + (previous - gap) / (2**n)
                        if level(mid, f"correction-{i}-{n}") is not None:
                            break
                        excess = level(gap, f"contour-{i}")
                    if excess is not None:
                        raise Rejected(
                            "Contour exceeds the normal band after bounded corrections", excess
                        )
                    previous = gap
                return
            hard = k.subtract(material, allowed)
            # Mirror the original opposite wall conservatively for bar access.
            if op.internal:
                hard = k.union((hard, k.mirrored(material)))
            obstacle = forbidden(hard, m)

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
                builder.commit(f"{op.id}/{key}", settings, cmds, True)

            if op.strategy == Strategy.X:
                # Protected material and the clearance datum stay fixed for
                # this stage. StockState checks each sweep against live stock.
                if op.doc and len(k.faces(zone)) > 1:
                    spacing = op.doc
                    stations = []
                    for pocket in k.faces(zone):
                        remaining = k.common(eligible, pocket)
                        if k.faces(remaining):
                            lo, hi, _ = limits(pocket, sign)
                            stations.extend(radial_grid(remaining, op, t, lo, hi, extra)[0])
                    stations.sort(reverse=True)
                else:
                    stations, spacing = radial_grid(eligible, op, t, rear, front, extra)
                rotated = tuple(c.quarter_turn() for c in k.boundary(obstacle))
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
                for i, d in enumerate(schedule(span, op, t), 1):
                    r = sign * (outer + t.nose - d)
                    intervals = free_intervals(obstacle, r, rear, front)
                    if not intervals:
                        raise Rejected(f"No anchor interval at recess level {i}")
                    for j, (a, b) in enumerate(intervals, 1):
                        stroke(
                            f"level-{i}/stroke-{j}",
                            [
                                (complex(a, rsafe), "position"),
                                (complex(a, r), "entry"),
                                (complex(b, r), "cut"),
                                (complex(b, rsafe), "withdraw"),
                            ],
                        )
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
        stage(op.rough, leave)[0]()
    if op.finish:
        for i in range(op.finish_passes + op.spring):
            left = max(0, op.finish_passes - i - 1) * leave / op.finish_passes
            stage(op.finish, left)[1](f"finish-{i + 1}", False)
    builder.residuals.append((op.id, k.common(builder.state.shape, zone)))
