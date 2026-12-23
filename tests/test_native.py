"""Standalone LinuxCNC interpreter checks. Only fixed synthetic fixtures."""

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest

from turning.domain import Family, GrooveFinish, Strategy, Units
from turning.examples import (
    divided_recesses,
    face_groove,
    journal,
    profile_groove,
    recesses,
    split_relief,
    stepped,
    taper_trial,
)
from turning.geometry import resolve
from turning.kernel import Curve
from turning.planner import generate
from turning.post import decode, deviation, draft


def pair_fixtures():
    from turning.examples import paired_grooves

    yield from fixture_rows(
        {"pair_" + side.lower(): paired_grooves(side) for side in ("OD", "ID", "face")}
    )


def shelf_fixtures():
    from turning.examples import interrupted_groove

    yield from fixture_rows(
        {"shelf_" + side.lower(): interrupted_groove(side) for side in ("OD", "ID", "face")}
    )


def cone_fixtures():
    from turning.examples import face_taper

    yield from fixture_rows({"cone_front": face_taper(), "cone_reverse": face_taper(True)})


def annulus_fixtures():
    from turning.examples import faced_bore

    j = faced_bore()
    op = j.operations[0]
    yield from fixture_rows(
        {
            "annulus_z": j,
            "annulus_early": replace(j, operations=(replace(op, early_face=True),)),
            "annulus_x": replace(j, operations=(replace(op, strategy=Strategy.X),)),
            "annulus_contour": replace(j, operations=(replace(op, strategy=Strategy.CONTOUR),)),
        }
    )


def tangent_fixtures():
    from turning.geometry import corner, tangent_solutions, with_arc

    j = journal()
    p = corner(replace(j.profiles[0], divisions=()), "C", 0.4, rounded=False)
    ((_, arc),) = tangent_solutions(p, 3)
    yield from fixture_rows({"tangent_journal": replace(j, profiles=(with_arc(p, 3, arc),))})


def undercut_fixtures():
    from turning.examples import undercut_groove

    yield from fixture_rows(
        {"undercut_" + side.lower(): undercut_groove(side) for side in ("OD", "ID", "face")}
    )


def scope_fixtures():
    from turning.examples import faced_bore

    j = faced_bore()
    o = j.operations[0]
    yield from fixture_rows(
        {
            "scope_gap": replace(j, operations=(replace(o, finish_edges=("v2", "v4")),)),
            "scope_late": replace(j, operations=(replace(o, finish_edges=("v2", "v3")),)),
            "scope_early": replace(
                j, operations=(replace(o, finish_edges=("v2", "v3"), early_face=True),)
            ),
        }
    )


def timing_fixtures():
    from turning.examples import face_taper, faced_bore

    def early(j, edges=None, repeat=False):
        op = replace(
            j.operations[0],
            early_face=True,
            finish_edges=edges,
            finish_passes=2 if repeat else 1,
            spring=1 if repeat else 0,
        )
        return replace(j, operations=(op,))

    yield from fixture_rows(
        {
            "timing_adjacent": early(journal(), ("C", "J")),
            "timing_separate": early(journal(), ("C", "D")),
            "timing_taper": early(face_taper(True), ("C", "J")),
            "timing_outside": early(journal(), repeat=True),
            "timing_inside": early(faced_bore(), repeat=True),
        }
    )


def entrance_fixtures():
    from turning.examples import blended_bore, faced_bore
    from turning.geometry import corner

    j = faced_bore()
    op = j.operations[0]
    rounded = corner(j.profiles[0], "v2", 1, rounded=True)
    bevel = corner(j.profiles[0], "v2", 1, rounded=False)
    yield from fixture_rows(
        {
            "entrance_blend": blended_bore(),
            "entrance_round": replace(
                j, profiles=(rounded,), operations=(replace(op, early_face=True),)
            ),
            "entrance_bevel": replace(
                j, profiles=(bevel,), operations=(replace(op, strategy=Strategy.X),)
            ),
            "entrance_exact": replace(
                j, operations=(replace(op, leave_dia=0, doc=0.25, cleanup=False, finish=None),)
            ),
        }
    )


