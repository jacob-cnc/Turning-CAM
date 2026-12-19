from dataclasses import replace
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Role, Strategy
from turning.examples import taper_trial
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.trial import fragment


def run(j, trial=False, cleanup=False, strategy=Strategy.Z):
    op = replace(j.operations[0], strategy=strategy, cleanup=cleanup)
    result = generate(
        replace(j, operations=(op,), clearance=replace(j.clearance, trial_exit=trial))
    )
    return result


@pytest.mark.parametrize("internal", [False, True])
def test_ramp_no_rear_shoulder(internal):
    j = taper_trial(internal)
    a = run(j)
    b = run(j, True)
    c = run(j, cleanup=True)
    from turning.geometry import resolve, stock_face
    from turning.stock import Rejected

    with pytest.raises(Rejected, match="level 2") as issue:
        run(j, strategy=Strategy.CONTOUR)
    assert k.area(issue.value.witness) == pytest.approx(0.00039442819, abs=1e-8)
    d = run(j, cleanup=True, strategy=Strategy.CONTOUR)
    kept = k.subtract(stock_face(j.stock), resolve(j.profiles[0]).section)
    for s, gap in zip(d.strokes, (2.2098, 1.5748, 0.9398, 0.0), strict=True):
        h = d.stock.history
        removed = k.subtract(h[s.first].before, h[s.stop - 1].after)
        assert not k.faces(k.subtract(removed, k.offset(kept, gap + 1.27)))
        assert not k.faces(k.common(removed, k.offset(kept, gap)))
    assert [len(x.strokes) for x in (a, b, c, d)] == [3, 3, 4, 4]
    assert k.area(a.residuals[0][1]) == pytest.approx(6.18894997)
    assert k.area(b.residuals[0][1]) == pytest.approx(0.00039442819, abs=1e-8)
    for other in (c, d):
        assert not k.faces(k.subtract(b.stock.shape, other.stock.shape))
        assert not k.faces(k.subtract(other.stock.shape, b.stock.shape))
    assert replay(b, draft(b)).difference_mm2 == 0
    assert all("exit-" not in s.key for s in a.strokes)
    assert all("exit-" in s.key for s in b.strokes)


@pytest.mark.parametrize("internal", [False, True])
def test_arc_exit_clips_at_previous_station(internal):
    j = taper_trial(internal, blend=True)
    r = run(j, True)
    cuts = [rec for rec in r.stock.history if rec.command.label == "local exit"]
    assert len(cuts) == 3
    last = None
    for rec in cuts:
        assert k.faces(rec.removed)
        path = rec.command.path
        assert path.center == pytest.approx(j.profiles[0].vertices[2].center.zx)
        assert (path.sweep > 0) == internal
        if last is not None:
            assert path.b == pytest.approx(last)
        last = path.a
    assert not k.faces(r.residuals[0][1])
    assert replay(r, draft(r)).difference_mm2 == 0


def test_boundary_cannot_authorize_a_trial():
    j = taper_trial()
    p = j.profiles[0]
    a, b, c, d = p.vertices
    p = replace(p, vertices=(a, b, replace(c, role=Role.BOUNDARY), d))
    j = replace(j, profiles=(p,))
    assert draft(run(j, True)).text == draft(run(j)).text


def test_trial_rechecks_and_discards_bad_retreat(monkeypatch):
    from turning.stock import Rejected, StockState

    j = taper_trial()
    expected = draft(run(j))
    original = StockState.apply
    attempts = []

    def reject_exit(self, cmds):
        if any(c.label == "local exit" for c in cmds):
            attempts.append(original(self, cmds))
            raise Rejected("Test obstruction after cut")
        return original(self, cmds)

    monkeypatch.setattr(StockState, "apply", reject_exit)
    assert draft(run(j, True)) == expected
    assert len(attempts) == 3


def test_fragment_never_crosses_branch_or_reverses():
    edge = k.Curve(0j, -1 + 1j)
    assert fragment([edge, k.Curve(-1 + 1j, -2 + 2j)], 0j, 2, 1) == edge
    assert fragment([k.Curve(0j, -1 - 1j)], 0j, 1, 1) is None
    assert fragment([k.Curve.rotate(0j, 1j, -pi)], 0j, 1, 1) is None


def test_bore_contour_checks_current_floor_and_actual_bar():
    from turning.examples import bushing
    from turning.stock import Rejected

    j = bushing()
    op = replace(j.operations[2], finish=None, doc=0.6, strategy=Strategy.CONTOUR)
    j = replace(j, stock=replace(j.stock, pilot_diameter=12), operations=(op,))
    with pytest.raises(Rejected, match="Bar reaches material") as exc:
        generate(j)
    issue = exc.value.diagnostic
    assert issue.stage == "op.Counterbore/contour-2"
    assert k.faces(issue.witness)
    # Different synthetic mount, never substituted automatically.
    other = replace(
        j, tools=tuple(replace(t, projection=3.5) if t.number == 2 else t for t in j.tools)
    )
    result = generate(other)
    assert replay(result, draft(result)).difference_mm2 == 0
    assert k.area(result.residuals[-1][1]) == pytest.approx(1.9994072938563896)


def test_contour_failure_restores_barrier_pose_and_partial_spans():
    from types import SimpleNamespace

    from turning.examples import journal
    from turning.planner import contour_levels
    from turning.stock import Rejected, StockState

    j = journal()
    stock = StockState(k.box(0, 0, 3, 3))
    b = SimpleNamespace(state=stock, barrier=True, pose=2j, strokes=["prior"])

    def fail(gap, key):
        b.state = StockState(k.box(0, 0, 2, 2))
        b.barrier = False
        b.pose = None
        b.strokes.append(key)
        raise Rejected("Second span failed")

    with pytest.raises(Rejected, match="Second span"):
        contour_levels(b, j.operations[0], k.box(0, 0, 1, 1), 0, j.tools[0], 2, fail)
    assert b.state is stock and b.pose == 2j and b.barrier
    assert b.strokes == ["prior"]
