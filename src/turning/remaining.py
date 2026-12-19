"""Read-only measurements of the actual residual at an operation boundary."""

from dataclasses import dataclass

from . import kernel as k
from .domain import Family
from .geometry import resolve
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

    def label(self, index, u):
        text = f"Section {index} · {k.area(self.shape) / u.mm(1) ** 2:.8g} {u.value}²"
        if self.opening:
            text += f" · Opening {self.opening}"
        return text

    def note(self, u):
        if not self.direction:
            return ""
        extra = ""
        if self.opposite > k.EPS:
            extra = f" and {u.display(self.opposite):.8g} {u.value} on the other side"
        return f"Stock extends {u.display(self.reach):.8g} {u.value} beyond the opening ({self.direction}){extra}. Check undercut access."


def sections(job, op, residual):
    """Measure maximum overhang in physical station units, independent of nose size.

    A residual face can extend both under a land and into the aperture. Its
    entire area is reported, never inferred to be hidden or unmachinable.
    """
    shapes = k.faces(residual)
    if not shapes:
        return ()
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
        piece = Section(shape)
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
