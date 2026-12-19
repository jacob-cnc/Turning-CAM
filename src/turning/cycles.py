"""Explicit reference motions for center work and blade cuts."""

from dataclasses import replace
from itertools import pairwise
from math import ceil

from . import kernel as k
from .center import CenterMount, Drill
from .domain import Family, GrooveFinish, Kind
from .engagement import sweep
from .finish import finish_levels
from .geometry import resolve
from .longitudinal import curve_extrema, extrema, limits
from .planner import levels
from .stock import Command, Rejected
from .tooling import mount


def center(b, op, profile):
    zone = resolve(profile).select(op.zones)
    bottom = limits(zone, 1)[0]
    s = b.job.stock
    cl = b.clearance
    for stage, setting in [("rough", op.rough), ("finish", op.finish)]:
        if not setting:
            continue
        t = b.tools[setting.tool]
        if t.kind != Kind.DRILL or not 0 < t.tip_angle <= 180:
            raise Rejected("Define an axial tool and point angle")
        if t.length < s.front - bottom:
            raise Rejected("Insufficient axial cutting reach")
        if op.family == Family.REAM:
            if t.tip_angle != 180 or op.peck:
                raise Rejected("Reaming needs flat axial geometry and continuous feed")
            if (
                limits(k.common(b.state.shape, k.box(bottom, 0, s.front, s.diameter / 2)), -1)[2]
                >= -k.EPS
            ):
                raise Rejected("Prepare pilot before reaming")
        m = CenterMount(Drill(t.width / 2, t.tip_angle, t.length))
        home = s.front + cl.axial
        current = home
        commands = []

        def move(z, label, commands=commands, m=m):
            nonlocal current
            if abs(z - current) > k.EPS:
                commands.append(
                    Command(
                        k.Curve(complex(current), complex(z)),
                        m,
                        zone if label == "cut" else None,
                        label,
                    )
                )
                current = z

        cycle = None
        if op.cycle83:
            if cl.cushion > 0.254 or op.peck <= 0.254:
                raise Rejected(
                    "G83 uses 0.254 mm re-entry. Choose explicit pecks for this clearance or step."
                )
            plane = s.front + cl.approach
            cycle = (plane, bottom, op.peck)
            move(plane, "approach")
            cuts = levels(plane - bottom, op.peck)
            for i, d in enumerate(cuts):
                move(plane - d, "cut")
                if i + 1 < len(cuts):
                    move(plane, "return")
                    move(plane - d + 0.254, "approach")
            move(home, "return")
        else:
            start = s.front
            for d in levels(start - bottom, op.peck or start - bottom):
                move(start + cl.approach, "approach")
                start = s.front - d
                move(start, "cut")
                move(home, "feed return" if op.family == Family.REAM else "return")
        b.commit(op.id + "/" + stage, setting, commands, cycle=cycle)
    b.residuals.append((op.id, k.common(b.state.shape, zone)))


def plunge_count(op, tool, span):
    """Total stations including both walls. Pitch is bounded by the flat edge."""
    flat = tool.width - 2 * tool.nose
    if flat <= k.EPS:
        raise Rejected("Blade requires a flat cutting edge")
    pitch = op.step or flat
    if op.step_percent:
        pitch = tool.width * op.step_percent / 100
    elif op.overlap:
        pitch = tool.width - op.overlap
    if pitch <= k.EPS:
        raise Rejected("Overlap must be smaller than blade width")
    if span <= k.EPS:
        if op.plunges > 1:
            raise Rejected("Single blade width needs one plunge")
        return 1
    if op.plunges:
        count = op.plunges
    else:
        count = 1 + max(1, ceil(span / pitch - 1e-12))
    if count > 10000:
        raise Rejected("Too many plunges")
    if count < 2 or span / (count - 1) > flat + k.EPS:
        raise Rejected("Spacing leaves a ridge between corners. Increase overlap or plunge count")
    return count


def profiled(zone, bounds=None):
    l, h, low, high = bounds or groove_limits(zone, rectangular=False)
    return bool(k.faces(k.subtract(k.box(l, low, h, high), zone)))


