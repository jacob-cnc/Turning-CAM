"""Offline import advisories. No controller or tool-offset writes."""

import json
import re
from dataclasses import dataclass, replace
from hashlib import sha256

from .domain import Kind, Tool, Units
from .storage import _convert

PROGRAM_HEADERS = {
    Units.IN: "(TURNING-CAM - INCH)",
    Units.MM: "(TURNING-CAM - METRIC)",
}

REVIEW_HEADERS = {
    Units.IN: "(TURNING-CAM REVIEW ONLY - INCH - NO MACHINE SETUP)",
    Units.MM: "(TURNING-CAM REVIEW ONLY - METRIC - NO MACHINE SETUP)",
}


def signature(t: Tool):
    data = _convert(Tool, t, "tool", False)
    data.pop("name")
    if t.cutting_arcs == 15:
        data.pop("cutting_arcs")
    if t.kind != Kind.TAP:
        for key in ("tap_pitch", "tap_pilot", "tap_lead", "tap_left"):
            data.pop(key)
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:20]


@dataclass(frozen=True)
class Scan:
    unit_lines: tuple[tuple[int, Units], ...]
    signatures: tuple[tuple[int, str], ...]
    uncertain: tuple[int, ...]
    sync_lines: tuple[tuple[int, str], ...]
    stopped_feeds: tuple[tuple[int, int], ...] = ()
    review_header: bool = False
    tool_conflicts: tuple[tuple[int, int, int, int], ...] = ()
    header_conflicts: tuple[tuple[int, Units, int, Units], ...] = ()


_LITERAL = re.compile(r"([A-Z])([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))")


_KNOWN_MODES = frozenset(
    [
        "0",
        "1",
        "2",
        "3",
        "7",
        "8",
        "17",
        "18",
        "19",
        "20",
        "21",
        "40",
        "43",
        "49",
        "54",
        "55",
        "56",
        "57",
        "58",
        "59",
        "61",
        "64",
        "80",
        "90",
        "91",
        "90.1",
        "91.1",
        "93",
        "94",
        "95",
        "96",
        "97",
    ]
)


def _normalize(literal):
    whole, _, fraction = literal.removeprefix("+").partition(".")
    fraction = fraction.rstrip("0")
    return (whole.lstrip("0") or "0") + ("." + fraction if fraction else "")


def _stopped_feeds(blocks):
    """First literal G95 feed after each M5 in straight-line, single-spindle text."""
    per_rev = False
    feeding = False
    stop = None
    for n, code in blocks:
        if not code:
            continue
        words = _LITERAL.findall(code)
        if "".join(k + v for k, v in words) != code or any(k == "O" for k, _ in words):
            # Do not carry modal assumptions across macros, block deletes,
            # named spindle selections, or malformed input.
            per_rev = feeding = False
            stop = None
            continue
        g = {_normalize(v) for k, v in words if k == "G"}
        m = {_normalize(v) for k, v in words if k == "M"}
        if mode := g & {"93", "94", "95"}:
            per_rev = mode == {"95"}
        if spindle := m & {"3", "4", "5"}:
            stop = n if spindle == {"5"} else None
        # A non-motion block such as G10 or G92 can contain axes. Only
        # continue modal motion across a known subset of literal modes.
        moves = g & {"0", "1", "2", "3", "80"}
        if moves:
            feeding = len(moves) == 1 and bool(moves & {"1", "2", "3"})
        if g - _KNOWN_MODES:
            feeding = False
        if stop is not None and per_rev and feeding and any(k in "XZ" for k, _ in words):
            yield stop, n
            stop = None
        if m & {"2", "30"}:
            return


def _tool_conflicts(blocks, signed, uncertain):
    """Compare a TC_TOOL comment only with its own or the next literal tool block."""
    pending = None
    for n, code in blocks:
        if n in signed:
            pending = signed[n]
        if not pending or not code:
            continue
        line, expected = pending
        pending = None
        if "T" not in code:
            continue
        words = _LITERAL.findall(code)
        numbers = [_normalize(v) for k, v in words if k == "T"]
        if (
            "".join(k + v for k, v in words) != code
            or any(k == "O" for k, _ in words)
            or len(numbers) != 1
            or not re.fullmatch("[0-9]{1,10}", numbers[0])
        ):
            uncertain.add(n)
            continue
        actual = int(numbers[0])
        if actual != expected:
            yield line, expected, n, actual


