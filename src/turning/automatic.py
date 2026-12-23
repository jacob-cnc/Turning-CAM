"""Temporary roughing partitions for OD profiles with recesses or rising shoulders."""

from dataclasses import replace
from itertools import pairwise

from . import kernel as k
from .domain import Division, Point, Role, Vertex
from .geometry import resolve
from .longitudinal import limits


def pockets(profile, radius):
    """Find falling and rising walls between lands, excluding the stock return."""
    vertices = [v for v in profile.vertices if v.role == Role.CONTOUR]
    if vertices and abs(vertices[-1].point.r - radius) <= k.EPS:
        vertices.pop()
    lip = shoulder = None
    for a, b in pairwise(vertices):
        if b.point.z > a.point.z + k.EPS:
            return ()
    found = []
    for a, b in pairwise(vertices):
        delta = b.point.r - a.point.r
        if shoulder and delta <= k.EPS:
            found.append((lip, shoulder))
            lip = shoulder = None
        if delta < -k.EPS and lip is None:
            lip = a
        elif delta > k.EPS and lip:
            shoulder = b
    if shoulder:
        found.append((lip, shoulder))
    return found


def transitions(profile, radius):
    """Split rising tapers at both lands and steps at the outer corner."""
    path = [v for v in profile.vertices if v.role == Role.CONTOUR]
    if path:
        path.insert(0, profile.vertices[profile.vertices.index(path[0])-1])
    if path and abs(path[-1].point.r - radius) <= k.EPS:
        path.pop()
    if any(b.point.z > a.point.z + k.EPS or b.point.r < a.point.r - k.EPS
           for a, b in pairwise(path)):
        return []
    walls = []
    for a, v, b in zip(path, path[1:], path[2:]):
        if v.center or b.center or v.point.z <= path[-1].point.z + k.EPS:
            continue
        left = abs(v.point.r - a.point.r) <= k.EPS
        right = abs(b.point.r - v.point.r) <= k.EPS
        if left != right and v.point.z > b.point.z + k.EPS:
            walls.append(v)
    return walls


def partition(profile, op, radius):
    spans = pockets(profile, radius)
    walls = [] if spans or op.count else transitions(profile, radius)
    if not spans and not walls:
        return
    original = resolve(profile)
    # Explicit subsets keep their exact machining permissions.
    original.select(op.zones)
    if op.zones is not None and set(op.zones) != set(original.zones):
        return
    vertices = list(profile.vertices)
    divisions = []
    anchors = {}
    for lip, shoulder in spans:
        if lip.point.z - shoulder.point.z <= k.EPS:
            return
        walls.extend((lip, shoulder))
    for end in walls:
        if end.id in anchors:
            continue
        z = end.point.z
        pos = complex(z, radius)
        anchor = next((v for v in vertices if abs(v.point.zx - pos) <= k.EPS), None)
        if anchor is None:
            for i, v in enumerate(vertices):
                a = vertices[i - 1].point
                if (
                    v.role == Role.BOUNDARY
                    and v.center is None
                    and abs(a.r - radius) <= k.EPS
                    and abs(v.point.r - radius) <= k.EPS
                    and min(a.z, v.point.z) < z < max(a.z, v.point.z)
                ):
                    anchor = Vertex(
                        Point(z, radius),
                        Role.BOUNDARY,
                        id=f"auto-stock-{i}-{end.id}",
                    )
                    vertices.insert(i or len(vertices), anchor)
                    break
        if anchor is None or anchor.id == end.id:
            return
        anchors[end.id] = anchor
        divisions.append(Division(end.id, anchor.id, f"wall-{end.id}"))
    for lip, shoulder in spans:
        divisions.append(Division(lip.id, shoulder.id, f"span-{lip.id}"))
    virtual = replace(profile, vertices=tuple(vertices), divisions=tuple(divisions))
    region = resolve(virtual)
    if (
        len(region.zones) != len(divisions) + 1
        or k.symmetric_area(original.section, region.section) > k.EPS**2
    ):
        return

    def priority(key):
        _, front, outer = limits(region.zones[key], 1)
        return -round(front, 8), -outer

    order = tuple(sorted(region.zones, key=priority))
    return virtual, replace(op, zones=None, rough_zone_order=order)


def try_zones(builder, op, profile):
    """Plan on a private copy. Rejected temporary walls cannot leave partial cuts."""
    from copy import copy

    from .longitudinal import plan

    try:
        candidate = partition(profile, op, builder.job.stock.diameter / 2)
        if candidate is None:
            return
        virtual, planned = candidate
        trial = copy(builder)
        # StockState and its history are immutable. Each accumulator is local.
        for name in ("strokes", "face_schedules", "rough_skips", "residuals", "events"):
            setattr(trial, name, list(getattr(builder, name)))
        if planned.face:
            trial.outside(planned, virtual)
        else:
            plan(trial, planned, virtual, rising=not pockets(profile, builder.job.stock.diameter / 2))
        return trial, planned
    except k.GeometryError:
        # Ambiguous splits, already cleared stages or a blocked approach:
        # run the unpartitioned planner with all original checks and scope.
        return None
