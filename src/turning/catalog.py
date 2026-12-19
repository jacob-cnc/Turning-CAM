"""Operator-managed geometry snapshots. The format cannot represent offsets."""

import json
from dataclasses import dataclass, replace

from .controller import add, signature
from .domain import Family, Job, Kind, Stock, Tool
from .storage import _convert, _unique, checked
from .tooling import mount


@dataclass(frozen=True)
class Catalog:
    tools: tuple[Tool, ...]
    schema: str = "turning-tools-1"
    units: str = "mm"


def validate(c):
    if c.schema != "turning-tools-1" or c.units != "mm":
        raise ValueError("Expected millimeter tool catalog v1")
    checked(Job(Stock(1, -1, 0), c.tools, (), ()))
    for t in c.tools:
        if t.kind not in (Kind.DRILL, Kind.TAP):
            mount(t)
    return c


def encode(tools):
    c = validate(Catalog(tuple(sorted(tools, key=lambda t: t.number))))
    return (
        json.dumps(
            _convert(Catalog, c, "tools", False),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )


def decode(text):
    return validate(
        _convert(Catalog, json.loads(text, object_pairs_hook=_unique), "tools", True)
    ).tools


def status(project, tool):
    for other in project:
        if other.number == tool.number:
            return "same" if signature(tool) == signature(other) else "occupied"
    return "available"


def import_one(job, tool, number):
    return replace(job, tools=transfer(job.tools, (tool,), {tool.number: number}))


# These specific references use published values. Other vendors can differ.
INSERT_DATA = {
    "CNMG 12 04 08-MF 2220": (12.7, 80, 0.7938),
    "DCMT 11 T3 04-UM 235": (9.525, 55, 0.3969),
}


def transfer(destination, source, assignments):
    """Stage an additive transfer. Omitted source numbers are skipped."""
    source_by_number = {t.number: t for t in validate(Catalog(tuple(source))).tools}
    merged = tuple(destination)
    for old, new in assignments.items():
        if type(old) is not int or old not in source_by_number:
            raise ValueError("Choose an existing source tool")
        if type(new) is not int or new <= 0:
            raise ValueError("Enter a positive destination T number")
        if any(t.number == new for t in merged):
            raise ValueError(f"T{new} already occupied. Choose another number.")
        merged = add(merged, replace(source_by_number[old], number=new))
    return validate(Catalog(merged)).tools


def reconcile_append(job, other, assignments):
    """Remap incoming typed references exactly once. Handwritten blocks stay literal."""
    from .transfers import renumber_changes

    conflicts = {t.number for t in other.tools if status(job.tools, t) == "occupied"}
    if conflicts != set(assignments):
        raise ValueError("Resolve every occupied tool number before appending")
    tools = transfer(job.tools, other.tools, assignments)
    reserved = {t.number for t in other.tools if t.number not in conflicts}
    if reserved.intersection(assignments.values()):
        raise ValueError("Destination is reserved by another tool in the incoming project")
    mapped = {t.number: t for t in tools}

    def remap(c):
        return replace(c, tool=assignments[c.tool]) if c and c.tool in assignments else c

    return checked(
        replace(
            other,
            changes=renumber_changes(other, assignments),
            tools=tuple(
                mapped[assignments[t.number]] if t.number in assignments else t for t in other.tools
            ),
            operations=tuple(
                replace(op, rough=remap(op.rough), finish=remap(op.finish))
                for op in other.operations
            ),
        )
    )


def changed_fields(left, right):
    from dataclasses import fields

    return tuple(
        f.name
        for f in fields(Tool)
        if f.name not in {"number", "name"} and getattr(left, f.name) != getattr(right, f.name)
    )


def advisories(job, reference):
    """Compare only referenced program definitions. No execution gates."""
    used = {
        c.tool
        for op in job.operations
        if op.family != Family.BLOCK
        for c in (op.rough, op.finish)
        if c
    }
    by_number = {t.number: t for t in reference}
    notes = {}
    for t in job.tools:
        if t.number not in used:
            continue
        other = by_number.get(t.number)
        if other is None:
            notes[t.number] = "Missing from snapshot"
        elif diff := changed_fields(t, other):
            notes[t.number] = "Check " + ", ".join(key.replace("_", " ") for key in diff)
    return notes


def write_snapshot(path, tools):
    content = encode(tools)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


def tool_fields(kind):
    """Applicable inputs shared by editing and comparison."""
    keys = {"name", "number", "kind", "q"}
    if kind == Kind.TAP:
        return keys | {"width", "length", "tap_pitch", "tap_pilot", "tap_lead", "tap_left"}
    if kind != Kind.DRILL:
        keys.add("nose")
    if kind in (Kind.BUTTON, Kind.ID_BUTTON):
        keys.add("cutting_arcs")
    if kind in (Kind.TURN, Kind.BORE):
        keys.update(("ic", "included", "mount", "primary", "secondary"))
    if kind in (Kind.BORE, Kind.ID_BLADE, Kind.ID_BUTTON):
        keys.update(("bar_diameter", "projection", "length"))
    if kind in (Kind.BLADE, Kind.ID_BLADE, Kind.FACE_BLADE):
        keys.update(("lateral", "width", "length"))
    if kind == Kind.DRILL:
        keys.update(("width", "tip_angle", "length"))
    return keys
