"""LinuxCNC program and simulation listing. The setup and initial position are unqualified."""

import re
from dataclasses import dataclass
from math import isfinite

from .cancellation import checkpoint
from .controller import PROGRAM_HEADERS, REVIEW_HEADERS, signature
from .domain import Units
from .kernel import Curve
from .operator_notes import headings, motion_note
from .planner import Result


@dataclass(frozen=True)
class TapWords:
    pitch: float
    reserve: float
    left: bool


@dataclass(frozen=True)
class Listing:
    text: str
    motion_lines: tuple[int, ...]

    @property
    def review_only(self):
        return self.text.partition("\n")[0] in REVIEW_HEADERS.values()

    def children(self, line):
        return tuple(i for i, n in enumerate(self.motion_lines) if n == line)

    def motion(self, line):
        return self.motion_lines.index(line) if line in self.motion_lines else None


def decimal_word(value, places=12):
    """Preserve fixed-point post rounding without padding or signed zero."""
    number = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return "0" if number == "-0" else number


START_NOTE = "(VERIFY START POSITION AND TOOL OFFSETS)"
SIM_NOTE = "(SIMULATION - UNPOSTED THREAD, TAP OR CUSTOM BLOCK)"


def _simulation(result):
    if result.events:
        return True
    if not any(r.command.sync for r in result.stock.history):
        return False
    from .domain import Family
    from .rates import peaks
    # A single index reference per pass cannot set independent start phases.
    if any(o.family == Family.TAP or (o.thread and (
            o.internal or o.thread.starts != 1 or o.thread.left or o.thread.taper))
           for o in result.job.operations):
        return True
    if any(d.exceeds and d.mode in ("Spindle", "Sync") for d in peaks(result)):
        return True
    return not any(o.family == Family.THREAD for o in result.job.operations)


def _source_lines(text):
    """Recover annotated moves only for internal replay, preserving physical line numbers."""
    lines = text.splitlines()
    if len(lines) < 5:
        raise ValueError("Incomplete program")
    if lines[0] in REVIEW_HEADERS.values():
        if lines[1] != SIM_NOTE or any(s and not s.startswith((";", "(")) for s in lines):
            raise ValueError("Unexpected executable block in simulation")
        return [s.removeprefix("; SIM ") for s in lines]
    if lines[0] not in PROGRAM_HEADERS.values() or lines[1] != START_NOTE:
        raise ValueError("Invalid program header")
    return lines


