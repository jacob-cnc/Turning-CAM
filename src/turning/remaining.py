"""Read-only measurements of the actual residual at an operation boundary."""

from dataclasses import dataclass

from . import kernel as k
from .domain import Family, Role
from .geometry import incoming, resolve
from .longitudinal import extrema


def bounds(shape):
    points = tuple(extrema(shape))
    z = [p.real for p in points]
    r = [p.imag for p in points]
    return min(z), max(z), min(r), max(r)


def extent_text(shape, units):
    if not k.faces(shape):
        return ""
    z0, z1, r0, r1 = bounds(shape)
    d = units.display
    return f"Section bounds · XØ {d(2 * r0):.8g} to {d(2 * r1):.8g}   Z {d(z0):.8g} to {d(z1):.8g} {units.value}"


@dataclass(frozen=True)
class Section:
    shape: k.Shape
    reach: float = 0.0
    direction: str = ""
    opening: int = 0
    opposite: float = 0.0
    contacts: tuple[tuple[str, float], ...] | None = ()

    def label(self, index, u):
        text = f"Section {index} · {k.area(self.shape) / u.mm(1) ** 2:.8g} {u.value}²"
        if self.opening:
            text += f" · Opening {self.opening}"
        return text

    def note(self, u, *, compact=False):
        if self.contacts is None:
            return "Finish contact measurement unavailable."
        if self.contacts:
            contacts = self.contacts[:4] if compact else self.contacts
            details = [f"{name} ({u.display(length):.6g} {u.value})" for name, length in contacts]
            if len(contacts) < len(self.contacts):
                details.append(f"+{len(self.contacts) - len(contacts)} more in Setup")
            return "Stock contact length along selected finish edges · " + ", ".join(details)
        if not self.direction:
            return ""
        extra = ""
        if self.opposite > k.EPS:
            extra = f" and {u.display(self.opposite):.8g} {u.value} on the other side"
        return f"Stock extends {u.display(self.reach):.8g} {u.value} beyond the opening ({self.direction}){extra}. Check undercut access."


def finish_curves(profile, op):
    owners = resolve(profile).contour_owners() if op.zones else {}
    for i, v in enumerate(profile.vertices):
        if v.role != Role.CONTOUR or (op.zones and owners[v.id] not in op.zones):
            continue
        if op.finish_edges and v.id not in op.finish_edges:
            continue
        previous = profile.vertices[i - 1]
        if v.corner:
            name = previous.id + (" radius" if v.center else " chamfer")
        else:
            start = profile.vertices[i - 2] if previous.corner else previous
            name = f"{start.id}→{v.id}"
        yield name, incoming(profile, i)


def contacts(curves, shape):
    """Lengths along requested edges, never radial depths or inferred causes."""
    try:
        if curves is None:
            return None
        return tuple(
            (name, length)
            for name, curve in curves
            if (length := sum(c.length for c in k.boundary_spans(curve, shape))) > k.EPS
        )
    except (ValueError, RuntimeError):
        return None


def sections(job, op, residual):
    """Measure maximum overhang in physical station units, independent of nose size.

    A residual face can extend both under a land and into the aperture. Its
    entire area is reported, never inferred to be hidden or unmachinable.
    """
    shapes = k.faces(residual)
    if not shapes:
        return ()
    curves = ()
    if op.family == Family.PROFILE and op.finish:
        profile = next(p for p in job.profiles if p.id == op.profile)
        try:
            curves = tuple(finish_curves(profile, op))
        except (ValueError, RuntimeError):
            curves = None
    windows = []
    if op.family in (Family.GROOVE, Family.RELIEF):
        from .cycles import groove_windows
        from .groove_profile import Frame, rim_chain

        frame = Frame(op.face, op.internal)
        profile = next(p for p in job.profiles if p.id == op.profile)
        target = resolve(profile).select(op.zones)
        for window in groove_windows(target, op.face):
            points = [frame.point(p) for p in extrema(window)]
            rim = max(p.imag for p in points)
            path = rim_chain(frame, window, rim)
            windows.append(
                (
                    min(p.real for p in points),
                    max(p.real for p in points),
                    path[0].a.real,
                    path[-1].b.real,
                )
            )

    parts = []
    for shape in shapes:
        z0, z1, r0, r1 = bounds(shape)
        lo, hi = (r0, r1) if op.face else (z0, z1)
        piece = Section(shape, contacts=contacts(curves, shape))
        for index, (a, b, left, right) in enumerate(windows, 1):
            if lo < a - k.EPS or hi > b + k.EPS:
                continue
            low, high = left - lo, hi - right
            direction = ""
            reach = max(low, high, 0.0)
            if reach > k.EPS:
                if op.face:
                    direction = "radially inward" if low >= high else "radially outward"
                else:
                    direction = "toward −Z" if low >= high else "toward +Z"
            piece = Section(shape, reach, direction, index, max(0.0, min(low, high)))
            break
        parts.append(((-hi, -lo, -z1, -r1, -k.area(shape)), piece))
    return tuple(s for _, s in sorted(parts, key=lambda row: row[0]))


