from dataclasses import replace
from hashlib import sha256

import pytest

from turning.catalog import write_snapshot
from turning.domain import Block, Family
from turning.examples import journal, twin_start
from turning.planner import generate
from turning.post import draft, verify
from turning.replay import replay
from turning.report import Review, main, setup
from turning.storage import save


def test_exact_block_sequence_and_terminal_notes():
    j = journal()
    op = j.operations[0]
    event = replace(op, id="stop", family=Family.BLOCK, block=Block("M0", j.units))
    end = replace(event, id="end", block=Block("G1 X0\n; pause here", j.units))
    result = generate(replace(j, operations=(event, op, end)))
    listing = draft(result)
    assert replay(result, listing).limitation
    for old, new in [
        ("; | M0", "; | M1"),
        ("; | G1 X0", "; | G1 X1"),
        ("; | ; pause here", "; | ; other"),
        ("; BLOCK operator event", "; BLOCK restored"),
    ]:
        assert old in listing.text
        with pytest.raises(ValueError, match="custom block"):
            verify(result, replace(listing, text=listing.text.replace(old, new)))
    lines = listing.text.splitlines()
    i = lines.index("; | M0")
    lines[i], lines[i + 1] = lines[i + 1], lines[i]
    with pytest.raises(ValueError, match="custom block"):
        verify(result, replace(listing, text="\n".join(lines)))


def test_annotation_integrity_and_evidence_binding():
    r = generate(twin_start())
    out = draft(r)
    ev = replay(r, out)
    assert ev.assumed_starts == 1 and ev.draft_sha256 == sha256(out.text.encode()).hexdigest()
    sheet = setup(r, ev)
    assert ev.draft_sha256 in sheet and "Synchronization intent only" in sheet
    changed = replace(r, job=replace(r.job, name="Different revision"))
    with pytest.raises(ValueError, match="another plan"):
        setup(changed, ev)
    with pytest.raises(ValueError, match="changed after replay"):
        Review(r, replace(out, text=out.text + "\n"), ev)
    line = next(l for l in out.text.splitlines() if l.startswith("(SYNC "))
    for bad in (line[:-1], line + ")", line.replace("(SYNC", "(INVALID")):
        with pytest.raises(ValueError):
            verify(r, replace(out, text=out.text.replace(line, bad)))
    with pytest.raises(ValueError):
        verify(r, replace(out, text=""))


def test_regenerate_review_exactly_with_snapshot(tmp_path):
    job = journal()
    project = tmp_path / "part.json"
    review = tmp_path / "review.txt"
    snapshot = tmp_path / "tools.json"
    write_snapshot(snapshot, job.tools)
    save(project, job)
    args = [str(project), str(review), "--catalog", str(snapshot)]
    main(args)
    text = review.read_text(encoding="utf-8")
    from turning.build_info import source_id

    assert "Tool snapshot" in text and "Draft SHA-256" in text
    assert "Source SHA-256   " + source_id() in text
    assert sha256(text.split("\n\nDraft listing\n\n")[1].encode()).hexdigest() in text
    main([*args, "--check"])
    setup_path = tmp_path / "setup.txt"
    sheet_args = [str(project), str(setup_path), "--setup-only", "--catalog", str(snapshot)]
    main(sheet_args)
    main([*sheet_args, "--check"])
    assert setup_path.read_text(encoding="utf-8") == text.split("\n\nDraft listing\n\n")[0] + "\n"
    with pytest.raises(SystemExit):
        main([*args[:2], "--check"])
    for old, new in [("G18", "G17"), ("Offline review", "Approved")]:
        modified = text.replace(old, new)
        review.write_text(modified, encoding="utf-8")
        with pytest.raises(SystemExit):
            main([*args, "--check"])
        assert review.read_text(encoding="utf-8") == modified
    review.write_text(text, encoding="utf-8")
    save(project, replace(job, name="Later revision"))
    with pytest.raises(SystemExit):
        main([*args, "--check"])


