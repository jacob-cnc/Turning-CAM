"""Offline import advisories. No controller or tool-offset writes."""

import json
import re
from dataclasses import replace
from hashlib import sha256

from .domain import Kind, Tool, Units
from .storage import _convert


def signature(t: Tool):
    data = _convert(Tool, t, "tool", False)
    data.pop("name")
    if t.kind != Kind.TAP:
        for key in ("tap_pitch", "tap_pilot", "tap_lead", "tap_left"):
            data.pop(key)
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:20]


def program_units(text):
    clean = re.sub(r"\([^)]*\)|;[^\n]*", "", text)
    return {
        Units.IN if x == "20" else Units.MM
        for x in re.findall(r"G\s*0*(2[01])(?:\.0+)?(?![.\d])", clean, re.IGNORECASE)
    }


def review(text, mode, tools):
    warnings = []
    units = program_units(text)
    if len(units) > 1:
        warnings.append("Mixed program units. Review every unit transition.")
    elif units and mode not in units:
        warnings.append(
            f"Switch controller mode to {next(iter(units)).value} to match the program."
        )
    by_number = {t.number: t for t in tools}
    differs = set()
    # Review exports also contain literal block text after semicolons.
    # It cannot provide active tool signatures for the enclosing job.
    comments = "\n".join(line.partition(";")[0] for line in text.splitlines())
    for number, digest in re.findall(r"\(TC_TOOL T(\d+) [^()\n]* SIG([0-9a-f]{20})\)", comments):
        n = int(number)
        if n not in by_number or signature(by_number[n]) != digest:
            differs.add(n)
    if differs:
        names = ", ".join(f"T{n}" for n in sorted(differs))
        warnings.append(
            f"Program tool sync warning. {names} missing or mismatched. Motion uses program definitions. Review the library or regenerate the program."
        )
    return tuple(warnings)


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