def groove_limits(zone, *, rectangular=True):
    l, h, _ = limits(zone, 1)
    radii = [v.imag for v in extrema(zone)]
    low, high = min(radii), max(radii)
    if rectangular and profiled(zone, (l, h, low, high)):
        raise Rejected("Plunge requires a rectangular groove section")
    return l, h, low, high


def part_floor(low, high, stop):
    if stop is None:
        return low
    if not low <= stop / 2 < high:
        raise Rejected("Stop diameter outside selected kerf")
    return stop / 2


def part_center(rear, face, tool, leave):
    if tool.width + 2 * leave > face - rear + k.EPS:
        raise Rejected("Blade too wide for kerf and leave. Widen the rear boundary.")
    return face - leave - tool.width / 2


def finish_tracks(style, first, last):
    """Blade-center stations. Each pair gets its own entry and withdrawal."""
    if last - first <= k.EPS:
        return [(first, first)]
    walls = [(first, first), (last, last)]
    if style == GrooveFinish.WALLS:
        return walls
    if style == GrooveFinish.SPLIT:
        middle = (first + last) / 2
        return [(first, middle), (last, middle)]
    if style == GrooveFinish.SEPARATE:
        return [*walls, (first, last)]
    return [(first, last)]


def blade_stages(op):
    if op.rough:
        yield "rough", op.rough, op.leave_dia / 2
    if op.finish:
        for index, extra in finish_levels(op):
            yield f"finish-{index}", op.finish, extra


def groove_windows(zone, face):
    """Order separate openings from the front or OD. Never bridge a land."""
    windows = []
    for section in k.faces(zone):
        bounds = groove_limits(section, rectangular=False)
        start, end = bounds[2:] if face else bounds[:2]
        windows.append((start, end, section))
    if not windows:
        raise Rejected("Select at least one groove opening")
    windows.sort(key=lambda item: item[1], reverse=True)
    for previous, current in pairwise(windows):
        if current[1] >= previous[0] - k.EPS:
            raise Rejected(
                "Groove openings overlap in the plunge direction. Select separate zones."
            )
    return [section for _, _, section in windows]


def first_face_cut(b, first, opening, tool):
    """First material-bearing command for this blade and opening, independent of Q."""
    for index in range(first, len(b.strokes)):
        stroke = b.strokes[index]
        for rec in b.state.history[stroke.first : stroke.stop]:
            if not k.faces(rec.removed):
                continue
            path = rec.command.path
            # For a side feed the precise contact onset may be inside this
            # command. Require the whole move within the supplied range.
            diameters = [2 * p.imag for p in curve_extrema(path)]
            low, high = min(diameters), max(diameters)
            if tool.first_cut_min is not None and (
                low < tool.first_cut_min - k.EPS or high > tool.first_cut_max + k.EPS
            ):
                u = b.job.units
                d = u.display
                error = Rejected(
                    f"T{tool.number} opening {opening} first cut at blade center "
                    f"Ø{d(low):.9g} to {d(high):.9g} falls outside the declared "
                    f"Ø{d(tool.first_cut_min):.9g} to {d(tool.first_cut_max):.9g} {u.value} range",
                    rec.removed,
                    path,
                )
                error.describe(
                    stock=rec.before,
                    mount=rec.command.tool,
                    movement=rec.command.label,
                    stage=stroke.key,
                    tool=tool.number,
                )
                raise error
            b.strokes[index] = replace(stroke, face_entry=(opening, low, high))
            return True
    return False