def test_count_actual_cycles_and_assumed_start_events():
    from turning.examples import stepped

    job = stepped()
    op = replace(job.operations[2], cycle83=True, peck=5)
    for enabled, count in [(True, 1), (False, 0)]:
        r = generate(replace(job, operations=(replace(op, cycle83=enabled),)))
        listing = draft(r)
        ev = replay(r, listing)
        assert ev.assumed_starts == 1 and ev.peck_cycles == count
        sheet = setup(r, ev)
        assert ("G83 cycles expanded" in sheet) == enabled
        assert "Assumed starts 1" in sheet


def test_blank_condition_does_not_confuse_through_and_blind():
    from turning.domain import Stock, Units
    from turning.report import blank_description

    s = Stock(25.4, -50.8, 0.508)
    assert "Solid blank" in blank_description(s, Units.IN)
    s = replace(s, pilot_diameter=6.35)
    for bottom in (None, s.rear):
        assert "Pilot Ø0.25 through" in blank_description(replace(s, pilot_bottom=bottom), Units.IN)
    for bottom, label in [(0, "Z0 · depth 0.02"), (-25.4, "Z-1 · depth 1.02")]:
        assert "Pilot Ø0.25 blind to " + label in blank_description(
            replace(s, pilot_bottom=bottom), Units.IN
        )
    # A thin membrane still matters.
    assert "blind" in blank_description(replace(s, pilot_bottom=s.rear + 0.001), Units.MM)


def test_realized_setup_order_and_dimensions():
    from turning.examples import manual_changes
    from turning.report import sequence_rows

    job = manual_changes()
    spare = replace(job.tools[0], number=12, name="Spare")
    job = replace(job, tools=(spare, *reversed(job.tools)))
    result = generate(job)
    assert any(s.transfer for s in result.strokes)
    rows = list(sequence_rows(result))
    assert [row.split()[0] for row in rows if row.startswith("T") and row[1:2].isdigit()] == [
        "T1",
        "T4",
        "T2",
        "T5",
        "T3",
    ]
    assert "No planned strokes   T12" in rows
    for model in ("insert only", "insert and simplified bar", "point and flute envelope"):
        assert any(row.endswith("Model · " + model) for row in rows)
    assert "3. Pilot   ·   drill   ·   T4   ·   1 stroke" in rows
    assert "11. Kerf   ·   part   ·   T3   ·   1 stroke" in rows
    assert any("Bar Ø8   Length 40   Projection 1" in row for row in rows)
    assert any("Width 3   Corner R0.2" in row for row in rows)
    assert any("Ø10   Point 118.0725°   Flute length 50" in row for row in rows)


def test_setup_event_and_tool_reuse():
    from turning.domain import Event
    from turning.report import sequence_rows

    j = journal()
    op = j.operations[0]
    t = replace(j.tools[0], number=7)
    op = replace(op, early_face=True, finish=replace(op.finish, tool=7))
    pause = replace(
        op,
        id="pause",
        name="Measure",
        family=Family.BLOCK,
        block=Block("M0", j.units, event=Event.PAUSE),
    )
    r = generate(replace(j, tools=(*j.tools, t), operations=(pause, op)))
    lines = list(sequence_rows(r))
    assert any("Measure   ·   custom block   ·   M0" in row for row in lines)
    assert any("T1 → T7 → T1 → T7" in row for row in lines)
    assert any("Nose R0.0314961   IC 0.5" in row for row in lines)
    assert "Check custom blocks separately for handwritten tool calls." in lines


@pytest.mark.parametrize(
    "units,label,word,other", [("in", "INCH", "G20", "METRIC"), ("mm", "METRIC", "G21", "INCH")]
)
def test_first_comment_names_program_units(units, label, word, other):
    from turning.domain import Units
    from turning.post import decode

    listing = draft(generate(replace(journal(), units=Units(units))))
    lines = listing.text.splitlines()
    assert label in lines[0] and lines[2].endswith(word)
    assert not listing.review_only and lines.count("M2") == 1 and lines[-2:] == ["M5", "M2"]
    assert next(s for s in lines if not s.startswith("(")).startswith("G18 ")
    with pytest.raises(ValueError):
        list(decode(listing.text.replace(lines[1], "M2")))
    assert "(Toolpath 1 - " in listing.text
    assert "(Retract)" in listing.text and "Withdraw" not in listing.text
    assert list(decode(listing.text))
    with pytest.raises(ValueError, match="header units"):
        list(decode(listing.text.replace(label, other, 1)))


