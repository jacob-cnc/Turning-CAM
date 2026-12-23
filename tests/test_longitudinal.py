from dataclasses import replace
from itertools import pairwise
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Strategy
from turning.examples import bushing, journal
from turning.geometry import resolve
from turning.planner import generate
from turning.post import draft
from turning.stock import Rejected


def case(i, pilot, strategy=Strategy.Z, doc=0.6):
    j = bushing()
    return replace(
        j,
        stock=replace(j.stock, pilot_diameter=pilot),
        operations=(replace(j.operations[i], strategy=strategy, doc=doc),),
    )


@pytest.mark.parametrize(
    "idx,pilot,direction,doc",
    [
        (0, 0, Strategy.Z, 0.6),
        (0, 0, Strategy.X, 0.75),
        (1, 10, Strategy.Z, 0.6),
        (2, 12, Strategy.X, 2),
    ],
)
def test_sides(idx, pilot, direction, doc):
    r = generate(case(idx, pilot, direction, doc))
    assert k.area(r.residuals[0][1]) == pytest.approx(
        (2 if idx == 0 else 1) * (0.4**2) * (1 - pi / 4), abs=1e-7
    )
    draft(r)


def test_guard():
    with pytest.raises(Rejected, match="Pilot"):
        generate(case(1, 0))
    with pytest.raises(Rejected, match="Bar"):
        generate(case(1, 8, Strategy.X, 2))
    j = case(0, 0)
    with pytest.raises(Rejected, match="increase count"):
        generate(replace(j, operations=(replace(j.operations[0], doc=None, count=4),)))


def test_divided_journal():
    j = journal()
    a, b, c = resolve(j.profiles[0]).zones
    face = replace(j.operations[0], zones=(a,), id="face-only")
    land = replace(j.operations[0], zones=(b, c), face=False)
    r = generate(replace(j, operations=(face, land)))
    assert k.symmetric_area(r.stock.shape, generate(j).stock.shape) < 1e-7
    with pytest.raises(Rejected, match="permission"):
        generate(replace(j, operations=(replace(face, zones=(a, b)), replace(land, zones=(c,)))))


def test_counterbore_x_passes_link_at_pilot_clearance():
    from turning.replay import replay

    result = generate(case(2, 12, Strategy.X, 2))
    h = result.stock.history
    passes = [s for s in result.strokes if "/x-" in s.key]
    assert len(passes) == 7
    for left, right in pairwise(passes):
        end = h[left.stop - 1].command
        start = h[right.first].command
        assert end.label == "withdraw" and start.label == "link"
        assert end.path.b == start.path.a
        assert start.path.a.imag == start.path.b.imag > 0
        assert start.path.b.real < start.path.a.real < result.job.stock.front
        assert start.allowed is None and not start.feed_motion
        assert not k.faces(h[right.first].removed)
    for s in passes:
        (off,) = [r for r in h[s.first : s.stop] if r.command.label == "diagonal retract"]
        delta = off.command.path.b - off.command.path.a
        assert delta.real == pytest.approx(-delta.imag)
        assert delta.real == pytest.approx(result.job.clearance.cushion)
        assert off.command.feed_motion and off.command.allowed is None and not k.faces(off.removed)
    assert h[passes[-1].stop - 1].command.path.b.real > result.job.stock.front
    assert replay(result, draft(result)).difference_mm2 == 0


@pytest.mark.parametrize("inside", [False, True])
def test_local_x_link_with_peck_replays_and_keeps_all_material_cuts(inside, monkeypatch):
    from turning import profile_links
    from turning.accuracy import boundary_bound
    from turning.replay import replay

    job = case(2, 12, Strategy.X, 2) if inside else journal()
    op = replace(job.operations[0], strategy=Strategy.X, rough_peck=1.0)
    job = replace(job, operations=(op,))
    r = generate(job)
    listing = draft(r)
    assert "G4 P" in listing.text and "(Link to next pass)" in listing.text
    assert replay(r, listing).max_boundary_bound_mm < 0.0005
    for h in r.stock.history:
        if h.command.label == "diagonal retract":
            delta = h.command.path.b - h.command.path.a
            assert delta.real > 0
            assert delta.real == pytest.approx((-1 if inside else 1) * delta.imag)
    monkeypatch.setattr(profile_links, "refine", lambda *_: None)
    before = generate(job)

    def productive(plan):
        return [
            (h.command.path, h.command.dwell)
            for h in plan.stock.history
            if k.faces(h.removed) or h.command.dwell
        ]

    assert productive(r) == productive(before)
    assert boundary_bound(before.stock.shape, r.stock.shape) < 1e-7

    def rapid(plan):
        return sum(h.command.path.length for h in plan.stock.history if not h.command.feed_motion)

    assert rapid(r) < rapid(before)


def test_link_candidate_failure_keeps_original_path(monkeypatch):
    from turning import profile_links
    from turning.stock import StockState

    job = case(2, 12, Strategy.X, 2)
    original = StockState.apply
    tried = set()

    def reject(self, commands):
        if commands[0].label in ("diagonal retract", "link"):
            tried.add(commands[0].label)
            raise Rejected("Test obstruction")
        return original(self, commands)

    monkeypatch.setattr(StockState, "apply", reject)
    result = generate(job)
    assert tried == {"diagonal retract", "link"}
    # Compare against the unlinked path with the same cleanup/finish preload.
    # Disabling refine altogether also removes backlash compensation.
    monkeypatch.setattr(StockState, "apply", original)
    monkeypatch.setattr(profile_links, "_link", lambda *_: None)
    monkeypatch.setattr(profile_links, "_relieve", lambda part, *_: part)
    assert draft(result) == draft(generate(job))