def button_rest_fixtures():
    from turning.examples import blended_bore

    job = blended_bore()
    first = job.operations[0]
    for name, nose, strategy in (
        ("repeat", 0.4, Strategy.Z),
        ("smaller_x", 0.2, Strategy.X),
        ("smaller_z", 0.2, Strategy.Z),
    ):
        spare = replace(job.tools[0], number=3, nose=nose)
        again = replace(
            first,
            id="again",
            strategy=strategy,
            rough=replace(first.rough, tool=3),
            doc=None,
            count=1,
            leave_dia=0,
            finish=first.finish if nose == 0.4 else None,
        )
        yield from fixture_rows(
            {"button_" + name: replace(job, operations=(first, again), tools=(*job.tools, spare))}
        )


def rest_fixtures():
    from turning.examples import faced_bore

    base = journal()
    for timing in (False, True):
        op = replace(
            base.operations[0], strategy=Strategy.X, doc=1.27, early_face=timing, cleanup=False
        )
        yield from fixture_rows(
            {"shoulder_x_early" if timing else "shoulder_x": replace(base, operations=(op,))}
        )

    for name, job in (("od", journal()), ("id", faced_bore())):
        op = job.operations[0]
        pre = replace(op, id="pre", finish=None, leave_dia=0.4)
        for mode, doc, count in (("doc", 0.12, None), ("count", None, 8)):
            rest = replace(op, id="rest", leave_dia=0.1, doc=doc, count=count)
            yield from fixture_rows(
                {f"rest_face_{name}_{mode}": replace(job, operations=(pre, rest))}
            )


def recess_rest_fixtures():
    for inside in (False, True):
        j = recesses(inside)
        side = "id" if inside else "od"
        p = j.profiles[0]
        v = p.vertices[-1]
        rear = replace(v, point=replace(v.point, z=-19))
        slope = replace(p, vertices=(*p.vertices[:-1], rear))
        jobs = {"return_" + side: replace(j, profiles=(slope,))}
        first = j.operations[0]
        for name, radius in (("repeat", 0.4), ("small", 0.2)):
            spare = replace(j.tools[0], number=4, nose=radius)
            second = replace(
                first,
                id="repeat",
                strategy=Strategy.X,
                leave_dia=0,
                rough=replace(first.rough, tool=4),
                doc=0.25,
                finish=first.finish if radius == 0.4 else None,
            )
            jobs[f"rest_recess_{side}_{name}"] = replace(
                j, operations=(first, second), tools=(*j.tools, spare)
            )
        yield from fixture_rows(jobs)


def peck_fixtures():
    j = journal()
    jobs = {}
    for strategy in (Strategy.Z, Strategy.X, Strategy.CONTOUR):
        op = replace(j.operations[0], strategy=strategy, rough_peck=1.0)
        jobs["profile_peck_" + strategy.value] = replace(j, operations=(op,))
    for internal in (False, True):
        window = recesses(internal)
        op = replace(window.operations[0], doc=None, count=5, rough_peck=3.0)
        name = "profile_peck_window_id" if internal else "profile_peck_window_od"
        jobs[name] = replace(window, operations=(op,))
    yield from fixture_rows(jobs)


def counted_cleanup_fixtures():
    from button_cases import button_opening

    from turning.examples import blended_bore, bushing

    bore = blended_bore()
    bore = replace(
        bore, stock=replace(bore.stock, pilot_diameter=16.8), tools=(bushing().tools[1],)
    )
    jobs = {
        "button_entry_od": button_opening(False, True, 0.0),
        "button_entry_id": button_opening(True, False, 0.0),
    }
    for name, job, count in (
        ("count_window_id", recesses(True), 5),
        ("count_window_od", recesses(False), 5),
        ("count_blend", bore, 2),
        ("count_trace_only", journal(), 1),
    ):
        op = replace(job.operations[0], doc=None, count=count, cleanup=True)
        jobs[name] = replace(job, operations=(op,))
    yield from fixture_rows(jobs)


def fixtures():
    for name, body, rows, _ in planned_fixtures():
        yield name, body, rows


