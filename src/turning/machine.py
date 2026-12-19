"""Portable work-coordinate defaults. No offsets or capability grants."""

import json
from dataclasses import dataclass, replace
from math import isfinite

from .domain import Point
from .storage import _convert, _unique


@dataclass(frozen=True)
class WorkPosition:
    x_diameter: float
    z: float

    def __post_init__(self):
        if self.x_diameter < 0 or not isfinite(self.x_diameter) or not isfinite(self.z):
            raise ValueError("Use finite work coordinates and nonnegative X diameter")

    def point(self):
        return Point(self.z, self.x_diameter / 2)


def position(p):
    return WorkPosition(p.r * 2, p.z) if p else None


@dataclass(frozen=True)
class Machine:
    name: str
    change: WorkPosition | None
    park: WorkPosition | None
    units: str = "mm"
    schema: str = "turning-machine-1"

    def __post_init__(self):
        if self.units != "mm" or self.schema != "turning-machine-1":
            raise ValueError("Expected machine defaults v1 in mm")
        if (
            not self.name.strip()
            or self.name != self.name.strip()
            or len(self.name) > 64
            or not self.name.isprintable()
            or self.name.casefold() == "offline"
        ):
            raise ValueError("Enter a machine name up to 64 characters other than offline")

    def apply(self, job):
        return replace(
            job,
            target=self.name,
            change_position=self.change and self.change.point(),
            park=self.park and self.park.point(),
        )

    def save(self, path):
        data = json.dumps(
            _convert(Machine, self, "machine", False), allow_nan=False, indent=2, ensure_ascii=False
        )
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(data + "\n")


def capture(job, name):
    return Machine(name, position(job.change_position), position(job.park))


def read(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    return _convert(Machine, data, "machine", True)


def describe(job):
    u = job.units

    def show(p):
        return f"X diameter {u.display(2 * p.r):.12g}   Z {u.display(p.z):.12g}" if p else "unset"

    return (
        f"{job.target} ({u.value})\nChange   {show(job.change_position)}\nPark   {show(job.park)}"
    )
