"""Offline import advisories. No controller or tool-offset writes."""

import json
import re
from dataclasses import dataclass, replace
from hashlib import sha256

from .domain import Kind, Tool, Units
from .storage import _convert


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


def scan(text):
    """Read literal words, never execute expressions, comments or subprograms."""
    units, signatures, uncertain, sync = [], [], set(), []
    for n, line in enumerate(text.splitlines(), 1):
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
                else:
                    uncertain.add(n)
            return " "

        raw = re.sub(r"\([^)]*\)?|;.*", comment, line)
        code = re.sub(r"[ \t]", "", raw).upper()
        # Skip named parameters and subroutine labels containing e.g. G21.
        code = re.sub(r"[#O]<[^>]*>", "!", code)
        for word in re.finditer(r"G(\+?[0-9]+(?:\.[0-9]*)?)?", code):
            literal = word[1]
            if literal is None:
                uncertain.add(n)
                continue
            whole, _, fraction = literal.partition(".")
            normalized = whole.lstrip("+0") or "0"
            if fraction.rstrip("0"):
                normalized += "." + fraction.rstrip("0")
            if normalized in ("20", "21"):
                units.append((n, Units.IN if normalized == "20" else Units.MM))
            if normalized in ("33", "33.1", "76"):
                sync.append((n, "G" + normalized))
    return Scan(tuple(units), tuple(signatures), tuple(sorted(uncertain)), tuple(sync))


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
        return tuple(warnings)

    def summary(self):
        rows = list(self.warnings()) or ["No conflicting unit or tool metadata found."]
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
