"""Immutable, chronological material transactions. All masks are analytic OCCT faces."""

from cmath import phase
from dataclasses import dataclass, replace
from itertools import pairwise
from math import pi

from . import kernel as k
from .cancellation import checkpoint
from .center import CenterMount
from .engagement import _stations, sweep
from .tooling import Body, Mount, SideLimit, dot


@dataclass(frozen=True)
class Diagnostic:
    reason: str
    witness: k.Shape | None = None
    curve: k.Curve | None = None
    stock: k.Shape | None = None
    mount: Mount | CenterMount | None = None
    movement: str = ""
    stage: str = ""
    tool: int | None = None
    operation: str = ""
    limiting_edge: k.Curve | None = None
    completed: tuple[tuple[str, k.Shape, k.Shape | None], ...] = ()
    # An empty sequence is a known plan with no swaps. None means no sequence was checked.
    change_keys: tuple[tuple[str, int, int, int], ...] | None = None
    contact_point: complex | None = None


@dataclass(frozen=True)
class SideContact:
    limit: SideLimit
    reach: float | None = None
    translation: complex = 0j


def side_contact(diagnostic: Diagnostic) -> SideContact | None:
    """Identify a split straight side, with optional local reach from nose tangency."""
    m, c, edge = diagnostic.mount, diagnostic.curve, diagnostic.limiting_edge
    if not isinstance(m, Mount) or c is None or edge is None:
        return None
    limit = next((e.limit for e in m.edges if e.limit and e.curve.translate(c.a) == edge), None)
    if limit is None:
        return None
    # Translation along a straight feed has zero projection on its normal.
    # Projecting a witness onto that normal thus recovers the position along
    # the insert side even though each contact happened at a different time.
    # A turning feed direction has no such invariant.
    if c.center is not None or diagnostic.witness is None:
        return SideContact(limit)
    normal = 1j * c.tangent(0)
    scale = dot(limit.direction, normal)
    if abs(scale) <= k.EPS:
        return SideContact(limit)
    if scale < 0:
        normal = -normal
    origin = c.a + limit.tangent
    reach = limit.usable
    point = None
    for arc in k.boundary(diagnostic.witness):
        points = [arc.a, arc.b]
        if arc.center is not None:
            extreme = arc.center + normal * abs(arc.a - arc.center)
            if k.fraction(arc, extreme) is not None:
                points.append(extreme)
        for p in points:
            distance = dot(p - origin, normal) / abs(scale)
            if distance > reach:
                reach, point = distance, p
    if point is None or reach > limit.usable + edge.length + k.EPS:
        return SideContact(limit)
    along = dot(point - origin - limit.direction * reach, c.tangent(0))
    if along < -k.EPS or along > c.length + k.EPS:
        return SideContact(limit)
    return SideContact(limit, reach, c.tangent(0) * min(c.length, max(0, along)))


class Rejected(k.GeometryError):
    def __init__(self, reason, witness=None, curve=None):
        super().__init__(reason)
        self.witness = witness
        self.curve = curve
        self.diagnostic = Diagnostic(reason, witness, curve)

    def describe(self, **context):
        self.diagnostic = replace(self.diagnostic, **context)


@dataclass(frozen=True)
class Sync:
    lead: float
    phase: float
    left: bool
    tap_reserve: float = 0

    def distance(self, c):
        return self.lead * c.length / abs((c.b - c.a).real)


@dataclass(frozen=True)
class Command:
    path: k.Curve
    tool: Mount | CenterMount
    allowed: k.Shape | None  # None requires travel through air
    label: str = ""
    sync: Sync | None = None
    dwell: float = 0.0  # seconds stationary at the endpoint

    @property
    def feed_motion(self):
        return (
            self.allowed is not None
            or self.label in ("feed return", "local entry", "chip break", "diagonal retract", "X preload")
            or self.path.center is not None
        )


