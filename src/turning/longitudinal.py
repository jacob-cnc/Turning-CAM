"""Front-accessible ID and OD cuts on a longitudinal closed window."""

from cmath import phase
from math import pi

from . import kernel as k
from .domain import Kind, Role, Strategy
from .geometry import resolve
from .stock import Command, Rejected
from .tooling import mount


def extrema(shape):
    for c in k.boundary(shape):
        yield from curve_extrema(c)


def curve_extrema(c):
    yield c.a
    yield c.b
    if c.center is None:
        return
    for unit in (1, -1, 1j, -1j):
        angle = (phase(unit / (c.a - c.center)) * (1 if c.sweep > 0 else -1)) % (2 * pi)
        if angle < abs(c.sweep):
            yield c.center + unit * abs(c.a - c.center)


def limits(s, side):
    points = tuple(extrema(s))
    if not points:
        raise Rejected("No material to measure")
    return (
        min(p.real for p in points),
        max(p.real for p in points),
        max(side * p.imag for p in points),
    )


def wall_path(shape, zfront, rear, extra, side, limit):
    # A front land running toward the chuck. Advance along the offset until the
    # terminal shoulder, or a through bore's permission boundary.
    for loop in k.loops(shape):
        for chain in (loop, tuple(e.reversed() for e in reversed(loop))):
            for i, c in enumerate(chain):
                if abs(c.a.real - zfront) > k.EPS or abs(c.tangent(0) + 1) > k.EPS:
                    continue
                if side * c.a.imag >= limit - k.EPS:
                    continue
                out = []
                for e in chain[i:] + chain[:i]:
                    if e.tangent(0.5).real > k.EPS or side * e.tangent(0.5).imag < -k.EPS:
                        break
                    if side * e.b.imag > limit + k.EPS:
                        # Clip the true arc at the first station outside material.
                        if side * e.a.imag >= limit - k.EPS:
                            return tuple(out)
                        if e.center is None:
                            fraction = (side * limit - e.a.imag) / (e.b.imag - e.a.imag)
                        else:
                            from .planner import crossings

                            x = next(x for x in crossings(e, side * limit))
                            fraction = (
                                phase((complex(x, side * limit) - e.center) / (e.a - e.center))
                                / e.sweep
                            )
                        out.append(e.portion(0, fraction))
                        return tuple(out)
                    out.append(e)
                    # A taper can blend directly back to untouched stock. Its
                    # offset ends at tangency with the rim, without a shoulder.
                    if abs(e.b.real - (rear + extra)) < k.EPS or (
                        abs(e.b.real - rear) < k.EPS
                        and abs(side * e.b.imag - limit) < k.EPS
                        and abs(e.tangent(1) + 1) < k.EPS
                    ):
                        return tuple(out)
    raise Rejected("No continuous front-accessible offset to the rear boundary")


def has_front_wall(p, zone, front):
    """A shared vertex alone never turns an adjacent authored face into a wall."""
    radial = [
        sorted([e.a.imag, e.b.imag])
        for e in k.boundary(zone)
        if e.center is None and max(abs(e.a.real - front), abs(e.b.real - front)) < k.EPS
    ]
    for i, v in enumerate(p.vertices):
        if v.role != Role.CONTOUR or v.center is not None:
            continue
        a, b = p.vertices[i - 1].point, v.point
        if max(abs(a.z - front), abs(b.z - front)) >= k.EPS:
            continue
        lo, hi = sorted((a.r, b.r))
        if any(min(hi, top) - max(lo, bottom) > k.EPS for bottom, top in radial):
            return True
    return False


