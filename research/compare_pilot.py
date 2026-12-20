"""Explicit long check against the reviewed four-strategy evidence, without writing it."""

import json
from pathlib import Path

import pytest

from .pilot import run


def test_full_roughing_pilot():
    source = Path(__file__).resolve().parents[1] / "evidence" / "roughing-pilot.json"
    expected = json.loads(source.read_text(encoding="utf8"))
    observed = run()
    assert len(expected) == 6 * 3 * 4
    assert observed.keys() == expected.keys()
    for key, row in expected.items():
        actual = observed[key]
        assert actual.keys() == row.keys(), key
        if "failed" in row:
            assert actual == row and actual["failed"] == "plan", key
            continue
        assert actual["overlap_mm2"] == actual["missing_mm2"] == 0, key
        assert actual["arcs"] == actual["posted_arcs"], key
        for field, value in row.items():
            if field == "plan_s":
                continue
            if isinstance(value, float) or field == "end_zr_mm":
                assert actual[field] == pytest.approx(value, rel=0, abs=1e-7), (key, field)
            else:
                assert actual[field] == value, (key, field)
