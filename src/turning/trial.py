"""Research-only one-layer exit. Never invoked for a normal roughing schedule."""

from dataclasses import replace
from math import pi

from . import kernel as k
from .finish import _fraction, selected_runs


def fragment(path, contact, previous, side):
    """Stay on one monotone authored fragment and clip exactly at the last level."""
    from .planner import crossings

    for edge in path:
        start = _fraction(edge, contact)
        if start is None or start >= 1 or abs(edge.sweep) > pi / 2 + k.EPS:
            continue
        # For an arc of at most a quadrant, endpoint tangents in the same
        # quadrant bound every tangent between them.
        if any(
            t.real > k.EPS or side * t.imag < -k.EPS for t in (edge.tangent(start), edge.tangent(1))
        ):
            continue
        end = 1.0
        if side * edge.b.imag > previous + k.EPS:
            hits = (
                _fraction(edge, complex(z, side * previous))
                for z in crossings(edge, side * previous)
            )
            end = min((t for t in hits if t is not None and t > start), default=start)
        b = edge.point(end)
        if b.real >= contact.real - k.EPS or side * (b.imag - contact.imag) <= k.EPS:
            continue
        return edge.portion(start, end)
    return None


def candidate(state, commands, region, op, path, kept, extra, leave, previous):
    """Try replacing the radial withdrawal after a straight Z cut. Fail back to A."""
    side = -1 if op.internal else 1
    index = next((i for i, c in enumerate(commands) if c.label == "cut"), None)
    if index is None or index + 2 >= len(commands):
        return None
    cut = commands[index]
    contact = cut.path.b
    depth = previous - side * contact.imag
    if depth <= k.EPS:
        return None
    owners = region.contour_owners()
    zones = region.zones if op.zones is None else op.zones
    keys = tuple(key for key, owner in owners.items() if owner in zones)
    try:
        runs = selected_runs(region.profile, keys, path, side, extra, require_all=False)
        part = fragment((edge for run in runs for edge in run), contact, previous, side)
        if part is None:
            return None
        lift, back = commands[index + 1 : index + 3]
        # Only the existing radial lift and axial clearance return can move.
        if (
            abs(lift.path.b.real - contact.real) > k.EPS
            or abs(back.path.b.imag - lift.path.b.imag) > k.EPS
            or side * lift.path.b.imag <= side * part.b.imag + k.EPS
        ):
            return None
        turn = complex(part.b.real, lift.path.b.imag)
        follow = replace(cut, path=part, label="local exit")
        trial = [
            follow,
            replace(lift, path=k.Curve(part.b, turn)),
            replace(back, path=k.Curve(turn, back.path.b)),
            *commands[index + 3 :],
        ]
        prefix = commands[: index + 1]
        stock = state.apply(prefix)
        ordinary = stock.apply(commands[index + 1 :])
        changed = stock.apply(trial)
        if not k.faces(changed.history[len(stock.history)].removed):
            return None
        if not k.faces(k.subtract(ordinary.shape, changed.shape)):
            return None
        removed = k.subtract(stock.shape, changed.shape)
        if k.faces(k.subtract(removed, k.offset(kept, leave + depth))):
            return None
        return [*prefix, *trial]
    except k.GeometryError:
        return None
