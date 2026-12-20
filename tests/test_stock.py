from dataclasses import replace

import pytest

from turning import kernel as k
from turning.examples import bushing, journal
from turning.stock import Command, Rejected, StockState
from turning.tooling import Body, mount

disk = mount(bushing().tools[0])
block = k.box(-10, 0, 0, 10)


@pytest.mark.parametrize("radial", [False, True])
def test_bar_clearance_matches_subdivision(monkeypatch, radial):
    from turning import stock
    from turning.accuracy import boundary_bound

    tool = replace(disk, holder=Body((-0.2j if radial else 0.2 + 0j,), 0.2))
    line = k.Curve(-5 + 1j, -5 + 15j) if radial else k.Curve(2 + 6j, -12 + 6j)
    material = k.box(-10, 3, 0, 13) if radial else block
    cmd = Command(line, tool, material)
    state = StockState(material)
    depths = []
    segment = stock._cut_segment

    def track(shape, command, depth):
        depths.append(depth)
        return segment(shape, command, depth)

    monkeypatch.setattr(stock, "_cut_segment", track)
    direct = state.apply([cmd])
    assert depths == [0]
    monkeypatch.setattr(stock, "_cleared_before_bar", lambda *_: False)
    reference = state.apply([cmd])
    assert max(depths) > 0
    assert boundary_bound(direct.shape, reference.shape) <= 0.001
    assert k.area(direct.shape) == pytest.approx(92)


@pytest.mark.parametrize("bar", [Body((0.5 + 0j,), 0.5), Body((-1 + 0j,), 0.2)])
def test_axial_bar_too_wide_or_ahead(bar):
    cmd = Command(k.Curve(2 + 6j, -12 + 6j), replace(disk, holder=bar), block)
    with pytest.raises(Rejected, match="Bar"):
        StockState(block).apply([cmd])


def test_trailing_holder():
    tool = replace(disk, holder=Body((1 + 0j,), 0.2))
    s = StockState(block)
    forward = Command(k.Curve(2 + 6j, -12 + 6j), tool, block)
    after = s.apply([forward])
    assert k.area(after.shape) == pytest.approx(92)
    with pytest.raises(Rejected, match="Bar"):
        s.apply([replace(forward, path=forward.path.reversed())])
    assert k.area(s.shape) == pytest.approx(100)


def test_rollback():
    s = StockState(block)
    a = Command(k.Curve(2 + 6j, -12 + 6j), disk, block)
    b = replace(a, path=a.path.translate(2j), allowed=k.box(-9, 5, 0, 9))
    with pytest.raises(Rejected, match="permission") as err:
        s.apply([a, b])
    assert k.area(err.value.witness) == pytest.approx(0.8)
    assert not s.history
    # The diagnostic belongs to move B after A, even though neither is committed.
    assert k.area(err.value.diagnostic.stock) == pytest.approx(92)
    assert err.value.diagnostic.curve == b.path
    assert k.area(s.shape) == pytest.approx(100)
    with pytest.raises(Rejected, match="Unknown"):
        s.unknown().apply([a])
    with pytest.raises(Rejected, match="Travel"):
        s.apply([replace(a, allowed=None)])
    result = s.apply([a, a])
    assert k.area(result.history[0].frame(0.5)) == pytest.approx(100 - 4 - 0.08 * 3.14159265)
    assert not k.faces(result.history[1].removed)


def test_lengths_and_secondary():
    t = journal().tools[0]
    cmd = Command(k.Curve(2 + 8j, -6 + 8j), mount(t), block)
    s = StockState(block)
    s.apply([cmd])
    short = mount(replace(t, primary=0.2))
    with pytest.raises(Rejected, match="Nonproductive") as failure:
        s.apply([replace(cmd, tool=short)])
    d = failure.value.diagnostic
    assert d.curve == cmd.path and d.stock is block and d.mount is short
    assert d.limiting_edge in [
        e.curve.translate(cmd.path.a) for e in short.edges if e.role == "body"
    ]
    assert k.faces(d.witness) and not s.history
    face = Command(k.Curve(-1 + 12j, -1 + 0j), mount(t), block)
    s.apply([face])
    with pytest.raises(Rejected, match="Nonproductive"):
        s.apply([replace(face, tool=mount(replace(t, secondary=0.1)))])


def test_rejection_retains_exact_subsegment_entry():
    tool = replace(disk, holder=Body((1 + 0.5j,), 0.2))
    state = StockState(block)
    cmd = Command(k.Curve(2 + 6j, -12 + 6j), tool, block, "rough")
    with pytest.raises(Rejected, match="Bar") as failure:
        state.apply([cmd])
    d = failure.value.diagnostic
    assert d.curve.length < 0.001 and d.curve.a != cmd.path.a
    prefix = replace(cmd, path=k.Curve(cmd.path.a, d.curve.a))
    expected = state.apply([prefix])
    assert k.symmetric_area(d.stock, expected.shape) < 1e-7
    assert k.area(d.stock) < k.area(block)
    assert not state.history and state.shape is block