@dataclass(frozen=True)
class Record:
    command: Command
    before: k.Shape
    after: k.Shape
    removed: k.Shape

    def frame(self, t):
        if not 0 <= t <= 1:
            raise ValueError("Frame outside move")
        if t == 1:
            return self.after
        c = self.command.path
        if t * c.length <= k.EPS or not k.faces(self.removed):
            return self.before
        if isinstance(self.command.tool, CenterMount):
            return k.subtract(self.before, self.command.tool.insert.sweep(c.portion(0, t)))
        return k.subtract(self.before, sweep(self.command.tool.insert, c.portion(0, t)))


def _arc_leading(edge, path):
    """Map the forward half of a translating circular edge into exact faces.

    For a CCW convex insert the outward normal is radial. In edge-relative
    angles it leads between the path radius and its antipode for CCW travel,
    or in the other half for CW. Intersect that moving interval with the
    fixed edge. A moving limit traces a concentric arc, a fixed one traces
    the original path translated by the corresponding edge endpoint.
    """
    if not 0 < edge.sweep <= pi:
        raise k.GeometryError("Expected a convex insert arc")
    angle = phase((path.a - path.center) / (edge.a - edge.center))
    if path.sweep < 0:
        angle -= pi

    def arc(a, b, center, sweep):
        # A stationary antipode at equal radii, or a collapsed section
        # exactly at tangency, can differ by a few arithmetic ulps.
        if max(abs(a - center), abs(b - center)) <= 1e-12 or (
            abs(sweep) <= 1e-14 and abs(a - b) <= 1e-12
        ):
            return []
        return [k.Curve(a, b, center, sweep)]

    def patch(start, stop, base):
        mid = base + path.sweep * (start + stop) / 2
        if mid >= edge.sweep or mid + pi <= 0:
            return []

        def interval(t):
            theta = base + path.sweep * t
            return (max(0, min(theta, edge.sweep)), max(0, min(theta + pi, edge.sweep)))

        a, b = interval(start)
        c, d = interval(stop)
        p, q = path.point(start), path.point(stop)
        lo, hi, end_lo, end_hi = (edge.point(x / edge.sweep) for x in (a, b, c, d))
        center = path.center + edge.center
        span = path.sweep * (stop - start)
        return (
            arc(p + lo, p + hi, p + edge.center, b - a)
            + arc(
                p + hi, q + end_hi, center if mid + pi < edge.sweep else path.center + edge.b, span
            )
            + arc(q + end_hi, q + end_lo, q + edge.center, c - d)
            + arc(q + end_lo, p + lo, center if mid > 0 else path.center + edge.a, -span)
        )

    for n in range(-2, 3):
        base = angle + 2 * pi * n
        cuts = {0.0, 1.0}
        for limit in (-pi, edge.sweep - pi, 0.0, edge.sweep):
            t = (limit - base) / path.sweep
            if (
                0 < t < 1
                and min(t, 1 - t) * max(path.length, abs(edge.a - edge.center) * abs(path.sweep))
                > 1e-12
            ):
                cuts.add(t)
        for start, stop in pairwise(sorted(cuts)):
            boundary = patch(start, stop, base)
            if boundary:
                yield k.face(boundary)


def _leading(edge, path):
    """Reject fresh stock swept by a forward-facing, nonproductive side.

    For a straight feed the leading boundary projects injectively normal to feed.
    For a curved feed an earlier pass through the same point may own it. Split
    chronologically before rejecting. Unresolvable arc patches use a conservative disk.
    """
    if edge.center is not None and path.center is not None:
        try:
            patches = tuple(_arc_leading(edge, path))
        except k.GeometryError:
            yield sweep(Body((edge.center,), abs(edge.a - edge.center)), path)
        else:
            yield from patches
        return
    if edge.center is not None:
        parts = ((edge.portion(a, b), path) for a, b in pairwise(_stations(edge, path.b - path.a)))
    elif path.center is not None:
        parts = ((edge, path.portion(a, b)) for a, b in pairwise(_stations(path, edge.b - edge.a)))
    else:
        parts = ((edge, path),)
    for e, p in parts:
        if dot(-1j * e.tangent(0.5), p.tangent(0.5)) > 1e-12:
            yield k.face(
                [
                    e.translate(p.a),
                    p.translate(e.b),
                    e.translate(p.b).reversed(),
                    p.translate(e.a).reversed(),
                ]
            )


