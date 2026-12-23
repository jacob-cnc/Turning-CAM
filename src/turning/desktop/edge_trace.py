"""Display-only pass boundaries. Geometry stays in physical Z + iR millimetres."""
from itertools import pairwise

from PySide6.QtGui import QPainterPath

from turning import kernel as k


def generated_edges(before, after):
    """Keep only new boundary intervals, including partial overlaps on a land."""
    if before is after:
        return
    prior = [edge for loop in k.loops(before) for edge in loop]
    for loop in k.loops(after):
        for edge in loop:
            spans = []
            for old in prior:
                if (old.center is None) != (edge.center is None):
                    continue
                if old.center is not None and abs(old.center - edge.center) > k.EPS:
                    continue
                if edge.center is None and abs((old.tangent(0) / edge.tangent(0)).imag) > 1e-8:
                    continue
                spans.append(old)
            cuts = {0.0, 1.0}
            for old in spans:
                for p in (old.a, old.b):
                    t = k.fraction(edge, p)
                    if t is not None:
                        cuts.add(t)
            for a, b in pairwise(sorted(cuts)):
                if abs(edge.point(b) - edge.point(a)) <= k.EPS:
                    continue
                mid = edge.point((a + b) / 2)
                if not any(k.fraction(old, mid) is not None for old in spans):
                    yield edge if a == 0 and b == 1 else edge.portion(a, b)


def new_surface(before, after):
    from turning.desktop.scene import path

    trace = QPainterPath()
    for edge in generated_edges(before, after):
        trace.addPath(path([edge]))
    return trace


class PassTrace:
    """One evolving boundary per feed sequence. Freeze it on the next rapid."""

    def __init__(self, history, hidden=()):
        self.hidden = hidden
        self.history = history
        self.completed = QPainterPath()
        self.start = self.cursor = 0

    def frame(self, index, shape):
        if index < 0:
            index += len(self.history)
        if index < self.start:
            self.completed = QPainterPath()
            self.start = self.cursor = 0
        while self.cursor <= index:
            rec = self.history[self.cursor]
            if self.cursor in self.hidden or not rec.command.feed_motion:
                if self.start < self.cursor:
                    self.completed.addPath(new_surface(self.history[self.start].before, rec.before))
                self.start = self.cursor + 1
            self.cursor += 1
        trace = QPainterPath(self.completed)
        if self.start <= index:
            trace.addPath(new_surface(self.history[self.start].before, shape))
        return trace