def plan(builder, op, p):
    from .planner import cleanup, contour_levels, crossings, schedule

    if op.face:
        raise Rejected("Select a longitudinal profile without a face or restricted finish")
    side = -1 if op.internal else 1
    region = resolve(p)
    zone = region.select(op.zones)
    blank = builder.blank
    material = builder.state.shape
    initial = k.common(material, zone)
    if not k.faces(initial) and not op.finish:
        builder.residuals.append((op.id, initial))
        return
    rear, front, limit = limits(zone, side)
    datum = builder.job.stock
    if front < datum.front - k.EPS and has_front_wall(p, zone, front):
        from .recess import plan as recess_plan

        return recess_plan(builder, op, region, zone)
    if front < datum.front - k.EPS:
        # A previously cleared approach is checked against actual current material.
        # A front construction return is not a physical wall.
        blank = k.common(blank, k.box(datum.rear, 0, front, datum.diameter / 2))
    kept = k.subtract(blank, zone)
    if not k.faces(kept):
        raise Rejected("No part boundary to follow")
    cl = builder.clearance
    if k.faces(initial):
        _, _, rim = limits(initial, side)
    else:
        rim = limit
    if op.internal and rim >= -k.EPS:
        raise Rejected("Pilot required before boring")
    if op.internal and not k.faces(initial):
        _, _, rim = limits(material, side)
    if front < builder.job.stock.front - k.EPS:
        entry = k.common(
            material, k.box(front, 0, builder.job.stock.front, builder.job.stock.diameter / 2)
        )
        if k.faces(entry) and limits(entry, side)[2] > rim + k.EPS:
            raise Rejected("Front access obstructed")

    def stage(settings, leave):
        t = builder.tools[settings.tool]
        if t.kind not in ((Kind.BORE, Kind.ID_BUTTON) if op.internal else (Kind.TURN, Kind.BUTTON)):
            raise Rejected("Wrong tool for selected side")
        m = mount(t)
        extra = t.nose + leave
        zsafe = builder.job.stock.front + m.insert.support(-1) + cl.axial
        ysafe = rim + t.nose + cl.approach
        home = complex(
            zsafe,
            0 if op.internal else side * (builder.job.stock.diameter / 2 + t.nose + cl.radial),
        )
        allowed = k.subtract(zone, k.offset(kept, leave))
        centerline = k.offset(kept, extra)
        walls = wall_path(centerline, front, rear, extra, side, limit + t.nose)
        target = side * walls[0].a.imag

        def finish_path():
            # A bore floor is an authored radial surface only when its
            # contour edge was selected. Never extend into a closing return.
            end = walls[-1].b
            tail = side * end.imag
            for i, v in enumerate(p.vertices):
                if v.id not in op.finish_edges or v.center is not None:
                    continue
                a, b = p.vertices[i - 1].point.zx, v.point.zx
                if abs(a.real - rear) > k.EPS or abs(b.real - rear) > k.EPS:
                    continue
                far = max(side * a.imag, side * b.imag)
                if far > tail + k.EPS:
                    tail = far
            return (
                walls
                if abs(tail - side * end.imag) < k.EPS
                else (*walls, k.Curve(end, complex(end.real, side * tail)))
            )

        def pos(z, y):
            return complex(z, side * y)

        def stroke(key, steps, optional, previous=None):
            cmds = []
            cur = home
            for x, label in steps + [(home, "return")]:
                if isinstance(x, k.Curve):
                    c = x
                    if abs(cur - c.a) > k.EPS:
                        raise Rejected("Gap in contour")
                else:
                    if abs(x - cur) <= k.EPS:
                        continue
                    c = k.Curve(cur, x)
                cmds.append(Command(c, m, allowed if label == "cut" else None, label))
                cur = c.b
            if cl.trial_exit and previous is not None:
                from .trial import candidate

                trial = candidate(
                    builder.state, cmds, region, op, walls, kept, extra, leave, previous
                )
                if trial:
                    key = key.replace("z-", "exit-")
                    cmds = trial
            builder.commit(op.id + "/" + key, settings, cmds, optional)

        def trace(key, optional):
            if op.finish_edges and key.startswith("finish-"):
                from .finish import restricted

                return restricted(
                    builder,
                    op,
                    p,
                    settings,
                    m,
                    finish_path(),
                    allowed,
                    extra,
                    home,
                    side * ysafe,
                    key,
                )
            y = target
            seq = [
                (pos(zsafe, y), "position"),
                (pos(zsafe - cl.axial + cl.approach, y), "approach"),
                (walls[0].a, "cut"),
            ]
            seq.extend((c, "cut") for c in walls)
            end = walls[-1].b
            seq.extend(
                [
                    (pos(end.real, max(ysafe, side * end.imag)), "cut"),
                    (pos(zsafe, max(ysafe, side * end.imag)), "withdraw"),
                ]
            )
            stroke(key, seq, optional)

        def rough():
            if op.strategy == Strategy.Z:
                span = max(0, rim + t.nose - target)
                previous = rim + t.nose
                for i, d in enumerate(schedule(span, op, t)):
                    y = rim + t.nose - d
                    hits = [x for c in walls for x in crossings(c, side * y) if x < front - k.EPS]
                    z = max(hits, default=rear + extra)
                    stroke(
                        f"z-{i + 1}",
                        [
                            (pos(zsafe, y), "position"),
                            (pos(zsafe - cl.axial + cl.approach, y), "approach"),
                            (pos(z, y), "cut"),
                            (pos(z, ysafe), "cut"),
                            (pos(zsafe, ysafe), "withdraw"),
                        ],
                        True,
                        previous,
                    )
                    previous = y
            elif op.strategy == Strategy.X:
                # Rotate +90 degrees to reuse exact line/arc station queries.
                rotated = [c.quarter_turn() for c in walls]
                z0 = limits(initial, side)[1] if k.faces(initial) else front
                for i, d in enumerate(schedule(max(0, z0 - rear - leave), op, t)):
                    z = z0 + t.nose - d
                    hits = [-side * x for c in rotated for x in crossings(c, z)]
                    y = max(hits, default=target)
                    stroke(
                        f"x-{i + 1}",
                        [
                            (pos(zsafe, ysafe), "position"),
                            (pos(z, ysafe), "approach"),
                            (pos(z, y), "cut"),
                            (pos(z, ysafe), "withdraw"),
                            (pos(zsafe, ysafe), "return"),
                        ],
                        True,
                    )
            else:
                span = max(0, rim + t.nose - target)

                def follow(gap, key):
                    stage(settings, leave + gap)[1](key, True)

                contour_levels(builder, op, kept, leave, t, span, follow)
                return
            if op.cleanup:
                amount = span if op.strategy == Strategy.Z else max(0, z0 - rear - leave)
                cleanup(
                    builder,
                    op,
                    kept,
                    leave,
                    op.doc or amount / op.count,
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
