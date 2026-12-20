"""Chronological visibility of removed contours without constraining authoring order."""

from dataclasses import replace

import pytest

from turning import kernel as k
from turning.domain import Point, Role
from turning.examples import split_relief, stepped
from turning.planner import generate
from turning.remaining import ChangeView, changes
from turning.report import setup


def opposing(reverse):
    out = split_relief()
    inner = split_relief(True)
    tools = tuple(replace(t, number=t.number + 10) for t in inner.tools)
    p = inner.profiles[0]
    points = [(-6, 5), (-9, 5), (-9, 8.5), (-6, 8.5)]
    p = replace(
        p,
        id="inner",
        vertices=tuple(
            replace(
                v, id="i" + v.id, point=Point(*pt), role=Role.CONTOUR if i == 3 else Role.BOUNDARY
            )
            for i, (v, pt) in enumerate(zip(p.vertices, points, strict=True))
        ),
    )
    op = inner.operations[0]
    op = replace(
        op,
        id="inner-op",
        profile=p.id,
        rough=replace(op.rough, tool=tools[0].number),
        finish=replace(op.finish, tool=tools[1].number),
    )
    po = out.profiles[0]
    po = replace(
        po,
        vertices=tuple(
            replace(v, point=Point(v.point.z, 7 if v.point.r == 6 else 10)) for v in po.vertices
        ),
    )
    ops = (*out.operations, op)
    return replace(
        out,
        stock=replace(out.stock, pilot_diameter=10),
        profiles=(po, p),
        tools=(*out.tools, *tools),
        operations=ops[::-1] if reverse else ops,
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_opposing_reliefs_in_either_order(reverse):
    j = opposing(reverse)
    result = generate(j)
    views = changes(result)
    assert list(views) == [j.operations[-1].id]
    view = views[j.operations[-1].id]
    assert view.counts == (1, 2)
    assert not view.unavailable
    assert "remaining wall" in view.message(j.units)
    ((_, (lost,)),) = view.spans
    # Only the ID floor between the two R0.2 corners was ever present.
    assert lost.length == pytest.approx(2.6 if reverse else 3.0)
    assert lost.a.imag == pytest.approx(8.5 if reverse else 7)
    sheet = setup(result)
    assert sheet.count("Stock sections changed from 1 to 2") == 1
    assert sheet.index("2. Split relief") < sheet.index("Stock sections changed")
    assert "Pink" not in sheet
    bounds = "XØ 17   Z -8.8 to -6.2 mm" if reverse else "XØ 14   Z -9 to -6 mm"
    assert bounds in sheet
    assert view.message(j.units, setup=True).splitlines()[-1] in sheet


def test_face_loss_only_once_and_no_kerf_notice():
    r = generate(stepped())
    views = changes(r)
    assert "op.Kerf" not in views
    assert not any(v.unavailable for v in views.values())
    face = [c for v in views.values() for name, spans in v.spans if name == "1 Face" for c in spans]
    assert sum(c.length for c in face) == pytest.approx(15)
    assert "3 mm" in views["op.ID groove"].message(r.job.units)
    assert "Stock sections changed" not in setup(r)


def test_reporting_includes_arc_extremum_and_converts_diameter_and_length():
    from math import pi

    from turning.domain import Units

    arc = k.Curve.rotate(25.4 + 25.4j, 25.4j, pi)
    view = ChangeView((("1 Round", (arc,)),))
    assert "XØ 2 to 4   Z -1 to 1 in" in view.message(Units.IN, setup=True)
    assert "3.141593 in of earlier contour removed" in view.message(Units.IN, setup=True)
    assert "Bounds" not in view.message(Units.IN)


def test_analytic_arc_support_includes_holes_and_excludes_tangency():
    from math import pi

    ring = k.subtract(k.disk(0j, 4), k.disk(0j, 2))
    arc = k.Curve.rotate(2 + 0j, 0j, pi)
    parts = k.boundary_spans(arc, ring)
    assert sum(c.length for c in parts) == pytest.approx(2 * pi)
    after = k.subtract(ring, k.box(0, 0, 5, 5))
    lost = [c for part in parts for c in k.removed_spans(part, after)]
    assert all(c.center is not None for c in lost)
    assert sum(c.length for c in lost) == pytest.approx(pi)
    assert not k.boundary_spans(k.Curve(-4 + 4j, 4 + 4j), ring)


def test_opaque_boundary_resets_comparison_but_pause_preserves_it():
    from turning.domain import Family

    r = generate(opposing(False))
    pause = replace(r.job.operations[0], id="block", family=Family.BLOCK)

    def with_event(status):
        i = r.stroke_ranges[0][1]
        return replace(
            r,
            job=replace(r.job, operations=(r.job.operations[0], pause, r.job.operations[1])),
            stroke_ranges=(r.stroke_ranges[0], (i, i), r.stroke_ranges[1]),
            events=((i, pause.id, status, ""),),
        )

    assert changes(with_event("operator event"))["inner-op"].spans
    assert not changes(with_event("operator supplied stock, position and modes"))["inner-op"].spans