def planned_fixtures():
    yield from counted_cleanup_fixtures()
    yield from peck_fixtures()
    yield from recess_rest_fixtures()
    yield from button_rest_fixtures()
    yield from rest_fixtures()
    yield from entrance_fixtures()
    yield from timing_fixtures()
    yield from scope_fixtures()
    yield from undercut_fixtures()
    yield from tangent_fixtures()
    yield from annulus_fixtures()
    od = journal()
    yield from fixture_rows(
        {
            "journal_contour": replace(
                od, operations=(replace(od.operations[0], strategy=Strategy.CONTOUR),)
            )
        }
    )
    yield from cone_fixtures()
    yield from shelf_fixtures()
    yield from pair_fixtures()
    yield from station_fixtures()
    yield from manual_fixtures()
    j = stepped()
    jobs = {
        "journal": journal(),
        "stepped": j,
        "face": face_groove(),
        "od": recesses(),
        "id": recesses(True),
    }
    for side in ("OD", "ID", "face"):
        blade = profile_groove(side)
        jobs["blade_" + side.lower()] = replace(
            blade, operations=(replace(blade.operations[0], cleanup=False),)
        )
        jobs["blade_cleanup_" + side.lower()] = blade
    for key in ("od", "id"):
        job = jobs[key]
        jobs[key + "_x"] = replace(
            job, operations=(replace(job.operations[0], strategy=Strategy.X),)
        )
        jobs[key + "_contour"] = replace(
            job, operations=(replace(job.operations[0], strategy=Strategy.CONTOUR),)
        )
    for key, internal in (("od_split", False), ("id_split", True)):
        job = divided_recesses(internal)
        jobs[key] = replace(
            job, operations=(replace(job.operations[0], strategy=Strategy.CONTOUR),)
        )
    for internal in (False, True):
        job = taper_trial(internal, blend=True)
        jobs["exit_id" if internal else "exit_od"] = replace(
            job,
            operations=(replace(job.operations[0], cleanup=False),),
            clearance=replace(job.clearance, trial_exit=True),
        )
    sample = jobs["journal"]
    owners = resolve(sample.profiles[0]).contour_owners()
    cap = replace(sample.operations[0], id="cap", zones=(owners["C"],))
    land = replace(
        sample.operations[0], face=False, zones=(owners["J"], owners["D"]), finish_edges=("J", "D")
    )
    jobs["split"] = replace(sample, operations=(cap, land))
    jobs["partial"] = replace(sample, operations=(replace(cap, finish_edges=("C",)),))
    face = jobs["face"]
    for style in GrooveFinish:
        if style != GrooveFinish.PATTERN:
            jobs["face_" + style.name.lower()] = replace(
                face, operations=(replace(face.operations[0], groove_finish=style),)
            )
    jobs["relief_od"] = split_relief()
    jobs["relief_id"] = split_relief(True)
    jobs["face_break"] = replace(
        face, operations=(replace(face.operations[0], step_percent=75, chip_break=0.2),)
    )
    jobs["radial_break"] = replace(
        j,
        operations=tuple(
            replace(o, peck=0.1 if o.internal else 1, chip_break=0.04 if o.internal else 0.15)
            if o.family in (Family.GROOVE, Family.PART, Family.RELIEF)
            else o
            for o in j.operations
        ),
    )
    for q in (1, 2, 6):
        jobs[f"kerf_q{q}"] = replace(
            j,
            stock=replace(j.stock, pilot_diameter=10),
            tools=(replace(j.tools[2], q=q, width=2),),
            operations=(replace(j.operations[-1], part_stop=12),),
        )
    for step in (5, 6):
        jobs[f"peck{step}"] = replace(
            j, operations=(replace(j.operations[2], cycle83=True, peck=step),)
        )
    yield from fixture_rows(jobs)


def station_fixtures():
    from turning.domain import Point
    from turning.examples import center_work, manual_changes

    j = center_work()
    spot, drill, ream = j.operations
    yield from fixture_rows(
        {
            "station_steps": manual_changes(),
            "station_pecks": replace(
                j,
                change_position=Point(12, 16),
                park=Point(18, 25),
                operations=(spot, replace(drill, cycle83=True), ream),
            ),
        }
    )


