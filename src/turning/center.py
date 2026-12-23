"""Axial tools translate on center. Their tip is the controlled point."""

from dataclasses import dataclass
from math import radians, tan

from . import kernel as k


@dataclass(frozen=True)
class Drill:
    radius: float
    angle: float
    reach: float

    @property
    def tip(self):
        return 0 if self.angle == 180 else self.radius / tan(radians(self.angle / 2))

    def at(self, p):
        if abs(p.imag) > k.EPS:
            raise k.GeometryError("Axial tool must remain centered")
        return self.section(p.real, p.real + self.reach)

    def section(self, front, back):
        if back - front <= self.tip:
            raise k.GeometryError("Insufficient flute length")
        r = self.radius * 1j
        if not self.tip:
            return k.box(front, -self.radius, back, self.radius)
        z = front + self.tip
        return k.polygon(front, z - r, back - r, back + r, z + r)

    def sweep(self, c):
        if max(abs(c.a.imag), abs(c.b.imag)) > k.EPS or c.center is not None:
            raise k.GeometryError("Axial travel only")
        return self.section(min(c.a.real, c.b.real), max(c.a.real, c.b.real) + self.reach)


@dataclass(frozen=True)
class Tap:
    radius: float
    pilot: float
    lead: float
    reach: float

    def at(self, p):
        if abs(p.imag) > k.EPS:
            raise k.GeometryError("Tap must remain centered")
        return self.section(p.real, p.real + self.reach)

    def section(self, front, back):
        r = 1j * self.radius
        p = 1j * self.pilot
        z = front + self.lead
        return k.polygon(front - p, z - r, back - r, back + r, z + r, front + p)

    def sweep(self, c):
        if c.center is not None or max(abs(c.a.imag), abs(c.b.imag)) > k.EPS:
            raise k.GeometryError("Axial tapping only")
        return self.section(min(c.a.real, c.b.real), max(c.a.real, c.b.real) + self.reach)


@dataclass(frozen=True)
class CenterMount:
    insert: Drill | Tap
    control: complex = 0j
    holder: None = None


@dataclass(frozen=True)
class AxialDepth:
    number: int
    radius: float
    tip_z: float
    full_z: float
    first_z: float
    feeds: int
    engaged: int
    cycle: bool

    def description(self, job):
        d = job.units.display
        text = f"T{self.number} · Tip Z{d(self.tip_z):.9g} · Full Ø{d(2 * self.radius):.9g} at Z{d(self.full_z):.9g} {job.units.value}"
        if self.full_z > job.stock.front + k.EPS:
            text += " · Point only in blank"
        elif self.full_z <= job.stock.rear + k.EPS:
            text += " · Full diameter reaches blank rear"
        elif self.tip_z <= job.stock.rear + k.EPS:
            text += " · Only the point reaches blank rear"
        if self.feeds > 1 or self.cycle:
            mode = "G83" if self.cycle else "Explicit"
            text += f" · {mode} first feed to Z{d(self.first_z):.9g} · {self.engaged}/{self.feeds} feeds removed stock"
        if not self.engaged:
            text += " · No stock removed"
        return text

    def point_edge(self):
        return k.Curve(complex(self.tip_z), complex(self.full_z, self.radius))


def axial_depths(result):
    """Programmed end positions and actual removal, independent of target closure."""
    from .domain import Family

    views = {}
    for op, (start, stop) in zip(result.job.operations, result.stroke_ranges, strict=True):
        if op.family not in (Family.SPOT, Family.DRILL, Family.REAM):
            continue
        stages = []
        for step in result.strokes[start:stop]:
            if step.transfer:
                continue
            cuts = [
                r for r in result.stock.history[step.first : step.stop] if r.command.label == "cut"
            ]
            if not cuts:
                continue
            body = cuts[-1].command.tool.insert
            end = cuts[-1].command.path.b.real
            stages.append(
                AxialDepth(
                    step.settings.tool,
                    body.radius,
                    end,
                    end + body.tip,
                    cuts[0].command.path.b.real,
                    len(cuts),
                    sum(bool(k.faces(r.removed)) for r in cuts),
                    bool(step.cycle),
                )
            )
        views[op.id] = tuple(stages)
    return views
