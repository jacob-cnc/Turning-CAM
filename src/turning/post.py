"""Inert LinuxCNC review listing. The setup and initial position are unqualified."""

from dataclasses import dataclass
from math import isfinite

from .controller import signature
from .domain import Units
from .kernel import Curve
from .planner import Result


@dataclass(frozen=True)
class Listing:
    text: str
    motion_lines: tuple[int, ...]

    def motion(self, line):
        return self.motion_lines.index(line) if line in self.motion_lines else None


def draft(result: Result):
    job = result.job
    units = job.units
    tools = {t.number: t for t in job.tools}

    def fmt(mm):
        return f"{units.display(mm):.12f}"

    def coords(p):
        return f"X{fmt(p.imag * 2)} Z{fmt(p.real)}"

    lines = [
        "(TURNING-CAM REVIEW ONLY - NO MACHINE SETUP)",
        "M2",
        "G18 G7 G90 G91.1 G40 G80 G97 G95 G61 " + ("G20" if units == Units.IN else "G21"),
    ]
    previous = None
    mapping = []

    def notes(i):
        for pos, _, status, text in result.events:
            if pos == i:
                lines.append("; BLOCK " + status)
                lines.extend("; | " + part for part in text.splitlines())

    for i, stroke in enumerate(result.strokes):
        notes(i)
        setting = stroke.settings
        t = tools[setting.tool]
        if t.number != previous:
            c = result.stock.history[stroke.first].command
            lines.extend(
                [
                    "M5",
                    f"(TC_TOOL T{t.number} Q{t.q} R{fmt(t.nose)} SIG{signature(t)})",
                    f"T{t.number} M6",
                    "G43",
                    f"(ASSUME {coords(c.path.a + c.tool.control)})",
                ]
            )
            previous = t.number
        lines.append(f"S{setting.rpm} M3")
        for record in result.stock.history[stroke.first : stroke.stop]:
            cmd = record.command
            path = cmd.path.translate(cmd.tool.control)
            if path.center is None:
                word = "G0" if cmd.allowed is None and cmd.label != "feed return" else "G1"
                center = ""
            else:
                word = "G3" if path.sweep > 0 else "G2"
                delta = path.center - path.a
                center = f" I{fmt(delta.imag)} K{fmt(delta.real)}"
            feed = "" if word == "G0" else f" F{fmt(setting.feed)}"
            if cmd.sync:
                sync = cmd.sync
                lines.append(
                    f"(SYNC X{fmt(2 * path.b.imag)} Z{fmt(path.b.real)} K{fmt(sync.distance(path))} P{sync.phase:.9f} H{int(sync.left)})"
                )
            else:
                lines.append(f"{word} {coords(path.b)}{center}{feed}")
            mapping.append(len(lines))
    notes(len(result.strokes))
    lines.extend(["M5", "M2"])
    output = Listing("\n".join(lines) + "\n", tuple(mapping))
    verify(result, output)
    return output


def decode(text):
    """Read only the closed review dialect. An unknown word invalidates the listing."""
    lines = text.splitlines()
    if (
        len(lines) < 5
        or lines[0] != "(TURNING-CAM REVIEW ONLY - NO MACHINE SETUP)"
        or lines[1] != "M2"
        or lines[-2:] != ["M5", "M2"]
    ):
        raise ValueError("Missing review guard")
    mode = lines[2].split()
    if mode[:-1] != ["G18", "G7", "G90", "G91.1", "G40", "G80", "G97", "G95", "G61"]:
        raise ValueError("Unexpected modes")
    scale = {"G20": 25.4, "G21": 1.0}[mode[-1]]
    p = tool = speed = None
    for n, line in enumerate(lines[3:-2], 4):
        if line.startswith("; "):
            continue
        if line.startswith("(TC_TOOL ") and line.endswith(")"):
            continue
        if line in ("M5", "G43"):
            continue
        if line.startswith("T") and line.endswith(" M6"):
            tool = int(line[1:-3])
            p = None
            continue
        if line.startswith("S") and line.endswith(" M3"):
            speed = int(line[1:-3])
            continue
        initial = line.startswith("(ASSUME ") and line.endswith(")")
        op, *words = line.rstrip(")").split()
        keys = (
            "XZ"
            if initial
            else {"(SYNC": "XZKPH", "G0": "XZ", "G1": "XZF", "G2": "XZIKF", "G3": "XZIKF"}[op]
        )
        if "".join(w[0] for w in words) != keys:
            raise ValueError("Unexpected motion words")
        v = {w[0]: float(w[1:]) * scale for w in words}
        if not all(isfinite(val) for val in v.values()):
            raise ValueError("Nonfinite motion word")
        q = complex(v["Z"], v["X"] / 2)
        if not initial:
            curve = (
                Curve(p, q)
                if "I" not in v
                else Curve.arc(p, q, p + complex(v["K"], v["I"]), op == "G2")
            )
            if op == "(SYNC":
                yield n, tool, speed, (v["K"], v["P"] / scale, v["H"] / scale), curve
            else:
                yield n, tool, speed, v.get("F"), curve
        p = q


def deviation(a, b):
    """Upper bound over equal fractions of an entire line or arc in physical mm.

    For lines the norm of interpolated endpoint error is convex. For arcs,
    separate the center displacement and the rotated start vector error.
    Rotation by an additional angle delta contributes at most radius*abs(delta).
    Include endpoint inconsistency at the decoder's radial closure tolerance.
    """
    if (a.center is None) != (b.center is None):
        return float("inf")
    if a.center is None:
        return max(abs(a.a - b.a), abs(a.b - b.b))
    if a.sweep * b.sweep <= 0:
        return float("inf")
    v = a.a - a.center
    w = b.a - b.center
    return (
        abs(a.center - b.center)
        + abs(v - w)
        + max(abs(v), abs(w)) * abs(a.sweep - b.sweep)
        + abs(a.point(1) - a.b)
        + abs(b.point(1) - b.b)
    )


def verify(result, listing):
    worst = 0.0
    if listing.text.splitlines()[2].split()[-1] != (
        "G20" if result.job.units == Units.IN else "G21"
    ):
        raise ValueError("Output unit change")
    rows = list(decode(listing.text))
    if len(rows) != len(result.stock.history) or tuple(r[0] for r in rows) != listing.motion_lines:
        raise ValueError("Motion count or mapping differs")
    for stroke in result.strokes:
        for i in range(stroke.first, stroke.stop):
            n, t, s, f, path = rows[i]
            cmd = result.stock.history[i].command
            target = cmd.path.translate(cmd.tool.control)
            feed = (
                stroke.settings.feed
                if cmd.allowed is not None
                or cmd.label == "feed return"
                or target.center is not None
                else None
            )
            if cmd.sync:
                if (
                    not isinstance(f, tuple)
                    or max(
                        abs(a - b)
                        for a, b in zip(
                            f,
                            (cmd.sync.distance(target), cmd.sync.phase, int(cmd.sync.left)),
                            strict=True,
                        )
                    )
                    > 1e-6
                ):
                    raise ValueError("Synchronization differs")
                f = feed
            if (
                (t, s) != (stroke.settings.tool, stroke.settings.rpm)
                or (f is None) != (feed is None)
                or abs((f or 0) - (feed or 0)) > 1e-6
            ):
                raise ValueError(f"Cutting conditions changed at line {n}")
            distance = deviation(target, path)
            if distance > 0.0001:
                raise ValueError(f"Geometry changed at line {n}")
            worst = max(worst, distance)
    return worst
