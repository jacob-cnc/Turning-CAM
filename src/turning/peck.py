"""Stationary chip breaking on profile rough feeds. All distances are physical mm."""

from dataclasses import replace

from .cancellation import checkpoint
from .domain import Strategy
from .kernel import EPS
from .stock import Rejected


def rough_pecks(op, stage, commands):
    """Split only the primary feed of each pass, carrying distance through contour joins."""
    interval = op.rough_peck
    contour = stage.startswith("contour-") or (
        op.strategy == Strategy.CONTOUR and stage.startswith("correction-")
    )
    if (
        not interval
        or not contour
        and not stage.startswith(("rough-", "z-", "x-", "level-", "face-rough-", "exit-"))
    ):
        return commands
    positions = []
    for i, cmd in enumerate(commands):
        if cmd.label in ("cut", "contour surface", "contour entry"):
            positions.append(i)
            if not contour:
                break
        elif positions:
            break
    if not positions:
        return commands
    first, last = positions[0], positions[-1]
    total = sum(commands[i].path.length for i in positions)
    if total <= interval + EPS:
        return commands
    if total / interval > 10001:
        raise Rejected("Too many chip pauses in one pass. Increase the rough peck length.")
    seconds = 150.0 / op.rough.rpm
    result = list(commands[:first])
    station = 1
    distance = 0.0
    for cmd in commands[first : last + 1]:
        edge = cmd.path
        end = distance + edge.length
        start = 0.0
        while station * interval < total - EPS and station * interval <= end + EPS:
            checkpoint()
            gap = end - station * interval
            stop = 1.0 if gap <= EPS else (station * interval - distance) / edge.length
            result.append(replace(cmd, path=edge.portion(start, stop), dwell=seconds))
            start = stop
            station += 1
        if start < 1:
            result.append(cmd if not start else replace(cmd, path=edge.portion(start, 1)))
        distance = end
    return result + list(commands[last + 1 :])
