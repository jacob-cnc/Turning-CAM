"""Operator-authored movements and per-occurrence unknown-state boundaries."""

import re

from . import kernel as k
from .controller import program_units
from .domain import Family, Kind, Motion, Operation, Point
from .geometry import resolve, stock_face
from .stock import Command, Rejected, StockState
from .tooling import mount


def quick(builder, op, profile):
    setting = op.finish or op.rough
    if op.finish and op.rough:
        raise Rejected("Choose one tool and feed for explicit moves")
    tool = builder.tools[setting.tool]
    if tool.kind == Kind.DRILL:
        from .center import CenterMount, Drill

        if not 0 < tool.tip_angle <= 180 or tool.length <= 0:
            raise Rejected("Define axial reach and point angle")
        m = CenterMount(Drill(tool.width / 2, tool.tip_angle, tool.length))
        for step in op.moves:
            if abs(step.end.r) > k.EPS or step.center:
                raise Rejected("Axial Quick Moves must stay on center")
            if builder.job.stock.front - step.end.z > tool.length + k.EPS:
                raise Rejected("Insufficient axial cutting reach")
    else:
        m = mount(tool)
    if len(op.moves) < 2:
        raise Rejected("Enter start and at least one move")
    start = op.moves[0]
    if start.rapid or start.center or start.clockwise or start.air_only or start.chip_pause:
        raise Rejected("First Quick Move row must be a start point")
    cur = start.end.zx
    commands = []
    zone = resolve(profile).select(op.zones)
    for step in op.moves[1:]:
        end = step.end.zx
        if step.rapid and step.chip_pause:
            raise Rejected("A chip pause must follow a feed")
        if step.rapid and (step.center or step.air_only) or step.clockwise and not step.center:
            raise Rejected("Review explicit arc")
        path = (
            k.Curve.arc(cur, end, step.center.zx, step.clockwise)
            if step.center
            else k.Curve(cur, end)
        )
        commands.append(
            Command(
                path.translate(-m.control),
                m,
                None if step.rapid or step.air_only else zone,
                "feed return" if step.air_only else "quick",
                dwell=150.0 / setting.rpm if step.chip_pause else 0.0,
            )
        )
        cur = end
    builder.commit(op.id, setting, commands)


def detach(job, result, index):
    """Replace one generated operation with fixed, editable controlled-point moves."""
    from dataclasses import replace
    from itertools import groupby

    from .storage import checked

    if result is None or result.job != job or len(result.stroke_ranges) != len(job.operations):
        raise ValueError("Generate the current job before detaching")
    op = job.operations[index]
    if op.family not in (Family.PROFILE, Family.GROOVE, Family.RELIEF, Family.SPOT, Family.DRILL):
        raise ValueError("Keep this toolpath in its original form")
    if any(c.operation == op.id for c in job.changes):
        raise ValueError("Clear this toolpath's tool change overrides before detaching")
    first, stop = result.stroke_ranges[index]
    if first == stop:
        raise ValueError("This toolpath generated no movements")

    def point(p):
        return Point(p.real, p.imag)

    replacements = []
    active = (s for s in result.strokes[first:stop] if not s.transfer)
    for settings, strokes in groupby(active, key=lambda s: s.settings):
        moves = []
        for stroke in strokes:
            for record in result.stock.history[stroke.first : stroke.stop]:
                cmd = record.command
                if cmd.sync:
                    raise ValueError("Cannot detach synchronized motion")
                path = cmd.path.translate(cmd.tool.control)
                if not moves:
                    moves.append(Motion(point(path.a)))
                if abs(moves[-1].end.zx - path.a) > k.EPS:
                    raise ValueError("Cannot detach discontinuous motion")
                moves.append(
                    Motion(
                        point(path.b),
                        not cmd.feed_motion,
                        point(path.center) if path.center is not None else None,
                        path.sweep < 0,
                        cmd.feed_motion and cmd.allowed is None,
                        bool(cmd.dwell),
                    )
                )
        replacements.append(
            Operation(
                f"{op.name} · fixed {len(replacements) + 1}",
                op.profile,
                None,
                settings,
                family=Family.QUICK,
                zones=op.zones,
                moves=tuple(moves),
            )
        )
    return checked(
        replace(
            job,
            operations=job.operations[:index] + tuple(replacements) + job.operations[index + 1 :],
        )
    )


