from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Units
from turning.examples import journal
from turning.planner import generate, levels
from turning.post import draft, verify


def test_schedule():
    assert levels(0.137, 0.05) == pytest.approx([0.05, 0.10, 0.137])
    assert levels(0.101, 0.05) == pytest.approx([0.05, 0.10, 0.101])
    assert levels(0.137, count=3) == pytest.approx([0.137 / 3, 0.274 / 3, 0.137])


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"doc": None, "count": 3},
        {"early_face": True},
        {"leave_dia": 0},
        {"rough": None},
        {"spring": 1, "finish_passes": 2},
    ],
)
def test_journal(options):
    j = journal()
    r = generate(replace(j, operations=(replace(j.operations[0], **options),)))
    assert k.area(r.residuals[0][1]) == pytest.approx(0.8**2 * (1 - pi / 4), abs=1e-7)
    if options.get("count"):
        assert [s.key for s in r.strokes if "/rough-" in s.key or s.key.endswith("/cleanup")] == [
            "turn/rough-1",
            "turn/rough-2",
            "turn/cleanup",
        ]
    if options.get("early_face"):
        assert r.strokes[1].key.endswith("face-finish")
    for u in Units:
        out = draft(replace(r, job=replace(j, units=u)))
        assert "G3 " in out.text and out.text.count("M6") == 1
        assert out.motion(out.motion_lines[-1]) == len(r.stock.history) - 1
        with pytest.raises(ValueError):
            verify(r, replace(out, text=out.text.replace("G3 ", "G2 ")))
