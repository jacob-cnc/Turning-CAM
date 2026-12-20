import re
from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Units
from turning.examples import journal, stepped, twin_start
from turning.planner import generate
from turning.post import decimal_word, deviation, draft, expand83, verify
from turning.replay import replay


@pytest.mark.parametrize("fn", [journal, stepped, twin_start])
def test_formatted_replay(fn):
    r = generate(fn())
    for u in Units:
        job = replace(r.job, units=u)
        plan = replace(r, job=job)
        listing = draft(plan)
        assert not re.search(r"\b[XZIKFRQP]-?\d+\.\d*0\b", listing.text)
        assert not re.search(r"\b[XZIKFRQP]-0(?=\s|\))", listing.text)
        evidence = replay(plan, listing)
        assert evidence.max_path_bound_mm < 0.000001
        assert evidence.max_shape_tolerance_mm < 0.0001
        if fn == twin_start:
            assert evidence.difference_mm2 is None
        else:
            assert evidence.difference_mm2 == 0


@pytest.mark.parametrize(
    "value,expected",
    [
        (10, "10"),
        (-100.0, "-100"),
        (3.125, "3.125"),
        (0.005, "0.005"),
        (-0.0, "0"),
        (-4e-13, "0"),
        (1e-12, "0.000000000001"),
        (1.2345678901234, "1.234567890123"),
    ],
)
def test_decimal_word(value, expected):
    assert decimal_word(value) == expected
    assert float(expected) == float(f"{value:.12f}")


def test_arc_bound():
    c = k.Curve.rotate(2, 0, 2 * pi - 1e-5)
    d = k.Curve.rotate(2 + 0.000002j, 0, 2 * pi - 2e-5)
    assert max(abs(c.point(i / 200) - d.point(i / 200)) for i in range(201)) <= deviation(c, d)
    assert deviation(c, c.reversed()) == float("inf")


def test_nan():
    r = generate(journal())
    v = draft(r)
    with pytest.raises(ValueError):
        verify(r, replace(v, text=v.text.replace("F0.004724409449", "Fnan")))


def test_replay_measures_each_distinct_planned_shape(monkeypatch):
    result = generate(journal())
    listing = draft(result)
    baseline = replay(result, listing)
    original = k.tolerance
    history = [r.after for r in result.stock.history]
    expected = [shape for i, shape in enumerate(history) if not i or history[i - 1] is not shape]
    assert 1 < len(expected) < len(history)
    seen = []

    def observe(shape):
        if any(shape is p for p in expected):
            seen.append(shape)
        return original(shape)

    monkeypatch.setattr(k, "tolerance", observe)
    assert replay(result, listing) == baseline
    assert [id(x) for x in seen] == [id(x) for x in expected]


def test_verify_rejects_non_post_numeric_spellings():
    result = generate(journal())
    listing = draft(result)
    match = re.search(r"^G[01] X-?([0-9.]+) ", listing.text, re.MULTILINE)
    assert match
    number = match[1]
    for replacement in ("0_" + number, number + "e0", "０" + number):
        text = listing.text[: match.start(1)] + replacement + listing.text[match.end(1) :]
        with pytest.raises(ValueError, match="numeric word"):
            verify(result, replace(listing, text=text))


def test_cycle_requires_fixed_point_but_accepts_small_modal_feed():
    cycle = "G83 Z-1 R0 Q1"
    for word in (cycle + " F1e-5", cycle.replace("Q1", "Q0_1") + " F1"):
        with pytest.raises(ValueError, match="numeric word"):
            list(expand83(word, 0j, 1))
    assert list(expand83(cycle, 0j, 1, 1e-5)) == list(expand83(cycle + " F0.00001", 0j, 1))
