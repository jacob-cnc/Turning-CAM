from dataclasses import replace
from math import pi
from pathlib import Path

import pytest

from turning import kernel as k
from turning.domain import Family, GrooveFinish, Grooving, Units
from turning.examples import profile_groove
from turning.geometry import resolve, stock_face
from turning.planner import generate
from turning.post import decode, draft
from turning.replay import replay
from turning.report import setup, unfinished_grooves
from turning.stock import Rejected
from turning.storage import dumps, loads


def change(job, **values):
    return replace(job, operations=(replace(job.operations[0], **values),))


@pytest.mark.parametrize("side", ["OD", "ID", "face"])
def test_blended_groove(side):
    j = profile_groove(side)
    path = (
        Path(__file__).resolve().parents[1] / "examples" / (side.lower() + "_profile_groove.json")
    )
    assert loads(path.read_text(encoding="utf8")) == j
    j = replace(j, units=Units.IN)
    r = generate(loads(dumps(j)))
    start = stock_face(j.stock)
    zone = resolve(j.profiles[0]).section
    # Six wide by four deep plus two entrance triangles minus two R1 fillets.
    expected = 6 * 4 + 1 - 2 * (1 - pi / 4)
    assert k.area(start) - k.area(r.stock.shape) == pytest.approx(expected, abs=1e-7)
    assert not k.faces(r.residuals[0][1])
    assert k.symmetric_area(r.stock.shape, k.subtract(start, zone)) < 1e-7
    listing = draft(r)
    motions = list(decode(listing.text))
    cleanup = next(s for s in r.strokes if s.key == "slot/cleanup")
    # Compare the intermediate section to a single offset of the actual
    # retained part, independent of the planner's extended flank construction.
    rough_target = k.common(start, k.offset(k.subtract(start, zone), 0.127))
    assert k.symmetric_area(rough_target, r.stock.history[cleanup.first].before) > 3.9
    assert k.symmetric_area(rough_target, r.stock.history[cleanup.stop - 1].after) < 1e-7
    arcs = [c for *_, c in motions[cleanup.first : cleanup.stop] if c.center is not None]
    assert sorted(abs(c.a - c.center) for c in arcs) == pytest.approx(
        [0.327] * 4 + [0.673] * 2, abs=1e-9
    )
    arcs = [c for *_, c in motions[cleanup.stop :] if c.center is not None]
    assert sorted(abs(c.a - c.center) for c in arcs) == pytest.approx(
        [0.2] * 4 + [0.8] * 2, abs=1e-9
    )
    sign = 1 if side == "OD" else -1
    assert [sign * c.sweep for c in arcs] == pytest.approx(
        [-pi / 4, -pi / 4, pi / 2, pi / 2, -pi / 4, -pi / 4], abs=1e-9
    )
    ev = replay(r, listing)
    assert ev.difference_mm2 == 0 and ev.max_path_bound_mm < 0.0001
    assert not unfinished_grooves(r)
    # Every move ends with a connected stock snapshot, including the fast returns.
    for i, rec in enumerate(r.stock.history):
        if i:
            assert rec.before is r.stock.history[i - 1].after
        if not rec.command.feed_motion:
            assert not k.faces(rec.removed)


@pytest.mark.parametrize(
    "style", [GrooveFinish.SPLIT, GrooveFinish.SEPARATE, GrooveFinish.WALLS, GrooveFinish.FLOOR]
)
def test_finish_extent(style):
    j = change(
        profile_groove(),
        family=Family.RELIEF,
        groove_finish=style,
        grooving=Grooving.STAGGER,
        chip_break=0.12,
    )
    r = generate(j)
    assert any(rec.command.label == "chip break" for rec in r.stock.history)
    shape = r.stock.shape
    assert (k.location(shape, -8 + 6.05j) == "inside") == (style == GrooveFinish.WALLS)
    assert (k.location(shape, -10.95 + 8j) == "inside") == (style == GrooveFinish.FLOOR)
    if style in (GrooveFinish.SPLIT, GrooveFinish.SEPARATE):
        assert not k.faces(r.residuals[0][1])
    assert replay(r, draft(r)).difference_mm2 == 0


