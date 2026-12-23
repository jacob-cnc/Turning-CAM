"""In-memory operation boundaries for one desktop document. Never persisted."""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from . import kernel as k
from .stock import StockState

if TYPE_CHECKING:
    from .planner import Result


@dataclass(frozen=True, slots=True)
class Boundary:
    shape: k.Shape | None
    pose: complex | None
    barrier: bool
    moves: int
    events: int
    residuals: int
    ends: int
    faces: int
    skips: int

    @classmethod
    def capture(cls, b, ends):
        return cls(
            b.state.shape,
            b.pose,
            b.barrier,
            len(b.state.history),
            len(b.events),
            len(b.residuals),
            len(ends),
            len(b.face_schedules),
            len(b.rough_skips),
        )


def keys(fields):
    """Keep all validated fields by default. Transfers are always planned afresh."""
    data = fields.copy()
    operations = data.pop("operations")
    # Serialized values preserve signed zero and distinguish enum and raw inputs
    # through the validation already performed by the planner.
    tools = {t["number"]: json.dumps(t) for t in data.pop("tools")}
    profiles = {p["id"]: json.dumps(p) for p in data.pop("profiles")}
    for name in ("change_position", "changes", "park"):
        del data[name]
    setup = json.dumps(data)
    for op in operations:
        yield (
            setup,
            json.dumps(op),
            profiles.get(op["profile"]),
            tuple(tools[s["tool"]] for s in (op["rough"], op["finish"]) if s),
        )


@dataclass(frozen=True, slots=True)
class Prefix:
    raw: "Result"
    identities: tuple
    boundaries: tuple[Boundary, ...]

    def restore(self, b, identities, ends, ranges):
        # Never take strokes from the routed plan. Transfers can change even
        # before a modified operation, including the outgoing side of a change.
        count = 0
        for old, new in zip(self.identities, identities, strict=False):
            if old != new:
                break
            count += 1
        if not count:
            return []
        last = self.boundaries[count - 1]
        raw = self.raw
        ranges.extend(raw.stroke_ranges[:count])
        ends.extend(raw.end_stock[: last.ends])
        b.state = StockState(last.shape, raw.stock.history[: last.moves])
        b.pose = last.pose
        b.barrier = last.barrier
        b.strokes.extend(raw.strokes[: ranges[-1][1]])
        b.events.extend(raw.events[: last.events])
        b.residuals.extend(raw.residuals[: last.residuals])
        b.face_schedules.extend(raw.face_schedules[: last.faces])
        b.rough_skips.extend(raw.rough_skips[: last.skips])
        return list(self.boundaries[:count])
