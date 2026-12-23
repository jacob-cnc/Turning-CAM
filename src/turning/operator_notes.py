"""Readable review notes derived from planned operations, without free-form code."""

from .domain import Family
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
        if op.rough_zone_order:
            from .geometry import resolve
            profile = next(p for p in result.job.profiles if p.id == op.profile)
            last_zone = tuple(resolve(profile).zones).index(op.rough_zone_order[-1]) + 1
        regions = {}
        stepped = any(s.key.startswith(op.id + "/z-") for s in result.strokes[first:stop])
        for s in result.strokes[first:stop]:
            stage = stage_name(s, op)
            if op.family == Family.PROFILE and op.rough and not s.transfer:
                component = s.key.removeprefix(op.id + "/").split("/")[0]
                if component.startswith("zone-"):
                    if op.rough_zone_order:
                        stage = f"Zone {component[5:]} - {stage}"
                    else:
                        number_in_order = regions.setdefault(component, len(regions) + 1)
                        if stepped:
                            stage = stage.replace("Recess roughing", "Rough pass").removesuffix(" stroke 1")
                        stage = f"Front to back - Auto region {number_in_order} - {stage}"
                elif component.startswith(("rough-", "exit-", "z-", "level-", "x-", "contour-")):
                    if op.rough_zone_order:
                        stage = f"Zone {last_zone} and remaining stock - {stage}"
                    elif regions:
                        label = f"Auto region {len(regions)+1}" if stepped else "Remaining stock"
                        stage = f"Front to back - {label} - {stage}"
                    elif op.strategy.value == "Z" and not op.internal:
                        order = "Front to back" if op.front_to_back else "By depth"
                        stage = f"{order} - {stage}"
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
    if "cleanup" in parts:
        return "Cleanup pass"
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
    if label == "stroke" and len(parts) > 1 and parts[-2].startswith("level-"):
        return f"Recess roughing {parts[-2][6:]} stroke {count}"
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
        "X preload": "Feed to entry X",
        "diagonal retract": "Diagonal retract at feed",
        "link": "Link to next pass",
        "return": "Retract",
        "local entry": "Feed to entry X",
        "entry": "Feed in",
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
