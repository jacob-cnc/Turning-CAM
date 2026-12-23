"""Generate reviewable strokes, with no implicit travel between cuts."""

import itertools
from cmath import phase
from dataclasses import dataclass, replace
from math import ceil, pi, sqrt, ulp

from . import kernel as k
from ._prefix import Boundary, Prefix, keys
from .cancellation import checkpoint
from .domain import Clearance, Cutting, Family, Job, Kind, Operation, Role, Strategy
from .finish import finish_levels
from .geometry import incoming, resolve, stock_face
from .peck import rough_pecks
from .stock import Command, Rejected, StockState
from .storage import validated_fields
from .tooling import mount


def levels(span, doc=None, count=None):
    if span < 0 or (doc is None) == (count is None):
        raise ValueError("Invalid schedule")
    if count is not None and (type(count) != int or count <= 0):
        raise ValueError("Invalid pass count")
    if doc is not None and doc <= 0:
        raise ValueError("Invalid DOC")
    if not span:
        return ()
    n = count or max(1, ceil(span / doc - 1e-12))
    if n > 10000:
        raise Rejected("Excessive pass count")
    step = doc if doc is not None else span / n
    return tuple(step * i for i in range(1, n)) + (span,)


_MIN_PREFERRED_DOC = 0.5


def _balance_tail(depths, doc, fixed=()):
    """Share a short final step with its predecessor within one roughing interval."""
    if not doc or len(depths) < 2:
        return depths
    middle, end = depths[-2:]
    # Subtraction at exact half DOC may round down by a few ulps.
    if end - middle >= _MIN_PREFERRED_DOC * doc - 4 * ulp(end):
        return depths
    start = depths[-3] if len(depths) > 2 else 0.0
    # A floor can leave two small fragments with less than a full DOC
    # between them. Do not shift such a required local grid.
    if end - start < doc - 4 * ulp(end):
        return depths
    candidate = (start + end) / 2
    if any(abs(middle - station) <= k.EPS for station in fixed):
        return depths
    return (*depths[:-2], candidate, end)


def feature_stations(path, origin, direction):
    """Project compensated vertices and arc extrema onto the infeed axis."""
    for edge in path:
        for point in k.curve_extrema(edge):
            yield origin - (point * direction.conjugate()).real


def schedule(span, op, t, *, fixed=(), floors=()):
    depths = levels(span, op.doc, op.count)
    if depths and t.kind in (Kind.BUTTON, Kind.ID_BUTTON) and depths[0] > 2 * t.nose + k.EPS:
        action = (
            f"increase count to at least {ceil(span / (2 * t.nose))}"
            if op.count
            else "reduce physical DOC"
        )
        raise Rejected(f"Button spacing leaves uncut strips. Please {action}.")
    if not floors or not op.doc:
        return _balance_tail(depths, op.doc, fixed)
    # A by-depth or ID grid can be interrupted by a required pocket floor.
    # Insert those levels before redistributing, keeping the existing grid
    # on both sides and never borrowing a pass from the preceding interval.
    fixed = tuple(fixed)
    result = []
    index = 0
    for stop in sorted(floors) + [span]:
        first = index
        while index < len(depths) and depths[index] < stop - k.EPS:
            index += 1
        interior = depths[first:index]
        if index < len(depths) and abs(depths[index] - stop) <= k.EPS:
            index += 1
        if interior:
            base = result[-1] if result else 0.0
            result.extend(_balance_tail((base, *interior, stop), op.doc, fixed)[1:])
        else:
            result.append(stop)
    return tuple(result)


def straight_z_levels(span, op, tool, *, fixed=()):
    """Keep the N-level spacing. For counted Z the profile trace owns level N."""
    levels = schedule(span, op, tool, fixed=fixed)
    return levels[:-1] if op.count and op.cleanup else levels


def crossings(c, r):
    if c.center is None:
        dy = (c.b - c.a).imag
        if abs(dy) < k.EPS:
            if abs(c.a.imag - r) < k.EPS:
                yield from (c.a.real, c.b.real)
        else:
            f = (r - c.a.imag) / dy
            if -k.EPS <= f <= 1 + k.EPS:
                yield c.point(f).real
        return
    y = r - c.center.imag
    sq = abs(c.a - c.center) ** 2 - y * y
    if sq < -1e-10:
        return
    for x in (-sqrt(max(0, sq)), sqrt(max(0, sq))):
        p = complex(x, y) + c.center
        angle = (phase((p - c.center) / (c.a - c.center)) * (1 if c.sweep > 0 else -1)) % (2 * pi)
        if angle <= abs(c.sweep) + 1e-10 or abs(p - c.a) < k.EPS:
            yield p.real


