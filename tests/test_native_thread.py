"""Interpreter-only G33 experiments. No user input, machine interface or output post."""

import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from importlib.util import find_spec
from pathlib import Path

import pytest


def probes():
    # Both forms cross the same Z0 datum. Additional air travel is only
    # a research hypothesis. Nothing here qualifies an actual approach.
    for unit, scale in (("G20", 25.4), ("G21", 1.0)):
        for direction in ("M3", "M4"):
            for starts, pitch, slope in ((2, 1.5875, 0.0), (3, 1.5, 1 / 32)):
                lead = starts * pitch
                sign = 1 if direction == "M3" else -1
                for index in range(starts):
                    extra = (sign * index) % starts
                    entry = math.ceil(6.35 / lead) * lead + extra * pitch
                    end = -22
                    stop = -25
                    r = 9.0
                    target = r - slope * end
                    exit_radius = 11.0
                    drive = lead * math.hypot(1, slope)
                    pull = lead * math.hypot(1, (exit_radius - target) / (end - stop))
                    name = f"thread_{unit}_{direction}_{starts}_{index}"
                    body = (
                        f"N10 G18 G7 G90 G40 G80 G97 G95 G61 {unit}\n"
                        f"N20 G0 X{2 * (r - slope * entry) / scale:.12f} Z{entry / scale:.12f}\n"
                        f"N30 S200 {direction}\n"
                        f"N40 G33 X{2 * target / scale:.12f} Z{end / scale:.12f} K{drive / scale:.12f}\n"
                        f"N50 G33 X{2 * exit_radius / scale:.12f} Z{stop / scale:.12f} K{pull / scale:.12f}\n"
                        "N60 M5\nN70 M2\n"
                    )
                    yield name, body


def capture(body, trace, geometry):
    calls = re.findall(r"\bN(\d+)\s+([^\r\n]+)", trace)
    return {
        "fixture_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "commands": [
            [int(n), call]
            for n, call in calls
            if call.startswith(
                (
                    "STRAIGHT_",
                    "ARC_FEED",
                    "RIGID_TAP",
                    "START_SPEED_FEED_SYNC",
                    "STOP_SPEED_FEED_SYNCH",
                    "START_SPINDLE_",
                    "SET_SPINDLE_SPEED",
                )
            )
        ],
        "callbacks_in": json.loads(
            next(s[6:] for s in geometry.splitlines() if s.startswith("TRACE "))
        ),
    }


def measure(name, body, record):
    _, unit, rotation, n, i = name.split("_")
    scale = 25.4 if unit == "G20" else 1.0
    sign = 1 if rotation == "M3" else -1
    hand = "CLOCKWISE" if sign == 1 else "COUNTERCLOCKWISE"
    starts, index = int(n), int(i)
    lead, slope = {2: (3.175, 0), 3: (4.5, 0.03125)}[starts]
    assert record["fixture_sha256"] == hashlib.sha256(body.encode()).hexdigest()
    moves = record["callbacks_in"]
    assert [m[0] for m in moves] == ["rapid", "line", "line"]
    points = []
    for m in moves:
        assert len(m) == 10 and not any(m[2:3] + m[4:])
        points.append(complex(m[3], m[1]) * 25.4)
    a, b, c = points
    assert 6.35 - 1e-9 <= a.real < 6.35 + 2 * lead
    assert abs(a.imag - (9 - slope * a.real)) < 1e-9
    assert abs(b - complex(-22, 9 + slope * 22)) < 1e-9
    assert abs(c - complex(-25, 11)) < 1e-9

    def motion(kind, point):
        return f"STRAIGHT_{kind}({point.imag / scale:.4f}, 0.0000, {point.real / scale:.4f}, 0.0000, 0.0000, 0.0000)"

    expected = [
        [20, motion("TRAVERSE", a)],
        [30, "SET_SPINDLE_SPEED(0, 200.0000)"],
        [30, f"START_SPINDLE_{hand}(0)"],
    ]
    turns = []
    for line, start, end in ((40, a, b), (50, b, c)):
        # The standalone printer rounds K to six decimals. Check its display
        # separately from the unrounded word used in this ideal phase model.
        word = next(row for row in body.splitlines() if row.startswith(f"N{line} "))
        k = float(word.split(" K")[1])
        expected.extend(
            [
                [line, f"START_SPEED_FEED_SYNC({k:.6f},0)"],
                [line, motion("FEED", end)],
                [line, "STOP_SPEED_FEED_SYNCH()"],
            ]
        )
        turns.append(abs(end - start) / (k * scale))
    assert record["commands"] == expected
    # Interpolate on the first straight drive and accumulate through the
    # junction. This assumes no missed index, restart or following error.
    seen = [turns[0] * a.real / (a.real - b.real), turns[0], sum(turns)]
    errors = []
    for z, revs in zip((0, b.real, c.real), seen, strict=True):
        # Only phase at Z0 wraps. An extra revolution later must be detected.
        initial = math.remainder(sign * seen[0] - index / starts, 1)
        errors.append(abs(initial * lead + sign * ((revs - seen[0]) * lead + z)))
    assert max(errors) <= 0.0001, "Registration drift at the face, end or pullout"
    return max(errors)


