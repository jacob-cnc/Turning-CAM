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


# Legacy X preload exceeds the measured .0156 inch diameter backlash.
# The planner works in radial millimetres, even for inch programs.
X_FEED_RADIUS = 0.020 * 25.4 / 2


def _preload(part, internal):
    """Replace the final X positioning rapid before cutting, after bore linking."""
    index = None
    for i, record in enumerate(part):
        cmd = record.command
        if cmd.feed_motion:
            break
        if cmd.path.a.imag != cmd.path.b.imag:
            index = i

    # A link can eliminate the rapid completely. Back away and reload even
    # when already at entry X. Keep any subsequent axial approach intact.
    i = index if index is not None else 0
    record = part[i]
    tool = record.command.tool
    start = record.command.path.a
    target = record.command.path.b if index is not None else start
    radius = target.imag + (-X_FEED_RADIUS if internal else X_FEED_RADIUS)
    if internal:
        radius = max(radius, -tool.control.imag)  # Clamp programmed X at zero.
        if radius >= target.imag:
            return part
    ready = complex(target.real, radius)
    moves = []
    if abs(start - ready) > k.EPS:
        moves.append(Command(k.Curve(start, ready), tool, None, "position"))
    else:
        ready = start
    if abs(ready - target) <= k.EPS:
        return part
    moves.append(Command(k.Curve(ready, target), tool, None, "X preload"))
    checked = StockState(record.before).apply(moves).history
    resume = i + 1 if index is not None else i
    return part[:i] + checked + part[resume:]


def _local_start(part, clearance):
    """Drop a proven empty axial lead-in by feeding in locally at the OD."""
    from .longitudinal import limits
    for i, rec in enumerate(part):
        if _air(rec):
            continue
        cmd = rec.command
        path = cmd.path
        if (not i or cmd.label != "cut" or path.center is not None
                or path.a.imag != path.b.imag or path.a.real <= path.b.real
                or not k.faces(rec.removed)):
            break
        try:
            front = limits(rec.removed, 1)[1]
            z = front + cmd.tool.insert.support(-1) + clearance.approach
            if not path.b.real + k.EPS < z < path.a.real - clearance.approach:
                break
            home = part[0].command.path.a
            above = complex(z, home.imag)
            start = complex(z, path.a.imag)
            # Check both the omitted feed and the new descent as air.
            stock = StockState(rec.before)
            stock.apply([Command(k.Curve(path.a, start), cmd.tool, None)])
            legs = [Command(k.Curve(home, above), cmd.tool, None, "position"),
                    Command(k.Curve(above, start), cmd.tool, None, "local entry")]
            checked = stock.apply(legs).history
            cut = replace(cmd, path=k.Curve(start, path.b))
            actual = stock.apply([cut]).history[0]
            if k.faces(k.subtract(actual.after, rec.after)) or k.faces(k.subtract(rec.after, actual.after)):
                break
            return checked + (replace(rec, command=cut),) + part[i+1:]
        except (k.GeometryError, RuntimeError):
            break
    return part


def _radial_air(part, radius, cushion):
    """Keep full OD clearance for links, feed only near the stock."""
    if cushion <= k.EPS:
        return part
    out = []
    for rec in part:
        cmd = rec.command
        a, b = cmd.path.a, cmd.path.b
        if (cmd.label not in ("entry", "local entry", "withdraw") or
                not cmd.feed_motion or cmd.path.center or a.real != b.real):
            out.append(rec)
            continue
        split = complex(a.real, radius + cmd.tool.insert.support(-1j) + cushion)
        if not min(a.imag,b.imag)+k.EPS < split.imag < max(a.imag,b.imag)-k.EPS:
            out.append(rec)
            continue
        try:
            if a.imag > b.imag:
                air = Command(k.Curve(a, split), cmd.tool, None, "approach")
                out.extend(StockState(rec.before).apply([air]).history)
                out.append(replace(rec, command=replace(cmd, path=k.Curve(split, b))))
            else:
                air = Command(k.Curve(split, b), cmd.tool, None, "withdraw")
                checked = StockState(rec.after).apply([air]).history
                out.append(replace(rec, command=replace(cmd, path=k.Curve(a, split))))
                out.extend(checked)
        except (k.GeometryError, RuntimeError):
            out.append(rec)
    return tuple(out)


def _family(key, op):
    local = key.removeprefix(op.id + "/")
    if local.startswith("zone-"):
        local = local.partition("/")[2]
    return local.partition("-")[0]


