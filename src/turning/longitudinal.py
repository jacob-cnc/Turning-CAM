"""Front-accessible ID and OD cuts on a longitudinal closed window."""

from cmath import phase
from dataclasses import replace
from math import pi

from . import kernel as k
from .domain import Kind, Role, Strategy
from .finish import finish_levels
from .geometry import incoming, resolve
from .peck import rough_pecks
from .stock import Command, Rejected, StockState
from .tooling import mount


def extrema(shape):
    for c in k.boundary(shape):
        yield from k.curve_extrema(c)


def limits(s, side):
    points = tuple(extrema(s))
    if not points:
        raise Rejected("No material to measure")
    return (
        min(p.real for p in points),
        max(p.real for p in points),
        max(side * p.imag for p in points),
    )


def trim_front(path, plane):
    """Discard only a leading run ahead of the insert's axial entry plane."""
    from .planner import crossings

    for i, edge in enumerate(path):
        if edge.a.real <= plane + k.EPS:
            return path[i:]
        if min(p.real for p in k.curve_extrema(edge)) >= plane - k.EPS:
            continue
        # Quarter turn maps Z to the radial axis. An arc may cross twice.
        fractions = [
            t
            for y in crossings(edge.quarter_turn(), plane)
            if (t := k.fraction(edge, complex(plane, -y))) is not None
        ]
        if not fractions:
            raise Rejected("Could not resolve contour entry at stock front")
        return (edge.portion(min(fractions), 1), *path[i + 1 :])
    return ()


def entrance_point(profile, kept, z, side):
    """Return the physical intersection of the stock face and the flared contour.

    A boundary drawn ahead of stock contributes no face material. Use the
    kernel-trimmed end of the radial face, not the original vertex in air.
    A straight cylinder still enters directly along its compensated land.
    """
    contours = [
        incoming(profile, i) for i, v in enumerate(profile.vertices) if v.role == Role.CONTOUR
    ]
    candidates = []
    for edge in k.boundary(kept):
        if edge.center is not None or max(abs(pt.real - z) for pt in (edge.a, edge.b)) > k.EPS:
            continue
        point = max((edge.a, edge.b), key=lambda pt: side * pt.imag)
        for c in contours:
            if k.fraction(c, point) is None:
                continue
            # Ignore a chamfer ending exactly at the stock front or a
            # coincident face return. There must be real depth behind it.
            if not any(
                v.real < z - k.EPS and side * (v.imag - point.imag) > k.EPS
                for v in k.curve_extrema(c)
            ):
                continue
            if not any(abs(point - other) <= k.EPS for other in candidates):
                candidates.append(point)
    if len(candidates) > 1:
        raise Rejected("Multiple entrances meet the stock face. Select one machining zone.")
    return candidates[0] if candidates else None


def wall_path(shape, zfront, rear, extra, side, limit, pilot=None, *, mouth=None):
    # A front land running toward the chuck. Advance along the offset until the
    # terminal shoulder, or a through bore's permission boundary.
    for loop in k.loops(shape):
        for chain in (loop, tuple(e.reversed() for e in reversed(loop))):
            for i, c in enumerate(chain):
                if mouth is not None:
                    if abs(c.a - (mouth + extra)) > k.EPS or abs(c.tangent(0) - side * 1j) > k.EPS:
                        continue
                elif abs(c.a.real - zfront) > k.EPS or abs(c.tangent(0) + 1) > k.EPS:
                    continue
                if side * c.a.imag >= limit - k.EPS:
                    continue
                out = []
                for e in chain[i:] + chain[:i]:
                    # A large offset can consume the straight pilot shoulder.
                    # Stop at its actual corner arc, before entering the pilot.
                    if (
                        out
                        and pilot is not None
                        and e.center is not None
                        and abs(e.center - complex(rear, pilot)) < k.EPS
                        and abs(abs(e.a - e.center) - extra) < k.EPS
                    ):
                        return tuple(out)
                    if e.tangent(0.5).real > k.EPS:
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