def ordered_intervals(cuts, op):
    """Keep shallow parent cuts before their children and finish forward pockets first."""
    if op.internal or not op.front_to_back:
        return cuts
    # At greater depth the allowed interval shrinks or splits. Its entry
    # cannot move forward of the parent. Stable ties retain depth order.
    return sorted(cuts, key=lambda cut: -round(cut[0], 8))


def recess_intervals(obstacle, r, rear, front, level):
    from .recess import free_intervals

    if front > rear + k.EPS:
        for j, (a, b) in enumerate(free_intervals(obstacle, r, rear, front), 1):
            if a < front - k.EPS and a - b > k.EPS:
                yield a, b, r, f"level-{level}/stroke-{j}"


def recess_passes(obstacle, cuts, safe, cushion, stroke):
    from .recess import escape_stations

    for a, b, r, key in cuts:
        checkpoint()
        entry = [(complex(a, safe), "position"), (complex(a, r), "cut"),
                 (complex(b, r), "cut")]
        try:
            stroke(key, [*entry, (complex(b, safe), "cut")], True)
        except Rejected as exc:
            if exc.diagnostic.movement not in ("cut", "return"):
                raise
            for station in escape_stations(obstacle, b, a, r, safe, cushion):
                try:
                    stroke(key, [*entry, (complex(station, r), "feed return"),
                                 (complex(station, safe), "feed return")], True)
                    break
                except Rejected:
                    continue
            else:
                raise exc


def pocket_depths(span, op, tool, path, top, sign):
    stations = tuple(feature_stations(path, top, sign * 1j))
    # A DOC grid may pass just inside the compensated journal. In that case
    # the approach stops on the nose chamfer and only cleanup reaches the land.
    lands, floors = set(), set()
    for i, c in enumerate(path):
        if (c.center is not None or abs(c.a.imag - c.b.imag) > k.EPS
                or c.a.real <= c.b.real + k.EPS):
            continue
        depth = top - sign * c.a.imag
        if not k.EPS < depth < span - k.EPS:
            continue
        if i and sign * path[i - 1].tangent(.5).imag < -k.EPS:
            floors.add(depth)
        if (op.front_to_back and sign == 1 and i + 1 < len(path)
                and path[i + 1].tangent(.5).imag < -k.EPS):
            lands.add(depth)
    if op.count:
        depths = straight_z_levels(span, op, tool)
        # Preserve the requested count and leave the last level for cleanup.
        for d in sorted(lands):
            n = round(d * op.count / span)
            if not 0 < n < op.count:
                continue
            lo = depths[n-2] if n > 1 else 0
            hi = depths[n] if n < len(depths) else span
            if not lo + k.EPS < d < hi - k.EPS:
                continue
            if tool.kind == Kind.BUTTON and max(d-lo, hi-d) > 2*tool.nose + k.EPS:
                continue
            depths = (*depths[:n-1], d, *depths[n:])
        return depths
    if not lands:
        return schedule(span, op, tool, fixed=stations, floors=floors)
    # Restart the DOC grid at each required diameter to avoid thin duplicate
    # passes. Free intervals and the swept cutter still determine actual reach.
    result = []
    start = 0
    for target in sorted(lands | floors | {span}):
        if target - start <= k.EPS:
            continue
        steps = schedule(target - start, op, tool, fixed=(d - start for d in stations))
        result.extend(start + d for d in steps)
        result[-1] = target
        start = target
    return result


def profile_floor(path):
    """Innermost compensated wall after the radial face and its entry blend."""
    wall = path[1:]
    if wall and wall[0].center is not None and abs(wall[0].tangent(0) - 1j) < k.EPS:
        wall = wall[1:]
    if not wall or not any(c.b.real < c.a.real - k.EPS for c in wall):
        raise Rejected(
            "No axial wall remains after face compensation. Review stock, allowance and nose radius."
        )
    return min(p.imag for c in wall for p in k.curve_extrema(c))