@dataclass(frozen=True)
class QuickView:
    """Removal for one group of fixed moves, with editor row 1 reserved for Start."""

    feeds: int
    cuts: tuple[tuple[int, k.Shape], ...]
    zone: k.Shape | None

    def message(self, u, setup):
        if not self.cuts:
            return "No stock removed by these Quick Moves."
        area = sum(k.area(shape) for _, shape in self.cuts) / u.mm(1) ** 2
        rows = []
        start = end = self.cuts[0][0]
        for row, _ in self.cuts[1:]:
            if row != end + 1:
                rows.append(str(start) if start == end else f"{start}–{end}")
                start = row
            end = row
        rows.append(str(start) if start == end else f"{start}–{end}")
        if not setup and len(rows) > 8:
            rows = [*rows[:8], "… (all rows in Setup)"]
        return (
            f"Modeled removal {area:.8g} {u.value}² · {len(self.cuts)} of {self.feeds} feed moves cut stock.\n"
            f"Quick Moves cutting rows · {', '.join(rows)}"
        )


def quick_view(result, op, start, stop):
    records = (
        result.stock.history[i]
        for stroke in result.strokes[start:stop]
        if not stroke.transfer
        for i in range(stroke.first, stroke.stop)
    )
    cuts = []
    zone = None
    feeds = 0
    for row, (move, record) in enumerate(zip(op.moves[1:], records, strict=True), 2):
        if not move.rapid:
            feeds += 1
        if record.command.allowed is not None:
            zone = record.command.allowed
        if k.faces(record.removed):
            cuts.append((row, record.removed))
    return QuickView(feeds, tuple(cuts), zone)


@dataclass(frozen=True)
class ChangeView:
    spans: tuple[tuple[str, tuple[k.Curve, ...]], ...] = ()
    counts: tuple[int, int] | tuple[()] = ()
    unavailable: bool = False
    quick: QuickView | None = None

    def message(self, u, *, setup=False):
        notes = []
        if self.quick:
            notes.append(self.quick.message(u, setup))
            if not setup:
                legend = []
                if self.quick.cuts:
                    legend.append("Green · Removed by this group")
                if self.quick.zone is not None:
                    legend.append("Dashed · Permitted cutting area")
                if legend:
                    notes.append("     ".join(legend))
        if self.counts:
            a, b = self.counts
            notes.append(f"Stock sections changed from {a} to {b}. Check the remaining wall.")
        for name, edges in self.spans:
            length = u.display(sum(c.length for c in edges))
            detail = f"{length:.7g} {u.value} of earlier contour removed from {name}."
            if setup:
                points = [p for edge in edges for p in k.curve_extrema(edge)]
                x = [u.display(2 * p.imag) for p in points]
                z = [u.display(p.real) for p in points]

                def span(values):
                    lo, hi = (f"{v:.8g}" for v in (min(values), max(values)))
                    return lo if lo == hi else f"{lo} to {hi}"

                notes.append(f"{detail} Bounds · XØ {span(x)}   Z {span(z)} {u.value}")
            else:
                notes.append("Pink · " + detail)
        if self.unavailable:
            notes.append("Contour comparison unavailable for this toolpath.")
        return "\n".join(notes)


def changes(result):
    """Inspection only. Never infer support across an opaque stock declaration."""

    job = result.job
    profiles = {p.id: p for p in job.profiles}
    barriers = {key for _, key, status, _ in result.events if status != "operator event"}
    views = {}
    tracked = []
    for n, (op, (start, stop)) in enumerate(
        zip(job.operations, result.stroke_ranges, strict=True), 1
    ):
        if op.id in barriers:
            tracked.clear()
        if start == stop or op.family in (Family.BLOCK, Family.THREAD, Family.TAP, Family.PART):
            continue
        before = result.stock.history[result.strokes[start].first].before
        after = result.stock.history[result.strokes[stop - 1].stop - 1].after
        counts = len(k.faces(before)), len(k.faces(after))
        counts = counts if counts[0] != counts[1] else ()
        quick = quick_view(result, op, start, stop) if op.family == Family.QUICK else None
        lost = []
        try:
            for name, spans in tracked:
                edges = tuple(edge for c in spans for edge in k.removed_spans(c, after))
                # Earlier losses stay absent. Report each span only on its first loss.
                if edges:
                    fresh = tuple(part for edge in edges for part in k.boundary_spans(edge, before))
                    if fresh:
                        lost.append((name, fresh))
            if op.finish and op.family in (Family.PROFILE, Family.GROOVE, Family.RELIEF):
                p = profiles[op.profile]
                spans = tuple(
                    c for _, curve in finish_curves(p, op) for c in k.boundary_spans(curve, after)
                )
                if spans:
                    tracked.append((f"{n} {op.name}", spans))
        except (ValueError, RuntimeError):
            views[op.id] = ChangeView(tuple(lost), counts, True, quick)
            continue
        if lost or counts or quick:
            views[op.id] = ChangeView(tuple(lost), counts, quick=quick)
    return views