def _local_link(records, prior, part, cushion):
    """Shorten an OD return using the full mount and stock after withdrawal."""
    from .engagement import forbidden
    from .planner import crossings
    if cushion <= k.EPS or len(part) < 2:
        return
    bridge = part[0].command
    if bridge.label not in ("link", "return") or bridge.feed_motion or not _air(part[0]):
        return
    tool = bridge.tool
    a, b = bridge.path.a, bridge.path.b
    if a.imag != b.imag:
        return
    start = len(records)
    while start > prior.first + 1:
        cmd = records[start-1].command
        c = cmd.path
        if (cmd.label != "withdraw" or cmd.tool != tool or c.center is not None
                or c.a.real != a.real or c.b.imag <= c.a.imag):
            break
        start -= 1
    if start == len(records):
        return
    stop = 1
    while stop < len(part)-1:
        cmd = part[stop].command
        c = cmd.path
        if (cmd.label not in ("approach", "entry", "local entry", "position") or cmd.tool != tool
                or c.center is not None or c.a.real != b.real or c.b.imag >= c.a.imag):
            break
        stop += 1
    if stop == 1:
        return
    exit_rec, entry_rec = records[start], part[stop-1]
    end = exit_rec.command.path.a
    begin = entry_rec.command.path.b
    stock = part[0].before
    try:
        # The configuration obstacle already accounts for the insert radius,
        # orientation and holder. Check extrema and both clipping stations.
        obstacle = tuple(k.boundary(forbidden(stock, tool)))
        def required(z0, minimum):
            lo, hi = sorted((z0, b.real))
            ceiling = max(minimum, begin.imag)
            for edge in obstacle:
                for point in k.curve_extrema(edge):
                    if lo-k.EPS <= point.real <= hi+k.EPS:
                        ceiling = max(ceiling, point.imag + cushion)
                rotated = edge.quarter_turn()
                for z in (lo, hi):
                    for x in crossings(rotated, z):
                        ceiling = max(ceiling, -x + cushion)
            return ceiling

        ceiling = required(a.real, end.imag)
        if ceiling >= a.imag-k.EPS:
            return
        left, right = complex(a.real, ceiling), complex(b.real, ceiling)
        # Prove both omitted radial portions are empty. Preserve cutting
        # grants only on the original feed legs, never on the rapid.
        state = StockState(stock)
        state.apply([Command(k.Curve(left, a), tool, None), bridge, Command(k.Curve(b, right), tool, None)])
        link = state.apply([replace(bridge, path=k.Curve(left, right))]).history
        def shorten(rec, src, dst, before, after):
            if abs(src-dst) <= k.EPS:
                if before is not after:
                    raise k.GeometryError("Cannot omit a productive leg")
                return ()
            move = replace(rec.command, path=k.Curve(src, dst))
            result = StockState(before).apply([move])
            if result.shape is not after and (k.faces(k.subtract(result.shape, after))
                                              or k.faces(k.subtract(after, result.shape))):
                raise k.GeometryError("Changed stock at link")
            return (replace(result.history[0], after=after),)
        outbound = shorten(exit_rec, end, left, exit_rec.before, stock)
        inbound = shorten(entry_rec, right, begin, stock, entry_rec.after)
        straight = start, outbound, link + inbound + part[stop:]
        if b.real - a.real <= cushion + k.EPS or not exit_rec.command.feed_motion:
            return straight
        # Retain the productive portion of the radial withdrawal. The actual
        # stock comparison below, not this estimate, determines acceptance.
        try:
            from .longitudinal import limits
            lift = end.imag
            if k.faces(exit_rec.removed):
                lift = max(lift, limits(exit_rec.removed, 1)[2] + 10*k.EPS)
            corner = complex(a.real, lift)
            off = corner + complex(cushion, cushion)
            radius = required(off.real, off.imag)
            if radius > ceiling + k.EPS:
                return straight
            near = complex(off.real, radius)
            far = complex(b.real, radius)
            # A diagonal must leave the stock entirely in air. Validate the
            # shortened cutting legs and each new transfer with the full mount.
            departure = shorten(exit_rec, end, corner, exit_rec.before, stock)
            legs = [Command(k.Curve(corner, off), tool, None, "diagonal retract")]
            if abs(near-off) > k.EPS:
                legs.append(Command(k.Curve(off, near), tool, None, "withdraw"))
            else:
                near = off
            departure += state.apply(legs).history
            transfer = state.apply([replace(bridge, path=k.Curve(near, far))]).history
            arrival = shorten(entry_rec, far, begin, stock, entry_rec.after)
            def distance(moves):
                return sum(v.command.path.length for v in moves)
            if distance(departure + transfer + arrival) + k.EPS < distance(outbound + link + inbound):
                return start, departure, transfer + arrival + part[stop:]
        except (k.GeometryError, RuntimeError):
            pass
        return straight
    except (k.GeometryError, RuntimeError):
        return