def has_front_wall(p, zone, front, side):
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
    # A taper or round can reach a longitudinal stock return at a single
    # front vertex. Require the selected contour itself, together with an
    # axial return on the opening side. A divider touching the vertex or
    # an open land behind a radial construction line is not a pocket wall.
    for i, v in enumerate(p.vertices):
        if abs(v.point.z - front) > k.EPS:
            continue
        following = (i + 1) % len(p.vertices)
        if v.role == p.vertices[following].role:
            continue
        previous = incoming(p, i).reversed()
        onward = incoming(p, following)
        wall, closure = (previous, onward) if v.role == Role.CONTOUR else (onward, previous)
        if (
            closure.center is not None
            or abs(closure.a.imag - closure.b.imag) > k.EPS
            or closure.b.real >= front - k.EPS
            or wall.b.real >= front - k.EPS
            or side * (wall.a.imag - wall.b.imag) <= k.EPS
        ):
            continue
        if k.boundary_spans(wall, zone):
            return True
    return False


def bore_face(p, zone, datum, rear, rim):
    """Find the authored annular face and check the entire selected cap."""
    R = datum.diameter / 2
    edges = [incoming(p, i) for i in range(len(p.vertices))]
    candidates = [
        i
        for i, e in enumerate(edges)
        if p.vertices[i].role == Role.CONTOUR
        and e.center is None
        and abs(e.a.imag - R) < k.EPS
        and abs(e.tangent(0) + 1j) < k.EPS
        and rear + k.EPS < e.a.real < datum.front - k.EPS
    ]
    if len(candidates) != 1:
        raise Rejected(
            "Define one radial face from stock OD inward to the bore, behind the stock front. For an entrance chamfer or blend alone, turn off Include face."
        )
    first = candidates[0]
    face = None
    wall = None
    keys = set()
    # From OD toward the pilot the contact tangent turns clockwise from
    # radial to axial. Check both ends and the directed sweep, so a major
    # arc cannot pass as a shallow lead-in with matching endpoints.
    angle = 0.0
    for step in range(len(edges)):
        i = (first + step) % len(edges)
        edge = edges[i]
        if p.vertices[i].role != Role.CONTOUR:
            break
        start_angle = phase(edge.tangent(0) * 1j)
        end_angle = start_angle + edge.sweep
        if start_angle > angle + 1e-10 or edge.sweep > 0 or end_angle < -pi / 2 - 1e-10:
            break
        angle = end_angle
        if edge.center is None and abs(edge.tangent(0) + 1j) < k.EPS:
            keys.add(p.vertices[i].id)
            continue
        if face is None:
            face = k.Curve(edges[first].a, edge.a)
        if edge.center is None and abs(edge.tangent(0) + 1) < k.EPS:
            if edge.a.imag > -rim + k.EPS:
                wall = edge.a
            break
    if face is None or wall is None:
        raise Rejected("Follow the radial face with a convex entrance and an axial bore wall")
    z = face.a.real
    if k.faces(k.subtract(k.box(z, -rim, datum.front, R), zone)):
        raise Rejected("Include the entire annular face and bore in the selected zones")
    return face, keys, wall


def link_bore_passes(builder, first):
    """Shorten only backtracking radial rapids at the common front clearance.

    Wait until cleanup trials and optional skips are resolved. Keep the entry
    and exit of the operation and all cutting records unchanged.
    """
    strokes = builder.strokes
    if len(strokes) - first < 2:
        return
    history = builder.state.history
    records = list(history[: strokes[first].first])
    rebuilt = []
    for s in strokes[first:]:
        part = history[s.first : s.stop]
        if rebuilt and rebuilt[-1].settings.tool == s.settings.tool:
            previous = records[-1]
            a, b = previous.command, part[0].command
            if (
                a.label == "return"
                and b.label == "position"
                and not a.feed_motion
                and not b.feed_motion
                and a.tool == b.tool
                and a.path.b == b.path.a
                and a.path.b.imag == 0
                and a.path.a.real == a.path.b.real == b.path.b.real
                and a.path.a.real >= builder.job.stock.front + builder.clearance.axial
                and a.path.a.imag * b.path.b.imag > 0
                and (a.path.a == b.path.b or abs(a.path.a - b.path.b) > k.EPS)
                and previous.after is part[0].before
                and rebuilt[-1].stop - rebuilt[-1].first > 1
                and len(part) > 1
            ):
                start, end = a.path.a, b.path.b
                link = ()
                if start != end:
                    # A shortened rapid must pass the normal insert and bar checks.
                    cmd = replace(b, path=k.Curve(start, end))
                    link = StockState(previous.before).apply((cmd,)).history
                records.pop()
                rebuilt[-1] = replace(rebuilt[-1], stop=len(records))
                part = link + part[1:]
        rebuilt.append(replace(s, first=len(records), stop=len(records) + len(part)))
        records.extend(part)
    builder.state = replace(builder.state, history=tuple(records))
    strokes[first:] = rebuilt


