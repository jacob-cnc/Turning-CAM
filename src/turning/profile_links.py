"""Refine proven air travel after all optional profile stages have committed."""

from dataclasses import replace

from . import kernel as k
from .domain import Strategy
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


def _trim_cleanup(part, cushion):
    """Move an existing checked diagonal exit forward along an empty axial feed."""
    if len(part) < 4 or part[-1].command.label != "return":
        return part
    diagonal = len(part) - 2
    if part[diagonal].command.label == "withdraw":
        diagonal -= 1
    if diagonal < 2 or part[diagonal].command.label != "diagonal retract":
        return part
    feed = part[diagonal - 1]
    cmd = feed.command
    line = cmd.path
    exit_legs = part[diagonal:]
    home = exit_legs[-1].command.path
    if (
        cmd.label != "cut"
        or line.center is not None
        or line.a.imag != line.b.imag
        or line.b.real >= line.a.real
        or not _air(feed)
        or not k.faces(part[diagonal - 2].removed)
        or any(
            not _air(r)
            or r.command.tool != cmd.tool
            or r.command.allowed is not None
            or r.command.path.center is not None
            for r in exit_legs
        )
        or home.a.imag != home.b.imag
    ):
        return part
    # Keep a short runout after contact. Preserve the checked diagonal, radial
    # clearance and exact return endpoint. Never reverse the final Z rapid.
    shift = line.length - cushion
    if cushion <= k.EPS or shift <= k.EPS or home.a.real + shift >= home.b.real - k.EPS:
        return part
    try:
        legs = [replace(cmd, path=k.Curve(line.a, line.b + shift))]
        legs.extend(
            replace(r.command, path=r.command.path.translate(shift)) for r in exit_legs[:-1]
        )
        legs.append(replace(exit_legs[-1].command, path=k.Curve(home.a + shift, home.b)))
        checked = StockState(feed.before).apply(legs).history
    except (k.GeometryError, RuntimeError):
        return part
    if not all(_air(r) for r in checked):
        return part
    return part[: diagonal - 1] + checked


def _link(records, previous, part):
    """Shorten an axial clearance return, optionally straddling a centerline reset."""
    if previous.stop - previous.first < 2 or len(part) < 2:
        return None
    count = 1
    tail = records[-1].command.path
    if tail.a.real == tail.b.real:
        # ID recesses reset radially at the front before positioning for the
        # next pocket. Require the two radial rapids to be exact reversals.
        if tail.b.imag != 0 or tail.reversed() != part[0].command.path:
            return None
        count = 2
    if previous.stop - previous.first <= count or len(part) <= count:
        return None
    outbound, inbound = records[-count:], part[:count]
    a, b = outbound[0].command, inbound[-1].command
    stock = outbound[0].before
    for leg, labels in ((outbound, ("return",)), (inbound, ("approach", "position"))):
        for rec in leg:
            cmd = rec.command
            if (
                not _air(rec)
                or rec.before is not stock
                or cmd.feed_motion
                or cmd.label not in labels
                or cmd.tool != a.tool
            ):
                return None
    if not (
        a.path.b == b.path.a
        and a.path.a.imag == a.path.b.imag == b.path.b.imag
        and a.path.a.real < a.path.b.real
        and b.path.b.real < b.path.a.real
    ):
        return None
    if a.path.a == b.path.b:
        return count, ()
    if abs(a.path.a - b.path.b) <= k.EPS:
        return None
    try:
        link = replace(b, path=k.Curve(a.path.a, b.path.b), label="link")
        return count, StockState(stock).apply((link,)).history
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
        if key == "cleanup" and op.trim_cleanup and op.strategy == Strategy.Z:
            part = _trim_cleanup(part, builder.clearance.cushion)
        family = key.partition("-")[0]
        if (
            changed
            and family in ("x", "level")
            and changed[-1].key.startswith(f"{op.id}/{family}-")
            and changed[-1].settings == s.settings
        ):
            candidate = _link(records, changed[-1], part)
            if candidate is not None:
                count, link = candidate
                del records[-count:]
                changed[-1] = replace(changed[-1], stop=len(records))
                part = link + part[count:]
        changed.append(replace(s, first=len(records), stop=len(records) + len(part)))
        records.extend(part)
    builder.state = replace(builder.state, history=tuple(records))
    builder.strokes[first:] = changed
