from dataclasses import replace
from pathlib import Path

import pytest

from turning import kernel as k
from turning.advisory import chuck_approaches
from turning.catalog import decode as read_tools
from turning.catalog import encode
from turning.controller import signature
from turning.domain import Units
from turning.examples import tapped_hole
from turning.manual import detach
from turning.planner import generate
from turning.playback import Timeline
from turning.post import TapWords, decode, draft
from turning.replay import replay
from turning.report import setup
from turning.stock import Rejected
from turning.storage import dumps, loads


def piloted(pilot=9.5, bottom=None):
    j = tapped_hole()
    return replace(
        j,
        stock=replace(j.stock, pilot_diameter=pilot, pilot_bottom=bottom),
        operations=j.operations[-1:],
    )


@pytest.mark.parametrize("left", [True, False])
@pytest.mark.parametrize("units", list(Units))
def test_tapping_cycle(left, units):
    j = tapped_hole()
    assert (
        loads(
            (Path(__file__).resolve().parents[1] / "examples" / "tap.json").read_text(
                encoding="utf8"
            )
        )
        == j
    )
    t = replace(j.tools[-1], tap_left=left)
    j = replace(j, tools=(*j.tools[:2], t), units=units, chuck_z=-20)
    r = generate(loads(dumps(j)))
    listing = draft(r)
    assert "G33" not in listing.text and listing.text.count("(TAP ") == 1
    assert listing.review_only and all(
        line.startswith(("(", ";")) for line in listing.text.splitlines()
    )
    assert "M3" not in listing.text.split("T4 M6")[-1]
    assert listing.children(listing.motion_lines[18]) == (18, 19)
    a, b = list(decode(listing.text))[-2:]
    assert a[1:3] == b[1:3] == (4, 200)
    assert a[3] == b[3] and isinstance(a[3], TapWords) and a[3].left == left
    assert a[3].pitch == pytest.approx(1.5) and a[3].reserve == pytest.approx(2)
    assert a[4].a == pytest.approx(1.27) and a[4].b == pytest.approx(-16)
    assert b[4] == a[4].reversed()
    evidence = replay(r, listing)
    assert evidence.tap_cycles == 1 and evidence.sync_segments == 0
    assert evidence.difference_mm2 is None and "overtravel" in evidence.limitation
    sheet = setup(r, evidence)
    assert "nominal full form" in sheet
    assert "Model · nominal tap envelope" in sheet
    approach = next(x for x in chuck_approaches(r) if x.tool == 4)
    assert approach.z == pytest.approx(-18) and approach.near
    expected = r.stock.history[-3].after
    for rec in r.stock.history[-2:]:
        assert rec.after is expected and rec.frame(0.25) is expected and not k.faces(rec.removed)
    times = Timeline.build(r).ends
    assert times[-1] - times[-3] == pytest.approx(2 * 17.27 * 60 / (200 * 1.5))
    with pytest.raises(ValueError, match="original form"):
        detach(j, r, 2)


def test_tap_tool_snapshot():
    t = tapped_hole().tools[-1]
    assert read_tools(encode((t,))) == (t,)
    for change in ({"tap_left": True}, {"tap_pitch": 1.25}, {"tap_lead": 2}, {"tap_pilot": 9.4}):
        assert signature(t) != signature(replace(t, **change))


@pytest.mark.parametrize(
    "dia,bottom,reason",
    [
        (0, None, "Pilot too small"),
        (9.498, None, "Pilot too small"),
        (9.502, None, "Missing thread"),
        (9.5, -17.999, "shallow"),
        (9.5, -16.5, "shallow"),
    ],
)
def test_pilot_guard(dia, bottom, reason):
    with pytest.raises(Rejected, match=reason) as exc:
        generate(piloted(dia, bottom))
    assert exc.value.diagnostic.operation == "tap"