def _ordered(stock, cmd, depth=0):
    try:
        return _cut_segment(stock, cmd, depth)
    except Rejected as error:
        # Keep the innermost failed subsegment after its successful siblings.
        if error.diagnostic.stock is None:
            error.describe(stock=stock, mount=cmd.tool, movement=cmd.label)
        raise


def _cleared_before_bar(m, c, witness):
    """Prove a chord of the insert swept the entire overlap before the bar."""
    # Project onto the dominant axis so all extrema remain cardinal.
    delta = c.b - c.a
    if abs(delta.real) >= abs(delta.imag):
        forward = 1 if delta.real > 0 else -1
    else:
        forward = 1j if delta.imag > 0 else -1j
    across = 1j * forward
    # Inward margin in mm. Never shrink the stock or the actual bar.
    guard = 0.001
    plane = m.holder.support(forward) + 2 * guard
    try:
        points = [p - c.a for e in k.boundary(witness) for p in k.curve_extrema(e)]
        if not points or not all(
            plane + guard <= dot(p, forward) <= dot(delta, forward) + plane - guard for p in points
        ):
            return False
        stations = [dot(p, across) for p in points]
        # For any continuous translation the leading plane must cross a
        # witness point before the holder can reach it. Include the entire
        # transverse excursion, even when an arc reverses direction.
        drift = [dot(p - c.a, across) for p in k.curve_extrema(c)]
        if c.center is not None:
            drift.append(dot(c.point(1) - c.a, across))
        insert = m.insert.at(0j)
        # Convexity puts the full rectangle inside the insert. Each stock
        # point crosses its middle plane strictly ahead of the holder.
        return all(
            k.location(insert, along * forward + offset * across) == "inside"
            for along in (plane - guard, plane + guard)
            for offset in (min(stations) - max(drift) - guard, max(stations) - min(drift) + guard)
        )
    except (k.GeometryError, RuntimeError):
        return False


def _possible_walls(bounds, points, body):
    """Broad phase only. A near touch always gets the full sweep and Boolean."""
    z0, z1, r0, r1 = bounds
    margin = 0.001
    if (
        min(p.real for p in points) - body.support(-1) > z1 + margin
        or max(p.real for p in points) + body.support(1) < z0 - margin
    ):
        return False, False
    low = min(p.imag for p in points) - body.support(-1j) - margin
    high = max(p.imag for p in points) + body.support(1j) + margin
    return low <= r1 and high >= r0, low <= -r0 and high >= -r1


def _contact(stock, envelope, path):
    hit = k.common(stock, envelope)
    if not k.faces(hit):
        point = k.conflict_point(envelope, stock)
        if point is not None:
            error = Rejected("Unresolved stock penetration near tangency", curve=path)
            error.describe(contact_point=point)
            raise error
    return hit


def _require_coverage(hit, allowed, path, reason):
    outside = k.subtract(hit, allowed)
    if k.faces(outside):
        raise Rejected(reason, outside, path)
    point = k.conflict_point(hit, allowed, difference=True)
    if point is not None:
        error = Rejected(reason, curve=path)
        error.describe(contact_point=point)
        raise error