def test_archived_phase_hypotheses():
    path = Path(__file__).resolve().parents[1] / "evidence" / "debian13-g33.json"
    evidence = json.loads(path.read_text(encoding="utf8"))
    cases = dict(probes())
    assert len(cases) == 20 and cases.keys() == evidence["cases"].keys()
    for name, body in cases.items():
        record = evidence["cases"][name]
        assert measure(name, body, record) == pytest.approx(record["ideal_error_mm"], abs=1e-10)


@pytest.mark.skipif(
    not shutil.which("rs274") or find_spec("gcode") is None,
    reason="Needs LinuxCNC standalone and its Python binding",
)
def test_native_phase_hypotheses():
    probe = Path(__file__).with_name("native_geometry.py").resolve()
    for name, body in probes():
        output = []
        for command in (
            ["rs274", "-n", "2", "-g", "-t", "tool.tbl", "probe.ngc"],
            [sys.executable, str(probe)],
        ):
            with tempfile.TemporaryDirectory() as root:
                path = Path(root)
                (path / "tool.tbl").write_text("T1 P1 Z0 X0\n")
                (path / "probe.ngc").write_text(body)
                output.append(
                    subprocess.run(
                        command,
                        cwd=root,
                        timeout=30,
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                    ).stdout
                )
        measure(name, body, capture(body, *output))


@pytest.mark.parametrize("fault", ["wrong start", "axial K on taper", "whole turn in pullout"])
def test_inconsistent_phase_even_with_matching_canonical_words(fault):
    path = Path(__file__).resolve().parents[1] / "evidence" / "debian13-g33.json"
    name = "thread_G21_M4_3_1"
    body = dict(probes())[name]
    record = json.loads(path.read_text(encoding="utf8"))["cases"][name]
    if fault == "wrong start":
        name = "thread_G21_M4_3_2"
    else:
        # Deliberately modify both the source and its reported K. The
        # independent registration test must catch a consistent bad pair.
        if fault == "axial K on taper":
            line, value = 40, 4.5
        else:
            line = 50
            value = math.hypot(3, 11 - 9.6875) / (3 / 4.5 + 1)
        rows = body.splitlines()
        idx = next(i for i, row in enumerate(rows) if row.startswith(f"N{line} "))
        rows[idx] = rows[idx].split(" K")[0] + f" K{value:.12f}"
        body = "\n".join(rows) + "\n"
        record["fixture_sha256"] = hashlib.sha256(body.encode()).hexdigest()
        for call in record["commands"]:
            if call[0] == line and call[1].startswith("START_SPEED_FEED_SYNC"):
                call[1] = f"START_SPEED_FEED_SYNC({value:.6f},0)"
    with pytest.raises(AssertionError, match="Registration drift"):
        measure(name, body, record)
