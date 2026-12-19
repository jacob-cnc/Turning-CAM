from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.examples import recesses
from turning.planner import generate
from turning.post import draft
from turning.recess import free_intervals
from turning.replay import replay
from turning.stock import Rejected


@pytest.mark.parametrize("internal", [False, True])
def test_intervals(internal):
    j = recesses(internal)
    r = generate(j)
    assert replay(r, draft(r)).difference_mm2 == 0
    steps = [x.key for x in r.strokes if "/level-" in x.key]
    assert steps == [
        f"recess/level-{n}/stroke-{i}" for n in range(1, 6) for i in ([1] if n == 1 else [1, 2])
    ]
    assert k.area(r.residuals[0][1]) == pytest.approx(4 * 0.4**2 * (1 - pi / 4), abs=1e-7)
    for stroke in r.strokes:
        if "/level-" not in stroke.key:
            continue
        cuts = [
            rec.command.path
            for rec in r.stock.history[stroke.first : stroke.stop]
            if rec.command.label == "cut"
        ]
        assert len(cuts) == 1 and cuts[0].a.real > cuts[0].b.real
        if "/level-1/" not in stroke.key:
            assert cuts[0].b.real >= -9 or cuts[0].a.real <= -14
    assert k.location(r.stock.shape, -11 + (6.2j if internal else 8.8j)) == "inside"


def test_blocked_bar():
    j = recesses(True)
    with pytest.raises(Rejected, match="Bar|interval"):
        generate(replace(j, tools=(replace(j.tools[0], bar_diameter=8),)))


def test_midpoint_classification():
    obstacle = k.union([k.box(-6, 0, -4, 2), k.box(-3, 0, -2, 3)])
    assert free_intervals(obstacle, 2, -7, 0) == [(0, -2), (-3, -7)]
    assert free_intervals(obstacle, 2 - 0.001, -7, 0) == [(0, -2), (-3, -4), (-6, -7)]
