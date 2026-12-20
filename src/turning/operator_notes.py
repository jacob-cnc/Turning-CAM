"""Readable review notes derived from planned operations, without free-form code."""

from .domain import Family, Strategy
from .planner import operation_ranges


def headings(result):
    for number, (op, (first, stop)) in enumerate(operation_ranges(result), 1):
        family = op.family.value.capitalize()
        if op.family in (Family.PROFILE, Family.GROOVE, Family.RELIEF, Family.THREAD):
            side = "ID" if op.internal else "OD"
            if op.face and op.family in (Family.GROOVE, Family.RELIEF):
                side = "Face"
            family = f"{side} {op.family.value}"
        elif op.family == Family.PART:
            family = "Part off"
        for s in result.strokes[first:stop]:
            stage = stage_name(s, op)
            yield f"(Toolpath {number} - {family}" + (f" - {stage}" if stage else "") + ")"


def stage_name(stroke, op):
    if stroke.transfer:
        return {
            "change in": "Move from tool station",
            "change out": "Move to tool change",
            "park": "Move to final park",
        }[stroke.transfer]
    parts = stroke.key.removeprefix(op.id + "/").split("/")
    key = parts[-1]
    if stroke.cycle:
        return "Peck drill"
    if parts[0] == "cleanup" and op.count and op.strategy == Strategy.Z:
        return f"Rough pass {op.count} - Rough cleanup"
    if key == "cleanup":
        return "Rough cleanup"
    if key == "face-finish":
        return "Finish face"
    label, _, count = key.rpartition("-")
    if not count.isdecimal():
        return ""
    if op.family == Family.THREAD and label == "pass" and len(parts) > 1:
        start = parts[-2].removeprefix("start-")
        if start.isdecimal():
            return f"Start {start} pass {count}"
    if label == "finish" and op.family == Family.PROFILE and int(count) > op.finish_passes:
        return f"Spring pass {int(count) - op.finish_passes}"
    if label in ("z", "x"):
        return f"Rough pass {count} along {label.upper()}"
    name = {
        "rough": "Rough pass",
        "contour": "Contour roughing",
        "exit": "Rough pass",
        "face-rough": "Rough face",
        "face-finish": "Finish face",
        "finish": "Finish pass",
        "correction": "Extra roughing pass",
    }.get(label)
    return f"{name} {count}" if name else ""


def motion_note(cmd):
    notes = {
        "position": "Position tool",
        "change in": "Move to approach",
        "change out": "Move to tool station",
        "park": "Park tool",
        "approach": "Approach",
        "withdraw": "Retract",
        "diagonal retract": "Diagonal retract at feed",
        "link": "Link to next pass",
        "return": "Retract",
        "feed return": "Retract at feed",
        "chip break": "Break chip",
        "infeed": "Thread infeed",
        "local exit": "Exit cut",
        "contour withdrawal": "Leave contour",
    }
    if cmd.label in notes:
        return notes[cmd.label]
    if cmd.label == "cut":
        if cmd.path.center is not None:
            return "Follow arc"
        if cmd.path.a.imag == cmd.path.b.imag:
            return "Feed along Z"
        if cmd.path.a.real == cmd.path.b.real:
            return "Feed along X"
        return "Feed on slope"
    return ""
