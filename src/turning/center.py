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
class CenterMount:
    insert: Drill
    control: complex = 0j
    holder: None = None
