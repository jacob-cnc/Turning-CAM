"""Stationary chip breaking on profile rough feeds. All distances are physical mm."""

from dataclasses import replace
from itertools import groupby

from .cancellation import checkpoint
from .kernel import EPS
from .stock import Rejected


def rough_pecks(op, stage, commands):
    """Carry the interval through rough profile joins and restart after each pull-away."""
    interval = op.rough_peck
    trace = stage == "cleanup" or stage.startswith(("contour-", "correction-"))
    primary = stage.startswith(("rough-", "z-", "x-", "level-", "face-rough-", "exit-"))
    if not interval or not (trace or primary):
        return commands

    def cutting(cmd):
        # Restricted recess traces share the finish path builder. The stage
        # check above excludes actual finishing and spring passes.
        return cmd.label in (
            "cut",
            "contour surface",
            "contour entry",
            "finish surface",
            "finish entry",
        )

    if not trace:
        for i, cmd in enumerate(commands):
            if cutting(cmd):
                return [
                    *commands[:i],
                    *_split([cmd], interval, op.rough.rpm, 10000),
                    *commands[i + 1 :],
                ]
        return commands

    result = []
    remaining = 10000
    for active, group in groupby(commands, cutting):
        run = list(group)
        if not active:
            result.extend(run)
            continue
        steps = _split(run, interval, op.rough.rpm, remaining)
        remaining -= sum(bool(cmd.dwell) for cmd in steps)
        result.extend(steps)
    return result


def _split(commands, interval, rpm, remaining):
    total = sum(cmd.path.length for cmd in commands)
    if total <= interval + EPS:
        return commands
    if total > (remaining + 1) * interval + EPS:
        raise Rejected("Too many chip pauses in one pass. Increase the rough peck length.")
    seconds = 150.0 / rpm
    result = []
    station = 1
    distance = 0.0
    for cmd in commands:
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
    return result