def _od_return(part):
    """Put an axial OD pass on the same return plane as adjacent zone strokes."""
    if len(part) < 4:
        return part
    cut, lift, back, reset = part[-4:]
    a = lift.command.path.a
    b = reset.command.path.b
    if (cut.command.label != "cut" or lift.command.label != "cut"
            or lift.command.path.b.real != a.real or back.command.label != "withdraw"
            or reset.command.label != "return" or b.imag <= a.imag + k.EPS):
        return part
    corner = complex(a.real, b.imag)
    try:
        tail = StockState(lift.before).apply([
            replace(lift.command, path=k.Curve(a, corner), label="withdraw"),
            replace(reset.command, path=k.Curve(corner, b)),
        ])
        if k.faces(k.subtract(tail.shape, reset.after)) or k.faces(k.subtract(reset.after, tail.shape)):
            return part
        return part[:-3] + (
            replace(tail.history[0], after=reset.after),
            replace(tail.history[1], before=reset.after, after=reset.after),
        )
    except (k.GeometryError, RuntimeError):
        return part


def refine(builder, op, first):
    strokes = builder.strokes[first:]
    if not strokes:
        return
    history = builder.state.history
    records = list(history[: strokes[0].first])
    changed = []
    local = not op.internal and op.strategy == Strategy.Z
    axial = ("rough", "level", "z")
    for s in strokes:
        part = history[s.first : s.stop]
        key = s.key.removeprefix(op.id + "/")
        if local and key.startswith("z-"):
            part = _od_return(part)
        if not key.startswith("face-") and "/span-" not in key:
            part = _relieve(part, -1 if op.internal else 1, builder.clearance.cushion)
        if key == "cleanup" and op.trim_cleanup and op.strategy == Strategy.Z:
            part = _trim_cleanup(part, builder.clearance.cushion)
        if key.partition("/")[0] == "cleanup" or key.startswith(("finish-", "face-finish")):
            part = _preload(part, op.internal)
        family = _family(s.key, op)
        if local and family in axial:
            part = _local_start(part, builder.clearance)
            part = _radial_air(part, builder.job.stock.diameter/2, builder.clearance.cushion)
        if (
            changed
            and (family in ("x", "level") or (local and family in axial))
            and (_family(changed[-1].key, op) == family or
                 (local and family in axial and _family(changed[-1].key, op) in axial))
            and changed[-1].settings == s.settings
        ):
            candidate = _link(records, changed[-1], part)
            if candidate is not None:
                count, link = candidate
                del records[-count:]
                changed[-1] = replace(changed[-1], stop=len(records))
                part = link + part[count:]
        if changed and local and family in axial:
            short = _local_link(records, changed[-1], part, builder.clearance.cushion)
            if short:
                start, outbound, part = short
                records[start:] = outbound
                changed[-1] = replace(changed[-1], stop=len(records))
        if (changed and local and key == "cleanup" and part
                and changed[-1].settings == s.settings
                and _family(changed[-1].key, op) in axial
                and records[-1].command.label == "return" and part[0].command.label == "position"):
            # Keep the final axial return in the last roughing stroke. Only
            # shorten its radius and the matching air approach to cleanup.
            short = _local_link(records[:-1], changed[-1], (records[-1],) + part,
                                builder.clearance.cushion)
            if short:
                start, outbound, joined = short
                records[start:] = outbound + joined[:1]
                part = joined[1:]
                changed[-1] = replace(changed[-1], stop=len(records))
        changed.append(replace(s, first=len(records), stop=len(records) + len(part)))
        records.extend(part)
    builder.state = replace(builder.state, history=tuple(records))
    builder.strokes[first:] = changed
    if op.rough and op.strategy == Strategy.Z:
        _corner_exits(builder, op, first)