def scan(text):
    """Read literal words, never execute expressions, comments or subprograms."""
    units, signatures, uncertain, sync = [], [], set(), []
    blocks, headers, signed = [], [], {}
    review_only = False
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        for unit, header in PROGRAM_HEADERS.items():
            if line.strip() in (header, REVIEW_HEADERS[unit]):
                headers.append((n, unit))
                review_only |= line.strip() == REVIEW_HEADERS[unit]

        # A semicolon within a parenthesized comment does not end the block.
        def comment(m, n=n):
            body = m[0]
            if body.startswith(";"):
                return ""
            if not body.endswith(")") or "(" in body[1:]:
                uncertain.add(n)
            elif body.startswith("(TC_TOOL "):
                match = re.fullmatch(r"\(TC_TOOL T([0-9]{1,10}) [^()]* SIG([0-9a-f]{20})\)", body)
                if match:
                    signatures.append((int(match[1]), match[2]))
                    if n in signed:
                        uncertain.add(n)
                    signed[n] = (n, int(match[1]))
                else:
                    uncertain.add(n)
            return " "

        raw = re.sub(r"\([^)]*\)?|;.*", comment, line)
        code = re.sub(r"[ \t]", "", raw).upper()
        # Skip named parameters and subroutine labels containing e.g. G21.
        code = re.sub(r"[#O]<[^>]*>", "!", code)
        blocks.append((n, code if n not in uncertain else "!"))
        for word in re.finditer(r"G(\+?[0-9]+(?:\.[0-9]*)?)?", code):
            literal = word[1]
            if literal is None:
                uncertain.add(n)
                continue
            normalized = _normalize(literal)
            if normalized in ("20", "21"):
                units.append((n, Units.IN if normalized == "20" else Units.MM))
            if normalized in ("33", "33.1", "76"):
                sync.append((n, "G" + normalized))
    conflicts = tuple(_tool_conflicts(blocks, signed, uncertain))
    return Scan(
        tuple(units),
        tuple(signatures),
        tuple(sorted(uncertain)),
        tuple(sync),
        tuple(_stopped_feeds(blocks)),
        review_only,
        conflicts,
        tuple((*header, *units[0]) for header in headers if units and header[1] != units[0][1]),
    )


def program_units(text):
    return {u for _, u in scan(text).unit_lines}


@dataclass(frozen=True)
class ImportReview:
    mode: Units
    scan: Scan
    missing: tuple[int, ...]
    mismatched: tuple[int, ...]
    catalog_supplied: bool

    def warnings(self):
        warnings = []
        units = {u for _, u in self.scan.unit_lines}
        if len(units) > 1:
            warnings.append("Mixed program units. Review every unit transition.")
        elif units and self.mode not in units:
            warnings.append(
                f"Switch controller mode to {next(iter(units)).value} to match the program."
            )
        for header, declared, line, actual in self.scan.header_conflicts:
            warnings.append(
                f"Program header on line {header} says {declared.value}, but the first unit command "
                f"on line {line} selects {actual.value}. Check the program dimensions and unit mode."
            )
        for comment, expected, line, actual in self.scan.tool_conflicts:
            warnings.append(
                f"Tool comment on line {comment} describes T{expected}, but line {line} selects "
                f"T{actual}. Check the tool number and geometry before relying on the comment."
            )
        if self.scan.uncertain:
            warnings.append(
                f"Incomplete advisory scan at line {self.scan.uncertain[0]}. Review dynamic words and comments manually."
            )
        differs = sorted(set(self.missing) | set(self.mismatched))
        if differs:
            names = ", ".join(f"T{n}" for n in differs)
            warnings.append(
                f"Program tool sync warning. {names} missing or mismatched. Motion uses program definitions. Review the library or regenerate the program."
            )
        for stop, feed in self.scan.stopped_feeds[:3]:
            warnings.append(
                f"G95 feed on line {feed} follows M5 on line {stop} without a visible M3 or M4. "
                "Check spindle command, actual rotation and at-speed feedback."
            )
        if len(self.scan.stopped_feeds) > 3:
            warnings.append(
                f"{len(self.scan.stopped_feeds) - 3} additional feed sequences after M5."
            )
        return tuple(warnings)

    def summary(self):
        rows = list(self.warnings()) or ["No conflicting unit or tool metadata found."]
        if self.scan.review_header:
            rows.insert(
                0,
                "Turning-CAM review header found. Offline review only. No machine setup is verified.",
            )
        first = {}
        for n, u in self.scan.unit_lines:
            first.setdefault(u.value, n)
        rows.append(
            "Literal units: "
            + (", ".join(f"{unit} at line {n}" for unit, n in first.items()) or "unspecified")
        )
        signed = sorted({n for n, _ in self.scan.signatures})
        if not signed:
            rows.append("No tool signatures. Check tool numbers manually.")
        elif not self.catalog_supplied:
            rows.append("No tool library supplied. Tool definitions unchecked.")
        else:
            for title, numbers in (
                ("Signed tools", signed),
                ("Missing", self.missing),
                ("Different", self.mismatched),
            ):
                if numbers:
                    rows.append(title + ": " + ", ".join(f"T{n}" for n in numbers))
        rows.append("Static advisory only. Motion, offsets and execution order unchecked.")
        return "\n".join(rows)


def inspect_import(text, mode, tools=None):
    parsed = scan(text)
    missing, different = set(), set()
    if tools is not None:
        known = {t.number: t for t in tools}
        for number, digest in set(parsed.signatures):
            if number not in known:
                missing.add(number)
            elif signature(known[number]) != digest:
                different.add(number)
    return ImportReview(
        Units(mode), parsed, tuple(sorted(missing)), tuple(sorted(different)), tools is not None
    )


def review(text, mode, tools):
    return inspect_import(text, mode, tools).warnings()


def add(tools, tool):
    if tool.number <= 0 or any(t.number == tool.number for t in tools):
        raise ValueError("Choose an unoccupied tool number")
    return (*tools, tool)


def renumber(tools, old, new):
    if old == new:
        return tools
    if not any(t.number == old for t in tools):
        raise ValueError("Tool absent")
    return add(
        tuple(t for t in tools if t.number != old),
        replace(next(t for t in tools if t.number == old), number=new),
    )


def sync_diagnostic(axis, move, tracking_fault):
    if tracking_fault and axis in ("X", "Z"):
        return f"{axis} axis cannot keep up with spindle synchronization at {move}. Reduce programmed spindle speed."
    return f"Synchronization unverified at {move}. Check spindle index, at-speed signal and controller diagnostics."