def groove(b, op, profile):
    zone = resolve(profile).select(op.zones)
    part = op.family == Family.PART
    windows = [zone] if part else groove_windows(zone, op.face)
    entered = set()
    for stage in blade_stages(op):
        for index, section in enumerate(windows, 1):
            prefix = op.id if len(windows) == 1 else f"{op.id}/opening-{index}"
            try:
                first = len(b.strokes)
                _blade_stage(b, op, section, stage, prefix)
                tool = b.tools[stage[1].tool]
                entry = index, tool.number
                if op.face and entry not in entered and first_face_cut(b, first, index, tool):
                    entered.add(entry)
            except Rejected as exc:
                if len(windows) > 1 and not exc.diagnostic.stage:
                    exc.describe(
                        stage=f"{prefix}/{stage[0]}", tool=stage[1].tool, stock=b.state.shape
                    )
                raise
    if part:
        _, h, low, high = groove_limits(zone)
        low = part_floor(low, high, op.part_stop)
        blade = b.tools[(op.finish or op.rough).tool]
        zone = k.box(h - blade.width, low, h, high)
    b.residuals.append((op.id, k.common(b.state.shape, zone)))


def _blade_stage(b, op, zone, stage, prefix):
    from .domain import Grooving

    l, h, low, high = groove_limits(zone, rectangular=op.family == Family.PART)

    inside = op.internal
    axial = op.face
    if inside and axial:
        raise Rejected("Choose either ID or face groove")
    if (inside or axial) and op.family == Family.PART:
        raise Rejected("Part from the OD")
    part = op.family == Family.PART
    if part:
        low = part_floor(low, high, op.part_stop)
    sign = -1 if inside else 1
    cl = b.clearance
    stock = b.job.stock
    axis = Kind.FACE_BLADE if axial else Kind.ID_BLADE if inside else Kind.BLADE
    if not part and profiled(zone, (l, h, low, high)):
        from .groove_profile import plan

        plan(b, op, zone, axis, stage, prefix)
        return
    start, end = (low, high) if axial else (l, h)

    def pose(station, level):
        return complex(level, station) if axial else complex(station, level)

    name, setting, leave = stage
    t = b.tools[setting.tool]
    if t.kind != axis:
        raise Rejected("Select a blade for the chosen side")
    m = mount(t)
    style = GrooveFinish.PATTERN if name == "rough" else op.groove_finish
    pattern = style == GrooveFinish.PATTERN
    # A partial finish retains the common rough leave on the omitted surface.
    wall = op.leave_dia / 2 if style == GrooveFinish.FLOOR else leave
    base = op.leave_dia / 2 if style == GrooveFinish.WALLS else leave
    span = end - start - t.width - 2 * wall
    if part:
        station = part_center(l, h, t, leave)
    elif span < -k.EPS:
        raise Rejected("Blade too wide for groove plus wall leave")
    floor = l + base if axial else high - base if inside else low + base
    if base >= (h - l if axial else high - low):
        raise Rejected("Leave consumes the groove depth")
    if axial:
        mask = k.box(floor, low + wall, h, high - wall)
        entry = stock.front
        first = stock.diameter / 2 + t.width / 2 + cl.radial
        safe = entry + t.nose + cl.axial
    else:
        if part:
            # The +Z edge faces the retained work. A narrower blade shifts
            # its center toward this edge and leaves the rear stock alone.
            mask = k.box(station - t.width / 2, floor, station + t.width / 2, high)
        else:
            mask = k.box(l + wall, low if inside else floor, h - wall, floor if inside else high)
        entry = stock.diameter / 2
        if inside:
            section = k.common(b.state.shape, k.box(l, 0, stock.front, stock.diameter / 2))
            entry = -limits(section, -1)[2]
            if entry <= 0:
                raise Rejected("No pilot for blade")
        first = stock.front + t.width / 2 + cl.axial
        safe = 0 if inside else entry + t.nose + cl.radial
    home = pose(first, safe)
    clear = entry + sign * (t.nose + cl.approach)
    depth = sign * (entry - floor)
    if depth <= 0:
        raise Rejected("Groove does not reach work")
    existing = k.common(b.state.shape, mask)
    if k.faces(existing):
        far = max((p.real if axial else sign * p.imag) for p in extrema(existing))
        if far - sign * floor > t.length + k.EPS:
            raise Rejected("Blade reach is shorter than the engaged depth")
    left = start + wall + t.width / 2
    if part:
        tracks = [(station, station)]
    elif not pattern:
        tracks = finish_tracks(style, left, left + span)
    elif op.grooving == Grooving.TRAVERSE and span > k.EPS:
        tracks = [(left, left + span)]
    else:
        n = plunge_count(op, t, span) - 1
        stations = [(start + end) / 2] if not n else [left + span * i / n for i in range(n + 1)]
        if op.grooving == Grooving.STAGGER:
            stations = stations[::2] + stations[1::2]
        tracks = [(z, z) for z in stations]
    if any(abs(a - b) > k.EPS for a, b in tracks) and not t.lateral:
        raise Rejected("Traverse requires lateral cutting capability")
    for i, (z, target) in enumerate(tracks):
        traverse = abs(target - z) > k.EPS
        cmds = []
        cur = home

        def move(point, label, cmds=cmds, m=m, mask=mask):
            nonlocal cur
            if abs(point - cur) > k.EPS:
                cmds.append(
                    Command(k.Curve(cur, point), m, mask if label == "cut" else None, label)
                )
                cur = point

        move(pose(first, clear), "position")
        move(pose(z, clear), "approach")
        prev = 0
        distances = levels(depth, op.peck or depth) if pattern else (depth,)
        if pattern and op.chip_break:
            # A previous stage may have cleared most of this station. Measure
            # depth only within the full rounded blade's remaining sweep.
            route = k.Curve(cur, pose(z, floor + sign * t.nose))
            local = k.common(b.state.shape, sweep(m.insert, route))
            remaining = max(
                ((v.real if axial else sign * v.imag) - sign * floor for v in extrema(local)),
                default=0.0,
            )
            remaining = min(depth, max(0.0, remaining))
            distances = tuple(depth - remaining + d for d in levels(remaining, op.peck)[:-1]) + (
                depth,
            )
        for d in distances:
            if prev and not op.chip_break:
                move(pose(z, clear - sign * prev), "approach")
            bottom = entry + sign * (t.nose - d)
            move(pose(z, bottom), "cut")
            if traverse:
                move(pose(target, bottom), "cut")
                move(pose(target, clear), "return" if pattern else "feed return")
            if traverse and not pattern:
                # Already clear at the far end. Return directly to home.
                break
            if op.chip_break and d < depth:
                move(pose(z, bottom + sign * op.chip_break), "chip break")
            else:
                move(pose(z, clear), "return" if pattern else "feed return")
            prev = d
        move(pose(first, clear), "return")
        move(home, "return")
        b.commit(f"{prefix}/{name}-{i + 1}", setting, cmds, name == "rough")


