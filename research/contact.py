"""Independent travel measurements. Never used for motion generation."""

from turning import kernel as k
from turning.planner import crossings


def stations(removed, tool):
    """Candidate ordinates for extrema of part x(y) minus leading tool x(y)."""
    for c in (*removed, *tool):
        yield c.a.imag
        yield c.b.imag
        if c.center is not None:
            radius = abs(c.a - c.center)
            yield c.center.imag - radius
            yield c.center.imag + radius
    # Between endpoints and circle extrema, equal slopes are the only
    # interior candidates. Extra stations are harmless after clipping.
    for a in removed:
        for b in tool:
            if a.center is not None and b.center is not None:
                r = abs(a.a - a.center)
                for s in (abs(b.a - b.center), -abs(b.a - b.center)):
                    if abs(s - r) > 1e-12:
                        yield (s * a.center.imag - r * b.center.imag) / (s - r)
            elif (a.center is None) != (b.center is None):
                line, arc = (a, b) if a.center is None else (b, a)
                dy = abs(arc.a - arc.center) * line.tangent(0).real
                yield arc.center.imag + dy
                yield arc.center.imag - dy


def points(edges, y):
    for e in edges:
        # Preserve endpoints at tangency and along constant-y segments.
        for p in (e.a, e.b):
            if abs(p.imag - y) < 1e-10:
                yield p.real
        yield from crossings(e, y)


def engagement(record):
    """For straight convex translation, first contact is continuous across
    each connected component. Project its range, then union the intervals.
    Curved trajectories contribute an explicit uncertainty interval.
    """
    path = record.command.path
    if not k.faces(record.removed):
        return 0.0, 0.0
    if path.center is not None:
        return 0.0, path.length

    def aligned(e):
        rot = path.tangent(0).conjugate()
        return k.Curve(e.a * rot, e.b * rot, None if e.center is None else e.center * rot, e.sweep)

    tool = tuple(aligned(e) for e in record.command.tool.insert.outline())
    intervals = []
    for face in k.faces(record.removed):
        boundary = tuple(aligned(e.translate(-path.a)) for e in k.boundary(face))
        times = []
        for y in set(stations(boundary, tool)):
            leading = max(points(tool, y), default=None)
            if leading is not None:
                times.extend(x - leading for x in points(boundary, y))
        if not times or min(times) < -0.001 or max(times) > path.length + 0.001:
            raise ValueError("First contact outside stroke")
        intervals.append((max(0, min(times)), min(path.length, max(times))))
    total = tail = 0.0
    for a, b in sorted(intervals):
        total += max(0, b - max(a, tail))
        tail = max(b, tail)
    return total, total
