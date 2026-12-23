"""Translate editable intersections into the exact trimmed wire used by the planner."""

from dataclasses import replace

from ..geometry import corner_vertices


class BreakError(ValueError):
    def __init__(self, row, tip, error):
        self.row = row
        super().__init__(
            f"Row {row + 1} ({tip.id}) · corner break. {error}. Reduce the size or clear the break."
        )


def remap(lines, keys):
    return tuple(
        replace(d, start=keys.get(d.start, d.start), end=keys.get(d.end, d.end)) for d in lines
    )


def authored(profile):
    points = []
    breaks = {}
    aliases = {}
    for v in profile.vertices:
        if v.corner is None:
            points.append(v)
        else:
            if not points or len(points) - 1 in breaks:
                return profile, {}
            i = len(points) - 1
            points[i] = replace(points[i], point=v.corner.original)
            breaks[i] = (v.id, v.corner)
            aliases[v.id] = points[i].id
    if not breaks:
        return profile, {}
    draft = replace(profile, vertices=tuple(points), divisions=remap(profile.divisions, aliases))
    # An external edit may have changed the expanded wire. Never silently
    # replace its actual geometry with an inconsistent construction.
    try:
        if expand(draft, breaks) == profile:
            return draft, breaks
    except ValueError:
        pass
    return replace(profile, vertices=tuple(replace(v, corner=None) for v in profile.vertices)), {}


def expand(draft, breaks):
    if not breaks:
        return draft
    points = list(draft.vertices)
    aliases = {}
    for offset, (i, (key, spec)) in enumerate(sorted(breaks.items())):
        j = i + offset
        tip = points[j]
        try:
            if len(draft.vertices) < 3:
                raise ValueError("Enter both adjacent points")
            first, last = corner_vertices(
                points[j - 1],
                tip,
                points[(j + 1) % len(points)],
                spec.size,
                rounded=spec.rounded,
                used=set(),
            )
        except (ValueError, RuntimeError, OverflowError) as exc:
            raise BreakError(i, tip, exc) from exc
        points[j : j + 1] = [first, replace(last, id=key, corner=replace(spec, original=tip.point))]
        if spec.attach_end:
            aliases[tip.id] = key
    return replace(draft, vertices=tuple(points), divisions=remap(draft.divisions, aliases))


def owners(profile):
    result = []
    row = -1
    for v in profile.vertices:
        if v.corner is None:
            row += 1
        result.append(row)
    return result