def chain_between(shape, start, end, tangent, rear_corner=None, clear_r=None):
    """Find an oriented, connected path between two named, resolved tangent points."""
    for loop in k.loops(shape):
        for edges in (loop, tuple(c.reversed() for c in reversed(loop))):
            for i, c in enumerate(edges):
                if abs(c.a - start) > k.EPS or abs(c.tangent(0) - tangent) > 1e-5:
                    continue
                path = []
                for e in edges[i:] + edges[:i]:
                    if (
                        rear_corner is not None
                        and e.center is not None
                        and abs(e.center - rear_corner) < k.EPS
                        and e.b.imag >= clear_r
                    ):
                        if e.a.imag < clear_r - k.EPS:
                            x = next(x for x in crossings(e, clear_r))
                            path.append(
                                k.Curve.arc(e.a, complex(x, clear_r), e.center, e.sweep < 0)
                            )
                        return tuple(path)
                    path.append(e)
                    if abs(e.b - end) < k.EPS:
                        return tuple(path)
    raise Rejected("Offset lost an endpoint. Review profile boundaries or nose radius.")


@dataclass(frozen=True)
class Stroke:
    key: str
    settings: Cutting
    first: int
    stop: int
    cycle: tuple[float, float, float] | None = None
    transfer: str = ""
    # Opening index and blade-center diameter extrema on first material removal.
    face_entry: tuple[int, float, float] | None = None
    # Per connected section, Z min/max and radius min/max in mm for the whole level.
    engagement: tuple[tuple[float, float, float, float], ...] | None = ()


@dataclass(frozen=True)
class FaceSchedule:
    operation: str
    front: float | None
    target: float
    levels: int
    cuts: int


@dataclass(frozen=True)
class Result:
    job: Job
    stock: StockState
    strokes: tuple[Stroke, ...]
    residuals: tuple[tuple[str, k.Shape], ...]
    events: tuple[tuple[int, str, str, str], ...] = ()
    end_stock: tuple[tuple[str, k.Shape], ...] = ()
    # Half-open stroke ranges in operation order. Never infer ownership from display keys.
    stroke_ranges: tuple[tuple[int, int], ...] = ()
    face_schedules: tuple[FaceSchedule, ...] = ()
    rough_skips: tuple[tuple[str, str], ...] = ()


def operation_ranges(result):
    """Validate the complete ownership partition before labeling any strokes."""
    if len(result.job.operations) != len(result.stroke_ranges):
        raise k.GeometryError("Invalid toolpath stroke range")
    index = 0
    for start, end in result.stroke_ranges:
        if start != index or not start <= end <= len(result.strokes):
            raise k.GeometryError("Invalid toolpath stroke range")
        index = end
    if index != len(result.strokes):
        raise k.GeometryError("Unassigned strokes")
    return zip(result.job.operations, result.stroke_ranges, strict=True)


def _band_trial(builder, kept, distance, trace, *, counted=False):
    """Commit the whole stroke group or restore the prior stock and entry contract."""
    before = builder.state
    index = len(builder.strokes)
    barrier, pose = builder.barrier, builder.pose
    accepted = False
    try:
        trace()
        if before is builder.state:
            return None
        try:
            removed = k.subtract(before.shape, builder.state.shape)
            excess = k.subtract(removed, k.offset(kept, distance))
            regions = k.faces(excess)
            if not counted and regions:
                return excess
            if counted and regions:
                from .remaining import bounds

                builder.strokes[index] = replace(
                    builder.strokes[index], engagement=tuple(bounds(f) for f in regions)
                )
        except Rejected:
            raise
        except (k.GeometryError, RuntimeError):
            # Only the optional measurement is recoverable. trace() above is mandatory.
            if not counted:
                raise
            builder.strokes[index] = replace(builder.strokes[index], engagement=None)
        accepted = True
        return None
    finally:
        if not accepted:
            builder.state = before
            builder.barrier, builder.pose = barrier, pose
            del builder.strokes[index:]


