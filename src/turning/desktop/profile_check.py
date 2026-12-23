"""Operator diagnostics. Only resolve() can approve a profile."""

from dataclasses import dataclass, replace
from itertools import combinations

from .. import kernel as k
from ..geometry import incoming, resolve
from .corners import owners


@dataclass(frozen=True)
class Issue:
    message: str
    vertices: tuple[int, ...] = ()
    edges: tuple[int, ...] = ()
    divisions: tuple[int, ...] = ()


def explain(profile, error):
    """Call only on failure. Keep diagnostic failures from hiding the primary error."""
    try:
        rows = owners(profile)
        labels = [v.id for v in profile.vertices if not v.corner]
        issue = _explain(profile, rows, labels) or Issue(str(error))
        return replace(
            issue,
            vertices=tuple(rows[i] for i in issue.vertices),
            edges=tuple(rows[i] for i in issue.edges),
        )
    except (ValueError, RuntimeError, OverflowError):
        return Issue(str(error))


def _explain(p, rows, labels):
    vs = p.vertices
    if len(vs) < 3:
        return Issue("Enter at least three distinct vertices.")
    ids = {}
    points = {}
    for i, v in enumerate(vs):
        name = f"Row {rows[i] + 1} ({labels[rows[i]]})"
        if v.id in ids:
            j = ids[v.id]
            return Issue(
                f"{name} repeats the ID in row {rows[j] + 1}. Give each vertex a unique ID.", (i, j)
            )
        if v.point.r < 0:
            return Issue(f"{name} has a negative diameter. Enter X at or above zero.", (i,))
        if v.point in points:
            j = points[v.point]
            if j == 0 and i == len(vs) - 1:
                return Issue(
                    f"{name} repeats {vs[0].id} in row 1. The wire closes automatically. Merge the closing row or remove it.",
                    (i, 0),
                )
            return Issue(
                f"{name} coincides with {labels[rows[j]]} in row {rows[j] + 1}. Move or remove the duplicate point.",
                (i, j),
            )
        ids[v.id] = i
        points[v.point] = i

    def label(i):
        if vs[i].corner:
            return f"break at {labels[rows[i]]}"
        return f"{labels[rows[i - 1]]} → {labels[rows[i]]}"

    curves = []
    for i, v in enumerate(vs):
        try:
            curves.append(incoming(p, i))
        except (ValueError, RuntimeError) as exc:
            help_text = (
                "Check the center or use Arc by radius." if v.center else "Separate the endpoints."
            )
            return Issue(
                f"Row {rows[i] + 1} · {label(i)}. {exc}. {help_text}", (i, (i - 1) % len(vs)), (i,)
            )
    try:
        k.face(curves)
    except (ValueError, RuntimeError) as exc:
        # Filter by analytic bounds before asking OCCT about individual pairs.
        boxes = []
        for c in curves:
            pts = tuple(k.curve_extrema(c))
            boxes.append(
                tuple(
                    (min(f(x) for x in pts), max(f(x) for x in pts))
                    for f in (lambda x: x.real, lambda x: x.imag)
                )
            )
        for i, j in combinations(range(len(vs)), 2):
            if any(
                a > d + k.EPS or c > b + k.EPS
                for (a, b), (c, d) in zip(boxes[i], boxes[j], strict=True)
            ):
                continue
            reason = k.edge_conflict(curves[i], curves[j])
            if reason:
                return Issue(
                    f"Edges {label(i)} and {label(j)} {reason}. Check rows {rows[i] + 1} and {rows[j] + 1} or reorder the vertices.",
                    edges=(i, j),
                )
        return Issue(f"Cannot close the wire. {exc}. Check edge lengths, order and enclosed area.")
    lines = []
    for i, d in enumerate(p.divisions):
        a, b = (labels[rows[ids[key]]] if key in ids else key for key in (d.start, d.end))
        tag = f"Division {i + 1} ({a} → {b})"
        if any(other.id == d.id for other in p.divisions[:i]):
            return Issue(
                f"{tag} repeats an earlier division ID. Enter a unique ID.", divisions=(i,)
            )
        for key in (d.start, d.end):
            if key not in ids:
                return Issue(
                    f"{tag} refers to missing vertex {key or '(blank)'}. Pick an existing ID.",
                    divisions=(i,),
                )
        if d.start == d.end:
            return Issue(f"{tag} needs two different endpoints.", (ids[d.start],), divisions=(i,))
        line = k.Curve(vs[ids[d.start]].point.zx, vs[ids[d.end]].point.zx)
        for j, other in enumerate(lines):
            if k.edge_conflict(line, other):
                return Issue(
                    f"{tag} conflicts with division {j + 1}. Choose endpoints that do not cross or overlap.",
                    divisions=(i, j),
                )
        for j, edge in enumerate(curves):
            if k.edge_conflict(line, edge):
                return Issue(
                    f"{tag} crosses or overlaps {label(j)}. Connect vertices through the interior.",
                    edges=(j,),
                    divisions=(i,),
                )
        try:
            resolve(replace(p, divisions=p.divisions[: i + 1]))
        except (ValueError, RuntimeError) as exc:
            return Issue(
                f"{tag}. {exc}. Choose two points that split one interior.", divisions=(i,)
            )
        lines.append(line)
    return None
