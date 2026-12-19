"""Level-first roughing of recessed OD and ID sections with one or more lands."""

from dataclasses import replace
from itertools import pairwise

from . import kernel as k
from .domain import Kind, Role, Strategy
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


def plan(builder, op, p, zone):
    if op.face or op.strategy != Strategy.Z:
        raise Rejected("Recesses currently require longitudinal Z passes")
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

        def trace(key, optional):
            offset = k.offset(kept, extra)
            chain = k.boundary(offset)
            if op.internal:
                chain = tuple(c.reversed() for c in reversed(chain))
            edges = op.finish_edges if not optional else None
            if edges is None:
                edges = tuple(v.id for v in p.vertices if v.role == Role.CONTOUR)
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
            )

        def rough():
            eligible = k.common(material, allowed)
            if not k.faces(eligible):
                return
            hard = k.subtract(material, allowed)
            # Mirror the original opposite wall conservatively for bar access.
            if op.internal:
                hard = k.union((hard, k.mirrored(material)))
            obstacle = forbidden(hard, m)
            outer = limits(eligible, sign)[2]
            floor = min(sign * v.imag for v in extrema(eligible))
            span = outer - floor
            for i, d in enumerate(schedule(span, op, t), 1):
                r = sign * (outer + t.nose - d)
                intervals = free_intervals(obstacle, r, rear, front)
                if not intervals:
                    raise Rejected(f"No anchor interval at recess level {i}")
                for j, (a, b) in enumerate(intervals, 1):
                    cmds = []
                    cur = home
                    points = [
                        (complex(zsafe, rsafe), "position"),
                        (complex(a, rsafe), "position"),
                        (complex(a, r), "entry"),
                        (complex(b, r), "cut"),
                        (complex(b, rsafe), "withdraw"),
                        (complex(zsafe, rsafe), "return"),
                        (home, "return"),
                    ]
                    for dst, label in points:
                        if abs(dst - cur) <= k.EPS:
                            continue
                        grant = allowed if label in ("entry", "cut", "withdraw") else None
                        cmds.append(Command(k.Curve(cur, dst), m, grant, label))
                        cur = dst
                    builder.commit(f"{op.id}/level-{i}/stroke-{j}", settings, cmds, True)
            if op.cleanup:
                cleanup(
                    builder,
                    op,
                    kept,
                    leave,
                    op.doc or span / op.count,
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