def contour_levels(builder, op, kept, leave, t, span, trace):
    """Validate each whole contour including entry and exit against its normal band."""
    if span <= k.EPS:
        return
    spacing = op.doc or span / op.count

    def level(gap, key):
        return _band_trial(
            builder, kept, leave + gap + spacing, lambda: trace(gap, key), counted=bool(op.count)
        )

    previous = span
    for i, d in enumerate(schedule(span, op, t), 1):
        gap = span - d
        excess = level(gap, f"contour-{i}")
        for n in range(1, 5):
            if excess is None:
                break
            if not op.cleanup:
                error = Rejected(
                    f"Contour level {i} needs a corrective layer. Enable Rough cleanup or plan separate rest work.",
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
            raise Rejected("Contour exceeds the normal band after bounded corrections", excess)
        previous = gap


def cleanup(builder, op, kept, leave, spacing, trace_at):
    """Bound actual removal by the normal band, including material at a corner."""
    if spacing <= k.EPS:
        return
    saved = builder.state
    barrier, pose = builder.barrier, builder.pose
    index = len(builder.strokes)

    def attempt(extra):
        key = "cleanup" if extra == leave else f"correction-{len(builder.strokes) - index}"
        return (
            _band_trial(
                builder,
                kept,
                extra + spacing,
                lambda: trace_at(extra)(key, True),
                counted=bool(op.count),
            )
            is None
        )

    try:
        for n in range(5):
            if attempt(leave + n * spacing):
                def advance(outer, target, depth=0):
                    checkpoint()
                    if attempt(target):
                        return
                    if depth >= 6 or outer-target < 100*k.EPS:
                        raise Rejected("Cleanup cannot reach stock within DOC. Review cutter and zones.")
                    mid = (outer + target)/2
                    advance(outer, mid, depth+1)
                    advance(mid, target, depth+1)
                for i in reversed(range(n)):
                    advance(leave+(i+1)*spacing, leave+i*spacing)
                return
        raise Rejected("Cleanup exceeds four corrective levels")
    except Exception:
        builder.state = saved
        builder.barrier, builder.pose = barrier, pose
        del builder.strokes[index:]
        raise


def zone_passes(builder, op, region, grid=(), *, rising=False):
    """Open one zone at a time. The normal last stage blends the shared edges."""
    if not op.rough_zone_order:
        return
    from .recess import plan as recess_plan
    order = op.rough_zone_order
    # Only selected geometry grants permission. The ordered prefix owns
    # the current strokes, without adding finish stock at internal divisions.
    envelope = region.select(op.zones)
    protected = k.subtract(builder.blank, envelope)
    permission = k.subtract(envelope, k.offset(protected, op.leave_dia / 2))
    for i, key in enumerate(order[:-1], 1):
        checkpoint()
        number = tuple(region.zones).index(key) + 1
        subset = order[:i]
        area = region.select(subset)
        part = replace(op, zones=subset, face=False, early_face=False,
                       finish=None, finish_edges=None, cleanup=op.cleanup and op.strategy == Strategy.CONTOUR,
                       trim_cleanup=False, rough_zone_order=())
        start = len(builder.strokes)
        if not k.faces(k.common(builder.state.shape, region.zones[key])):
            continue
        try:
            recess_plan(builder, part, region, area, permission=permission, grid=grid, rising=rising)
        except Rejected as exc:
            reason = f"Zone {number} cannot be roughed in position {i}. {exc}"
            exc.describe(reason=reason)
            exc.args = (reason,)
            raise
        for n in range(start, len(builder.strokes)):
            stroke = builder.strokes[n]
            tail = stroke.key.removeprefix(op.id + "/")
            builder.strokes[n] = replace(stroke, key=f"{op.id}/zone-{number}/{tail}")
        if len(builder.strokes) == start:
            remaining = k.common(builder.state.shape, region.zones[key])
            if k.faces(k.common(remaining, permission)):
                raise Rejected(f"No accessible rough cut in Zone {number}. Review the order or cutter.")


class Builder:
    def __init__(self, job):
        self.job = job
        self.tools = {t.number: t for t in job.tools}
        self.blank = stock_face(job.stock)
        self.state = StockState(self.blank)
        self.strokes = []
        self.face_schedules = []
        self.rough_skips = []
        self.residuals = []
        self.clearance = job.clearance
        self.events = []
        self.pose = None
        self.barrier = False

    def commit(self, key, settings, commands, optional=False, cycle=None):
        begin = len(self.state.history)
        prior = self.strokes[-1] if self.strokes else None
        if self.barrier and (
            self.pose is None
            or abs(self.pose - commands[0].path.a - commands[0].tool.control) > k.EPS
        ):
            raise Rejected("Restored controlled pose must match next entry")
        if (
            not self.barrier
            and prior
            and prior.settings.tool == settings.tool
            and abs(self.state.history[-1].command.path.b - commands[0].path.a) > k.EPS
        ):
            raise Rejected("Missing inter-stroke transfer")
        try:
            candidate = self.state.apply(commands)
        except Rejected as error:
            error.describe(stage=key, tool=settings.tool)
            raise
        if optional and not any(k.faces(r.removed) for r in candidate.history[begin:]):
            return
        self.state = candidate
        self.barrier = False
        self.pose = None
        self.strokes.append(Stroke(key, settings, begin, len(candidate.history), cycle))

    def rough_remaining(self, op, mask, tool, center_exclusion):
        """A round button can only touch stock within one radius of a legal center."""
        remaining = k.common(self.state.shape, mask)
        if not k.faces(remaining):
            self.rough_skips.append((op.id, "no stock within roughing permission"))
            return None
        if tool.kind in (Kind.BUTTON, Kind.ID_BUTTON) and center_exclusion is not None:
            # Any material outside the exclusion already gives a possible center.
            # Only try the more expensive disk sum for narrow remnants. Failure
            # of this optional proof must leave normal stroke validation intact.
            try:
                if not k.faces(k.subtract(remaining, center_exclusion)):
                    centers = k.dilate(remaining, tool.nose)
                    if not k.faces(k.subtract(centers, center_exclusion)):
                        self.rough_skips.append(
                            (op.id, "remaining stock beyond button reach at this allowance")
                        )
                        return None
            except (k.GeometryError, RuntimeError):
                pass
        return remaining

    def rough_face(self, op, initial, target, face_pass):
        """Freeze the level grid at the current material front in the authorized zone."""
        from .longitudinal import limits

        tool = self.tools[op.rough.tool]
        front = limits(initial, 1)[1] if k.faces(initial) else None
        depth = front - target if front is not None else 0.0
        depths = schedule(depth, op, tool) if depth > k.EPS else ()
        first = len(self.strokes)
        for i, advance in enumerate(depths, 1):
            z = target if i == len(depths) else front - advance
            face_pass(z + tool.nose, f"face-rough-{i}")
        self.face_schedules.append(
            FaceSchedule(op.id, front, target, len(depths), len(self.strokes) - first)
        )

    def outside(self, op: Operation, p):
        region = resolve(p)
        zone = region.select(op.zones)
        kept = k.subtract(self.blank, zone)
        contour = [incoming(p, i) for i, v in enumerate(p.vertices) if v.role == Role.CONTOUR]
        first, last = contour[0], contour[-1]
        R = self.job.stock.diameter / 2
        front = self.job.stock.front
        if (
            not op.face
            or abs(first.a.imag) > k.EPS
            or abs(last.b.imag - R) > k.EPS
            or last.center is not None
            or abs(last.tangent(0) - 1j) > k.EPS
        ):
            raise Rejected("Expected a centerline face and a shoulder returning to stock OD")
        if any(abs(a.b - b.a) > k.EPS for a, b in itertools.pairwise(contour)):
            raise Rejected("Interrupted authored contour")
        z0 = first.a.real
        cl = self.clearance

        from .longitudinal import limits, trim_front

        rear, window_front, _ = limits(zone, 1)
        if window_front <= z0 + k.EPS and front > z0 + k.EPS:
            raise Rejected(
                "Selected zones exclude the face. Disable Include face and clear the front stock first, or add the face zone."
            )
        face_only = abs(rear - z0) < k.EPS and window_front > z0
        if face_only and not k.faces(k.subtract(k.box(z0, 0, window_front, R), zone)):
            contour = []
        elif face_only:
            raise Rejected("Select the entire front face")

        def stage(settings, leave, *, finishing=False):
            t = self.tools[settings.tool]
            if t.kind not in (Kind.TURN, Kind.BUTTON):
                raise Rejected("External turning tool required")
            m = mount(t)
            allowance = k.offset(kept, leave)
            mask = k.subtract(zone, allowance)
            extra = t.nose + leave
            start = z0 + extra + 0j
            end = complex(last.b.real + extra, R)
            center_exclusion = None if face_only else k.offset(kept, extra)
            path = (
                (k.Curve(start, complex(start.real, R)),)
                if face_only
                else chain_between(
                    center_exclusion,
                    start,
                    complex(rear + extra, R),
                    1j,
                    complex(rear, R),
                    R + t.nose,
                )
            )
            if path:
                end = path[-1].b
            zsafe = front + m.insert.support(-1) + cl.axial
            rsafe = R + m.insert.support(-1j) + cl.radial
            home = complex(zsafe, rsafe)

            def stroke(label, waypoints, optional=False, previous=None):
                cur = home
                cmds = []
                for target, role in [*waypoints, (home, "return")]:
                    if isinstance(target, k.Curve):
                        if abs(target.a - cur) > k.EPS:
                            raise Rejected("Discontinuous path")
                        c = target
                    elif abs(target - cur) < k.EPS:
                        continue
                    else:
                        c = k.Curve(cur, target)
                    cmds.append(Command(c, m, mask if role in ("cut", "withdraw") else None, role))
                    cur = c.b
                if cl.trial_exit and previous is not None:
                    from .trial import candidate

                    trial = candidate(
                        self.state, cmds, region, op, path, kept, extra, leave, previous
                    )
                    if trial:
                        label = label.replace("rough-", "exit-")
                        cmds = trial
                self.commit(op.id + "/" + label, settings, rough_pecks(op, label, cmds), optional)

            def face(z, label):
                stroke(
                    label,
                    [
                        (complex(z, rsafe), "position"),
                        (complex(z, rsafe - cl.radial + cl.approach), "approach"),
                        (complex(z, 0), "cut"),
                        (complex(zsafe, 0), "withdraw"),
                    ],
                    optional=not finishing,
                )

            def trace(label, optional=False, skip_face=False, *, early_pass=False):
                if finishing and op.finish_edges:
                    from .finish import restricted

                    return restricted(
                        self,
                        op,
                        p,
                        settings,
                        m,
                        path,
                        mask,
                        extra,
                        home,
                        rsafe,
                        label,
                        split_face_z=start.real if op.early_face and not face_only else None,
                        early_pass=early_pass,
                    )
                run = path[int(skip_face) :]
                entry = path[0].b if skip_face else start
                approach_z = zsafe - cl.axial + cl.approach
                contour_pass = not finishing and op.strategy == Strategy.CONTOUR
                if contour_pass:
                    contact_z = limits(self.state.shape, 1)[1] + m.insert.support(-1)
                    approach_z = contact_z + cl.approach
                    if not skip_face and start.real >= contact_z - k.EPS:
                        run = run[1:]
                    run = trim_front(run, contact_z + cl.cushion)
                    if not run:
                        return
                    entry = run[0].a
                steps = [
                    (complex(zsafe, entry.imag), "position"),
                    (complex(approach_z, entry.imag), "approach"),
                    (entry, "cut"),
                    *((c, "cut") for c in run),
                ]
                if contour_pass:
                    contact_r = rsafe - cl.radial
                    if end.imag < contact_r - k.EPS:
                        steps.append((complex(end.real, contact_r), "withdraw"))
                    steps.append((complex(end.real, rsafe), "return"))
                else:
                    steps.append((complex(end.real, rsafe), "withdraw"))
                stroke(label, steps, optional)

            def rough():
                floor = profile_floor(path)
                grid = ()
                if op.rough_zone_order and op.doc and op.strategy == Strategy.Z:
                    # Share compensated land and pocket levels across divisions.
                    top = R + t.nose
                    grid = tuple(top - d for d in pocket_depths(
                        top - floor, op, t, path, top, 1))
                zone_passes(self, op, region, grid)
                # Rebase once after facing and any early finish. An earlier
                # operation may have reduced the OD or left only a short band.
                remaining = self.rough_remaining(op, mask, t, center_exclusion)
                if remaining is None:
                    return
                _, current_front, rim = limits(remaining, 1)
                span = max(0, rim + t.nose - floor)
                if op.strategy == Strategy.CONTOUR:

                    def follow(gap, key):
                        stage(settings, leave + gap)[1](key, True)

                    contour_levels(self, op, kept, leave, t, span, follow)
                    return
                if op.strategy == Strategy.X:
                    rotated = [c.quarter_turn() for c in path]
                    axial = max(0, current_front - rear - leave)
                    fixed = feature_stations(path, current_front + t.nose, 1)
                    for i, d in enumerate(schedule(axial, op, t, fixed=fixed)):
                        z = current_front + t.nose - d
                        hits = [-x for c in rotated for x in crossings(c, z)]
                        r = max(hits, default=floor)
                        # A station coincident with the terminal shoulder can
                        # traverse that straight wall back to its tangency.
                        # Stop at the first blend, obstruction or change of Z.
                        for edge in reversed(path):
                            if (
                                edge.center is not None
                                or abs(edge.b.imag - r) > k.EPS
                                or max(abs(v.real - z) for v in (edge.a, edge.b)) > k.EPS
                                or edge.a.imag >= edge.b.imag
                            ):
                                break
                            r = edge.a.imag
                        stroke(
                            f"x-{i + 1}",
                            [
                                (complex(z, rsafe), "position"),
                                (complex(z, rsafe - cl.radial + cl.approach), "approach"),
                                (complex(z, r), "cut"),
                                (complex(z, rsafe), "return"),
                            ],
                            True,
                        )
                    if op.cleanup:
                        cleanup(
                            self,
                            op,
                            kept,
                            leave,
                            op.doc or axial / op.count,
                            lambda x: stage(settings, x)[1],
                        )
                    return
                # A falling wall after the face blend may expose disconnected
                # cuts behind a land. Use the complete mount for access.
                obstacle = None
                if any(e.tangent(.5).imag < -k.EPS for e in path[1:]):
                    from .engagement import forbidden
                    obstacle = forbidden(k.subtract(self.state.shape, mask), m)
                deferred = []
                previous = rim + t.nose
                fixed = feature_stations(path, previous, 1j)
                depths = (straight_z_levels(span, op, t, fixed=fixed) if obstacle is None else
                          pocket_depths(span, op, t, path, previous, 1))
                for i, d in enumerate(depths):
                    r = rim + t.nose - d
                    hits = [z for c in path for z in crossings(c, r)] or (
                        [end.real] if r > R else []
                    )
                    if not hits:
                        raise Rejected("No terminus for depth")
                    z = max(hits) if r > floor + k.EPS or obstacle is not None else min(hits)
                    if obstacle is not None:
                        # A tangent land is traversable up to the next obstacle.
                        from .recess import free_intervals
                        spans = free_intervals(obstacle, r, rear, zsafe)
                        if spans and abs(spans[0][0]-zsafe) <= k.EPS:
                            z = max(rear+extra, spans[0][1])
                    base = [
                        (complex(zsafe, r), "position"),
                        (complex(zsafe - cl.axial + cl.approach, r), "approach"),
                        (complex(z, r), "cut"),
                    ]
                    stroke(
                        f"rough-{i + 1}", [*base, (complex(z, rsafe), "withdraw")], True, previous
                    )
                    if obstacle is not None:
                        cuts = recess_intervals(obstacle, r, rear, z, i + 1)
                        if op.front_to_back:
                            deferred.extend(cuts)
                        else:
                            recess_passes(obstacle, cuts, rsafe, cl.cushion, stroke)
                    previous = r
                if deferred:
                    recess_passes(obstacle, ordered_intervals(deferred, op), rsafe, cl.cushion, stroke)
                if op.cleanup:
                    cleanup(
                        self,
                        op,
                        kept,
                        leave,
                        op.doc or span / op.count,
                        lambda x: stage(settings, x)[1],
                    )

            return face, trace, rough, t.nose

        leave = op.leave_dia / 2
        if op.rough:
            face, _, rough, _ = stage(op.rough, leave)
            self.rough_face(op, k.common(self.state.shape, zone), z0 + leave, face)

        if face_only:
            if op.finish:
                for index, left in finish_levels(op):
                    face, trace, _, nose = stage(op.finish, left, finishing=True)
                    if op.finish_edges:
                        trace(f"finish-{index}")
                    else:
                        face(z0 + nose + left, f"face-finish-{index}")
            self.residuals.append((op.id, k.common(self.state.shape, zone)))
            return
        if op.finish and op.early_face:
            for index, left in finish_levels(op):
                face, trace, _, nose = stage(op.finish, left, finishing=True)
                if op.finish_edges:
                    trace(f"face-finish-{index}", early_pass=True)
                else:
                    label = "face-finish" if index == 1 else f"face-finish-{index}"
                    face(z0 + nose + left, label)
        if op.rough:
            rough()
        if op.finish:
            for index, left in finish_levels(op):
                _, trace, _, _ = stage(op.finish, left, finishing=True)
                trace(f"finish-{index}", False, op.early_face)
        self.residuals.append((op.id, k.common(self.state.shape, zone)))


def _completed(job, b, entry, ends, ranges, count, event_count):
    """Only retain stock views. A rejected operation never supplies a draft or motion."""
    if not ends:
        return ()
    if job.change_position or job.changes:
        from .transfers import plan

        ops = job.operations[: len(ranges)]
        ids = {op.id for op in ops}
        prefix = replace(
            job,
            operations=ops,
            park=None,
            changes=tuple(c for c in job.changes if c.operation in ids),
        )
        candidate = Result(
            prefix,
            entry,
            tuple(b.strokes[: ranges[-1][1]]),
            tuple(b.residuals[:count]),
            tuple(b.events[:event_count]),
            tuple(ends),
            tuple(ranges),
        )
        try:
            plan(candidate)
        except k.GeometryError:
            # An earlier transfer is unresolved. Preserve the original rejection.
            return ()
    residuals = dict(b.residuals[:count])
    return tuple((key, stock, residuals.get(key)) for key, stock in ends)


def generate(job: Job, clearance: Clearance | None = None, *, progress=None):
    if clearance is not None:
        job = replace(job, clearance=clearance)
    return _plan(job, progress, None, False)[0]


def generate_cached(job: Job, previous: Prefix | None = None, *, progress=None):
    """Desktop worker only. Publish the next prefix only after full draft replay."""
    return _plan(job, progress, previous, True)


def _plan(job, progress, previous, retain):
    try:
        fields = validated_fields(job)
    except ValueError as exc:
        raise Rejected(str(exc)) from exc
    checkpoint()
    b = Builder(job)
    profiles = {p.id: p for p in job.profiles}
    ends = []
    ranges = []
    identities = tuple(keys(fields)) if retain else ()
    boundaries = previous.restore(b, identities, ends, ranges) if previous else []
    reused = len(boundaries)
    for ordinal, op in enumerate(job.operations[reused:], reused + 1):
        checkpoint()
        if progress is not None:
            progress(ordinal, len(job.operations), op.name)
        first = len(b.strokes)
        count = len(b.residuals)
        entry = b.state
        event_count = len(b.events)
        try:
            trial = None
            if (op.family == Family.PROFILE and op.rough and not op.internal
                    and op.strategy == Strategy.Z and op.front_to_back and not op.rough_zone_order):
                from .automatic import try_zones

                trial = try_zones(b, op, profiles[op.profile])
            if trial is None:
                _operation(b, op, profiles)
                planned = op
            else:
                b, planned = trial
            if op.family == Family.PROFILE:
                from .profile_links import refine

                refine(b, planned, first)
        except Rejected as error:
            error.describe(operation=op.id)
            if error.diagnostic.stock is None:
                error.describe(stock=entry.shape)
            error.describe(completed=_completed(job, b, entry, ends, ranges, count, event_count))
            raise
        ranges.append((first, len(b.strokes)))
        if len(b.residuals) > count or op.family in (Family.THREAD, Family.QUICK, Family.TAP):
            ends.append((op.id, b.state.shape))
        if retain:
            boundaries.append(Boundary.capture(b, ends))
    result = Result(
        job,
        b.state,
        tuple(b.strokes),
        tuple(b.residuals),
        tuple(b.events),
        tuple(ends),
        tuple(ranges),
        tuple(b.face_schedules),
        tuple(b.rough_skips),
    )
    prefix = Prefix(result, identities, tuple(boundaries)) if retain else None
    if job.change_position or job.changes or job.park:
        from .transfers import plan

        result = plan(result)
    return result, prefix, reused


def _operation(b, op, profiles):
    from . import cycles, manual

    if op.rough_zone_order:
        if not op.rough or op.family != Family.PROFILE:
            raise Rejected("Custom zone order requires profile roughing")
        region = resolve(profiles[op.profile])
        selected = tuple(region.zones if op.zones is None else op.zones)
        if len(op.rough_zone_order) != len(selected) or set(op.rough_zone_order) != set(selected):
            raise Rejected("Zones changed. Review the roughing order in Zones.")
    if op.family == Family.BLOCK:
        manual.block(b, op)
        return
    if b.state.shape is None:
        raise Rejected("Restore stock, position and modes after custom block")
    if op.family == Family.QUICK:
        manual.quick(b, op, profiles[op.profile])
        return

    if op.family == Family.TAP:
        from .tapping import plan

        plan(b, op, profiles[op.profile])
    elif op.family == Family.THREAD:
        from .threading import plan as thread_plan

        thread_plan(b, op, profiles[op.profile])
    elif op.family in (Family.SPOT, Family.DRILL, Family.REAM):
        cycles.center(b, op, profiles[op.profile])
    elif op.family in (Family.GROOVE, Family.RELIEF, Family.PART):
        cycles.groove(b, op, profiles[op.profile])
    elif (
        not op.rough
        and len(
            arcs := [
                incoming(profiles[op.profile], i)
                for i, v in enumerate(profiles[op.profile].vertices)
                if v.role == Role.CONTOUR
            ]
        )
        == 1
        and arcs[0].center is not None
    ):
        cycles.lip(b, op, profiles[op.profile], arcs[0])
    elif op.face and not op.internal:
        b.outside(op, profiles[op.profile])
    else:
        from .longitudinal import plan

        plan(b, op, profiles[op.profile])