def draft(result: Result):
    from .rates import pullout_limits

    for index, maximum, axis in pullout_limits(result):
        raise ValueError(f"Toolpath {index + 1} exceeds pullout velocity. "
                         f"Maximum {maximum} RPM ({axis} limit).")
    job = result.job
    units = job.units
    tools = {t.number: t for t in job.tools}

    def fmt(mm):
        return decimal_word(units.display(mm))

    def coords(p):
        return f"X{fmt(p.imag * 2)} Z{fmt(p.real)}"

    lines = [
        PROGRAM_HEADERS[units],
        START_NOTE,
        "G18 G7 G90 G91.1 G40 G80 G97 G95 G61 " + ("G20" if units == Units.IN else "G21"),
    ]
    previous = None
    simulation = _simulation(result)
    mapping = []
    active_feed = None

    def notes(i):
        recovery = False
        for pos, _, status, text in result.events:
            if pos == i:
                recovery |= status != "operator event"
                lines.append("; BLOCK " + status)
                lines.extend("; | " + part for part in text.splitlines())
        return recovery

    event_starts = {pos for pos, *_ in result.events}
    for i, (stroke, heading) in enumerate(zip(result.strokes, headings(result), strict=True)):
        checkpoint()
        recovery = notes(i)
        if i in event_starts or stroke.transfer or stroke.settings.tool != previous:
            active_feed = None
        lines.extend(["", heading, ""])
        setting = stroke.settings
        t = tools[setting.tool]
        if t.number != previous:
            c = result.stock.history[stroke.first].command
            lines.extend(
                [
                    "M5",
                    f"(TC_TOOL T{t.number} Q{t.q} R{fmt(t.nose)} SIG{signature(t)})",
                    *([f"(X TIP Z LEFT SHOULDER - TIP OFFSET +{fmt(t.shoulder_to_tip)})"]
                      if t.shoulder_to_tip else []),
                    f"T{t.number} M6",
                    "G43",
                    f"(ASSUME {coords(c.path.a + c.tool.control)})",
                ]
            )
            previous = t.number
        elif recovery:
            # The operator supplied a fresh start pose. Do not assume a cutting
            # move from the previous pose or invent another tool change.
            c = result.stock.history[stroke.first].command
            lines.append(f"(ASSUME {coords(c.path.a + c.tool.control)})")
        if stroke.transfer:
            lines.append("M5")
        first = result.stock.history[stroke.first].command
        if first.sync and first.sync.tap_reserve:
            active_feed = None
            s = first.sync
            lines.append(
                f"(TAP Z{fmt(first.path.b.real)} K{fmt(s.lead)} R{fmt(s.tap_reserve)} H{int(s.left)} S{setting.rpm})"
            )
            mapping.extend((len(lines), len(lines)))
            continue
        if not stroke.transfer:
            # The radial infeed precedes the synchronized drive. Use the
            # hand of the entire stroke, including for the first move.
            directions = {
                rec.command.sync.left
                for rec in result.stock.history[stroke.first : stroke.stop]
                if rec.command.sync
            }
            if len(directions) > 1:
                raise ValueError("Inconsistent spindle hand within thread stroke")
            spindle = "M4" if True in directions else "M3"
            lines.append(f"S{setting.rpm} {spindle}")
        if stroke.cycle:
            plane, bottom, step = stroke.cycle
            word = f"G83 Z{fmt(bottom)} R{fmt(plane)} Q{fmt(step)}"
            if fmt(setting.feed) != active_feed:
                word += f" F{fmt(setting.feed)}"
            records = result.stock.history[stroke.first : stroke.stop]
            try:
                initial = complex(units.mm(float(fmt(records[0].command.path.a.real))))
                previous_feed = units.mm(float(active_feed)) if active_feed else None
                expanded = tuple(expand83(word, initial, units.mm(1), previous_feed))
                matches = len(records) == len(expanded) and all(
                    (child[0] is None) == (rec.command.allowed is None)
                    and deviation(child[1], rec.command.path) < 0.0001
                    for child, rec in zip(expanded, records, strict=True)
                )
            except ValueError:
                matches = False
            if matches:
                active_feed = fmt(setting.feed)
                lines.extend(["G17 G98", word, "G80 G18"])
                mapping.extend([len(lines) - 1] * len(records))
                continue
            lines.append("; Cycle expansion differs. Explicit reference retained.")
        for record in result.stock.history[stroke.first : stroke.stop]:
            cmd = record.command
            path = cmd.path.translate(cmd.tool.control)
            if path.center is None:
                word = "G1" if cmd.feed_motion else "G0"
                center = ""
            else:
                word = "G3" if path.sweep > 0 else "G2"
                delta = path.center - path.a
                center = f" I{fmt(delta.imag)} K{fmt(delta.real)}"
            feed = ""
            if cmd.sync:
                active_feed = None
                sync = cmd.sync
                words = f"{coords(path.b)} K{fmt(sync.distance(path))}"
                if simulation:
                    lines.append(f"(SYNC {words} P{decimal_word(sync.phase, 9)} H{int(sync.left)})")
                else:
                    if cmd.label not in ("thread", "pullout") or sync.left or sync.tap_reserve:
                        raise ValueError("Unsupported G33 motion")
                    # K is true travel per turn, including radial pullout.
                    # Phase is review metadata only. The index establishes the
                    # same physical reference for every single-start pass.
                    lines.append(f"G33 {words} (Phase ref {decimal_word(sync.phase, 9)})")
            else:
                if word != "G0" and fmt(setting.feed) != active_feed:
                    active_feed = fmt(setting.feed)
                    feed = f" F{active_feed}"
                note = motion_note(cmd)
                tail = f" ({note})" if note else ""
                lines.append(f"{word} {coords(path.b)}{center}{feed}{tail}")
            mapping.append(len(lines))
            if cmd.dwell:
                lines.append(f"G4 P{decimal_word(cmd.dwell)} (Chip break)")
    notes(len(result.strokes))
    lines.extend(["M5", "M2"])
    if simulation:
        # Never post positioning moves around missing synchronized or custom motion.
        lines[:2] = [REVIEW_HEADERS[units], SIM_NOTE]
        lines = [s if not s or s.startswith(("(", ";")) else "; SIM " + s for s in lines]
    output = Listing("\n".join(lines) + "\n", tuple(mapping))
    verify(result, output)
    return output