def test_review_binds_setup_and_compares_both_formats():
    result = generate(journal())
    listing = draft(result)
    evidence = replay(result, listing)
    review = Review(result, listing, evidence)
    job = result.job
    sheet = review.text(job, setup_only=True)
    full = review.text(job)
    assert review.compare(sheet, job) == "Setup sheet"
    assert review.compare(full, job) == "Full review"
    with pytest.raises(ValueError, match="another plan"):
        Review(replace(result, job=replace(job, name="Other")), listing, evidence)
    with pytest.raises(ValueError, match="changed after replay"):
        review.text(replace(job, name="Other"))
    with pytest.raises(ValueError, match="G-code line 3"):
        review.compare(full.replace("G18 G7", "G17 G7"), job)
    with pytest.raises(ValueError, match="Setup differs at line 1"):
        review.compare("Other" + sheet, job)
    for altered in (
        sheet[:-1],
        sheet + "G0 X0",
        full[:-1],
        full + "M2",
        full.replace("Draft listing", "Draft"),
    ):
        with pytest.raises(ValueError):
            review.compare(altered, job)


def test_verify_companion_against_replayed_listing(tmp_path, capsys):
    job = journal()
    project = tmp_path / "part.1.json"
    save(project, job)
    companion = project.with_suffix(".ngc")
    sheet = tmp_path / "elsewhere.txt"
    args = [str(project), str(sheet), "--setup-only"]
    with pytest.raises(SystemExit):
        main([*args, "--check-ngc"])
    assert not sheet.exists()
    main(args)
    check = [*args, "--check", "--check-ngc"]
    with pytest.raises(SystemExit):
        main(check)
    assert not companion.exists()
    original = draft(generate(job)).text.encode()
    companion.write_bytes(original)
    main(check)
    assert "byte for byte" in capsys.readouterr().out
    for raw, message in [
        (original.replace(b"(VERIFY", b"(CHECK", 1), "G-code line 2"),
        (original.replace(b"\n", b"\r\n"), "line endings"),
        (b"\xef\xbb\xbf" + original, "encoding"),
        (b"\xff", "UTF-8"),
        (original + b"M3\n", "G-code line"),
    ]:
        companion.write_bytes(raw)
        with pytest.raises(SystemExit):
            main(check)
        assert message in capsys.readouterr().err
        assert companion.read_bytes() == raw