def manual_fixtures():
    from turning.manual import detach
    from turning.storage import loads

    center = loads(
        (Path(__file__).resolve().parents[1] / "examples" / "center.json").read_text(
            encoding="utf8"
        )
    )
    spot, pilot, ream = center.operations
    cycle = replace(center, operations=(spot, replace(pilot, cycle83=True), ream))
    blade = profile_groove("ID")
    yield from fixture_rows(
        {
            "center": center,
            "center_cycle": cycle,
            "fixed_peck": detach(cycle, generate(cycle), 1),
            "fixed_id": detach(blade, generate(blade), 0),
        }
    )


def fixture_rows(jobs):
    for name, job in jobs.items():
        for unit in (Units.MM, Units.IN):
            result = generate(replace(job, units=unit))
            listing = draft(result)
            lines = listing.text.splitlines()
            assert (
                lines.count("M2") == 1
                and lines[-1] == "M2"
                and "(SYNC" not in listing.text
                and "(TAP " not in listing.text
            )
            body = []
            for i, line in enumerate(lines[2:], 3):
                if line.startswith("(ASSUME "):
                    line = "G0 " + line[8:-1]
                body.append(f"N{i} {line}")
            yield (
                name + "_" + unit.name,
                "\n".join(body) + "\n",
                [
                    (n, t, s, f, rec.command.path.translate(rec.command.tool.control))
                    for (n, t, s, f, _), rec in zip(
                        decode(listing.text), result.stock.history, strict=True
                    )
                ],
                result,
            )


def expectations(body, rows):
    lines = {int(s[1:].split()[0]): s.split(" ", 1)[1] for s in body.splitlines()}
    scale = 25.4 if lines[3].endswith("G20") else 1
    expected = []
    last = 2
    for n, tool, rpm, feed, c in rows:
        if last != n:
            for i in range(last + 1, n):
                if lines[i].startswith("G0 "):
                    expected.append((i, None, None, None, c.a, None, None))
            if lines[n].startswith("G83 "):
                # Canonical XY positioning at the same location before Z pecking.
                expected.append((n, tool, rpm, None, c.a, None, None))
        expected.append((n, tool, rpm, feed, c.b, c.center, c.sweep))
        last = n

    return lines, scale, expected