def test_traverse_layers():
    j = change(
        profile_groove(),
        grooving=Grooving.TRAVERSE,
        peck=1,
        finish=None,
        groove_finish=GrooveFinish.PATTERN,
    )
    r = generate(j)
    assert len(r.strokes) == 4
    for i, s in enumerate(r.strokes[:3], 1):
        cuts = [
            x.command.path for x in r.stock.history[s.first : s.stop] if x.command.label == "cut"
        ]
        assert cuts[-1].a.imag == pytest.approx(10 + 0.127 + 0.2 - i)
    assert k.location(r.stock.shape, -8 + 6.126j) == "inside"
    assert k.location(r.stock.shape, -8 + 6.128j) == "free"
    assert k.location(r.stock.shape, -10.874 + 8j) == "inside"
    assert k.location(r.stock.shape, -10.872 + 8j) == "free"
    # Probe either side of the same normal allowance on a 45-degree entry.
    for delta, expected in ((0.126, "inside"), (0.128, "free")):
        assert k.location(r.stock.shape, -11.5 + 9.5j + delta * (1 + 1j) / 2**0.5) == expected
    assert replay(r, draft(r)).difference_mm2 == 0


def test_blade_access_and_residual():
    j = profile_groove()
    t = j.tools[0]
    for changes, why in (
        ({"width": 8.1}, "fit|opening"),
        ({"lateral": False}, "lateral"),
        ({"length": 3}, "reach"),
    ):
        with pytest.raises(Rejected, match=why):
            generate(replace(j, tools=(replace(t, **changes),)))
    wide = replace(j, tools=(replace(t, width=6.1),))
    with pytest.raises(Rejected, match="Cleanup stock exceeds"):
        generate(wide)
    r = generate(change(wide, cleanup=False))
    assert k.area(r.residuals[0][1]) > 15
    assert unfinished_grooves(r) == list(r.job.operations)
    assert "Stock remains after groove finish" in setup(r)
    assert not k.faces(
        k.subtract(k.subtract(stock_face(j.stock), r.stock.shape), resolve(j.profiles[0]).section)
    )
    j = profile_groove("ID")
    with pytest.raises(Rejected, match="pilot"):
        generate(replace(j, stock=replace(j.stock, pilot_diameter=0)))


@pytest.mark.parametrize("undercut", [False, True])
def test_sloped_walls_and_undercut_stock(undercut):
    from turning.domain import Point, Role, Vertex

    j = profile_groove()
    a, b = (2, 4) if undercut else (4, 2)
    coords = ((-8 - a, 10), (-8 - b, 6), (-8 + b, 6), (-8 + a, 10))
    p = replace(
        j.profiles[0],
        vertices=tuple(
            Vertex(Point(z, r), Role.CONTOUR if i else Role.BOUNDARY, id=f"u{i}")
            for i, (z, r) in enumerate(coords)
        ),
    )
    r = generate(replace(j, profiles=(p,)))
    assert replay(r, draft(r)).difference_mm2 == 0
    residual = k.area(r.residuals[0][1])
    if undercut:
        # Each flank hides a 2 x 4 triangle behind the opening.
        assert residual == pytest.approx(8 + 2 * 0.2**2 * (1 - pi / 4), abs=1e-7)
        assert k.location(r.stock.shape, -11 + 6.5j) == "inside"
    else:
        assert residual < 0.006
    assert k.location(r.stock.shape, -8 + 6.01j) == "free"
    assert k.location(r.stock.shape, -8 + 5.99j) == "inside"


def test_groove_arc_split_retains_center():
    from turning.groove_profile import divide

    arc = k.Curve.rotate(-3 + 0j, 0, pi)
    left, right = divide([arc], 0.75)
    assert left[0].b == right[0].a
    assert left[0].b.real == pytest.approx(0.75)
    assert left[0].center == right[0].center == 0
    assert left[0].sweep + right[0].sweep == pytest.approx(pi)


def test_separate_rough_and_finish_share_only_actual_remaining_stock():
    j = profile_groove()
    o = j.operations[0]
    second = replace(
        j.profiles[0],
        id="second",
        vertices=tuple(replace(v, id="fresh-" + v.id) for v in j.profiles[0].vertices),
    )
    rough = replace(o, id="rough-only", finish=None, groove_finish=GrooveFinish.PATTERN)
    finish = replace(o, id="finish-only", profile=second.id, rough=None, peck=0)
    job = replace(
        j, profiles=(*j.profiles, second), operations=(rough, finish, replace(rough, id="repeat"))
    )
    r = generate(job)
    assert not any(s.key.startswith("repeat/") for s in r.strokes)
    assert r.strokes[-1].key.startswith("finish-only/")
    assert k.faces(r.residuals[0][1])
    assert not k.faces(r.residuals[1][1]) and not k.faces(r.residuals[2][1])
    assert replay(r, draft(r)).difference_mm2 == 0
