from cmath import rect
from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.accuracy import MAX_BOUNDARY_MM, _interval, _loop, boundary_bound
from turning.examples import journal
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.report import setup


def test_full_arcs_with_rotated_seam_and_unequal_subdivisions():
    circle = k.disk(0j, 3)
    other = k.face(k.Curve.rotate(rect(3, 0.42 + i * pi / 3), 0j, pi / 3) for i in range(6))
    assert boundary_bound(circle, other) < 1e-10
    assert boundary_bound(other, circle) < 1e-10
    line = k.box(0, 0, 6, 4)
    split = k.polygon(0, 2, 6, 6 + 4j, 4j)
    assert boundary_bound(line, split) < 1e-10
    edges = k.boundary(split)
    assert _loop(k.boundary(line), tuple(e.reversed() for e in reversed(edges))) < 1e-10


def test_diameter_budget_and_interior_arc_bulge():
    a = k.box(0, 0, 5, 1)
    for d in [0.00049, 0.00051]:
        b = k.box(0, d, 5, 1 + d)
        if 2 * d <= 0.001:
            assert boundary_bound(a, b) == pytest.approx(d, abs=1e-12)
        else:
            with pytest.raises(k.GeometryError, match="diameter"):
                boundary_bound(a, b)
    # Same endpoints, different interior. A vertex-only comparison sees zero.
    straight = k.Curve(-1, 1)
    arc = k.Curve.arc(-1, 1, -800j, True)
    assert _interval(straight, 0, 1, arc, 0, 1) >= abs(arc.point(0.5)) > MAX_BOUNDARY_MM
    shape = k.face([arc, k.Curve(1, 1 - 1j), k.Curve(1 - 1j, -1 - 1j), k.Curve(-1 - 1j, -1)])
    with pytest.raises(k.GeometryError):
        boundary_bound(k.box(-1, -1, 1, 0), shape)


def test_pairing_tracks_holes_and_material_islands():
    solid = k.box(-5, -5, 5, 5)
    perforated = k.subtract(solid, k.disk(1j, 0.1))
    island = k.union([perforated, k.disk(1j, 0.02)])
    assert boundary_bound(island, island) < 1e-10
    for left, right in [(solid, perforated), (perforated, island), (island, solid)]:
        for a, b in [(left, right), (right, left)]:
            with pytest.raises(k.GeometryError, match="components"):
                boundary_bound(a, b)


def test_replay_catches_intermediate_error_even_when_final_stock_matches():
    result = generate(journal())
    listing = draft(result)
    evidence = replay(result, listing)
    assert evidence.boundary_checks > 1
    assert 2 * evidence.max_boundary_bound_mm < 0.001
    assert "X diameter bound" in setup(result, evidence)
    records = list(result.stock.history)
    i = next(i for i, r in enumerate(records) if k.faces(r.removed))
    records[i] = replace(records[i], after=records[i].before)
    corrupted = replace(result, stock=replace(result.stock, history=tuple(records)))
    with pytest.raises(k.GeometryError, match="Replay line .*boundaries"):
        replay(corrupted, listing)


def test_narrow_notch_cannot_hide_in_small_area():
    base = k.box(0, 0, 10, 5)
    notch = k.subtract(base, k.box(4.2, 4.9993, 4.2002, 6))
    assert 0 < k.symmetric_area(base, notch) < 2e-7
    for a, b in [(base, notch), (notch, base)]:
        with pytest.raises(k.GeometryError):
            boundary_bound(a, b)


def test_hole_identity_stays_with_its_parent():
    left = k.box(-5, 0, -1, 3)
    right = k.box(1, 0, 5, 3)
    a = k.union([k.subtract(left, k.disk(-2 + 1j, 0.2)), right])
    b = k.union([left, k.subtract(right, k.disk(2 + 1j, 0.2))])
    assert k.area(a) == pytest.approx(k.area(b))
    with pytest.raises(k.GeometryError):
        boundary_bound(a, b)


@pytest.mark.parametrize("sweep", [-1.98 * pi, -pi / 7, 0.0003, pi / 2, 1.9 * pi])
def test_interval_bound_covers_independent_rotation_samples(sweep):
    a = k.Curve.rotate(11 + 4j, 1 + 4j, sweep)
    b = k.Curve.rotate(11.0001 + 4.0001j, 1 + 4.0001j, sweep + 0.00002)
    bound = _interval(a, 0.01, 0.95, b, 0.01, 0.95)
    assert bound < MAX_BOUNDARY_MM
    for i in range(501):
        t = 0.01 + 0.94 * i / 500
        actual = abs(
            (1 + 4j + rect(10, t * sweep)) - (1 + 4.0001j + rect(10.0001, t * (sweep + 0.00002)))
        )
        assert actual <= bound + 1e-13


@pytest.mark.parametrize("radius,leave", [(0.4, 0), (0.8, 0.254), (1.2, 0.254)])
def test_q2_journal_from_drawing_through_saved_project_and_post(radius, leave):
    from turning.domain import Units
    from turning.storage import dumps, loads

    base = journal()
    for units, scale in ((Units.IN, 25.4), (Units.MM, 1)):
        job = replace(
            base,
            units=units,
            tools=(replace(base.tools[0], nose=radius),),
            operations=(replace(base.operations[0], leave_dia=leave),),
        )
        saved = dumps(job)
        plan = generate(loads(saved))
        listing = draft(plan)
        assert draft(generate(job)) == listing
        assert dumps(plan.job) == saved
        # The drawing has a 0.25 inch journal, 0.5 inch long, cut from
        # 0.375 inch stock. At the shoulder a square minus a quadrant remains.
        section = 7.3 * 4.7625 + 12.7 * 3.175 + radius**2 * (1 - pi / 4)
        assert k.area(plan.stock.shape) == pytest.approx(section, abs=1e-8, rel=0)
        # Read actual finish words independently of the post decoder, the
        # planner's tool shift and the application's unit conversion routines.
        rows = listing.text.splitlines()
        assert rows[2].endswith("G20" if scale == 25.4 else "G21")
        start = rows.index("S800 M3")
        cuts = [
            row.partition(" (")[0].split() for row in rows[start:] if row.startswith(("G1 ", "G3 "))
        ]
        assert [row[0] for row in cuts[:4]] == ["G1", "G1", "G3", "G1"]
        words = [{word[0]: float(word[1:]) * scale for word in row[1:]} for row in cuts[:4]]
        expected = [
            {"X": -2 * radius, "Z": 0, "F": 0.06},
            {"X": 6.35 - 2 * radius, "Z": 0},
            {"X": 6.35, "Z": -radius, "I": 0, "K": -radius},
            {"X": 6.35, "Z": -12.7},
        ]
        for observed, target in zip(words, expected, strict=True):
            assert observed == pytest.approx(target, abs=1e-9, rel=0)
