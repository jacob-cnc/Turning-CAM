"""Offline spindle phase intent. No target phase capability is inferred."""

import itertools
from dataclasses import replace
from math import isclose, radians, sqrt, tan

from . import kernel as k
from .domain import FormType, Kind
from .geometry import resolve
from .stock import Command, Record, Rejected, StockState, Sync
from .tooling import mount


def depths(t, spring=0):
    if not 1 <= t.passes <= 500 or not 1 <= t.starts <= 100 or not 0 <= spring <= 100:
        raise Rejected("Invalid thread pass schedule")
    return (
        tuple(
            t.depth * (i / t.passes if t.equal_depth else sqrt(i / t.passes))
            for i in range(1, t.passes + 1)
        )
        + (t.depth,) * spring
    )


def check(t, internal):
    sign = -1 if internal else 1
    angle = {FormType.ACME: 29, FormType.TRAPEZOID: 30, FormType.CUSTOM: t.angle}.get(t.form, 60)
    if not isclose(t.angle, angle) or not 0 < angle < 180:
        raise Rejected("Confirm thread flank angle")
    if t.form == FormType.NPT and not isclose(abs(t.taper), 1 / 16):
        raise Rejected("NPT requires 1 in 16 diameter taper")
    if (
        min(t.pitch, t.depth, t.entry, t.runout, t.diameter, t.pitch_diameter, t.z_start - t.z_end)
        <= 0
    ):
        raise Rejected("Confirm pitch, depth, span, entry and pullout")
    if not 0 < sign * (t.diameter - t.pitch_diameter) / 2 < t.depth:
        raise Rejected("Pitch diameter outside thread form")
    if (
        t.diameter + min(-t.entry * t.taper, (t.z_start - t.z_end + t.runout) * t.taper)
        <= 2 * t.depth
    ):
        raise Rejected("Thread crosses axis")
    if t.depth * 2 * tan(radians(t.angle / 2)) >= t.pitch:
        raise Rejected("Adjacent flanks overlap")
    depths(t)


def contour(t, internal):
    """An axial inspection section only. Never used as clearance."""
    check(t, internal)
    sign = -1 if internal else 1

    def p(z, d=0):
        return complex(z, (t.diameter + (t.z_start - z) * t.taper) / 2 - sign * d)

    half = tan(radians(t.angle / 2)) * t.depth
    slot = t.pitch / 4 - (t.depth - abs(t.diameter - t.pitch_diameter) / 2) * tan(
        radians(t.angle / 2)
    )
    if slot <= 0 or slot + half >= t.pitch / 2:
        raise Rejected("Pitch diameter leaves no crest or root flat")
    points = [p(t.z_start)]
    for i in range(min(10000, int((t.z_start - t.z_end) / t.pitch))):
        z = t.z_start - t.pitch * (i + 0.5)
        points.extend(
            [p(z + half + slot), p(z + slot, t.depth), p(z - slot, t.depth), p(z - half - slot)]
        )
    points.append(p(t.z_end))
    return tuple(k.Curve(a, b) for a, b in itertools.pairwise(points) if abs(a - b) > k.EPS)


def plan(b, op, p):
    t = op.thread
    contour(t, op.internal)
    settings = op.finish or op.rough
    if op.finish and op.rough:
        raise Rejected("Threading uses one pass schedule and tool")
    tool = b.tools[settings.tool]
    if tool.kind != (Kind.BORE if op.internal else Kind.TURN) or not isclose(
        t.angle, tool.included
    ):
        raise Rejected("Select a mounted threading insert matching the flank angle")
    m = mount(tool)
    sign = -1 if op.internal else 1
    if not isclose(m.insert.support(-1j * sign), tool.nose):
        raise Rejected("Review mounted thread tip")
    zone = resolve(p).select(op.zones)
    lead = t.starts * t.pitch
    settings = replace(settings, feed=lead)
    start = t.z_start + t.entry
    stop = t.z_end - t.runout
    top = max(
        sign * t.diameter / 2,
        sign * (t.diameter + (t.z_start - stop) * t.taper) / 2,
        sign * (t.diameter - t.entry * t.taper) / 2,
    )
    clear = sign * (top + tool.nose + b.clearance.radial)
    if clear <= 0:
        raise Rejected("No radial clearance inside bore")
    home = complex(start, clear)
    for n in range(t.starts):
        phase = 360 * n / t.starts
        for i, d in enumerate(depths(t, op.spring)):

            def position(z, depth=d):
                return complex(
                    z, (t.diameter + t.taper * (t.z_start - z)) / 2 + sign * (tool.nose - depth)
                )

            a = position(start)
            end = position(t.z_end)
            out = complex(stop, clear)
            signed = -1 if t.left else 1
            sync = Sync(lead, (phase - signed * 360 * t.entry / lead) % 360, t.left)
            pull = Sync(lead, (phase + signed * 360 * (t.z_start - t.z_end) / lead) % 360, t.left)
            cmds = [
                Command(k.Curve(home, a), m, None, "infeed"),
                Command(k.Curve(a, end), m, zone, "thread", sync),
                Command(k.Curve(end, out), m, zone, "pullout", pull),
                Command(k.Curve(out, home), m, None, "return"),
            ]
            # Validate one full stroke on scratch stock. Restore nominal crest
            # before the next occurrence, including all spring passes.
            before = b.state
            b.commit(f"{op.id}/start-{n + 1}/pass-{i + 1}", settings, cmds)
            empty = k.subtract(zone, zone)
            b.state = StockState(
                before.shape,
                before.history
                + tuple(Record(cmd, before.shape, before.shape, empty) for cmd in cmds),
            )