def _decimal(text):
    """Accept only the ASCII fixed-point syntax emitted by decimal_word."""
    if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", text):
        raise ValueError("Invalid numeric word")
    return float(text)


def _integer(text):
    if not re.fullmatch(r"[0-9]+", text):
        raise ValueError("Invalid integer numeric word")
    return int(text)


def expand83(word, initial, scale, previous_feed=None):
    """Expand a single G17 G98 Z peck in the formatted controller units."""
    cycle, *words = word.split()
    keys = "".join(w[0] for w in words)
    if cycle != "G83" or keys not in ("ZRQ", "ZRQF"):
        raise ValueError("Unsupported cycle")
    bottom, plane, step = (_decimal(w[1:]) for w in words[:3])
    if keys == "ZRQF":
        rate = _decimal(words[3][1:])
    elif previous_feed is not None:
        rate = previous_feed / scale
    else:
        raise ValueError("Missing cycle feed")
    if not all(isfinite(x) for x in (bottom, plane, step, rate)) or not (
        step > 0 and rate > 0 and bottom < plane
    ):
        raise ValueError("Invalid cycle parameters")
    if initial is None or initial.imag != 0 or initial.real < plane * scale - 1e-7:
        raise ValueError("Unresolved cycle entry")
    current = initial
    if abs(current.real - plane * scale) > 1e-7:
        yield None, Curve(current, complex(plane * scale))
        current = complex(plane * scale)
    depth = plane - step
    for _ in range(10000):
        if depth <= bottom:
            break
        yield rate * scale, Curve(current, complex(depth * scale))
        yield None, Curve(complex(depth * scale), complex(plane * scale))
        current = complex((depth + 0.254 / scale) * scale)
        yield None, Curve(complex(plane * scale), current)
        depth -= step
    else:
        raise ValueError("Excessive cycle length")
    yield rate * scale, Curve(current, complex(bottom * scale))
    yield None, Curve(complex(bottom * scale), initial)


