"""Independent checks for curved cuts. No planned path or replay as reference."""

from math import pi

import pytest

from turning import kernel as k
from turning.examples import bushing
from turning.stock import Command, StockState
from turning.tooling import mount


@pytest.mark.parametrize("direction", [-1, 1])
def test_button_compound_stock_and_partial_frames(direction):
    # From the front face, bore a 5 mm land, tangent quarter turn and
    # 2 mm shoulder. The swept tube has no overlap and only one end cap
    # inside the blank. Its area depends on true travel, never chord length.
    blank = k.box(-12, 0, 0, 16)
    tool = mount(bushing().tools[0])
    r = 0.4
    elbow = -5 + 8j
    center = elbow + direction * 3j
    tip = center - 3
    commands = [
        Command(k.Curve(1 + 8j, elbow), tool, blank),
        Command(k.Curve.rotate(elbow, center, -direction * pi / 2), tool, blank),
        Command(k.Curve(tip, tip + direction * 2j), tool, blank),
    ]
    result = StockState(blank).apply(commands)
    cumulative = -1
    for rec, length in zip(result.history, (6, 3 * pi / 2, 2), strict=True):
        for t in (0.25, 0.5, 0.875, 1):
            traveled = cumulative + t * length
            expected = 192 - (2 * r * traveled + pi * r * r / 2)
            assert k.area(rec.frame(t)) == pytest.approx(expected, abs=1e-8)
        cumulative += length
    repeated = result.apply(commands)
    assert all(not k.faces(rec.removed) for rec in repeated.history[3:])


def _separation(point, core):
    """Nearest point on an unrounded convex insert, using segment projections."""
    if len(core) == 1:
        return point - core[0]
    outside = False
    nearest = None
    for a, b in zip(core, core[1:] + core[:1], strict=True):
        local = (point - a) / (b - a)
        outside |= local.imag < 0
        difference = point - a - (b - a) * min(1, max(0, local.real))
        if nearest is None or abs(difference) < abs(nearest):
            nearest = difference
    return nearest if outside else 0j


def _occupied(body, point, path):
    """Bound a fixed point against continuous translation, without kernel operations.

    At mid-travel the closest core point supplies a separating plane. The
    projection of the endpoint chord plus a sagitta bound encloses all motion
    on the interval. Subdivide only if that plane cannot rule out contact.
    """
    from cmath import rect

    center = path.center
    radius = abs(path.a - center) if center is not None else 0

    def visit(a, b, angle, depth):
        mid = (a + b) / 2 if center is None else center + (a - center) * rect(1, angle / 2)
        delta = _separation(point - mid, body.core)
        if abs(delta) < body.radius:
            return True
        normal = delta.conjugate() / abs(delta)
        reach = max(((end - mid) * normal).real for end in (a, b))
        # Linear interpolation error <= max acceleration / 8 on [0, 1].
        if abs(delta) - reach - radius * angle**2 / 8 > body.radius:
            return False
        assert depth < 32, "Probe touches the boundary, choose a strict interior/exterior point"
        return visit(a, mid, angle / 2, depth + 1) or visit(mid, b, angle / 2, depth + 1)

    return visit(path.a, path.b, path.sweep, 0)


@pytest.mark.parametrize("inside", [False, True])
def test_mounted_insert_compound_sweep_against_separation(inside):
    from turning.engagement import sweep
    from turning.examples import journal

    body = mount(bushing().tools[1] if inside else journal().tools[0]).insert
    sign = -1 if inside else 1
    arc = k.Curve.rotate(0j, sign * 8j, -sign * 2 * pi / 3)
    path = (k.Curve(5, 0), arc, k.Curve(arc.b, arc.b + 4 * arc.tangent(1)))
    volume = k.union(sweep(body, move) for move in path)
    # Probe both sides of every boundary piece, including concave transitions.
    # Also check a grid independent of which pieces the kernel returned.
    probes = {complex(x, y) for x in range(-10, 21, 3) for y in range(-25, 26, 4)}
    for edge in k.boundary(volume):
        for fraction in (0.25, 0.75):
            normal = 1j * edge.tangent(fraction)
            probes.update(edge.point(fraction) + d * normal for d in (-0.0004, 0.0004))
    for point in probes:
        expected = any(_occupied(body, point, c) for c in path)
        assert k.location(volume, point) == ("inside" if expected else "free"), point


def test_blended_bore_progressive_engagement():
    from turning.examples import blended_bore
    from turning.planner import generate

    result = generate(blended_bore())
    seen = set()
    for record in result.stock.history:
        cmd = record.command
        path = cmd.path
        if path.center is None or not k.faces(record.removed):
            continue
        seen.add(1 if path.sweep > 0 else -1)
        for t in (0.5, 1):
            stock = record.frame(t)
            partial = path.portion(0, t)
            active = 0
            for edge in k.boundary(stock):
                mid = edge.point(0.5)
                normal = edge.tangent(0.5) * 1j
                for d in (-0.0004, 0.0004):
                    point = mid + d * normal
                    if k.location(record.before, point) != "inside":
                        continue
                    cut = _occupied(cmd.tool.insert, point, partial)
                    active += int(cut)
                    assert k.location(stock, point) == ("free" if cut else "inside")
            assert active
    assert seen