def compare(body, rows, trace):
    lines, scale, expected = expectations(body, rows)
    pauses = [
        (n, float(line.split()[1][1:])) for n, line in lines.items() if line.startswith("G4 ")
    ]
    observed = []
    actual = []
    active = rpm = feed = mode = plane = units = None
    finished = False
    for line in trace.splitlines():
        m = re.fullmatch(r"\s*\d+ N([.\d]+)\s+(\w+)\((.*)\)\s*", line)
        if not m:
            assert line.strip() in ("", "executing"), line
            continue
        num, op, data = m.groups()
        if op == "DWELL":
            assert not finished and actual and actual[-1][0] == int(num) - 1
            observed.append((int(num), float(data)))
        elif op == "CHANGE_TOOL":
            active = int(data)
        elif op == "SET_SPINDLE_SPEED":
            rpm = float(data.split(",")[1])
        elif op == "STOP_SPINDLE_TURNING":
            rpm = None
        elif op == "SET_FEED_RATE":
            feed = float(data)
        elif op == "SET_FEED_MODE":
            mode = int(data.split(",")[1])
        elif op == "SELECT_PLANE":
            plane = data
        elif op == "USE_LENGTH_UNITS":
            units = data
        elif op == "PROGRAM_END":
            assert int(num) == max(lines)
            finished = True
        elif op in ("STRAIGHT_TRAVERSE", "STRAIGHT_FEED", "ARC_FEED"):
            assert not finished
            n = int(num)
            assert mode == 1
            assert units == ("CANON_UNITS_MM" if scale == 1 else "CANON_UNITS_INCHES")
            assert plane == ("CANON_PLANE_XY" if lines[n].startswith("G83 ") else "CANON_PLANE_XZ")
            values = list(map(float, data.split(",")))
            if op == "ARC_FEED":
                z, r, cz, cr, turn, y, a, b, d = values
                center = complex(cz, cr)
            else:
                r, y, z, a, b, d = values
                turn = center = None
            assert y == a == b == d == 0
            actual.append(
                (
                    n,
                    active,
                    rpm,
                    None if op == "STRAIGHT_TRAVERSE" else feed,
                    complex(z, r),
                    center,
                    turn,
                )
            )
        else:
            assert not op.startswith(("ARC_", "STRAIGHT_", "RIGID_TAP", "NURBS_")), op
    assert finished and len(expected) == len(actual), (len(expected), len(actual))
    assert pauses == observed

    def check(got, want):
        # The standalone canonical text stream prints just four decimals.
        assert abs(got - want / scale) <= 0.0000500001, (n, got, want / scale)

    for exp, obs in zip(expected, actual, strict=True):
        n, t, s, f, end, center, sweep = exp
        num, tool, speed, rate, p, origin, turn = obs
        assert num == n, (n, num)
        if t is not None:
            assert (tool, speed) == (t, s), (n, tool, speed, t, s)
        if f is None:
            assert rate is None
        else:
            check(rate, f)
        check(p.real, end.real)
        check(p.imag, end.imag)
        if center is None:
            assert origin is None
        else:
            assert turn == (1 if sweep > 0 else -1)
            check(origin.real, center.real)
            check(origin.imag, center.imag)
    return {
        "moves": len(rows),
        "arcs": sum(c.center is not None for *_, c in rows),
        "canonical_moves": len(actual),
        **(
            {"chip_pauses": len(observed), "pause_seconds": sum(t for _, t in observed)}
            if observed
            else {}
        ),
        "fixture_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "trace_sha256": hashlib.sha256(trace.encode()).hexdigest(),
    }


