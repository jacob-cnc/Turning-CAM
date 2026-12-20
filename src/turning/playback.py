"""Nominal motion clock. No controller timing or machine dynamics."""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate

RAPID_MM_MIN = 1500.0
TIME_BASIS = (
    f"Programmed feed, RPM and synchronized lead. Rapids assume {RAPID_MM_MIN:g} mm/min. "
    "Includes rough peck pauses. Excludes acceleration, spindle delays, manual tool changes, waits and custom blocks."
)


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
    pauses: tuple[float, ...] = ()

    @classmethod
    def build(cls, result):
        history = result.stock.history
        durations, tools, pauses = [], [], []
        for stroke in result.strokes:
            if stroke.first != len(tools):
                raise ValueError("Discontinuous playback history")
            for i in range(stroke.first, stroke.stop):
                command = history[i].command
                durations.append(seconds(command, stroke.settings) + command.dwell)
                pauses.append(command.dwell)
                tools.append(stroke.settings.tool)
        if len(history) != len(tools):
            raise ValueError("Unmapped playback movement")
        return cls(tuple(accumulate(durations)), tuple(tools), tuple(pauses) if any(pauses) else ())

    def duration(self, stroke):
        """Seconds of modeled motion in this half-open movement range."""
        start = self.ends[stroke.first - 1] if stroke.first else 0.0
        return self.ends[stroke.stop - 1] - start

    def locate(self, elapsed):
        if elapsed >= self.ends[-1]:
            return len(self.ends) - 1, 1.0
        i = bisect_right(self.ends, elapsed)
        start = self.ends[i - 1] if i else 0.0
        arrival = self.arrival(i)
        if elapsed >= arrival:
            return i, 1.0
        return i, max(0, elapsed - start) / (arrival - start)

    def arrival(self, index):
        return self.ends[index] - (self.pauses[index] if self.pauses else 0)