@pytest.mark.parametrize("reverse", [False, True])
def test_small_arc_at_center_uses_only_traveled_extrema(reverse):
    from math import hypot, sqrt

    sign = -1 if reverse else 1
    path = k.Curve.arc(sign + 0.12j, -sign + 0.12j, -8j, reverse)
    stock = k.box(-1.6 if not reverse else 0, 0, 0 if not reverse else 1.6, 3)
    state = StockState(stock)
    cmd = Command(path, disk, stock)
    result = state.apply([cmd])
    # The round insert overlaps its mirror, but its center stays on the
    # positive side. Check the swept outer arc from the parent radius.
    for z in (0.02, 0.25, 0.6, 0.95):
        top = sqrt((hypot(1, 8.12) + 0.4) ** 2 - z * z) - 8
        assert k.location(result.shape, complex(-sign * z, top - 0.0001)) == "free"
        assert k.location(result.shape, complex(-sign * z, top + 0.0001)) == "inside"
    with pytest.raises(Rejected, match="Travel"):
        state.apply([replace(cmd, allowed=None)])
    assert not state.history


def test_arc_with_both_endpoints_positive_can_reach_opposite_wall():
    path = k.Curve.arc(2 + 0.15j, -2 + 0.15j, 4j, True)
    assert path.point(0.5).imag < -0.3
    state = StockState(k.box(-0.05, 0.5, 0.05, 0.6))
    with pytest.raises(Rejected, match="opposite-wall") as exc:
        state.apply([Command(path, disk, state.shape)])
    assert k.area(exc.value.witness) == pytest.approx(0.01)
    assert not state.history


@pytest.mark.parametrize(
    "side,usable,span", [("primary", 0.2, 2), ("secondary", 0.1, 1), ("secondary", 0, 1)]
)
def test_side_contact_measures_from_nose_tangency(side, usable, span):
    from math import cos, radians, sin

    from turning.stock import side_contact

    tool = mount(replace(journal().tools[0], **{side: usable}))
    feed = k.Curve(2 + 8j, -6 + 8j) if side == "primary" else k.Curve(-1 + 12j, -1 + 0j)
    with pytest.raises(Rejected, match="Nonproductive") as caught:
        StockState(block).apply([Command(feed, tool, block)])
    d = caught.value.diagnostic
    contact = side_contact(d)
    limit, reach = contact.limit, contact.reach
    assert limit.side == side and limit.usable == usable
    # Stock extends span beyond the anchor across the feed. The corner
    # consumes a projection of R sin(5 degrees) before straight contact.
    angle = radians(5)
    assert reach == pytest.approx((span - 0.8 * sin(angle)) / cos(angle), abs=1e-7)
    curved = k.Curve.rotate(feed.a, feed.a + 1j, 0.2)
    assert side_contact(replace(d, curve=curved)).reach is None
    assert side_contact(replace(d, witness=None)).reach is None
    assert side_contact(replace(d, limiting_edge=None)) is None


def test_side_contact_on_internal_insert_with_rounded_stock():
    from cmath import rect
    from math import pi

    from turning.stock import side_contact

    t = replace(bushing().tools[1], primary=0.2)
    tool = replace(mount(t), holder=None)
    # Rounded stock maximum is between the arc endpoints.
    path = k.Curve(2 + 6j, -6 + 6j)
    center = -2 + 4j
    part = k.face(k.Curve.rotate(center + rect(0.7, a), center, pi) for a in (0, pi))
    with pytest.raises(Rejected, match="Nonproductive") as caught:
        StockState(part).apply([Command(path, tool, part)])
    contact = side_contact(caught.value.diagnostic)
    limit, reach = contact.limit, contact.reach
    point = path.a + contact.translation + limit.tangent + limit.direction * reach
    assert point == pytest.approx(-2 + 3.3j, abs=1e-7)
    assert limit.side == "primary"
    assert (path.a + limit.tangent + limit.direction * reach).imag == pytest.approx(3.3, abs=1e-7)


def test_empty_removal_requires_unchanged_stock(monkeypatch):
    original = k.subtract
    calls = []

    def checked(a, b):
        assert a is not b
        calls.append((a, b))
        return original(a, b)

    monkeypatch.setattr(k, "subtract", checked)
    air = Command(k.Curve(3 + 6j, 2 + 6j), disk, None)
    s = StockState(block).apply([air, replace(air, path=air.path.reversed())])
    assert s.shape is block and not calls
    a, b = s.history
    assert a.removed is not b.removed
    for rec in s.history:
        assert not rec.removed.IsNull() and not k.faces(rec.removed)
        assert k.area(rec.removed) == 0 and k.tolerance(rec.removed) == 0
        assert rec.frame(0.5) is block
    path = k.Curve(2 + 6j, -12 + 6j)
    with pytest.raises(Rejected, match="Travel"):
        s.apply([Command(path, disk, None)])
    cut = s.apply([Command(path, disk, block)])
    assert any(x is block and y is cut.shape for x, y in calls)
    assert k.area(cut.history[-1].removed) == pytest.approx(8)