def operator_event(b):
    plain = re.sub(r"\([^()\n]*\)|;[^\n]*", "", b.text).strip().upper()
    # LinuxCNC active comments may invoke embedded interpreter behavior.
    active = re.search(r"[(;]\s*(?:py|pyrun|pyreload)\s*[,)]", b.text, re.IGNORECASE)
    return b.event is not None or (not active and plain in ("", "M0", "M00", "M1", "M01"))


def block(builder, op):
    b = op.block
    if b.event is None and (
        b.units != builder.job.units or program_units(b.text) - {builder.job.units}
    ):
        raise Rejected("Inactive block. Rewrite in current job units.")
    status = "operator event"
    if not operator_event(b):
        incoming = builder.state
        builder.state = incoming.unknown()
        builder.barrier = True
        builder.pose = None
        status = "unknown stock, position and modes"
        if b.keep_incoming:
            if incoming.shape is None:
                raise Rejected("Removal-only block needs known incoming stock")
            builder.state = incoming
            builder.pose = b.restored_pose.zx
            status = (
                "operator declared removal only, incoming stock retained, pose and modes supplied"
            )
        elif b.restored_stock and b.restored_pose and b.modes_confirmed:
            shape = stock_face(b.restored_stock)
            if k.faces(k.subtract(shape, builder.blank)):
                raise Rejected("Restored envelope exceeds original setup")
            builder.state = StockState(shape, builder.state.history)
            builder.pose = b.restored_pose.zx
            status = "operator supplied stock, position and modes"
    builder.events.append((len(builder.strokes), op.id, status, b.text))


def append_job(job, other):
    """Append an independent job in this setup with namespaced source identities."""
    import json
    from dataclasses import replace

    from .controller import signature
    from .domain import uid
    from .storage import checked

    if (job.stock, job.units, job.target) != (other.stock, other.units, other.target):
        raise ValueError("Match setup, units and target before appending")
    tools = {t.number: t for t in job.tools}
    for t in other.tools:
        if t.number in tools and signature(t) != signature(tools[t.number]):
            raise ValueError(f"T{t.number} occupied by a different tool. Renumber before append.")
        tools.setdefault(t.number, t)
    prefix = uid() + "."

    def zone(key):
        name, sides = json.loads(key)
        return json.dumps(
            [prefix + name, [[prefix + n, v] for n, v in sides]], separators=(",", ":")
        )

    profiles = tuple(
        replace(
            p,
            id=prefix + p.id,
            vertices=tuple(replace(v, id=prefix + v.id) for v in p.vertices),
            divisions=tuple(
                replace(d, id=prefix + d.id, start=prefix + d.start, end=prefix + d.end)
                for d in p.divisions
            ),
        )
        for p in other.profiles
    )
    ops = tuple(
        replace(
            o,
            id=prefix + o.id,
            profile=prefix + o.profile,
            finish_edges=tuple(prefix + k for k in o.finish_edges) if o.finish_edges else None,
            rough_zone_order=tuple(map(zone, o.rough_zone_order)),
            zones=tuple(zone(k) for k in o.zones) if o.zones else None,
        )
        for o in other.operations
    )
    return checked(
        replace(
            job,
            profiles=job.profiles + profiles,
            operations=job.operations + ops,
            changes=job.changes
            + tuple(replace(c, operation=prefix + c.operation) for c in other.changes),
            tools=tuple(tools.values()),
        )
    )