def plan(builder, op, p, *, rising=False):
    from .planner import cleanup, contour_levels, crossings, feature_stations, schedule, straight_z_levels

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
    if op.face and front > datum.front + k.EPS:
        raise Rejected(
            "The profile extends ahead of stock. Turn off Include face to machine a bore entrance only. For facing, define the radial cut from stock OD and close at the stock front."
        )
    if op.face and front < datum.front - k.EPS:
        raise Rejected("Include the stock front in the selected ID face")
    if front < datum.front - k.EPS and has_front_wall(p, zone, front, side):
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

    face, face_keys, wall = bore_face(p, zone, datum, rear, rim) if op.face else (None, set(), None)
    early = bool(
        face
        and op.early_face
        and op.finish
        and (op.finish_edges is None or face_keys.intersection(op.finish_edges))
    )
    early_complete = early and (op.finish_edges is None or face_keys.issubset(op.finish_edges))
    wall_front = face.a.real if face else min(front, datum.front)
    mouth = entrance_point(p, kept, wall_front, side) if not face else None

    def stage(settings, leave, *, finishing=False):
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
        walls = wall_path(
            centerline,
            wall.real if face else wall_front,
            rear,
            extra,
            side,
            limit + t.nose,
            datum.pilot_diameter / 2 if face and datum.pilot_diameter else None,
            mouth=mouth,
        )
        # Roughing levels reference the cylindrical wall. Only the trace and
        # station queries follow the compensated entrance above that wall.
        entrance = ()
        if mouth is not None:
            split = next(
                (
                    n
                    for n, c in enumerate(walls)
                    if c.center is None and abs(c.tangent(0) + 1) < k.EPS
                ),
                None,
            )
            if split is None:
                raise Rejected("No axial land behind the entrance.")
            entrance, walls = walls[:split], walls[split:]
        target = side * walls[0].a.imag
        compound = face is not None and abs(face.b - wall) > k.EPS
        if face and abs(walls[0].a - (wall - extra * 1j)) > k.EPS:
            raise Rejected("Offset lost the bore entrance tangency")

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
            builder.commit(op.id + "/" + key, settings, rough_pecks(op, key, cmds), optional)

        def face_entry(z):
            outer = datum.diameter / 2 + m.insert.support(-1j)
            safe = outer + cl.radial
            return [
                (complex(zsafe, safe), "position"),
                (complex(z, safe), "position"),
                (complex(z, outer + cl.approach), "approach"),
            ]

        def face_pass(z, key):
            stroke(
                key,
                face_entry(z) + [(complex(z, -rim), "cut"), (complex(zsafe, -rim), "withdraw")],
                not finishing,
            )

        def face_lead():
            from .planner import chain_between

            z = wall_front + extra
            lead = chain_between(centerline, complex(z, datum.diameter / 2), walls[0].a, -1j)
            if abs(lead[0].b.imag - face.b.imag) > k.EPS:
                raise Rejected("ID face offset no longer meets the authored bore entrance")
            return lead

        def button_lead(approach_z):
            # A round button following a flared mouth can leave a crescent
            # between its outer sweep and the penultimate straight cut. Check
            # only the omitted entry, stopping at the axial land tangency.
            start = pos(approach_z, target)
            land = walls[0].a
            if start.real <= land.real + k.EPS:
                return []
            gap = k.common(builder.state.shape, k.disk_sweep(k.Curve(start, land), t.nose))
            for edge in entrance:
                if not k.faces(gap):
                    return []
                gap = k.subtract(gap, k.disk_sweep(edge, t.nose))
            if not k.faces(gap):
                return []
            stop = max(land.real, limits(gap, side)[0])
            return [
                (pos(zsafe, target), "position"),
                (start, "approach"),
                (pos(stop, target), "cut"),
                (start, "withdraw"),
                (complex(approach_z, entrance[0].a.imag), "position"),
            ]

        def trace(key, optional, *, early_pass=False):
            if finishing and op.finish_edges:
                from .finish import restricted

                path = (*entrance, *finish_path())
                if face:
                    path = (*face_lead(), *path)
                return restricted(
                    builder,
                    op,
                    p,
                    settings,
                    m,
                    path,
                    allowed,
                    extra,
                    home,
                    side * ysafe,
                    key,
                    split_face_z=wall_front + extra if early else None,
                    early_pass=early_pass,
                )
            contour = not finishing and op.strategy == Strategy.CONTOUR
            lead = face_lead() if face else entrance
            if face and early_complete:
                lead = lead[1:]
            run = (*lead, *walls)
            radial_entry = face is not None and not early_complete
            approach_z = zsafe - cl.axial + cl.approach
            if contour:
                contact_z = limits(builder.state.shape, side)[1] + m.insert.support(-1)
                approach_z = contact_z + cl.approach
                if radial_entry and run[0].a.real >= contact_z - k.EPS:
                    # The face was roughed separately. Start on the entry blend.
                    radial_entry = False
                    run = run[1:]
                run = trim_front(run, contact_z + cl.cushion)
                if not run:
                    return
            if radial_entry:
                seq = face_entry(wall_front + extra) + [(lead[0].b, "cut")]
                run = run[1:]
            else:
                start = run[0].a
                seq = [
                    (complex(zsafe, start.imag), "position"),
                    (complex(approach_z, start.imag), "approach"),
                    (start, "cut"),
                ]
            if (
                key == "cleanup"
                and op.count
                and op.strategy == Strategy.Z
                and entrance
                and t.kind in (Kind.BUTTON, Kind.ID_BUTTON)
            ):
                lead_in = button_lead(approach_z)
                if lead_in:
                    seq = lead_in + seq[2:]  # Already on the approach plane.
            seq.extend((c, "cut") for c in run)
            end = walls[-1].b
            if contour:
                # Stop feeding at the pilot/OD tangency. Only the remaining
                # clearance leg may be rapid, subject to normal stock checks.
                contact = min(ysafe, rim + m.insert.support(-side * 1j))
                if side * end.imag < contact - k.EPS:
                    seq.append((pos(end.real, contact), "cut"))
            seq.extend(
                [
                    (pos(end.real, max(ysafe, side * end.imag)), "withdraw" if contour else "cut"),
                    (pos(zsafe, max(ysafe, side * end.imag)), "withdraw"),
                ]
            )
            stroke(key, seq, optional)

        def rough():
            remaining = builder.rough_remaining(op, allowed, t, centerline)
            if remaining is None:
                return
            # Schedule against the live roughable stock after the face stages.
            # Keep original entry clearance for withdrawals and repeat finishes.
            _, current_front, current_rim = limits(remaining, side)
            stations = (*face_lead()[1:], *walls) if compound else (*entrance, *walls)
            if op.strategy == Strategy.Z:
                finish_y = extra - face.b.imag if compound else target
                if compound:
                    # The flared entrance may already be finished. End at the
                    # farthest remaining material, never past the contour limit.
                    finish_y = max(finish_y, t.nose - limits(remaining, -side)[2])
                deferred = []
                obstacle = None
                if any(side*c.tangent(.5).imag < -k.EPS for c in walls):
                    from .planner import ordered_intervals, pocket_depths, recess_intervals, recess_passes
                    from .engagement import forbidden
                    hard = k.subtract(builder.state.shape, allowed)
                    if op.internal:
                        hard = k.union((hard, k.mirrored(builder.state.shape)))
                    obstacle = forbidden(hard, m)
                    finish_y = min(finish_y, *(side*v.imag for c in walls for v in k.curve_extrema(c)))
                span = max(0, current_rim + t.nose - finish_y)
                previous = current_rim + t.nose
                fixed = feature_stations(stations, previous, side * 1j)
                depths = (straight_z_levels(span, op, t, fixed=fixed) if obstacle is None else
                          pocket_depths(span, op, t, walls, previous, side))
                for i, d in enumerate(depths):
                    y = current_rim + t.nose - d
                    hits = [
                        x
                        for c in stations
                        for x in crossings(c, side * y)
                        if compound or x < front - k.EPS
                    ]
                    z = max(hits, default=rear + extra)
                    # At tangency an entire straight land is admissible. Its
                    # front endpoint is not a shoulder. Stop at the first
                    # change of support, never across a disconnected interval.
                    if abs(y - target) <= k.EPS:
                        for edge in walls:
                            if (
                                edge.center is not None
                                or max(abs(v.imag - side * y) for v in (edge.a, edge.b)) > k.EPS
                            ):
                                break
                            z = edge.b.real
                    if obstacle is not None:
                        from .recess import free_intervals
                        spans = free_intervals(obstacle, side*y, rear, zsafe)
                        if not spans or abs(spans[0][0]-zsafe) > k.EPS:
                            raise Rejected("Blocked longitudinal approach")
                        z = max(rear+extra, spans[0][1])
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
                    if obstacle is not None:
                        def pocket(key, moves, optional):
                            stroke(key, [(pos(zsafe, ysafe), "position"), *moves,
                                         (pos(zsafe, ysafe), "return")], optional)
                        cuts = recess_intervals(obstacle, side*y, rear, z, i + 1)
                        if op.front_to_back and not op.internal:
                            deferred.extend(cuts)
                        else:
                            recess_passes(obstacle, cuts, side*ysafe, cl.cushion, pocket)
                    previous = y
                if deferred:
                    recess_passes(obstacle, ordered_intervals(deferred, op), side*ysafe, cl.cushion, pocket)
            elif op.strategy == Strategy.X:
                # Rotate +90 degrees to reuse exact line/arc station queries.
                rotated = [c.quarter_turn() for c in stations]
                z0 = current_front
                fixed = feature_stations(stations, z0 + t.nose, 1)
                for i, d in enumerate(schedule(max(0, z0 - rear - leave), op, t, fixed=fixed)):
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
                span = max(0, current_rim + t.nose - target)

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

        return rough, trace, face_pass

    first = len(builder.strokes)
    leave = op.leave_dia / 2
    if op.rough:
        rough, _, face_pass = stage(op.rough, leave)
        if face:
            builder.rough_face(op, initial, wall_front + leave, face_pass)

    if early:
        for index, left in finish_levels(op):
            _, trace, face_pass = stage(op.finish, left, finishing=True)
            if op.finish_edges:
                trace(f"face-finish-{index}", False, early_pass=True)
            else:
                label = "face-finish" if index == 1 else f"face-finish-{index}"
                face_pass(wall_front + builder.tools[op.finish.tool].nose + left, label)
    if op.rough:
        from .planner import zone_passes
        grid = ()
        if rising and op.doc:
            # Use the same balanced last pair on both sides of a taper.
            tool = builder.tools[op.rough.tool]
            top = rim + tool.nose
            span = rim - min(v.point.r for v in p.vertices if v.role == Role.CONTOUR) - leave
            if span > k.EPS:
                grid = tuple(top-d for d in straight_z_levels(span, op, tool))
        zone_passes(builder, op, region, grid, rising=rising)
        rough()
    if op.finish and not (early and op.finish_edges and face_keys.issuperset(op.finish_edges)):
        for index, left in finish_levels(op):
            stage(op.finish, left, finishing=True)[1](f"finish-{index}", False)
    if op.internal:
        link_bore_passes(builder, first)
    builder.residuals.append((op.id, k.common(builder.state.shape, zone)))
