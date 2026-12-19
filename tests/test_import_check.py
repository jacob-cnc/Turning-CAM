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