@pytest.mark.skipif(not shutil.which("rs274"), reason="LinuxCNC standalone interpreter absent")
def test_native():
    for name, body, rows in fixtures():
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            (path / "tool.tbl").write_text("".join(f"T{i} P{i} Z0 X0\n" for i in range(1, 11)))
            (path / "probe.ngc").write_text(body)
            proc = subprocess.run(
                ["rs274", "-n", "2", "-g", "-t", "tool.tbl", "probe.ngc"],
                check=False,
                cwd=root,
                timeout=30,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            assert proc.returncode == 0, (name, proc.stdout[-500:])
            compare(body, rows, proc.stdout)


def interpreted_paths(body, rows, trace):
    """Keep only real motion. The synthetic pose and G83 no-op set the next start."""
    curves = []
    lines, _, expected = expectations(body, rows)
    cycles = {i for i, s in lines.items() if s.startswith("G83 ")}
    (payload,) = (x[6:] for x in trace.splitlines() if x.startswith("TRACE "))
    moves = json.loads(payload)
    paths = iter(row[-1] for row in rows)
    start = None
    worst = 0.0
    for exp, move in zip(expected, moves, strict=True):
        n, t, _, feed, end, center, _sweep = exp
        kind, *v = move
        assert kind == ("rapid" if feed is None else "arc" if center is not None else "line")
        if kind == "arc":
            z, r, cz, cr, turn, *extra = v
            assert turn in (-1, 1)
        else:
            r, y, z, *extra = v
            assert y == 0
        assert len(extra) == (7 if kind == "arc" else 6) and not any(extra)
        point = complex(z, r) * 25.4
        if t is None or (feed is None and n in cycles):
            error = abs(point - end)
            if t is not None:
                assert start == point
                cycles.remove(n)
        else:
            native = (
                Curve.arc(start, point, complex(cz, cr) * 25.4, turn < 0)
                if kind == "arc"
                else Curve(start, point)
            )
            error = deviation(next(paths), native)
            curves.append(native)
        # The geometry callback retains full precision. Match the posted path gate.
        assert error <= 0.0001, (n, error)
        worst = max(worst, error)
        start = point
    assert next(paths, None) is None and not cycles
    return worst, curves


def compare_geometry(body, rows, trace):
    return interpreted_paths(body, rows, trace)[0]


def compare_stock(result, rows, curves):
    """Replay interpreter geometry on fresh stock with the fixture's declared tools."""
    from turning import kernel as k
    from turning.accuracy import boundary_bound
    from turning.center import CenterMount, Drill
    from turning.domain import Kind
    from turning.geometry import stock_face
    from turning.stock import StockState
    from turning.tooling import mount

    assert not result.events, "Native stock fixtures require uninterrupted stock history"
    selected = {r[1] for r in rows}
    tools = {
        t.number: CenterMount(Drill(t.width / 2, t.tip_angle, t.length))
        if t.kind == Kind.DRILL
        else mount(t)
        for t in result.job.tools
        if t.number in selected
    }
    shape = stock_face(result.job.stock)
    peak = 0.0
    checks = 0
    cutting = 0
    previous = None
    for i, (record, row, path) in enumerate(
        zip(result.stock.history, rows, curves, strict=True), 1
    ):
        line, number, _, _, _ = row
        tool = tools[number]
        cmd = record.command
        assert not cmd.sync and cmd.tool == tool, (i, line, number)
        observed = replace(cmd, tool=tool, path=path.translate(-tool.control))
        state = StockState(shape).apply([observed])
        shape = state.shape
        contact = bool(k.faces(state.history[-1].removed))
        assert contact == bool(k.faces(record.removed)), (i, line, "changed contact")
        cutting += int(contact)
        if previous is None or record.after is not previous[0] or shape is not previous[1]:
            peak = max(peak, boundary_bound(record.after, shape))
            checks += 1
            previous = record.after, shape
    assert checks and 2 * peak <= 0.001
    for a, b in ((shape, result.stock.shape), (result.stock.shape, shape)):
        assert not k.faces(k.subtract(a, b)), "Native path changed final stock"
    return {"checkpoints": checks, "removing_moves": cutting, "diameter_bound_mm": 2 * peak}


@pytest.mark.skipif(
    importlib.util.find_spec("gcode") is None, reason="LinuxCNC Python binding absent"
)
def test_native_geometry():
    probe = Path(__file__).with_name("native_geometry.py").resolve()
    for name, body, rows, result in planned_fixtures():
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "probe.ngc").write_text(body)
            proc = subprocess.run(
                [sys.executable, str(probe)],
                check=False,
                cwd=root,
                timeout=30,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            assert proc.returncode == 0, (name, proc.stdout[-500:])
            _, curves = interpreted_paths(body, rows, proc.stdout)
            compare_stock(result, rows, curves)


def test_native_comparators_reject_drift_and_missing_motion():
    body = "N3 G21\nN4 G0 X0 Z0\nN5 G1 X0 Z25.4 F1\nN6 M2\n"
    rows = [(5, 1, 100, 1, Curve(0j, 25.4 + 0j))]
    trace = """1 N3 USE_LENGTH_UNITS(CANON_UNITS_MM)
2 N3 SELECT_PLANE(CANON_PLANE_XZ)
3 N3 SET_FEED_MODE(0, 1)
4 N4 CHANGE_TOOL(1)
5 N4 STRAIGHT_TRAVERSE(0,0,0,0,0,0)
6 N5 SET_SPINDLE_SPEED(0, 100)
7 N5 SET_FEED_RATE(1)
8 N5 STRAIGHT_FEED(0,0,25.4,0,0,0)
9 N6 PROGRAM_END()
"""
    assert compare(body, rows, trace)["moves"] == 1
    for corrupt in (
        trace.replace("25.4", "25.41"),
        trace.replace("N5 STRAIGHT_FEED", "N4 STRAIGHT_FEED"),
        trace.split("9 N6")[0],
    ):
        with pytest.raises(AssertionError):
            compare(body, rows, corrupt)
    moves = [["rapid"] + [0] * 9, ["line", 0, 0, 1] + [0] * 6]
    assert compare_geometry(body, rows, "TRACE " + json.dumps(moves)) == 0
    for axis in (1, 3):
        for drift in (0.00011, 0.0006, 0.002):
            changed = [row.copy() for row in moves]
            changed[1][axis] += drift / 25.4
            with pytest.raises(AssertionError):
                compare_geometry(body, rows, "TRACE " + json.dumps(changed))
    with pytest.raises(ValueError):
        compare_geometry(body, rows, "TRACE " + json.dumps(moves[:1]))


def test_native_stock_detects_short_cut_and_lost_contact():
    from turning import kernel as k

    _, _, rows, result = next(fixture_rows({"journal": journal()}))
    paths = [r[-1] for r in rows]
    observed = compare_stock(result, rows, paths)
    assert observed["diameter_bound_mm"] < 1e-7
    assert observed["checkpoints"] > 1
    assert observed["removing_moves"] > 0
    first = next(i for i, rec in enumerate(result.stock.history) if k.faces(rec.removed))
    cut = paths[first]
    # Bypass the path comparator to isolate the chronological stock check.
    paths[first] = Curve(cut.a, cut.point(0.95))
    with pytest.raises(k.GeometryError, match="boundaries"):
        compare_stock(result, rows, paths)
    paths[first] = Curve(cut.a, cut.point(0.01))
    with pytest.raises(AssertionError, match="changed contact"):
        compare_stock(result, rows, paths)


def tap_probes():
    """Fixed interpreter-only experiments. Never accept project text or machine data."""
    for unit, scale in (("G20", 25.4), ("G21", 1.0)):
        for hand in ("M3", "M4"):
            yield (
                f"tap_{unit}_{hand}",
                (
                    f"N10 G18 G7 G90 G40 G80 G97 G95 {unit}\n"
                    f"N20 G0 X0 Z{1.27 / scale:.12f}\nN30 S200 {hand}\n"
                    f"N40 G33.1 Z{-16 / scale:.12f} K{1.5 / scale:.12f}\n"
                    f"N50 G91 G0 Z{2.54 / scale:.12f}\nN60 M5\nN70 M2\n"
                ),
            )


def compare_tap(name, body, trace, geometry):
    scale = 25.4 if "G20" in name else 1.0
    hand = "COUNTERCLOCKWISE" if name.endswith("M4") else "CLOCKWISE"
    assert f"START_SPINDLE_{hand}(0)" in trace
    operations = re.findall(r"N40\s+([^\n]+)", trace)
    assert operations == [
        f"START_SPEED_FEED_SYNC({1.5 / scale:.6f},0)",
        f"RIGID_TAP(0.0000, 0.0000, {-16 / scale:.4f})",
        "STOP_SPEED_FEED_SYNCH()",
    ]
    moves = json.loads(next(x[6:] for x in geometry.splitlines() if x.startswith("TRACE ")))
    assert [m[0] for m in moves] == ["rapid", "tap", "rapid"]
    assert [len(m) for m in moves] == [10, 4, 10]
    for m in moves:
        assert not any(m[1:3] + m[4:])
    points = [m[3] * 25.4 for m in moves]
    error = max(abs(z - expected) for z, expected in zip(points, (1.27, -16, 3.81), strict=True))
    assert error < 1e-8
    return {
        "fixture_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "hand": hand,
        "canonical": operations,
        "callback_z_mm": points,
        "max_endpoint_error_mm": error,
    }


@pytest.mark.skipif(
    not shutil.which("rs274") or importlib.util.find_spec("gcode") is None,
    reason="Requires standalone LinuxCNC and its Python binding",
)
def test_native_tap():
    probe = Path(__file__).with_name("native_geometry.py").resolve()
    for name, body in tap_probes():
        traces = []
        for argv in (
            ["rs274", "-n", "2", "-g", "-t", "tool.tbl", "probe.ngc"],
            [sys.executable, str(probe)],
        ):
            with tempfile.TemporaryDirectory() as root:
                path = Path(root)
                (path / "tool.tbl").write_text("".join(f"T{i} P{i} Z0 X0\n" for i in range(1, 11)))
                (path / "probe.ngc").write_text(body)
                traces.append(
                    subprocess.run(
                        argv,
                        cwd=root,
                        timeout=30,
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                    ).stdout
                )
        compare_tap(name, body, *traces)
