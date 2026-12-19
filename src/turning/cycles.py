"""Explicit reference motions for center work and blade cuts."""

from math import ceil

from . import kernel as k
from .center import CenterMount, Drill
from .domain import Family, Kind
from .geometry import resolve
from .longitudinal import extrema, limits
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

        start = s.front
        for d in levels(start - bottom, op.peck or start - bottom):
            move(start + cl.approach, "approach")
            start = s.front - d
            move(start, "cut")
            move(home, "feed return" if op.family == Family.REAM else "return")
        b.commit(op.id + "/" + stage, setting, commands)
    b.residuals.append((op.id, k.common(b.state.shape, zone)))


def groove(b, op, profile):
    zone = resolve(profile).select(op.zones)
    l, h, _ = limits(zone, 1)
    radii = [v.imag for v in extrema(zone)]
    low, high = min(radii), max(radii)
    if k.faces(k.subtract(k.box(l, low, h, high), zone)):
        raise Rejected("Plunge requires a rectangular groove section")
    inside = op.internal
    if inside and op.family == Family.PART:
        raise Rejected("Part from the OD")
    sign = -1 if inside else 1
    cl = b.clearance
    stock = b.job.stock
    for name, setting, leave in [("rough", op.rough, op.leave_dia / 2), ("finish", op.finish, 0)]:
        if not setting:
            continue
        tool = b.tools[setting.tool]
        if tool.kind != (Kind.ID_BLADE if inside else Kind.BLADE):
            raise Rejected("Select a blade for the chosen side")
        m = mount(tool)
        span = h - l - tool.width - 2 * leave
        if span < -k.EPS:
            raise Rejected("Blade too wide for groove plus wall leave")
        floor = high - leave if inside else low + leave
        mask = k.box(l + leave, low if inside else floor, h - leave, floor if inside else high)
        pitch = op.step or tool.width - 2 * tool.nose
        if pitch > tool.width - 2 * tool.nose + k.EPS and span > 0:
            raise Rejected("Step leaves a ridge between corners")
        n = max(0, ceil(span / pitch - 1e-12))
        if n > 10000:
            raise Rejected("Too many plunges")
        zs = (
            [(l + h) / 2]
            if not n
            else [l + leave + tool.width / 2 + span * i / n for i in range(n + 1)]
        )
        pilot = -limits(b.state.shape, -1)[2] if inside else stock.diameter / 2
        if inside and pilot <= 0:
            section = k.common(b.state.shape, k.box(l, 0, stock.front, stock.diameter / 2))
            pilot = -limits(section, -1)[2]
            if pilot <= 0:
                raise Rejected("No pilot for blade")
        if sign * (pilot - floor) <= 0:
            raise Rejected("Groove does not reach work")
        home = complex(
            stock.front + tool.width / 2 + cl.axial, 0 if inside else pilot + tool.nose + cl.radial
        )
        clear = pilot + sign * (tool.nose + cl.approach)
        for i, z in enumerate(zs):
            cmds = []
            cur = home

            def move(point, label, cmds=cmds, m=m, mask=mask):
                nonlocal cur
                if abs(point - cur) > k.EPS:
                    cmds.append(
                        Command(k.Curve(cur, point), m, mask if label == "cut" else None, label)
                    )
                    cur = point

            move(complex(home.real, clear), "position")
            move(complex(z, clear), "approach")
            depth = sign * (pilot - floor)
            prev = 0
            for d in levels(depth, op.peck or depth):
                if prev:
                    move(complex(z, clear - sign * prev), "approach")
                move(complex(z, pilot + sign * (tool.nose - d)), "cut")
                move(complex(z, clear), "return")
                prev = d
            move(complex(home.real, clear), "return")
            move(home, "return")
            b.commit(f"{op.id}/{name}-{i + 1}", setting, cmds, name == "rough")
    b.residuals.append((op.id, k.common(b.state.shape, zone)))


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
