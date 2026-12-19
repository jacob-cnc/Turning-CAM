from cmath import rect
from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.catalog import changed_fields, decode, encode
from turning.controller import signature
from turning.domain import Kind
from turning.examples import bushing
from turning.stock import Command, Rejected, StockState, _arc_leading
from turning.storage import dumps, loads
from turning.tooling import Body, mount


def test_integrated_leading_area():
    # Integral of positive normal velocity over a disk boundary is 2r per
    # unit travel, counting overlap once per traversal.
    for radius in (0.3, 1.0, 3.0):
        for start in (0, 0.38, pi / 2, pi, -pi / 2):
            for angle in (pi / 2, -pi / 2, 0.1, -0.3, pi, -pi, 5.4, -5.4):
                p = k.Curve.rotate(rect(radius, start) + 5j, 5j, angle)
                s = sum(k.area(f) for e in Body((0j,), 1).outline() for f in _arc_leading(e, p))
                assert s == pytest.approx(2 * p.length, abs=1.0e-7, rel=0)


@pytest.mark.parametrize("internal", [False, True])
def test_mounted_sectors(internal):
    t = bushing().tools[0]
    if internal:
        t = replace(t, kind=Kind.ID_BUTTON, q=8, projection=2, length=12, bar_diameter=3)
    default = mount(t)
    for mask in range(1, 16):
        changed = replace(t, cutting_arcs=mask)
        m = mount(changed)
        assert (m.control, m.components) == (default.control, default.components)
        assert [e.role for e in m.edges] == [
            f"quadrant{i}" if mask & (1 << i) else "body" for i in range(4)
        ]
        assert decode(encode((changed,))) == (changed,)
        assert (signature(t) == signature(changed)) == (mask == 15)
    for bad in (0, -1, 16, True):
        with pytest.raises(ValueError):
            mount(replace(t, cutting_arcs=bad))


def test_catalog_and_job():
    j = bushing()
    t = replace(j.tools[0], cutting_arcs=6)
    assert changed_fields(t, j.tools[0]) == ("cutting_arcs",)
    job = replace(j, tools=(t, *j.tools[1:]))
    assert loads(dumps(job)) == job
    with pytest.raises(ValueError):
        dumps(replace(job, tools=(t, replace(j.tools[1], cutting_arcs=8), *j.tools[2:])))


@pytest.mark.parametrize(
    ("path", "stock", "mask"),
    [
        (k.Curve.rotate(3 + 5j, 5j, pi / 2), k.box(1.82, 7.39, 1.86, 7.42), 2),
        (k.Curve.rotate(3 + 5j, 5j, -pi / 2), k.box(1.82, 2.58, 1.86, 2.61), 4),
        (k.Curve(2 + 5j, -2 + 5j), k.box(-0.1, 5.1, 0.1, 5.2), 2),
        (k.Curve(-2 + 5j, 2 + 5j), k.box(-0.1, 4.8, 0.1, 4.9), 8),
    ],
)
def test_only_leading_quadrant_owns_stock(path, stock, mask):
    def command(active):
        return Command(path, mount(replace(bushing().tools[0], cutting_arcs=active)), stock)

    state = StockState(stock)
    with pytest.raises(Rejected, match="Nonproductive") as exc:
        state.apply([command(15 - mask)])
    assert exc.value.diagnostic.limiting_edge is not None and not state.history
    done = state.apply([command(mask), command(15 - mask)])
    assert not k.faces(done.shape)
    assert not k.faces(done.history[-1].removed)


def test_arc_ownership_by_circle_intersection():
    """Independent polar probe of the leading crossing on each work radius."""
    from cmath import phase
    from math import acos

    center = 1.2 + 5.8j
    offset = 0.2 - 0.17j
    insert = Body((offset,), 1.0)
    start = 0.37
    for R in (0.4, 1.0, 2.7):
        for sweep in (-5.1, 4.7):
            path = k.Curve.rotate(center + rect(R, start), center, sweep)
            patches = [tuple(_arc_leading(e, path)) for e in insert.outline()]
            sign = 1 if sweep > 0 else -1
            inner = abs(R - 1)
            for i in range(7):
                rho = inner + (R + 1 - inner) * (i + 0.37) / 7
                lag = acos((rho**2 + R**2 - 1) / (2 * rho * R))
                for j in range(31):
                    azimuth = (j + 0.23) * 2 * pi / 31
                    theta = azimuth - sign * lag
                    expected = []
                    if (sign * (theta - start)) % (2 * pi) < abs(sweep):
                        normal = rect(rho, azimuth) - rect(R, theta)
                        expected = [int((phase(normal) % (2 * pi)) / (pi / 2))]
                    point = center + offset + rect(rho, azimuth)
                    hits = [
                        q
                        for q, parts in enumerate(patches)
                        if any(k.location(f, point) != "free" for f in parts)
                    ]
                    assert hits == expected


def test_journal_needs_both_left_quadrants():
    from turning.controller import review
    from turning.examples import journal
    from turning.planner import generate
    from turning.post import draft
    from turning.replay import replay
    from turning.report import setup

    j = journal()
    op = replace(j.operations[0], doc=0.5)

    def run(mask):
        t = replace(bushing().tools[0], cutting_arcs=mask)
        return generate(replace(j, tools=(t,), operations=(op,)))

    default = run(15)
    restricted = run(6)
    code = draft(restricted)
    assert len(restricted.stock.history) == 38
    assert k.symmetric_area(default.stock.shape, restricted.stock.shape) == 0
    assert replay(restricted, code).difference_mm2 == 0
    assert "Cutting arcs" in setup(restricted)
    assert not review(code.text, j.units, restricted.job.tools)
    assert "T1" in review(code.text, j.units, default.job.tools)[0]
    for mask in (4, 11):
        with pytest.raises(Rejected, match="Nonproductive") as error:
            run(mask)
        assert error.value.diagnostic.limiting_edge is not None


@pytest.mark.parametrize("angle", [35, 55, 80])
def test_partial_corner_arcs_share_the_same_leading_boundary(angle):
    from math import radians

    # Unequal normal spans exercise the rounded corners of a rhombus.
    offset = 0.87 - 0.66j
    radius = 0.4
    first = radians(angle)
    spans = (first, pi - first, first, pi - first)
    v = offset + rect(radius, -0.52)
    arcs = []
    for span in spans:
        c = k.Curve.rotate(v, offset, span)
        arcs.append(c)
        v = c.b
    for sweep in (-4.1, 2.3):
        path = k.Curve.rotate(3 + 7j, 1 + 6j, sweep)
        area = sum(k.area(f) for e in arcs for f in _arc_leading(e, path))
        assert area == pytest.approx(2 * radius * path.length, abs=1.0e-7, rel=0)
