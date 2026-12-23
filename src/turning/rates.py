"""Informational demand from approved motion. No speed substitutions or target grants."""

from cmath import phase
from dataclasses import dataclass
from math import hypot, tau


def components(path):
    """Peak absolute radial and axial tangent components, independently."""
    first = path.tangent(0)
    if path.center is None:
        return abs(first.imag), abs(first.real)
    last = path.tangent(1)

    def peak(direction, ends):
        for target in (direction, -direction):
            angle = phase(target / first) * (1 if path.sweep > 0 else -1) % tau
            if angle <= abs(path.sweep):
                return 1.0
        return max(ends)

    return peak(1j, (abs(first.imag), abs(last.imag))), peak(1, (abs(first.real), abs(last.real)))


@dataclass(frozen=True)
class Demand:
    mode: str
    axis: str
    rate: float
    limit: float | None
    move: int
    stroke: str
    action: str
    rpm: int

    @property
    def exceeds(self):
        return self.limit is not None and self.rate > self.limit + 1e-10

    def describe(self):
        state = "unknown limit" if self.limit is None else f"limit {self.limit:.8g}"
        unit = "rpm" if self.mode == "Spindle" else "mm/s"
        prefix = "Review   " if self.exceeds else ""
        return f"{prefix}{self.mode} {self.axis} {self.rate:.8g} {unit}   {state}   move {self.move}   {self.stroke} · {self.action} · S{self.rpm}"


def peaks(result):
    limits = result.job.limits
    if limits is None:
        return ()
    found = {}
    for stroke in result.strokes:
        if stroke.transfer:
            continue
        rpm = stroke.settings.rpm
        records = result.stock.history[stroke.first : stroke.stop]
        left = next((r.command.sync.left for r in records if r.command.sync), False)
        for i, rec in enumerate(records, stroke.first):
            cmd = rec.command

            def record(
                mode,
                axis,
                rate,
                limit,
                move=i + 1,
                key_name=stroke.key,
                action=cmd.label,
                spindle=rpm,
            ):
                key = mode, axis
                if rate > 0 and (key not in found or rate > found[key].rate):
                    found[key] = Demand(mode, axis, rate, limit, move, key_name, action, spindle)

            sync = cmd.sync
            # The simulation listing has no qualified spindle-hand mapping. Model
            # the requested thread hand and both directions of a rigid tap.
            reverse = left != (cmd.label == "tap return")
            if reverse:
                record("Spindle", "reverse", rpm, limits.reverse_rpm)
            else:
                record("Spindle", "forward", rpm, limits.forward_rpm)
            path = cmd.path
            if sync:
                delta = path.b - path.a
                z = sync.lead * rpm / 60
                x = z * abs(delta.imag / delta.real)
                speed = hypot(x, z)
                mode = "Sync"
            elif cmd.feed_motion:
                speed = stroke.settings.feed * rpm / 60
                dx, dz = components(path)
                x, z = dx * speed, dz * speed
                mode = "Feed"
            else:
                continue
            record(mode, "X radial", x, limits.x_mm_s)
            record(mode, "Z", z, limits.z_mm_s)
            record(mode, "path", speed, limits.path_mm_s)
    return tuple(found.values())


def review(result):
    return describe_peaks(peaks(result))


def describe_peaks(rows):
    if not rows:
        return []
    text = ["Requested peaks at programmed rpm · advisory only", *(r.describe() for r in rows)]
    if any(r.exceeds and r.mode == "Sync" for r in rows):
        text.append(
            "Synchronized motion exceeds a configured velocity. Review the indicated move and reduce programmed spindle speed. This estimate cannot diagnose a tracking fault."
        )
    if any(r.exceeds and r.mode == "Spindle" for r in rows):
        text.append("Review spindle limits and direction, including reversal for tapping.")
    if any(r.exceeds and r.mode == "Feed" for r in rows):
        text.append(
            "Programmed feed exceeds a configured velocity. Review feed per revolution and rpm."
        )
    text.append(
        "Nominal feed and sync only. Rapids, acceleration, joint limits, overrides and physical tracking unchecked. Spindle direction assumes right-hand forward and left-hand reverse for synchronized cuts."
    )
    return text


def pullout_limits(result):
    """Whole RPM ceilings from the actual synchronized segments in each thread."""
    from math import floor
    from .planner import operation_ranges

    limits = result.job.limits
    if not limits:
        return
    for index, (op, (first, last)) in enumerate(operation_ranges(result)):
        if not op.thread:
            continue
        setting = op.finish or op.rough
        spindle = limits.reverse_rpm if op.thread.left else limits.forward_rpm
        bounds = [(spindle, "spindle")] if spindle is not None else []
        over = False
        for stroke in result.strokes[first:last]:
            for rec in result.stock.history[stroke.first:stroke.stop]:
                c = rec.command
                if not c.sync or c.label not in ("thread", "pullout"):
                    continue
                delta = c.path.b - c.path.a
                z = c.sync.lead / 60
                x = z * abs(delta.imag / delta.real)
                for axis, per_rpm, maximum in (
                    ("X", x, limits.x_mm_s), ("Z", z, limits.z_mm_s),
                    ("combined path", hypot(x, z), limits.path_mm_s),
                ):
                    if maximum is None or not per_rpm:
                        continue
                    bounds.append((maximum / per_rpm, axis))
                    if c.label == "pullout" and setting.rpm * per_rpm > maximum + 1e-10:
                        over = True
        if over:
            ceiling, axis = min(bounds)
            yield index, floor(ceiling), axis
