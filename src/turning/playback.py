"""Nominal motion clock. No controller timing or machine dynamics."""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate

RAPID_MM_MIN = 1500.0


def clock_text(seconds):
    minutes, s = divmod(int(seconds), 60)
    hours, m = divmod(minutes, 60)
    return f"{hours:02d}:{m:02d}:{s:02d}"


def seconds(command, settings):
    path = command.path
    if command.sync:
        rate = command.sync.distance(path) * settings.rpm
    elif command.feed_motion:
        rate = settings.feed * settings.rpm
    else:
        rate = RAPID_MM_MIN
    return 60 * path.length / rate


@dataclass(frozen=True)
class Timeline:
    ends: tuple[float, ...]
    tools: tuple[int, ...]

    @classmethod
    def build(cls, result):
        history = result.stock.history
        durations, tools = [], []
        for stroke in result.strokes:
            if stroke.first != len(tools):
                raise ValueError("Discontinuous playback history")
            for i in range(stroke.first, stroke.stop):
                durations.append(seconds(history[i].command, stroke.settings))
                tools.append(stroke.settings.tool)
        if len(history) != len(tools):
            raise ValueError("Unmapped playback movement")
        return cls(tuple(accumulate(durations)), tuple(tools))

    def locate(self, elapsed):
        if elapsed >= self.ends[-1]:
            return len(self.ends) - 1, 1.0
        i = bisect_right(self.ends, elapsed)
        start = self.ends[i - 1] if i else 0.0
        return i, max(0, elapsed - start) / (self.ends[i] - start)