def decode(text):
    """Read only the closed review dialect. An unknown word invalidates the listing."""
    lines = _source_lines(text)
    if lines[-2:] != ["M5", "M2"]:
        raise ValueError("Missing program end")
    mode = lines[2].split()
    if mode[:-1] != ["G18", "G7", "G90", "G91.1", "G40", "G80", "G97", "G95", "G61"]:
        raise ValueError("Unexpected modes")
    if mode[-1] not in ("G20", "G21"):
        raise ValueError("Invalid unit word")
    units = Units.IN if mode[-1] == "G20" else Units.MM
    if lines[0] not in (PROGRAM_HEADERS[units], REVIEW_HEADERS[units]):
        raise ValueError("Review header units disagree with program mode")
    scale = units.mm(1)
    p = tool = speed = active_feed = None
    for n, line in enumerate(lines[3:-2], 4):
        checkpoint()
        if not line or re.fullmatch(r"\(Toolpath [0-9]+ - [a-zA-Z0-9 -]+\)", line):
            continue
        if line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            line = re.sub(r" \([a-zA-Z ]+\)$", "", line)
        if re.fullmatch(r"G4 P[0-9]+(?:\.[0-9]+)? \(Chip break\)", line):
            if (
                not lines[n - 2].startswith(("G1 ", "G2 ", "G3 "))
                or float(line.split()[1][1:]) <= 0
            ):
                raise ValueError("Invalid chip break")
            continue
        if line.startswith("(TAP "):
            active_feed = None
            fields = line.removesuffix(")").split()[1:]
            if (
                not line.endswith(")")
                or "".join(f[0] for f in fields) != "ZKRHS"
                or p is None
                or p.imag
            ):
                raise ValueError("Invalid axial tap annotation")
            z, k, r = (_decimal(f[1:]) * scale for f in fields[:3])
            hand, rpm = (_integer(f[1:]) for f in fields[3:])
            if (
                not all(isfinite(x) for x in (z, k, r))
                or z >= p.real
                or min(k, r, rpm) <= 0
                or hand not in (0, 1)
            ):
                raise ValueError("Invalid tapping parameters")
            drive = Curve(p, complex(z))
            words = TapWords(k, r, bool(hand))
            yield n, tool, rpm, words, drive
            yield n, tool, rpm, words, drive.reversed()
            continue
        if line == "G17 G98":
            if n + 1 >= len(lines) or lines[n + 1] != "G80 G18":
                raise ValueError("Missing G83 cancellation")
            for feed, c in expand83(lines[n], p, scale, active_feed):
                if feed is not None:
                    active_feed = feed
                yield n + 1, tool, speed, feed, c
            continue
        if n >= 6 and lines[n - 3] == "G17 G98" and line == "G80 G18":
            continue
        if lines[n - 2] == "G17 G98" and line.startswith("G83 "):
            continue
        if (
            line.startswith(("; BLOCK ", "; | "))
            or line == "; Cycle expansion differs. Explicit reference retained."
        ):
            if line.startswith("; BLOCK "):
                active_feed = None
            continue
        if line.startswith(("(TC_TOOL ", "(X TIP Z LEFT SHOULDER ")) and line.endswith(")"):
            continue
        if line in ("M5", "G43"):
            if line == "M5":
                speed = active_feed = None
            continue
        if line.startswith("T") and line.endswith(" M6"):
            tool = _integer(line[1:-3])
            p = active_feed = None
            continue
        if line.startswith("S") and line.endswith((" M3", " M4")):
            speed = _integer(line[1:-3])
            continue
        if line.startswith("G33 "):
            match = re.fullmatch(r"G33 (X[^ ]+ Z[^ ]+ K[^ ]+) \(Phase ref ([0-9.]+)\)", line)
            if not match or lines[0] in REVIEW_HEADERS.values():
                raise ValueError("Invalid G33 segment")
            line = f"(SYNC {match[1]} P{match[2]} H0)"
        elif line.startswith("(SYNC ") and lines[0] not in REVIEW_HEADERS.values():
            raise ValueError("Missing executable synchronized motion")
        initial = line.startswith("(ASSUME ") and line.endswith(")")
        annotation = line.startswith(("(ASSUME ", "(SYNC "))
        if annotation:
            if not line.endswith(")") or line.count(")") != 1:
                raise ValueError(f"Malformed review annotation at line {n}")
            line = line[:-1]
        if not line or ")" in line or (not initial and p is None):
            raise ValueError(f"Invalid motion or missing initial position at line {n}")
        op, *words = line.split()
        keys = {
            "(ASSUME": "XZ",
            "(SYNC": "XZKPH",
            "G0": "XZ",
            "G1": "XZF",
            "G2": "XZIKF",
            "G3": "XZIKF",
        }.get(op)
        if keys is None or (op.startswith("(") and not annotation):
            raise ValueError(f"Unknown motion at line {n}")
        if keys.endswith("F") and (not words or words[-1][0] != "F"):
            if active_feed is None:
                raise ValueError("Feed not established before cutting motion")
            keys = keys[:-1]
        if "".join(w[0] for w in words) != keys:
            raise ValueError("Unexpected motion words")
        v = {w[0]: _decimal(w[1:]) * scale for w in words}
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
                active_feed = None
                yield n, tool, speed, (v["K"], v["P"] / scale, v["H"] / scale), curve
            else:
                if "F" in v:
                    if v["F"] <= 0:
                        raise ValueError("Feed must be positive")
                    active_feed = v["F"]
                yield n, tool, speed, None if op == "G0" else active_feed, curve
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