def _cut_segment(stock, cmd, depth):
    c = cmd.path
    m = cmd.tool
    if cmd.sync and cmd.sync.tap_reserve:
        from .tapping import check_leg

        check_leg(stock, cmd)
        return stock
    if not k.faces(stock):
        return stock
    if isinstance(m, CenterMount):
        if cmd.label in ("change out", "change in", "park") and (c.a.imag or c.b.imag):
            # Offset axial tools only during an explicit, axis-aligned air transfer.
            # Bound the complete point and shank by a cylinder, checking both sides.
            if (
                c.center is not None
                or cmd.allowed is not None
                or (c.a.real != c.b.real and c.a.imag != c.b.imag)
            ):
                raise Rejected("Invalid off-center axial transfer", curve=c)
            sw = k.box(
                min(c.a.real, c.b.real),
                min(c.a.imag, c.b.imag) - m.insert.radius,
                max(c.a.real, c.b.real) + m.insert.reach,
                max(c.a.imag, c.b.imag) + m.insert.radius,
            )
            for obstacle in (stock, k.mirrored(stock)):
                hit = _contact(obstacle, sw, c)
                if k.faces(hit):
                    raise Rejected("Off-center axial envelope meets material", hit, c)
            return stock
        sw = m.insert.sweep(c)
        hit = _contact(stock, sw, c)
        if not k.faces(hit):
            return stock
        if cmd.allowed is None or c.b.real >= c.a.real:
            raise Rejected("Axial transfer meets material", hit, c)
        if k.faces(_contact(stock, m.insert.at(c.a), c)):
            raise Rejected("Drill starts embedded", hit, c)
        _require_coverage(hit, cmd.allowed, c, "Drill exceeds selected section")
        return k.subtract(stock, sw)
    bounds = k.outer_bounds(stock)
    points = tuple(k.curve_extrema(c))
    if c.center is not None:
        points += (c.point(1),)
    near, far = _possible_walls(bounds, points, m.insert)
    sw = sweep(m.insert, c) if near or far else None
    hit = _contact(stock, sw, c) if near else None
    cut = near and bool(k.faces(hit))
    if cut:
        if cmd.allowed is None:
            raise Rejected("Travel intersects material", hit, c)
        _require_coverage(hit, cmd.allowed, c, "Outside stage permission")
        initial = _contact(stock, m.insert.at(c.a), c)
        if k.faces(initial):
            raise Rejected("Starts embedded in material", initial, c)

    issue = None
    if m.holder:
        walls = _possible_walls(bounds, points, m.holder)
        bar = sweep(m.holder, c) if any(walls) else None
        for opposite_wall, possible in enumerate(walls):
            if not possible:
                continue
            witness = _contact(k.mirrored(stock) if opposite_wall else stock, bar, c)
            if k.faces(witness):
                if cut and not opposite_wall and _cleared_before_bar(m, c, witness):
                    continue
                issue = Rejected("Bar reaches material", witness, c)
                break
    # Every generator disk whose center stays above the axis covers its
    # opposite-wall projection on the positive side at that same instant.
    # Only the traveled interval matters. Using the whole parent circle
    # makes two equivalent near-axis passes disagree about reflected contact.
    low = min(p.imag for p in points)
    if far and low + min(v.imag for v in m.insert.core) < -k.EPS:
        opposite = _contact(k.mirrored(stock), sw, c)
        if k.faces(opposite):
            issue = Rejected("Unresolved opposite-wall contact", opposite, c)
    if cut and issue is None:
        for e in m.edges:
            if e.role != "body":
                continue
            for ribbon in _leading(e.curve, c):
                witness = _contact(stock, ribbon, c)
                if k.faces(witness):
                    issue = Rejected("Nonproductive edge contacts stock", witness, c)
                    issue.describe(limiting_edge=e.curve.translate(c.a))
                    break
            if issue:
                break
    if issue:
        if (
            not cut
            or depth >= 14
            or c.length <= 0.0001
            or (c.center is None and str(issue).startswith("Nonproductive"))
        ):
            raise issue
        for a, b in ((0, 0.5), (0.5, 1)):
            stock = _ordered(stock, Command(c.portion(a, b), m, cmd.allowed, cmd.label), depth + 1)
        return stock
    return k.subtract(stock, sw) if cut else stock


@dataclass(frozen=True)
class StockState:
    shape: k.Shape | None
    history: tuple[Record, ...] = ()

    def unknown(self):
        return StockState(None, self.history)

    def apply(self, commands):
        if self.shape is None:
            raise Rejected("Unknown stock. Restore a verified setup.")
        s = self.shape
        records = []
        for cmd in commands:
            checkpoint()
            after = _ordered(s, cmd)
            # Only the exact same stock object proves an empty difference here.
            # _ordered still verifies the full sweep and interference first.
            removed = k.empty_section() if after is s else k.subtract(s, after)
            records.append(Record(cmd, s, after, removed))
            s = after
        return StockState(s, self.history + tuple(records))
