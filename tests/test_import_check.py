import json
from dataclasses import replace

import pytest

from turning.catalog import write_snapshot
from turning.controller import inspect_import, program_units, scan, signature
from turning.domain import Units
from turning.examples import journal
from turning.import_check import main, tracking_message


@pytest.mark.parametrize(
    "text",
    [
        "g 2 0",
        "G020.000",
        "N10G+20.X.1",
        "G2\t0",
        "(ignore ; G21) G20 ;G21",
        "G20\n#<G21>=1\nO<G21> call",
    ],
)
def test_inch_literal(text):
    assert program_units(text) == {Units.IN}


@pytest.mark.parametrize(
    "text", ["G201", "G200", "G21.1", "G2\n0", "(G20)\n;G21", "G2.01", "(unclosed G20\n;G21"]
)
def test_no_literal(text):
    assert not program_units(text)


def test_signed_tools():
    t = journal().tools[0]

    def comment(number):
        return f"(TC_TOOL T{number} Q2 R0 SIG{signature(replace(t, number=number))})"

    text = f"G 2 1 (a;b) {comment(1)}\n{comment(2)}\n{comment(3)}\n{comment(4)}\n{comment(2)} ;{comment(5)}"
    r = inspect_import(text, "in", (replace(t, number=2, nose=0.4), replace(t, number=4)))
    assert r.missing == (1, 3)
    assert r.mismatched == (2,)
    assert "Switch controller mode to mm" in r.warnings()[0]
    assert "T1, T2, T3 missing" in r.warnings()[1]
    assert "Missing: T1, T3" in r.summary()
    assert "Different: T2" in r.summary()
    assert "No tool library supplied" in inspect_import(text, "mm").summary()
    assert not inspect_import("T7 M6", "in", ()).warnings()


def test_incomplete():
    r = inspect_import("G[#1]\nG#<G21>\n(TC_TOOL T1 malformed)\nG20\nG21", "mm")
    assert r.scan.uncertain == (1, 2, 3)
    assert "Mixed" in r.summary() and "Incomplete" in r.summary()


@pytest.mark.parametrize("word", ["G33", "g 3 3.10", "G076"])
def test_tracking_only_for_confirmed_fault(word):
    s = scan(f"G0 (G33)\n{word} Z-1\nG33 G76\nG33 G#1")
    assert "Z axis" in tracking_message(s, 2, "Z")
    assert "Reduce" not in tracking_message(s, 2)
    for line in (1, 3, 4):
        assert "Reduce" not in tracking_message(s, line, "X")


def test_read_only(tmp_path, capsys):
    t = journal().tools[0]
    code = tmp_path / "job.ngc"
    catalog = tmp_path / "tools.json"
    write_snapshot(catalog, (t,))
    code.write_text(f"G21\n(TC_TOOL T1 Q2 R0 SIG{signature(t)})\nG33 Z-1 K1", encoding="utf-8-sig")
    before = (code.read_bytes(), catalog.read_bytes())
    args = [str(code), "--mode", "in", "--catalog", str(catalog)]
    main([*args, "--json", "--sync-line", "3", "--tracking-axis", "X"])
    data = json.loads(capsys.readouterr().out)
    assert data["scan"]["unit_lines"] == [[1, "mm"]]
    assert len(data["warnings"]) == 1 and not data["mismatched"]
    assert "X axis" in data["diagnostic"]
    main(args)
    assert "Signed tools: T1" in capsys.readouterr().out
    for extra in (["--tracking-axis", "X"], ["--sync-line", "0"], ["--sync-line", "4"]):
        with pytest.raises(SystemExit, match="2"):
            main([*args, *extra])
    assert before == (code.read_bytes(), catalog.read_bytes())


def test_stopped_feed_advisory(tmp_path, capsys):
    text = "g095.00\nm005.0 (M3)\nG0 X4\nG1 F.01 ;M4\nZ-1\nX1\nM3\nM5 G2 X2 I1"
    report = inspect_import(text, "in")
    assert report.scan.stopped_feeds == ((2, 5), (8, 8))
    assert "G95 feed on line 5 follows M5 on line 2" in report.summary()
    code = tmp_path / "job.ngc"
    code.write_text(text)
    main([str(code), "--mode", "in", "--json"])
    assert json.loads(capsys.readouterr().out)["scan"]["stopped_feeds"] == [[2, 5], [8, 8]]
    assert code.read_text() == text


@pytest.mark.parametrize(
    "block", ["M3", "S120M04", "G94", "G93", "M2", "M30", "/M3", "O100 call", "M#1", "M4 $1"]
)
def test_no_stopped_feed_inference(block):
    assert not scan(f"G95\nM5\n{block}\nG1 X1").stopped_feeds


def test_review_guard_and_non_motion():
    from turning.controller import REVIEW_HEADERS

    report = inspect_import(f"{REVIEW_HEADERS[Units.IN]}\nM2\nG95 M5\nG1 Z1", "in")
    assert not report.warnings()
    assert "Offline review only" in report.summary()
    assert not scan("G95 G1 X2\nM5\nG92 X0\nG10 L2 P1 Z0").stopped_feeds


def test_generated_import_detects_edited_tool_and_unit_header(tmp_path, capsys):
    from turning.planner import generate
    from turning.post import draft

    job = journal()
    original = draft(generate(job)).text
    assert not inspect_import(original, job.units, job.tools).warnings()
    modified = original.replace("T1 M6", "N20 t 0 2.0 m06").replace(" G20", " G21")
    report = inspect_import(modified, "mm", job.tools)
    assert not report.missing and not report.mismatched
    assert "describes T1" in report.summary() and "selects T2" in report.summary()
    assert "says in" in report.summary() and "selects mm" in report.summary()
    assert "Switch controller" not in report.summary()
    path = tmp_path / "edited.ngc"
    path.write_text(modified)
    main([str(path), "--mode", "mm", "--json"])
    data = json.loads(capsys.readouterr().out)
    comment, expected, line, actual = data["scan"]["tool_conflicts"][0]
    assert "(TC_TOOL T1 " in modified.splitlines()[comment - 1]
    assert modified.splitlines()[line - 1] == "N20 t 0 2.0 m06"
    assert (expected, actual) == (1, 2)
    assert data["scan"]["header_conflicts"] == [[1, "in", 3, "mm"]]
    assert path.read_text() == modified


def test_tool_comment_scope_and_nonliteral_selection():
    t = journal().tools[0]
    tag = f"(TC_TOOL T1 Q2 R0 SIG{signature(t)})"
    assert scan(f"{tag}\n; T7\n\n(T9)\nT3 M6").tool_conflicts == ((1, 1, 5, 3),)
    assert scan(f"T3 M6 {tag}").tool_conflicts == ((1, 1, 1, 3),)
    for code in ("T01 M6", "G0 X2\nT2 M6", "T1 M6\nT2 M6", "M2\nT2 M6"):
        assert not inspect_import(f"{tag}\n{code}", "in", (t,)).warnings()
    for code in ("T#1 M6", "T1 T2 M6", "T1.5 M6", "/T2 M6"):
        parsed = scan(f"{tag}\n{code}")
        assert not parsed.tool_conflicts and parsed.uncertain == (2,)
    assert not inspect_import("G21\nT2 M6", "mm", ()).warnings()