def test_saved_target_evidence(tmp_path, capsys, monkeypatch):
    import json

    from turning import report
    from turning.linuxcnc import read_ini
    from turning.machine import Machine, WorkPosition

    ini = tmp_path / "lathe.ini"
    raw = b"[TRAJ]\nLINEAR_UNITS=mm\nMAX_LINEAR_VELOCITY=0.01\n"
    ini.write_bytes(raw)
    machine = Machine(
        "Bench",
        None,
        WorkPosition(64, 20),
        schema="turning-machine-2",
        limits=read_ini(ini, "2.9.10"),
    )
    defaults = tmp_path / "defaults.json"
    machine.save(defaults)
    job = machine.apply(journal())
    project = tmp_path / "project.json"
    save(project, job)
    program = project.with_suffix(".ngc")
    program.write_bytes(draft(generate(job)).text.encode())
    sheet = tmp_path / "setup.txt"
    output = tmp_path / "record.json"
    args = [str(project), str(sheet), "--setup-only"]
    main(args)
    check = [
        *args,
        "--check",
        "--check-ngc",
        "--machine",
        str(defaults),
        "--ini",
        str(ini),
        "--record",
        str(output),
    ]
    main(check)
    saved = output.read_bytes()
    evidence = json.loads(saved)
    assert evidence["environment"]["machine_qualification"] == "unverified"
    assert evidence["native_replay"] == "unverified"
    assert evidence["toolpaths"][0]["family"] == "profile"
    assert evidence["toolpaths"][0]["strokes_excluding_transfers"] > 0
    assert evidence["rate_warnings"] and evidence["ini_copy"]["version"] == "2.9.10"
    assert evidence["file_sha256"] == {
        key: sha256(path.read_bytes()).hexdigest()
        for key, path in [
            ("ngc", program),
            ("project", project),
            ("machine", defaults),
            ("ini", ini),
            ("review", sheet),
        ]
    }
    assert evidence["review_only"] is False
    assert evidence["file_sha256"]["ngc"] == evidence["replay"]["draft_sha256"]
    assert str(tmp_path) not in saved.decode()
    with pytest.raises(SystemExit):
        main(check)
    assert saved == output.read_bytes()
    output.unlink()
    for other, message in [
        (replace(machine, name="Other"), "Machine name"),
        (replace(machine, park=None), "park position"),
        (replace(machine, limits=replace(machine.limits, path_mm_s=12)), "Machine limits"),
    ]:
        defaults.unlink()
        other.save(defaults)
        with pytest.raises(SystemExit):
            main(check)
        assert message in capsys.readouterr().err and not output.exists()
    defaults.unlink()
    machine.save(defaults)
    ini.write_bytes(raw + b"; same rates but changed source\n")
    with pytest.raises(SystemExit):
        main(check)
    assert "INI copy differs" in capsys.readouterr().err and not output.exists()
    ini.write_bytes(raw)
    original = report._record

    def changed(*a):
        project.write_bytes(project.read_bytes() + b"\n")
        original(*a)

    monkeypatch.setattr(report, "_record", changed)
    with pytest.raises(SystemExit):
        main(check)
    assert "changed during verification" in capsys.readouterr().err and not output.exists()


def test_record_distinguishes_quick_moves_and_opaque_blocks(tmp_path, capsys):
    import json

    from turning.domain import Motion, Point
    from turning.linuxcnc import read_ini
    from turning.machine import capture

    j = journal()
    quick = replace(
        j.operations[0],
        family=Family.QUICK,
        rough=None,
        moves=(Motion(Point(2, 5)), Motion(Point(2, 4), True), Motion(Point(0, 4))),
    )
    opaque = replace(
        j.operations[0],
        id="last",
        family=Family.BLOCK,
        block=Block("G1 X0\n; confidential", j.units),
    )
    ini = tmp_path / "source.ini"
    ini.write_bytes(b"[TRAJ]\nLINEAR_UNITS=inch\n[AXIS_X]\nMAX_VELOCITY=1\n")
    job = replace(j, operations=(quick, opaque), target="confidential", limits=read_ini(ini))
    defaults = tmp_path / "defaults.json"
    capture(job, job.target).save(defaults)
    project = tmp_path / "part.json"
    save(project, job)
    snapshot = tmp_path / "confidential.json"
    write_snapshot(snapshot, job.tools)
    project.with_suffix(".ngc").write_bytes(draft(generate(job)).text.encode())
    args = [str(project), str(tmp_path / "review.txt"), "--catalog", str(snapshot)]
    main(args)
    record = tmp_path / "record.json"
    main(
        [
            *args,
            "--check",
            "--check-ngc",
            "--ini",
            str(ini),
            "--machine",
            str(defaults),
            "--record",
            str(record),
        ]
    )
    raw = record.read_bytes()
    assert b"confidential" not in raw
    data = json.loads(raw)
    assert "Simulation only" in capsys.readouterr().out
    assert data["review_only"] is True
    assert data["version_source"] == "unknown"
    assert data["file_sha256"]["catalog"] == sha256(snapshot.read_bytes()).hexdigest()
    moves, block = data["toolpaths"]
    assert moves["family"] == "quick move" and moves["strokes_excluding_transfers"] > 0
    assert block["family"] == "custom block" and not block["strokes_excluding_transfers"]
    assert "Block effects" in data["replay"]["limitation"]
    assert data["replay"]["difference_mm2"] is None
