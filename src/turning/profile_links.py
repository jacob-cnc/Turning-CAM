"""Refine proven air travel after all optional profile stages have committed."""

from dataclasses import replace

from . import kernel as k
from .stock import Command, StockState


def _air(record):
    return record.before is record.after and not record.command.dwell and not record.command.sync


def _relieve(part, side, clearance):
    """Replace a radial air exit followed by a front return. Never trim a cutting stroke."""
    for i in range(len(part) - 1, 0, -1):
        rec = part[i]
        cmd = rec.command
        if not _air(rec) or cmd.path.center is not None:
            break
        if cmd.label not in ("withdraw", "return") or cmd.feed_motion:
            continue
        if cmd.path.b.real <= cmd.path.a.real or cmd.path.b.imag != cmd.path.a.imag:
            continue
        # Retain the clearance station. Include consecutive radial air legs
        # (such as the feed out of a bore and rapid to pilot clearance).
        start = i
        while start:
            h = part[start - 1]
            p = h.command.path
            if (
                not _air(h)
                or h.command.label not in ("cut", "withdraw", "return")
                or p.center is not None
                or p.a.real != p.b.real
                or side * (p.b.imag - p.a.imag) <= k.EPS
            ):
                break
            start -= 1
        if start == i or not start:
            continue
        # The tool must be leaving a feed, never moving between approach points.
        prior = part[start - 1].command
        if not prior.feed_motion:
            continue
        # A productive radial pass already running out to the pilot or OD
        # tangency can continue straight into clearance. Do not add air feed.
        incoming = prior.path
        if (
            incoming.center is None
            and incoming.a.real == incoming.b.real
            and side * (incoming.b.imag - incoming.a.imag) > 0
        ):
            continue
        a = part[start].command.path.a
        b = cmd.path.a
        travel = min(abs(a.imag - b.imag), clearance, cmd.path.length / 2)
        if travel <= k.EPS:
            continue
        off = a + complex(travel, side * travel)
        safe = b + travel
        if abs(off - safe) <= k.EPS:
            off = safe
        legs = [Command(k.Curve(a, off), cmd.tool, None, "diagonal retract")]
        if off != safe:
            legs.append(Command(k.Curve(off, safe), cmd.tool, None, "withdraw"))
        legs.append(replace(cmd, path=k.Curve(safe, cmd.path.b)))
        try:
            checked = StockState(rec.before).apply(legs).history
        except (k.GeometryError, RuntimeError):
            continue
        return part[:start] + checked + part[i + 1 :]
    return part


def _link(previous, incoming):
    """Two adjacent axial rapids may share a clearance radius inside the pilot."""
    a, b = previous.command, incoming.command
    if not (
        _air(previous)
        and _air(incoming)
        and not a.feed_motion
        and not b.feed_motion
        and a.label == "return"
        and b.label in ("approach", "position")
        and a.tool == b.tool
        and previous.after is incoming.before
        and a.path.b == b.path.a
        and a.path.a.imag == a.path.b.imag == b.path.b.imag
        and a.path.a.real < a.path.b.real
        and b.path.b.real < a.path.a.real - k.EPS
    ):
        return None
    try:
        link = replace(b, path=k.Curve(a.path.a, b.path.b), label="link")
        return StockState(previous.before).apply((link,)).history[0]
    except (k.GeometryError, RuntimeError):
        return None


def refine(builder, op, first):
    strokes = builder.strokes[first:]
    if not strokes:
        return
    history = builder.state.history
    records = list(history[: strokes[0].first])
    changed = []
    for s in strokes:
        part = history[s.first : s.stop]
        key = s.key.removeprefix(op.id + "/")
        if not key.startswith("face-") and "/span-" not in key:
            part = _relieve(part, -1 if op.internal else 1, builder.clearance.cushion)
        if (
            changed
            and key.startswith("x-")
            and changed[-1].key.startswith(op.id + "/x-")
            and changed[-1].stop - changed[-1].first > 1
            and len(part) > 1
        ):
            link = _link(records[-1], part[0])
            if link is not None:
                records.pop()
                changed[-1] = replace(changed[-1], stop=len(records))
                part = (link, *part[1:])
        changed.append(replace(s, first=len(records), stop=len(records) + len(part)))
        records.extend(part)
    builder.state = replace(builder.state, history=tuple(records))
    builder.strokes[first:] = changed
