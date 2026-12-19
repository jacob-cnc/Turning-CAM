import json
from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Family, GrooveFinish, Units
from turning.examples import face_groove, split_relief
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.report import setup
from turning.stock import Rejected
from turning.storage import dumps, loads


@pytest.mark.parametrize("style", list(GrooveFinish))
def test_face_finish_tracks(style):
    job = face_groove()
    op = replace(job.operations[0], groove_finish=style)
    job = replace(job, operations=(op,), units=Units.IN)
    r = generate(loads(dumps(job)))
    assert replay(r, draft(r)).difference_mm2 == 0
    assert style.value in setup(r)
    # The only ideal sharp-corner residuals are two blade corner fillets.
    expected = 2 * 0.2**2 * (1 - pi / 4)
    if style == GrooveFinish.WALLS:
        expected += 5 * 0.127
    if style == GrooveFinish.FLOOR:
        expected += 2 * 4 * 0.127
    assert k.area(r.residuals[0][1]) == pytest.approx(expected, abs=1e-7)
    if style in (GrooveFinish.WALLS, GrooveFinish.FLOOR):
        section = r.stock.shape
        floor_probe = -3.95 + 8j
        wall_probes = (-2 + 6.05j, -2 + 10.95j)
        assert (k.location(section, floor_probe) == "inside") == (style == GrooveFinish.WALLS)
        for probe in wall_probes:
            assert (k.location(section, probe) == "inside") == (style == GrooveFinish.FLOOR)
    finish = [s for s in r.strokes if "/finish-" in s.key]
    assert len(finish) == {
        GrooveFinish.PATTERN: 3,
        GrooveFinish.SEPARATE: 3,
        GrooveFinish.WALLS: 2,
        GrooveFinish.SPLIT: 2,
    }.get(style, 1)
    if style != GrooveFinish.PATTERN:
        for s in finish:
            commands = [x.command for x in r.stock.history[s.first : s.stop]]
            assert sum(c.label == "feed return" for c in commands) == 1
            assert not any(c.label == "chip break" for c in commands)
            cuts = [c for c in commands if c.label == "cut"]
            if style == GrooveFinish.SPLIT:
                assert cuts[-1].path.b.imag == pytest.approx(8.5)


@pytest.mark.parametrize("inside", [False, True])
def test_split_relief_separate_tools_and_springs(inside):
    j = split_relief(inside)
    t, f = j.tools
    r = generate(j)
    assert replay(r, draft(r)).difference_mm2 == 0
    assert k.area(r.residuals[0][1]) == pytest.approx(2 * 0.2**2 * (1 - pi / 4), abs=1e-7)
    assert len([s for s in r.strokes if s.settings.tool == 8]) == 6
    assert all(not k.faces(c.removed) for c in r.stock.history[r.strokes[-2].first :])
    with pytest.raises(Rejected, match="lateral"):
        generate(replace(j, tools=(t, replace(f, lateral=False))))


def test_groove_finish_legacy_and_scope():
    j = face_groove()
    data = json.loads(dumps(j))
    del data["operations"][0]["groove_finish"]
    assert loads(json.dumps(data)) == j
    op = replace(j.operations[0], groove_finish=GrooveFinish.CONTINUOUS)
    for change in ({"finish": None}, {"family": Family.PART}, {"rough": None}):
        with pytest.raises(ValueError, match="GROOVE_"):
            dumps(replace(j, operations=(replace(op, **change),)))


def test_exact_width_and_finish_only_roundtrip():
    j = face_groove()
    op = replace(j.operations[0], rough=None, peck=0, groove_finish=GrooveFinish.SPLIT)
    t = replace(j.tools[0], width=5, lateral=False)
    j = replace(j, operations=(op,), tools=(t,))
    result = generate(loads(dumps(j)))
    assert len(result.strokes) == 1
    assert replay(result, draft(result)).difference_mm2 == 0
    assert sum(r.command.label == "cut" for r in result.stock.history) == 1
    with pytest.raises(Rejected, match="too wide"):
        generate(replace(j, tools=(replace(t, width=5.001),)))


@pytest.mark.parametrize("inside", [False, True])
def test_relief_fixture_matches_template(inside):
    from pathlib import Path

    name = "id_split_relief" if inside else "od_split_relief"
    p = Path(__file__).resolve().parents[1] / "examples" / (name + ".json")
    assert loads(p.read_text(encoding="utf8")) == split_relief(inside)


@pytest.mark.parametrize(
    "inside,q,right", [(False, 1, True), (False, 2, False), (True, 3, False), (True, 4, True)]
)
def test_posted_split_datums(inside, q, right):
    from turning.post import decode

    j = split_relief(inside)
    t, f = j.tools
    j = replace(j, units=Units.IN, tools=(t, replace(f, q=q)))
    r = generate(j)
    moves = list(decode(draft(r).text))
    # T8 is 1.6 wide, so its touched edge is .8 mm from the blade center.
    # Both spring passes must arrive at the same midpoint. Decode works in mm.
    floor = 10 if inside else 6
    offset = 0.8 if right else -0.8
    for stroke, start in zip(r.strokes[-2:], (-9.2, -5.8), strict=True):
        tracks = [
            (row[-1], row[-2])
            for row, rec in zip(
                moves[stroke.first : stroke.stop],
                r.stock.history[stroke.first : stroke.stop],
                strict=True,
            )
            if rec.command.label in ("cut", "feed return")
        ]
        assert len(tracks) == 3
        entry, across, withdrawal = (path for path, _ in tracks)
        assert entry.b == pytest.approx(complex(start + offset, floor), abs=1e-9)
        assert across.b == pytest.approx(complex(-7.5 + offset, floor), abs=1e-9)
        assert withdrawal.b.real == pytest.approx(across.b.real, abs=1e-9)
        assert (withdrawal.b.imag < floor) == inside
        for _, feed in tracks:
            assert feed == pytest.approx(0.04, abs=1e-9)
