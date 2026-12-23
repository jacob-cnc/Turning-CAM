"""Explicit work-coordinate manual change travel. No tool offsets or machine axes."""

from dataclasses import dataclass, replace
from itertools import pairwise

from . import kernel as k
from .domain import Family, Point
from .planner import Stroke
from .stock import Command, Rejected, StockState


@dataclass(frozen=True)
class Site:
    operation: str
    occurrence: int
    previous: int
    incoming: int
    position: Point | None
    custom: bool

    @property
    def key(self):
        return self.operation, self.occurrence, self.previous, self.incoming


def sites(result):
    """Key each actual T transition to its receiving operation and local ordinal."""
    overrides = {c.key: c.position for c in result.job.changes}
    previous = None
    for op, (first, stop) in zip(result.job.operations, result.stroke_ranges, strict=True):
        ordinal = 0
        for i in range(first, stop):
            stroke = result.strokes[i]
            if stroke.transfer:
                continue
            number = stroke.settings.tool
            if previous is not None and previous != number:
                ordinal += 1
                key = op.id, ordinal, previous, number
                yield (
                    i,
                    Site(*key, overrides.get(key, result.job.change_position), key in overrides),
                )
            previous = number


def route(stock, tool, start, end, label):
    """Check the two possible axis orders. No diagonal shortcut."""
    if abs(start - end) <= k.EPS:
        return ()
    elbows = (complex(end.real, start.imag), complex(start.real, end.imag))
    if label == "change in":
        elbows = elbows[::-1]
    failure = None
    for elbow in dict.fromkeys(elbows):
        points = (start, elbow, end)
        commands = [
            Command(k.Curve(a, b), tool, None, label)
            for a, b in pairwise(points)
            if abs(a - b) > k.EPS
        ]
        try:
            return StockState(stock).apply(commands).history
        except Rejected as exc:
            failure = exc
    raise failure


def plan(result):
    """Splice validated empty strokes around accepted cuts, preserving their history."""

    job = result.job
    stations = dict(sites(result))
    sequence = tuple(s.key for s in stations.values())
    keys = set(sequence)
    stale = [c for c in job.changes if c.key not in keys]
    if stale:
        c = stale[0]
        owner = next(
            (f"Toolpath {i}" for i, o in enumerate(job.operations, 1) if o.id == c.operation),
            "Removed toolpath",
        )
        more = f" {len(stale)} unmatched positions." if len(stale) > 1 else ""
        error = Rejected(
            f"{owner} · change {c.occurrence} · T{c.previous} → T{c.incoming} no longer matches the sequence.{more} "
            "Review stale overrides under Stock → Tool changes and park."
        )
        error.describe(operation=c.operation, change_keys=sequence)
        raise error
    history = result.stock.history
    strokes = []
    records = []
    boundaries = [0]
    opaque = {i for i, _, status, _ in result.events if status != "operator event"}
    owners = {
        i: o.id
        for o, (start, end) in zip(job.operations, result.stroke_ranges, strict=True)
        for i in range(start, end)
    }

    bores = {o.id for o in job.operations if o.family == Family.PROFILE and o.internal}

    def trim_home(i, stroke, target, inbound):
        """Let the checked transfer reach the bore clearance instead of the axis."""
        if target is None or owners[i] not in bores or stroke.stop - stroke.first < 2:
            return stroke
        index = stroke.first if inbound else stroke.stop - 1
        cmd = history[index].command
        path = cmd.path if inbound else cmd.path.reversed()
        if (
            cmd.label != ("position" if inbound else "return")
            or cmd.feed_motion
            or path.a.imag != 0
            or path.a.real != path.b.real
            or path.a.real < job.stock.front + job.clearance.axial
            or path.b.imag <= 0
        ):
            return stroke
        if inbound:
            return replace(stroke, first=stroke.first + 1)
        return replace(stroke, stop=stroke.stop - 1)

    def completed(i, label):
        # Inbound and outbound routes belong to the operation using the tool.
        # Park is separate, after every cutting operation. Preserve stock only.
        prior = set()
        for op in job.operations:
            if label != "park" and op.id == owners[i]:
                break
            prior.add(op.id)
        residuals = dict(result.residuals)
        return tuple(
            (key, stock, residuals.get(key)) for key, stock in result.end_stock if key in prior
        )

    def add(i, stroke, target, label):
        if target is None:
            return
        inbound = label == "change in"
        rec = history[stroke.first if inbound else stroke.stop - 1]
        m = rec.command.tool
        dest = target.zx - m.control
        start, end = (dest, rec.command.path.a) if inbound else (rec.command.path.b, dest)
        shape = rec.before if inbound else rec.after
        try:
            legs = route(shape, m, start, end, label)
        except Rejected as exc:
            exc.describe(
                operation=owners[i],
                stage=label,
                tool=stroke.settings.tool,
                completed=completed(i, label),
            )
            raise
        if legs:
            first = len(records)
            records.extend(legs)
            strokes.append(Stroke(label, stroke.settings, first, len(records), transfer=label))

    for i, stroke in enumerate(result.strokes):
        station = stations.get(i)
        entry = station.position if station else None
        if not i and i not in opaque:
            entry = job.change_position
        next_station = stations.get(i + 1)
        final = i + 1 == len(result.strokes)
        exit_point = job.park if final else next_station.position if next_station else None
        if exit_point and i + 1 in opaque:
            if final:
                raise Rejected("Final park requires known motion after a custom block")
            raise Rejected("Cannot bridge a custom block with an automatic manual-change route")
        stroke = trim_home(i, stroke, entry, True)
        stroke = trim_home(i, stroke, exit_point, False)
        add(i, stroke, entry, "change in")
        first = len(records)
        records.extend(history[stroke.first : stroke.stop])
        strokes.append(replace(stroke, first=first, stop=len(records)))
        add(i, stroke, exit_point, "park" if final else "change out")
        boundaries.append(len(strokes))

    return replace(
        result,
        stock=StockState(result.stock.shape, tuple(records)),
        strokes=tuple(strokes),
        events=tuple((boundaries[i], *data) for i, *data in result.events),
        stroke_ranges=tuple((boundaries[a], boundaries[b]) for a, b in result.stroke_ranges),
    )


def renumber_changes(job, changes):
    return tuple(
        replace(
            c,
            previous=changes.get(c.previous, c.previous),
            incoming=changes.get(c.incoming, c.incoming),
        )
        for c in job.changes
    )


def summary(result):
    job = result.job
    u = job.units

    def label(point):
        if point is None:
            return "unspecified · independent entry assumption"
        return f"work XØ{u.display(2 * point.r):.9g} Z{u.display(point.z):.9g} {u.value}"

    if not result.strokes:
        return []
    first = result.stock.history[0].command
    start = first.path.a + first.tool.control
    rows = [
        f"First tool T{result.strokes[0].settings.tool} · confirm at {label(Point(start.real, start.imag))}"
    ]
    names = {op.id: op.name for op in job.operations}
    for i, site in sites(result):
        source = "override" if site.custom else "default"
        rows.append(
            f"Change T{site.previous} → T{site.incoming} · {names[site.operation]} · {source} · {label(site.position)}"
        )
    if job.park:
        rows.append("Final park · " + label(job.park))
    rows.append(
        "Manual change. Verify actual offsets and re-establish the incoming tool position. The physical swap is unmodeled."
    )
    return rows
