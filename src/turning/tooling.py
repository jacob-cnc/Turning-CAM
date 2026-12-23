"""Fixed mounted geometry. The control point is a constant translation of the anchor."""

from cmath import phase, rect
from dataclasses import dataclass
from math import pi, radians, sin

from .domain import Kind, Tool
from .kernel import EPS, Curve, GeometryError, face


def unit(v):
    if abs(v) < EPS:
        raise GeometryError("Zero direction")
    return v / abs(v)


def dot(v, w):
    return (v * w.conjugate()).real


@dataclass(frozen=True)
class SideLimit:
    side: str
    usable: float
    tangent: complex
    direction: complex


@dataclass(frozen=True)
class Edge:
    role: str
    curve: Curve
    limit: SideLimit | None = None


@dataclass(frozen=True)
class Body:
    """Strictly convex CCW core plus circular dilation. A single vertex makes a disk."""

    core: tuple[complex, ...]
    radius: float

    def __post_init__(self):
        if self.radius <= EPS or not self.core or len(self.core) == 2:
            raise GeometryError("Degenerate body")
        if len(self.core) > 1:
            for i, v in enumerate(self.core):
                d = self.core[(i + 1) % len(self.core)] - v
                if any(
                    dot(w - v, 1j * unit(d)) <= EPS
                    for j, w in enumerate(self.core)
                    if j not in (i, (i + 1) % len(self.core))
                ):
                    raise GeometryError("Expected strictly convex CCW core")

    def reflected(self):
        return Body(tuple(-v for v in self.core), self.radius)

    def outline(self):
        pts = self.core
        r = self.radius
        if len(pts) == 1:
            return tuple(
                Curve.rotate(pts[0] + rect(r, i * pi / 2), pts[0], pi / 2) for i in range(4)
            )
        n = tuple(-1j * unit(b - a) for a, b in zip(pts, pts[1:] + pts[:1]))
        out = []
        for i, v in enumerate(pts):
            out.append(Curve.rotate(v + r * n[i - 1], v, phase(n[i] / n[i - 1])))
            out.append(Curve(v + r * n[i], pts[(i + 1) % len(pts)] + r * n[i]))
        return tuple(out)

    def at(self, p):
        return face(e.translate(p) for e in self.outline())

    def support(self, n):
        return max(dot(p, n) for p in self.core) + self.radius * abs(n)


@dataclass(frozen=True)
class Mount:
    insert: Body
    edges: tuple[Edge, ...]
    control: complex
    holder: Body | None = None

    @property
    def components(self):
        return (self.insert,) if self.holder is None else (self.insert, self.holder)


class EdgeLengthError(GeometryError):
    def __init__(self, role, limit):
        super().__init__(f"Productive length outside straight side ({role})")
        self.role = role
        self.limit = limit


def _label(c, amount, role, reverse=False):
    if amount < 0 or amount > c.length + EPS:
        raise EdgeLengthError(role, c.length)
    limit = SideLimit(role, amount, c.b if reverse else c.a, c.tangent(0) * (-1 if reverse else 1))
    if amount == 0:
        return [Edge("body", c, limit)]
    if abs(amount - c.length) < EPS:
        return [Edge(role, c)]
    t = amount / c.length
    if reverse:
        return [Edge("body", c.portion(0, 1 - t), limit), Edge(role, c.portion(1 - t, 1))]
    return [Edge(role, c.portion(0, t)), Edge("body", c.portion(t, 1), limit)]


def q_shift(q: int, r: float):
    if q not in range(10):
        raise GeometryError("Invalid Q")
    z = int(q in (1, 4, 5)) - int(q in (2, 3, 7))
    x = int(q in (3, 4, 8)) - int(q in (1, 2, 6))
    return r * complex(z, x)


ARC_NAMES = ("+Z +X", "−Z +X", "−Z −X", "+Z −X")


def arc_names(mask):
    return ", ".join(name for i, name in enumerate(ARC_NAMES) if mask & (1 << i))


def mount(t: Tool) -> Mount:
    r = t.nose
    if t.kind in (Kind.DRILL, Kind.TAP):
        raise GeometryError("Use drill point and axial tool model")
    holder = None
    if t.kind in (Kind.BORE, Kind.ID_BLADE, Kind.ID_BUTTON):
        d = t.bar_diameter
        z = t.projection
        if min(d, t.length, z) <= 0:
            raise GeometryError("Missing bar dimensions")
        # Effective top of bar one projection below the leading radial edge.
        top = r - z
        fillet = min(0.1, d / 4, t.length / 4)
        x0 = fillet
        x1 = t.length - fillet
        low = top - d + fillet
        high = top - fillet
        holder = Body(
            tuple(complex(x, y) for x, y in [(x0, low), (x1, low), (x1, high), (x0, high)]), fillet
        )
    if t.kind in (Kind.BUTTON, Kind.ID_BUTTON):
        if type(t.cutting_arcs) is not int or not 1 <= t.cutting_arcs <= 15:
            raise GeometryError("Select at least one button cutting arc")
        body = Body((0j,), r)
        return Mount(
            body,
            tuple(
                Edge(f"quadrant{i}" if t.cutting_arcs & (1 << i) else "body", e)
                for i, e in enumerate(body.outline())
            ),
            q_shift(t.q, r),
            holder,
        )
    if t.kind in (Kind.BLADE, Kind.ID_BLADE, Kind.FACE_BLADE):
        a = t.width / 2 - r
        h = t.length - 2 * r
        if min(a, h) <= 0:
            raise GeometryError("Invalid blade")
        ext = t.kind == Kind.BLADE
        axial = t.kind == Kind.FACE_BLADE
        sign = -1j if axial else 1 if ext else -1
        body = Body(tuple(sign * z for z in (-a + 0j, a + 0j, a + h * 1j, -a + h * 1j)), r)
        roles = {0: "corner", 1: "front", 2: "corner"}
        if t.lateral:
            roles.update({3: "side", 7: "side"})
        delta = q_shift(t.q, r)
        if t.q not in ((2, 3, 7) if axial else (1, 2, 6) if ext else (3, 4, 8)):
            raise GeometryError("Blade Q and touch datum disagree")
        return Mount(
            body,
            tuple(Edge(roles.get(i, "body"), e) for i, e in enumerate(body.outline())),
            complex(delta.real, delta.imag * t.width / (2 * r))
            if axial
            else complex(delta.real * t.width / (2 * r), delta.imag),
            holder,
        )

    angle = radians(t.included)
    if not 0 < angle < pi or t.ic <= 2 * r:
        raise GeometryError("Invalid insert")
    length = (t.ic - 2 * r) / sin(angle)
    a = rect(length, radians(t.mount))
    b = a * rect(1, angle)
    internal = t.kind == Kind.BORE
    if internal:
        a, b = b.conjugate(), a.conjugate()
    body = Body((0j, a, a + b, b), r)
    out = []
    for i, e in enumerate(body.outline()):
        if i in (1, 7):
            primary = (i == 7) != internal
            out += _label(
                e,
                t.primary if primary else t.secondary,
                "primary" if primary else "secondary",
                i == 7,
            )
        else:
            out.append(Edge("nose" if i == 0 else "body", e))
    # The stock kernel works at the nose center. Only the programmed
    # datum moves to the left shoulder. Q6 keeps X on the OD tip.
    return Mount(body, tuple(out), q_shift(t.q, r) - t.shoulder_to_tip, holder)
