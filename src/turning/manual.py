"""Operator-authored movements and per-occurrence unknown-state boundaries."""

import re

from . import kernel as k
from .controller import program_units
from .geometry import resolve, stock_face
from .stock import Command, Rejected, StockState
from .tooling import mount


def quick(builder, op, profile):
    setting = op.finish or op.rough
    if op.finish and op.rough:
        raise Rejected("Choose one tool and feed for explicit moves")
    m = mount(builder.tools[setting.tool])
    if len(op.moves) < 2:
        raise Rejected("Enter start and at least one move")
    cur = op.moves[0].end.zx
    commands = []
    zone = resolve(profile).select(op.zones)
    for step in op.moves[1:]:
        end = step.end.zx
        if step.rapid and step.center or step.clockwise and not step.center:
            raise Rejected("Review explicit arc")
        path = (
            k.Curve.arc(cur, end, step.center.zx, step.clockwise)
            if step.center
            else k.Curve(cur, end)
        )
        commands.append(
            Command(path.translate(-m.control), m, None if step.rapid else zone, "quick")
        )
        cur = end
    builder.commit(op.id, setting, commands)


def block(builder, op):
    b = op.block
    if b.units != builder.job.units or program_units(b.text) - {builder.job.units}:
        raise Rejected("Inactive block. Rewrite in current job units.")
    plain = re.sub(r"\([^()\n]*\)|;[^\n]*", "", b.text).strip().upper()
    event = plain in ("", "M0", "M00", "M1", "M01")
    status = "operator event"
    if not event:
        builder.state = builder.state.unknown()
        builder.barrier = True
        status = "unknown stock, position and modes"
        if b.restored_stock and b.restored_pose and b.modes_confirmed:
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
            zones=tuple(zone(k) for k in o.zones) if o.zones else None,
        )
        for o in other.operations
    )
    return checked(
        replace(
            job,
            profiles=job.profiles + profiles,
            operations=job.operations + ops,
            tools=tuple(tools.values()),
        )
    )
