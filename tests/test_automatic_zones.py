"""Regression checks for automatically sequenced OD roughing."""

from dataclasses import replace
from pathlib import Path

import pytest

from turning.automatic import partition, try_zones
from turning.domain import Point, Vertex
from turning.geometry import resolve
from turning.longitudinal import limits
from turning.planner import Builder, generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected
from turning.storage import dumps, loads


def template(size):
    folder = Path(__file__).resolve().parents[1] / "examples/bench/Templates/External threads"
    return loads(next(folder.glob(f"M{size} *.json")).read_text(encoding="utf-8"))


@pytest.mark.parametrize("size", [4, 8, 12])
def test_thread_roughing(size):
    job = template(size)
    before = dumps(job)
    result = generate(job)
    listing = draft(result)
    assert dumps(result.job) == before
    assert replay(result, listing).sync_segments == 34
    assert "Auto region 3" in listing.text
    zcuts = [
        line.split()[1:3]
        for line in listing.text.split("Cleanup pass")[0].splitlines()
        if "(Feed along Z)" in line
    ]
    if size == 8:
        assert [float(x[1:]) for x, z in zcuts] == pytest.approx(
            [9, 8.026, 7.026, 6.420968, 6.139791, 9, 8.16, 8.026, 7.026, 6.420968, 9]
        )
        assert zcuts[0][1].startswith("Z-8.59748")
        assert zcuts[-1][1] == "Z-13.92"
        rough = listing.text.split("Cleanup pass")[0]
        assert rough.count("Diagonal retract at feed") == len(zcuts)
        for start, end in (("7.026", "7.534"), ("6.420968245269", "6.928968245269")):
            assert (f"G1 X{start} Z-11.92 (Feed along Z)\n"
                    f"G1 X{end} Z-11.666 (Diagonal retract at feed)") in rough
    if size == 12:
        assert [float(x[1:]) for x, z in zcuts[:3]] == pytest.approx([13, 12.49675, 11.9935])


def test_two_recesses_and_selected_subset():
    j = template(8)
    p = j.profiles[0]
    vertices = list(p.vertices)
    vertices[5:5] = [Vertex(Point(z, r)) for z, r in [(-2, 3.933), (-2, 3), (-4, 3), (-4, 3.933)]]
    p = replace(p, vertices=tuple(vertices))
    virtual, planned = partition(p, j.operations[0], 5)
    reg = resolve(virtual)
    bounds = [limits(reg.zones[key], 1) for key in planned.rough_zone_order]
    assert len(bounds) == 7
    assert bounds[1][1:] == (-2, 5)
    assert bounds[2][1:] == (-2, 3.933)
    restricted = replace(j.operations[0], zones=planned.rough_zone_order[:2])
    assert partition(virtual, restricted, 5) is None


def test_failed_trial_restores_builder(monkeypatch):
    j = template(8)
    builder = Builder(j)

    def reject(self, *args, **kwargs):
        self.strokes.append(None)
        self.residuals.append(None)
        self.barrier = True
        raise Rejected("blocked")

    monkeypatch.setattr(Builder, "outside", reject)
    assert try_zones(builder, j.operations[0], j.profiles[0]) is None
    assert not builder.strokes and not builder.residuals and not builder.barrier


def test_manual_order_precedes_automatic(monkeypatch):
    job = template(8)
    profile, planned = partition(job.profiles[0], job.operations[0], 5)
    front, outer, relief, rear = planned.rough_zone_order
    manual = replace(planned, rough_zone_order=(front, outer, rear, relief))
    job = replace(job, profiles=(profile, *job.profiles[1:]), operations=(manual,))
    monkeypatch.setattr("turning.automatic.try_zones", lambda *_: pytest.fail("manual override"))
    result = generate(job)
    numbers = tuple(resolve(profile).zones)
    stages = [
        int(s.key.split("/")[1].split("-")[1])
        for s in result.strokes
        if "/zone-" in s.key
    ]
    assert list(dict.fromkeys(stages)) == [
        numbers.index(k) + 1 for k in (front, outer, rear)
    ]
    assert replay(result, draft(result)).sync_segments == 0


