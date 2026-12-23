"""Portable work-coordinate defaults. No offsets or capability grants."""

import json
from dataclasses import dataclass, replace
from math import isfinite

from .domain import Point
from .linuxcnc import Limits, read_ini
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
    limits: Limits | None = None

    def __post_init__(self):
        expected = "turning-machine-2" if self.limits else "turning-machine-1"
        if self.units != "mm" or self.schema != expected:
            raise ValueError("Expected machine defaults in mm with matching schema")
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
            limits=self.limits,
            change_position=self.change and self.change.point(),
            park=self.park and self.park.point(),
        )

    def save(self, path):
        raw = _convert(Machine, self, "machine", False)
        if self.limits is None:
            raw.pop("limits")
        data = json.dumps(raw, allow_nan=False, indent=2, ensure_ascii=False)
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(data + "\n")


def capture(job, name):
    return Machine(
        name,
        position(job.change_position),
        position(job.park),
        schema="turning-machine-2" if job.limits else "turning-machine-1",
        limits=job.limits,
    )


def read(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    if type(data) is dict and data.get("schema") == "turning-machine-1" and "limits" not in data:
        data["limits"] = None
    return _convert(Machine, data, "machine", True)


def describe(job):
    u = job.units

    def show(p):
        return f"X diameter {u.display(2 * p.r):.12g}   Z {u.display(p.z):.12g}" if p else "unset"

    return (
        f"{job.target} ({u.value})\nChange   {show(job.change_position)}\nPark   {show(job.park)}"
        + ("\n" + job.limits.describe() if job.limits else "\nNo controller limits attached")
    )


def main(argv=None):
    """Prepare a portable file without launching LinuxCNC or reading tool data."""
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser(description=main.__doc__)
    p.add_argument("ini", type=Path, help="Self-contained LinuxCNC INI")
    p.add_argument("output", type=Path, help="New machine defaults JSON")
    p.add_argument("--name", required=True)
    p.add_argument("--version", default="unknown", help="Operator-supplied LinuxCNC version")
    p.add_argument("--positions", type=Path, help="Preserve work positions from this machine file")
    args = p.parse_args(argv)
    try:
        base = read(args.positions) if args.positions else Machine(args.name, None, None)
        if base.name != args.name:
            raise ValueError("The work positions must be for the same machine name")
        limits = read_ini(args.ini, args.version)
        machine = replace(base, limits=limits, schema="turning-machine-2")
        machine.save(args.output)
    except (OSError, ValueError, OverflowError) as exc:
        p.error(str(exc))
    print(machine.name)
    print(limits.describe())
    print("Offline advisory only. No machine capability has been qualified.")


if __name__ == "__main__":
    main()
