"""Decode and resweep the actual formatted control path, never execute controller code."""

from dataclasses import dataclass, replace

from . import kernel as k
from .geometry import stock_face
from .post import decode, verify
from .stock import StockState


@dataclass(frozen=True)
class Evidence:
    movement_count: int
    max_path_bound_mm: float
    max_shape_tolerance_mm: float
    difference_mm2: float | None
    limitation: str = ""


def replay(result, listing):
    bound = verify(result, listing)
    original = result.stock.history
    worst = max((k.tolerance(r.after) for r in original), default=0.0)
    if result.events or any(rec.command.sync for rec in original):
        return Evidence(
            len(original),
            bound,
            worst,
            None,
            "Block or synchronization intent requires separate verification",
        )
    s = StockState(stock_face(result.job.stock))
    for row, rec in zip(decode(listing.text), original, strict=True):
        n, _, _, _, path = row
        cmd = rec.command
        decoded = replace(cmd, path=path.translate(-cmd.tool.control))
        try:
            s = StockState(s.shape).apply([decoded])
            worst = max(worst, k.tolerance(s.shape))
            if bool(k.faces(s.history[-1].removed)) != bool(k.faces(rec.removed)):
                raise k.GeometryError("Air/contact classification changed")
        except k.GeometryError as exc:
            raise k.GeometryError(f"Replay line {n} failed. {exc}") from exc
    # Area alone cannot distinguish a narrow, deep sliver. Require absence
    # of any surviving discrepancy face at the kernel's resolution.
    for a, b in ((s.shape, result.stock.shape), (result.stock.shape, s.shape)):
        if k.faces(k.subtract(a, b)):
            raise k.GeometryError("Review path changed final stock")
    return Evidence(len(original), bound, worst, 0.0)
