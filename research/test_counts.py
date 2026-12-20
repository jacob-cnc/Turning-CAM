"""Small live controls for the paired rough-stock study."""

import pytest

from turning.domain import Strategy
from turning.examples import journal

from .counts import compare


@pytest.mark.parametrize("strategy", [Strategy.CONTOUR, Strategy.X, Strategy.Z])
def test_count_doubling_journal(strategy):
    pair = compare(journal(), strategy, 2)
    assert pair["boundary_mm"] <= 0.0005
    assert pair["more_at_base_mm2"] == pair["more_at_double_mm2"] == 0
    for row, count in [(pair["base"], 2), (pair["double"], 4)]:
        assert row["count"] == count
        assert row["replay_mm"] <= 0.0005
        assert row["unmeasured"] == 0
        # This example includes its own counted facing stage before the profile.
        assert row["strokes"] == 2 * count + int(strategy != Strategy.CONTOUR)
        if strategy == Strategy.CONTOUR:
            assert row["advisories"] > 0
