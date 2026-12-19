from cmath import rect
from dataclasses import replace
from hashlib import sha256
from math import hypot, pi

import pytest

from turning.domain import Units
from turning.examples import bore_thread, journal, tapped_hole, twin_start
from turning.kernel import Curve
from turning.linuxcnc import Limits, read_ini
from turning.machine import capture, main, read
from turning.planner import generate
from turning.post import draft
from turning.rates import components, peaks, review
from turning.report import setup
from turning.storage import dumps, loads

CONFIG = """[DISPLAY]
MAX_LINEAR_VELOCITY = 100
[TRAJ]
LINEAR_UNITS = inch
COORDINATES = X Z
MAX_LINEAR_VELOCITY = .5
[AXIS_X]
MAX_VELOCITY = 0.25
[AXIS_Z]
MAX_VELOCITY = 1
[SPINDLE_0]
MAX_FORWARD_VELOCITY = 1500
MAX_REVERSE_VELOCITY = 0
[HAL]
HALFILE = private
HALFILE = secret
[EMCIO]
TOOL_TABLE = hidden.tbl
"""


def test_limits_snapshot_and_cli(tmp_path):
    source = tmp_path / "shop.ini"
    source.write_text(CONFIG, encoding="utf-8-sig")
    ini = source.read_bytes()
    limits = read_ini(source, "2.9.10")
    assert limits == Limits(sha256(ini).hexdigest(), "2.9.10", "inch", 6.35, 25.4, 12.7, 1500, 0)
    source_job = replace(journal(), units=Units.MM)
    positions = tmp_path / "v1.json"
    capture(source_job, "Bench").save(positions)
    target = tmp_path / "v2.json"
    args = [
        str(source),
        str(target),
        "--version",
        "2.9.10",
        "--name",
        "Bench",
        "--positions",
        str(positions),
    ]
    main(args)
    assert source.read_bytes() == ini
    raw = target.read_text()
    assert "turning-machine-2" in raw
    assert not any(token in raw for token in ("secret", "private", "hidden", "shop.ini", "HALFILE"))
    with pytest.raises(SystemExit):
        main(args)
    assert target.read_text() == raw
    profile = read(target)
    j = profile.apply(source_job)
    assert j.limits == limits and j.units == Units.MM and loads(dumps(j)) == j
    assert capture(j, "Bench") == profile
    assert read(positions).apply(j).limits is None
    assert '"limits"' not in dumps(source_job)


@pytest.mark.parametrize(
    "extra",
    [
        "#INCLUDE extra.ini",
        "[TRAJ]\nLINEAR_UNITS = mm",
        "[AXIS_Z]\nMAX_VELOCITY=2",
        "[broken",
        "[TRAJ]\nCOORDINATES = XZ",
    ],
)
def test_reject_ambiguous_config(tmp_path, extra):
    path = tmp_path / "machine.ini"
    path.write_text(CONFIG + extra)
    with pytest.raises(ValueError):
        read_ini(path)


@pytest.mark.parametrize(
    "literal", ["0", "-2", "NaN", "INF", "2_0", "1e999", "#<var>", "1 + 1", "4 ; comment", ""]
)
def test_literal_rates_only(tmp_path, literal):
    path = tmp_path / "machine.ini"
    path.write_text(CONFIG.replace("= 0.25", "= " + literal))
    with pytest.raises(ValueError):
        read_ini(path)


def test_unset_and_spindle_defaults(tmp_path):
    path = tmp_path / "mm.ini"
    path.write_text("[TRAJ]\nLINEAR_UNITS = mm\n[SPINDLE_0]\nMAX_FORWARD_VELOCITY = 1500\n")
    snap = read_ini(path)
    assert snap.x_mm_s is None and snap.reverse_rpm == 1500
    rows = review(generate(replace(journal(), limits=snap)))
    assert "unknown limit" in " ".join(rows)
    assert not any(s.startswith("Review") for s in rows)


def test_twin_start_pullout_uses_radial_motion_and_actual_lead(tmp_path):
    path = tmp_path / "lathe.ini"
    path.write_text(CONFIG)
    j = twin_start()
    r = generate(j)
    assert not peaks(r)
    target = replace(j, limits=read_ini(path), target="Bench")
    checked = generate(target)
    assert draft(checked) == draft(r)
    values = {row.axis: row for row in peaks(checked)}
    z = 2 * 1.5875 * 200 / 60
    x = (1.27 + 0.9) * 200 / 60
    assert values["Z"].rate == pytest.approx(z)
    assert not values["Z"].exceeds
    assert values["X radial"].rate == pytest.approx(x)
    assert values["X radial"].action == "pullout"
    assert values["X radial"].exceeds
    assert values["path"].rate == pytest.approx(hypot(x, z))
    assert values["path"].exceeds
    sheet = setup(checked)
    assert "reduce programmed spindle speed" in sheet
    assert "Review   Sync X radial" in sheet
    assert target.limits.source_sha256[:12] in sheet
    assert peaks(replace(checked, job=replace(target, units=Units.MM))) == peaks(checked)


def test_hand_and_tap_reversal(tmp_path):
    path = tmp_path / "shop.ini"
    path.write_text(CONFIG)
    limits = read_ini(path)
    tap = peaks(generate(replace(tapped_hole(), limits=limits)))
    reverse = next(d for d in tap if d.axis == "reverse")
    assert reverse.action == "tap return" and reverse.rate == 200 and reverse.exceeds
    left = peaks(generate(replace(bore_thread(), limits=limits)))
    assert [v.axis for v in left if v.mode == "Spindle"] == ["reverse"]


@pytest.mark.parametrize("direction", [1, -1])
def test_rate_extrema_inside_arcs(direction):
    path = Curve.rotate(rect(8, -direction * pi / 4), 0j, direction * pi)
    assert components(path) == (1, 1)
    assert components(Curve(0, 3 + 4j)) == pytest.approx((0.8, 0.6))