def lip(b, op, profile, arc):
    """One convex front radius with explicit material authority."""
    settings = op.finish
    t = b.tools[settings.tool]
    if (
        t.kind != Kind.BUTTON
        or abs(arc.tangent(0) - (-1j if op.internal else 1j)) > k.EPS
        or abs(arc.tangent(1) + 1) > k.EPS
    ):
        raise Rejected("Expected a front quarter round and button tool")
    if op.finish_passes != 1:
        raise Rejected("Single lip finish required")
    m = mount(t)
    zone = resolve(profile).select(op.zones)
    path = k.Curve.rotate(arc.a + t.nose, arc.center, arc.sweep)
    cl = b.clearance
    home = complex(
        b.job.stock.front + t.nose + cl.axial, b.job.stock.diameter / 2 + t.nose + cl.radial
    )
    start = complex(home.real, path.a.imag)
    cmds = [
        Command(k.Curve(home, start), m, None, "position"),
        Command(k.Curve(start, path.a), m, zone, "cut"),
        Command(path, m, zone, "cut"),
        Command(path.reversed(), m, None, "withdraw"),
        Command(k.Curve(path.a, start), m, None, "return"),
        Command(k.Curve(start, home), m, None, "return"),
    ]
    for i in range(op.spring + 1):
        b.commit(f"{op.id}/finish-{i + 1}", settings, cmds)
    b.residuals.append((op.id, k.common(b.state.shape, zone)))