def test_bar_proof_includes_full_arc_excursion():
    from turning.stock import _cleared_before_bar

    tool = replace(disk, holder=Body((0.2 + 0j,), 0.2))
    witness = k.box(-1, 5.95, 1, 6.05)
    shallow = k.Curve.arc(2 + 6j, -2 + 6j, -20j)
    deep = k.Curve.arc(2 + 6j, -2 + 6j, 5j)
    assert _cleared_before_bar(tool, shallow, witness)
    assert not _cleared_before_bar(tool, deep, witness)


def test_bar_alone_can_hit_opposite_wall_in_air():
    material = k.box(-10, 5, 0, 10)
    tool = replace(disk, holder=Body((0.2 - 8j,), 0.2))
    with pytest.raises(Rejected, match="Bar"):
        StockState(material).apply([Command(k.Curve(2 + 2j, -3 + 2j), tool, None)])


@pytest.mark.parametrize("angle", [0, 0.47, -0.83])
@pytest.mark.parametrize("side", [-1, 1])
def test_nearly_coincident_travel_cannot_hide_stock(angle, side):
    from cmath import exp

    rotation = exp(angle * 1j)
    origin = 23j - 16

    def point(z, r):
        return origin + rotation * complex(z, side * r)

    material = k.polygon(point(-10, -4), point(0, -4), point(0, 0), point(-10, 0))
    state = StockState(material)

    def travel(depth):
        height = disk.insert.radius - depth
        path = k.Curve(point(2, height), point(-12, height))
        return state.apply([Command(path, disk, None)])

    for depth in (0, -2 * k.EPS):
        assert travel(depth).shape is material
    for depth in (2 * k.EPS, 1e-5):
        with pytest.raises(Rejected) as caught:
            travel(depth)
        assert caught.value.diagnostic.stock is material
        assert caught.value.diagnostic.curve is not None
        if caught.value.witness is None:
            assert caught.value.diagnostic.contact_point is not None
    assert not state.history


@pytest.mark.parametrize("direction", [0.328, -1.135])
@pytest.mark.parametrize("round_stock", [False, True])
def test_contact_at_interior_of_rotated_arc(direction, round_stock):
    from cmath import exp

    normal = exp(direction * 1j)
    base = 20j
    surface = base + normal * 5
    if round_stock:
        material = k.disk(base, 5)
    else:
        span = 3j * normal
        material = k.polygon(base - span, surface - span, surface + 2 * span, base + 2 * span)

    def approach(depth):
        tip = surface + normal * (disk.insert.radius - depth)
        move = Command(k.Curve(tip + normal * (2 + 0.7j), tip), disk, None)
        return StockState(material).apply([move])

    assert approach(0).shape is material
    assert approach(-2 * k.EPS).shape is material
    with pytest.raises(Rejected):
        approach(2 * k.EPS)


@pytest.mark.parametrize("axial", [False, True])
def test_near_tangent_travel_against_opposite_bore_wall(axial):
    from turning.center import CenterMount, Drill

    state = StockState(k.box(-10, 5, 0, 10))

    def travel(depth):
        if axial:
            tool = CenterMount(Drill(1, 118, 20))
            height = -4 - depth
        else:
            tool = replace(disk, holder=Body((-6.8j,), 0.2))
            height = 2 - depth
        path = k.Curve(2 + height * 1j, -12 + height * 1j)
        return state.apply([Command(path, tool, None, "park")])

    for depth in (0, -2 * k.EPS):
        assert travel(depth).shape is state.shape
    with pytest.raises(Rejected) as caught:
        travel(2 * k.EPS)
    error = caught.value
    if error.witness is None:
        point = error.diagnostic.contact_point
        assert point is not None
        assert point.imag == pytest.approx(-5, abs=3 * k.EPS)


@pytest.mark.parametrize("axial", [False, True])
def test_empty_permission_difference_cannot_hide_overcut(axial):
    from turning.center import CenterMount, Drill

    state = StockState(block)
    if axial:
        tool = CenterMount(Drill(1, 180, 20))
        path = k.Curve(2, -8)
    else:
        tool = disk
        path = k.Curve(2 + 9.4j, -12 + 9.4j)

    def cut(depth):
        low, high = (0, 1 - depth) if axial else (9 + depth, 10)
        zone = k.box(-10, low, 0, high)
        return state.apply([Command(path, tool, zone)])

    assert k.area(cut(0).shape) == pytest.approx(92)
    for depth in (2 * k.EPS, 0.0001):
        with pytest.raises(Rejected, match="selected section|stage permission"):
            cut(depth)
    assert state.shape is block and not state.history


def test_permission_hole_at_mid_pass_survives_empty_difference():
    # The top of the protected island reaches into the middle of the cut.
    # Neither end of the pass nor the midpoint lies over the island.
    path = k.Curve(2 + 9.4j, -12 + 9.4j)
    state = StockState(block)

    def cut(depth):
        island = k.disk(-3 + 8j, 1 + depth)
        permitted = k.subtract(block, island)
        return state.apply([Command(path, disk, permitted)])

    assert k.area(cut(0).shape) == pytest.approx(92)
    with pytest.raises(Rejected, match="Outside stage permission"):
        cut(2 * k.EPS)
    assert not state.history and k.area(state.shape) == pytest.approx(100)
