"""The roughing comparison must distinguish direct links from broken paths."""

from dataclasses import replace

import pytest

from turning.geometry import stock_face
from turning.planner import generate

from .cases import cases, variant
from .pilot import check_returns, metrics


def test_linked_bore_counts_only_actual_returns():
    job = variant(next(j for name, j in cases() if name == "floor"), "base", "C")
    result = generate(job)
    stats = metrics(result, "floor", stock_face(job.stock))
    assert stats["entries"] == 5
    assert stats["linked_passes"] == 4
    assert stats["returns"] == 1
    assert stats["motion_s"] == pytest.approx(stats["feed_s"] + stats["rapid_mm"] / 25)
    assert stats["missing_mm2"] == stats["overlap_mm2"] == 0

    strokes = result.strokes
    history = result.stock.history
    with pytest.raises(ValueError, match="front clearance"):
        check_returns(strokes, history, False)
    with pytest.raises(ValueError, match="final benchmark return"):
        check_returns(strokes[:-1], history[: strokes[-1].first], True)
    with pytest.raises(ValueError, match="stroke indices"):
        check_returns((strokes[0], *strokes[2:]), history, True)
    # An omitted positioning move cannot be hidden by renumbering the strokes.
    i = strokes[1].first
    modified = list(history)
    modified[i] = replace(history[i], command=history[i + 1].command)
    with pytest.raises(ValueError, match="benchmark movement"):
        check_returns(strokes, modified, True)


def test_audit_failure_is_not_a_planner_rejection(monkeypatch):
    from . import pilot

    def broken(*args):
        raise ValueError("Incomplete audit")

    job = next(cases())
    monkeypatch.setattr(pilot, "cases", lambda: [job])
    monkeypatch.setattr(pilot, "generate", lambda job: None)
    monkeypatch.setattr(pilot, "metrics", broken)
    with pytest.raises(ValueError, match="Incomplete audit"):
        pilot.run()