def _corner_exits(builder, op, first):
    """Try axial feed exits within the original withdrawal permission.

    Replay through cleanup, or require identical stock at the end of
    roughing when no cleanup stroke exists. Never rely on finishing.
    """
    side = -1 if op.internal else 1
    families = ("level", "z", "rough")
    gap = builder.clearance.cushion
    strokes = builder.strokes[first:]
    # A restricted cleanup can consist of several cleanup/span-N strokes.
    stop = max((i for i, s in enumerate(strokes)
                if _family(s.key, op) in families
                or s.key.removeprefix(op.id + "/").partition("/")[0] == "cleanup"), default=-1)
    if stop < 0 or gap <= k.EPS:
        return
    history = builder.state.history
    commands = [v.command for v in history]
    edits = {}
    for s in strokes[:stop+1]:
        if _family(s.key, op) not in families:
            continue
        for i in range(s.first + 1, s.stop):
            cmd = commands[i]
            prev = commands[i-1]
            if (cmd.label not in ("withdraw", "cut") or cmd.allowed is None or cmd.dwell
                    or cmd.path.center or cmd.path.a.real != cmd.path.b.real
                    or side * (cmd.path.b.imag - cmd.path.a.imag) <= k.EPS or prev.label != "cut"
                    or prev.path.center or prev.path.a.imag != prev.path.b.imag
                    or prev.path.a.real <= prev.path.b.real):
                continue
            a = cmd.path.a
            j = i + 1
            while (j < s.stop and commands[j].label in ("withdraw", "diagonal retract")
                   and (commands[j].label == "diagonal retract"
                        or commands[j].path.a.real == commands[j].path.b.real)):
                j += 1
            if j >= strokes[stop].stop:
                continue
            link = commands[j]
            # A shoulder exit can now precede a transfer to the next zone.
            # Keep its original radial clearance for the entire rearward link.
            rearward = (link.label == "link" and j == s.stop
                        and link.path.b.real < a.real + gap - k.EPS)
            if (link.label not in ("link", "return", "withdraw") or link.feed_motion or link.tool != cmd.tool
                    or link.path.a.imag != link.path.b.imag
                    or (not rearward and link.path.b.real <= a.real + gap)
                    or side * (link.path.a.imag - a.imag) < gap - k.EPS):
                continue
            off = a + complex(gap, side * gap)
            near = complex(off.real, link.path.a.imag)
            far = link.path.b
            entry = commands[j+1] if j+1 < strokes[stop].stop else None
            # Verify an air corridor one cushion below the proposed rapid,
            # including any extension beyond the start of the previous cut.
            if (entry is not None and not op.internal and not rearward
                    and far.imag > off.imag + k.EPS
                    and entry.label in ("entry", "local entry", "position", "approach")
                    and entry.path.a == far and entry.path.b.real == far.real
                    and entry.path.b.imag < off.imag - k.EPS and entry.tool == cmd.tool):
                try:
                    corridor = k.Curve(off - gap*1j, complex(far.real, a.imag))
                    StockState(history[i].before).apply([Command(corridor, cmd.tool, None)])
                except (k.GeometryError, RuntimeError):
                    pass
                else:
                    near = off
                    far = complex(far.real, off.imag)
                    edits[j+1] = [replace(entry, path=k.Curve(far, entry.path.b))]
            moves = [Command(k.Curve(a, off), cmd.tool, cmd.allowed, "diagonal retract")]
            if abs(off-near) > k.EPS:
                moves.append(Command(k.Curve(off, near), cmd.tool, None, "withdraw"))
            else:
                near = off
            edits[i] = moves
            for n in range(i+1, j):
                edits[n] = []
            edits[j] = [replace(link, path=k.Curve(near, far))]
            break
    if not edits:
        return
    start = strokes[0].first
    end = strokes[stop].stop
    state = StockState(history[start].before)
    changed = []
    try:
        for s in strokes[:stop+1]:
            moves = [m for i in range(s.first, s.stop) for m in edits.get(i, [commands[i]])]
            begin = start + len(state.history)
            state = state.apply(moves)
            changed.append(replace(s, first=begin, stop=start + len(state.history)))
        target = history[end-1].after
        if k.faces(k.subtract(state.shape, target)) or k.faces(k.subtract(target, state.shape)):
            return
    except (k.GeometryError, RuntimeError):
        return
    delta = len(state.history) - (end-start)
    builder.strokes[first:] = changed + [
        replace(s, first=s.first+delta, stop=s.stop+delta) for s in strokes[stop+1:]
    ]
    builder.state = replace(builder.state, history=history[:start] + state.history + history[end:])
