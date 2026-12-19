from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Units
from turning.examples import journal, stepped, twin_start
from turning.planner import generate
from turning.post import deviation, draft, verify
from turning.replay import replay


@pytest.mark.parametrize("fn", [journal, stepped, twin_start])
def test_formatted_replay(fn):
    r = generate(fn())
    for u in Units:
        job = replace(r.job, units=u)
        plan = replace(r, job=job)
        evidence = replay(plan, draft(plan))
        assert evidence.max_path_bound_mm < 0.000001
        assert evidence.max_shape_tolerance_mm < 0.0001
        if fn == twin_start:
            assert evidence.difference_mm2 is None
        else:
            assert evidence.difference_mm2 == 0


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