def test_taper_land_boundaries_and_links():
    folder = Path(__file__).resolve().parents[1] / "examples/bench/Templates"
    job = loads((folder / "taper-arbor.json").read_text(encoding="utf-8"))
    op = replace(job.operations[0], front_to_back=True)
    job = replace(job, operations=(op,))
    virtual, planned = partition(job.profiles[0], op, job.stock.diameter / 2)
    zones = resolve(virtual).zones
    assert [limits(zones[key], 1)[0] for key in planned.rough_zone_order] == [-6, -26, -34]
    result = generate(job)
    code = draft(result)
    replay(result, code)
    rough = code.text.split("Cleanup pass")[0]
    assert [rough.count(f"Auto region {i} ") for i in (1, 2, 3)] == [9, 8, 3]
    assert rough.count("Diagonal retract") == 20
    assert "Feed along X" not in rough
    assert "Z1.87" not in rough.split("Feed along Z)", 1)[1].split("Auto region 3")[0]
    assert "Z-25.765" in rough.split("Auto region 3")[1]
    assert all(v.command.feed_motion or v.before is v.after
               for v in result.stock.history)


def test_stepped_shaft_crosses_divisions_but_protects_finish_stock():
    from turning import kernel as k
    from turning.geometry import stock_face
    from turning.stock import StockState

    folder = Path(__file__).resolve().parents[1] / "examples/bench/Templates"
    job = loads((folder / "three-step-shaft.json").read_text(encoding="utf-8"))
    op = replace(job.operations[0], front_to_back=True)
    job = replace(job, operations=(op,))
    result = generate(job)
    replay(result, draft(result))
    virtual, planned = partition(job.profiles[0], op, job.stock.diameter / 2)
    region = resolve(virtual)
    blank = stock_face(job.stock)
    history = result.stock.history
    grant = k.subtract(region.section, k.offset(k.subtract(blank, region.section), op.leave_dia / 2))
    assert result.strokes[16].key.endswith("/z-1")
    assert result.strokes[19].key.endswith("/cleanup")
    for n, strokes in enumerate((result.strokes[:10], result.strokes[10:16], result.strokes[16:19]), 1):
        opened = region.select(planned.rough_zone_order[:n])
        overlap = False
        for stroke in strokes:
            for record in history[stroke.first:stroke.stop]:
                if k.faces(record.removed):
                    assert not k.faces(k.subtract(record.removed, grant))
                    overlap |= bool(k.faces(k.subtract(record.removed, opened)))
                if record.command.allowed is not None:
                    assert not k.faces(k.subtract(record.command.allowed, grant))
        assert overlap == (n < 3)
    # The former standalone shoulder cut is absorbed by front pass seven.
    stroke = result.strokes[6]
    contact = next(v for v in history[stroke.first:stroke.stop] if v.command.label == "cut")
    cmd = contact.command
    assert cmd.path.b.real == pytest.approx(-9.51242539)
    # Drive into finish allowance alone, then into finished part material.
    for end in (-9.58, -11):
        overrun = replace(cmd, path=k.Curve(cmd.path.a, complex(end, cmd.path.b.imag)))
        with pytest.raises(Rejected, match="Outside stage permission"):
            StockState(contact.before).apply([overrun])


def test_excluded_zone_is_never_granted():
    from turning import kernel as k
    from turning.planner import zone_passes

    j = template(8)
    profile, op = partition(j.profiles[0], j.operations[0], 5)
    region = resolve(profile)
    chosen = op.rough_zone_order[:2]
    op = replace(op, zones=chosen, rough_zone_order=chosen)
    builder = Builder(j)
    zone_passes(builder, op, region)
    excluded = k.subtract(region.section, region.select(chosen))
    assert builder.strokes and k.faces(excluded)
    for move in builder.state.history:
        if move.command.allowed is not None:
            assert not k.faces(k.common(move.command.allowed, excluded))
    # The same X depth is roughable on the rear land in the full job, but
    # a request to continue through it with this selection must be refused.
    from turning.stock import StockState

    move = next(v for v in builder.state.history if v.command.label == "cut")
    cmd = move.command
    extended = replace(cmd, path=k.Curve(cmd.path.a, complex(-13, cmd.path.b.imag)))
    with pytest.raises(Rejected, match="Outside stage permission"):
        StockState(move.before).apply([extended])