def verify_transitions(result, listing):
    """Check tool and spindle events at the motion boundary where they belong."""
    tools = {t.number: t for t in result.job.tools}
    restored = {i for i, _, status, _ in result.events if status != "operator event"}
    reverse = {
        index
        for op, (start, stop) in zip(result.job.operations, result.stroke_ranges, strict=True)
        if op.thread and op.thread.left
        for index in range(start, stop)
    }
    previous = None
    expected = []

    def add_notes(position, index):
        for boundary, _, status, body in result.events:
            if boundary == position:
                expected.append((index, "; BLOCK " + status))
                expected.extend((index, "; | " + part) for part in body.splitlines())

    for i, (stroke, heading) in enumerate(zip(result.strokes, headings(result), strict=True)):
        checkpoint()
        add_notes(i, stroke.first)
        expected.append((stroke.first, heading))
        number = stroke.settings.tool
        if number != previous:
            t = tools[number]
            radius = result.job.units.display(t.nose)
            expected.extend(
                (stroke.first, s)
                for s in (
                    "M5",
                    f"(TC_TOOL T{number} Q{t.q} R{decimal_word(radius)} SIG{signature(t)})",
                    *([f"(X TIP Z LEFT SHOULDER - TIP OFFSET +{decimal_word(result.job.units.display(t.shoulder_to_tip))})"]
                      if t.shoulder_to_tip else []),
                    f"T{number} M6",
                    "G43",
                )
            )
        if previous != number or i in restored:
            expected.append((stroke.first, "ASSUME"))
        if stroke.transfer:
            expected.append((stroke.first, "M5"))
        else:
            lead = result.stock.history[stroke.first].command.sync
            if not lead or not lead.tap_reserve:
                direction = "M4" if i in reverse else "M3"
                expected.append((stroke.first, f"S{stroke.settings.rpm} {direction}"))
        previous = number
    add_notes(len(result.strokes), len(result.stock.history))

    observed = []
    index = 0
    for n, line in enumerate(_source_lines(listing.text)[3:-2], 4):
        while index < len(listing.motion_lines) and listing.motion_lines[index] < n:
            index += 1
        if line.startswith("(ASSUME ") and line.endswith(")"):
            observed.append((index, "ASSUME"))
        elif line in ("M5", "G43") or line.startswith(
            ("(Toolpath ", "(TC_TOOL ", "(X TIP Z LEFT SHOULDER ", "T", "S", "; BLOCK ", "; | ")
        ):
            observed.append((index, line))
    if observed != expected:
        raise ValueError(
            "Tool change, position assumption, spindle sequence or custom block changed"
        )


def verify(result, listing):
    worst = 0.0
    lines = _source_lines(listing.text)
    if listing.review_only != _simulation(result) or not lines[2].strip():
        raise ValueError("Incorrect program type or modes")
    if lines[2].split()[-1] != ("G20" if result.job.units == Units.IN else "G21"):
        raise ValueError("Output unit change")
    verify_transitions(result, listing)
    rows = list(decode(listing.text))
    if len(rows) != len(result.stock.history) or tuple(r[0] for r in rows) != listing.motion_lines:
        raise ValueError("Motion count or mapping differs")
    dwells = {n: line for n, line in enumerate(lines, 1) if line.startswith("G4 ")}
    for stroke in result.strokes:
        for i in range(stroke.first, stroke.stop):
            n, t, s, f, path = rows[i]
            cmd = result.stock.history[i].command
            if cmd.dwell:
                expected = f"G4 P{decimal_word(150 / stroke.settings.rpm)} (Chip break)"
                if cmd.dwell != 150 / stroke.settings.rpm or dwells.pop(n + 1, None) != expected:
                    raise ValueError(f"Chip break changed after line {n}")
            if lines[n - 1].startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
                note = motion_note(cmd)
                actual = lines[n - 1].partition(" (")[2]
                if actual != (note + ")" if note else ""):
                    raise ValueError(f"Movement comment changed at line {n}")
            target = cmd.path.translate(cmd.tool.control)
            feed = stroke.settings.feed if cmd.feed_motion else None
            if cmd.sync and cmd.sync.tap_reserve:
                if (
                    not isinstance(f, TapWords)
                    or f.left != cmd.sync.left
                    or abs(f.pitch - cmd.sync.lead) > 1e-9
                    or abs(f.reserve - cmd.sync.tap_reserve) > 1e-9
                ):
                    raise ValueError(f"Tapping conditions changed at line {n}")
                f = feed
            elif isinstance(f, TapWords):
                raise ValueError("Unexpected tap annotation")
            elif cmd.sync:
                if not listing.review_only:
                    if not lines[n-1].startswith("G33 "):
                        raise ValueError("Expected G33")
                    if cmd.label == "pullout" and not lines[n-2].startswith("G33 "):
                        raise ValueError("Interrupted synchronized pullout")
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
                (t, s) != (stroke.settings.tool, None if stroke.transfer else stroke.settings.rpm)
                or (f is None) != (feed is None)
                or abs((f or 0) - (feed or 0)) > 1e-6
            ):
                raise ValueError(f"Cutting conditions changed at line {n}")
            distance = deviation(target, path)
            if distance > 0.0001:
                raise ValueError(f"Geometry changed at line {n}")
            worst = max(worst, distance)
    if dwells:
        raise ValueError("Unexpected chip break")
    return worst
