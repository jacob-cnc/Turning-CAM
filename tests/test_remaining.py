from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Units
from turning.examples import paired_grooves, profile_groove, undercut_groove
from turning.geometry import resolve
from turning.planner import generate
from turning.post import draft
from turning.remaining import sections
from turning.replay import replay
from turning.report import setup


@pytest.mark.parametrize("side", ["OD", "ID", "face"])
def test_overhang_is_measured_separately_from_corner_area(side):
    job = undercut_groove(side)
    region = resolve(job.profiles[0]).section
    (whole,) = sections(job, job.operations[0], region)
    assert whole.opposite == pytest.approx(2)
    assert "2 mm on the other side" in whole.note(Units.MM)
    result = generate(job)
    left, right = parts = sections(job, job.operations[0], result.residuals[0][1])
    assert [left.direction, right.direction] == (
        ["radially outward", "radially inward"] if side == "face" else ["toward +Z", "toward −Z"]
    )
    for p in parts:
        assert p.opening == 1
        assert k.area(p.shape) == pytest.approx(4 + 0.2**2 * (1 - pi / 4))
        assert p.reach == pytest.approx(2)
        assert "0.078740157 in beyond" in p.note(Units.IN)
    assert setup(result).count("2 mm beyond") == 2
    assert replay(result, draft(result)).difference_mm2 == 0
    assert k.symmetric_area(k.union([p.shape for p in parts]), result.residuals[0][1]) == 0


@pytest.mark.parametrize("side", ["OD", "ID", "face"])
def test_measurement_uses_own_opening_only(side):
    j = paired_grooves(side)
    op = j.operations[0]
    target = resolve(j.profiles[0]).select(op.zones)
    pieces = sections(j, op, target)
    assert [p.opening for p in pieces] == [1, 2]
    assert all(not p.note(j.units) for p in pieces)
    single = replace(op, zones=op.zones[:1])
    selected = resolve(j.profiles[0]).select(single.zones)
    (piece,) = sections(j, single, selected)
    assert piece.opening == 1 and piece.reach == 0


def test_corner_stock_is_not_overhang():
    j = profile_groove()
    op = replace(j.operations[0], cleanup=False)
    job = replace(j, operations=(op,), tools=(replace(j.tools[0], width=6.1),))
    result = generate(job)
    parts = sections(job, op, result.residuals[0][1])
    assert parts and all(not p.direction for p in parts)
    assert "Stock remains" in setup(result) and "undercut" not in setup(result)


@pytest.mark.parametrize("rounded", [True, False])
def test_residual_on_trimmed_corner(rounded, monkeypatch):
    from turning.desktop.corners import expand
    from turning.domain import CornerBreak
    from turning.examples import journal

    j = journal()
    p = j.profiles[0]
    profile = expand(p, {4: ("D.break", CornerBreak(p.vertices[4].point, 0.254, rounded))})
    job = replace(j, profiles=(profile,))
    op = job.operations[0]
    result = generate(job)
    stock = result.residuals[0][1]
    (piece,) = sections(job, op, stock)
    name = "D radius" if rounded else "D chamfer"
    assert dict(piece.contacts) == pytest.approx(
        {"J→D": 0.546, name: 0.254 * (pi / 2 if rounded else 2**0.5), "D→E": 0.546}
    )
    assert name in setup(result) and "D.break" not in piece.note(Units.IN)
    assert ("0.015708 in" if rounded else "0.0141421 in") in piece.note(Units.IN)
    (selected,) = sections(job, replace(op, finish_edges=("E",)), stock)
    assert dict(selected.contacts) == pytest.approx({"D→E": 0.546})
    (rough,) = sections(job, replace(op, finish=None), stock)
    assert not rough.note(Units.MM)

    def unavailable(*args):
        raise k.GeometryError("test")

    monkeypatch.setattr(k, "boundary_spans", unavailable)
    assert "measurement unavailable" in setup(result)


def test_contacts_at_divider_exclude_neighbor_and_point_only_contact():
    from turning.examples import journal

    j = journal()
    region = resolve(j.profiles[0])
    zone = region.contour_owners()["D"]
    op = replace(j.operations[0], zones=(zone,))
    (piece,) = sections(j, op, region.select((zone,)))
    assert dict(piece.contacts) == pytest.approx({"J→D": 6.35, "D→E": 1.5875})
    (piece,) = sections(j, j.operations[0], region.select((zone,)))
    assert dict(piece.contacts) == pytest.approx({"J→D": 6.35, "D→E": 1.5875})
    (piece,) = sections(j, op, region.section)
    assert dict(piece.contacts) == pytest.approx({"J→D": 6.35, "D→E": 1.5875})


def test_finish_nose_note_matches_shape_and_selected_edges():
    from turning.examples import journal

    job = journal()
    op = job.operations[0]
    residual = generate(job).residuals[0][1]
    (piece,) = sections(job, op, residual)
    assert "Shoulder XØ 0.25 Z -0.5" in piece.note(Units.IN)
    assert "nose R0.8 mm" in piece.note(Units.MM)
    changed = replace(job, tools=(replace(job.tools[0], nose=0.4),))
    assert sections(changed, op, residual)[0].corner is None
    assert sections(job, replace(op, finish_edges=("D",)), residual)[0].corner is None