def test_exact_pilot_bottom_and_through_exit():
    for j in (
        piloted(bottom=-18),
        piloted(),
        replace(piloted(), stock=replace(piloted().stock, rear=-10)),
    ):
        r = generate(j)
        assert replay(r, draft(r)).tap_cycles == 1
    # Material at the entrance above the authorized band is never silently skimmed.
    j = piloted()
    with pytest.raises(Rejected, match="exceeds selected"):
        generate(replace(j, stock=replace(j.stock, front=0.5)))


def test_tap_reach_zone_and_pitch():
    j = piloted()
    t = j.tools[-1]
    op = j.operations[0]
    for changes, reason in (
        ({"length": 17.999}, "reach"),
        ({"tap_pitch": 1.4}, "feed"),
        ({"width": 11.1}, "major"),
        ({"tap_pilot": 9.4}, "rectangle"),
    ):
        with pytest.raises(Rejected, match=reason):
            generate(replace(j, tools=(replace(t, **changes),)))
    for reserve in (0, -1, 15, 20):
        with pytest.raises(Rejected, match="reserve"):
            generate(replace(j, operations=(replace(op, tap_reserve=reserve),)))


def test_tap_annotation_tampering():
    result = generate(piloted())
    good = draft(result)
    for a, b in [
        ("Z-16 ", "Z-17 "),
        ("K1.5", "K1.6"),
        ("R2 ", "R1 "),
        ("H0", "H1"),
        ("S200", "S300"),
        ("X0 ", "X1 "),
    ]:
        assert a in good.text
        with pytest.raises(ValueError):
            replay(result, replace(good, text=good.text.replace(a, b)))


@pytest.mark.parametrize("units", list(Units))
@pytest.mark.parametrize("left", [True, False])
@pytest.mark.parametrize("front", [-40.173, 0, 6.35])
def test_translated_reserve_boundary(units, left, front):
    job = piloted()
    profile = job.profiles[-1]
    vertexes = tuple(
        replace(v, point=replace(v.point, z=v.point.z + front)) for v in profile.vertices
    )
    for clearance in (-0.001, 0, 0.001):
        shifted = replace(
            job,
            units=units,
            profiles=(replace(profile, vertices=vertexes),),
            tools=(replace(job.tools[-1], tap_left=left),),
            stock=replace(
                job.stock, front=front, rear=front - 35, pilot_bottom=front - 18 - clearance
            ),
        )
        restored = loads(dumps(shifted))
        if clearance < 0:
            with pytest.raises(Rejected, match="shallow"):
                generate(restored)
            continue
        result = generate(restored)
        listing = draft(result)
        evidence = replay(result, listing)
        assert evidence.tap_cycles == 1 and evidence.max_path_bound_mm < 1e-8
        assert abs(list(decode(listing.text))[-1][-1].b.real - front - 1.27) < 1e-8


@pytest.mark.parametrize("change", ["hand", "pitch", "reserve", "travel"])
def test_tap_replay_checks_requested_conditions(change):
    job = piloted()
    plan = generate(job)
    op = job.operations[0]
    if change == "travel":
        # Internally consistent but ends 0.02 mm short of the requested reversal.
        a, b = plan.stock.history
        down = replace(a.command.path, b=a.command.path.b + 0.02)
        records = (
            replace(a, command=replace(a.command, path=down)),
            replace(b, command=replace(b.command, path=down.reversed())),
        )
        bad = replace(plan, stock=replace(plan.stock, history=records))
    elif change == "reserve":
        bad = replace(
            plan, job=replace(job, operations=(replace(op, tap_reserve=op.tap_reserve + 0.5),))
        )
    else:
        tools = tuple(
            replace(t, tap_left=not t.tap_left)
            if change == "hand"
            else replace(t, tap_pitch=t.tap_pitch + 0.01)
            for t in job.tools
        )
        bad = replace(plan, job=replace(job, tools=tools))
    listing = draft(bad)
    with pytest.raises(k.GeometryError, match="tap pitch, hand, reserve or extent"):
        replay(bad, listing)
