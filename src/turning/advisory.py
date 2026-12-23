"""Optional axial workholding reminder. No geometry or motion changes."""

from cmath import phase
from dataclasses import dataclass
from math import pi

from .center import CenterMount

CHUCK_MARGIN = 3.175  # 0.125 inch


def minimum_z(curve):
    z = min(curve.a.real, curve.b.real)
    if curve.center is not None:
        start = curve.a - curve.center
        angle = phase(-1 / start) * (1 if curve.sweep > 0 else -1) % (2 * pi)
        if angle <= abs(curve.sweep):
            z = min(z, curve.center.real - abs(start))
    return z


def rear_extent(tool):
    """Axial support relative to the physical anchor, independent of tool control Q."""
    if isinstance(tool, CenterMount):
        return 0.0, "tip"
    return min(
        (min(p.real for p in body.core) - body.radius, name)
        for body, name in ((tool.insert, "insert"), (tool.holder, "bar"))
        if body is not None
    )


@dataclass(frozen=True)
class Approach:
    operation: str
    tool: int
    move: int
    feature: str
    z: float
    gap: float

    @property
    def near(self):
        return self.gap < CHUCK_MARGIN - 1e-10


def chuck_approaches(result):
    """Closest recorded approach per operation and tool. Include all travel."""
    face = result.job.chuck_z
    if face is None:
        return ()
    closest = {}
    for op, (first, stop) in zip(result.job.operations, result.stroke_ranges, strict=True):
        for stroke in result.strokes[first:stop]:
            tool = stroke.settings.tool
            key = (op.id, tool)
            for i in range(stroke.first, stroke.stop):
                cmd = result.stock.history[i].command
                offset, feature = rear_extent(cmd.tool)
                z = minimum_z(cmd.path) + offset
                if cmd.sync and cmd.sync.tap_reserve:
                    z -= cmd.sync.tap_reserve
                    feature = "reserved tip"
                if key not in closest or z < closest[key].z:
                    closest[key] = Approach(op.name, tool, i + 1, feature, z, z - face)
    return tuple(sorted(closest.values(), key=lambda x: x.z))


def chuck_notes(result):
    job = result.job
    if job.chuck_z is None:
        return []
    u = job.units
    rows = [
        f"Chuck face Z{u.display(job.chuck_z):.9g} · advisory distance {u.display(CHUCK_MARGIN):g} {u.value}"
    ]
    approaches = chuck_approaches(result)
    for a in approaches:
        if not a.near and a is not approaches[0]:
            break
        label = "Check chuck" if a.near else "Nearest"
        rows.append(
            f"{label} · {a.operation} · T{a.tool} {a.feature} · move {a.move} · Z{u.display(a.z):.9g} · axial gap {u.display(a.gap):.9g} {u.value}"
        )
    rows.append(
        "Recorded moves only. Negative gap is behind the face. Check jaws, holder and actual setup manually."
    )
    if any(status != "operator event" for _, _, status, _ in result.events):
        rows.append("Custom block motion is excluded from the chuck advisory.")
    return rows
