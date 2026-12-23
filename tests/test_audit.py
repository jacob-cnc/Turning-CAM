"""Installed offline checks. No machine, UI session or external programs."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest

from turning import environment, examples
from turning.audit import differences, inputs, reference, totals

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence" / "template-boundaries.json"


def test_stock_evidence_matches_every_bundled_example():
    rows = reference(ARCHIVE.read_bytes())
    expected = {
        f"{name}_{unit}": sha256(raw).hexdigest()
        for name, raw in inputs(None, True)
        for unit in ("MM", "IN")
    }
    assert expected == {key: r["input_sha256"] for key, r in rows.items()}
    assert totals(rows)["cases"] == len(examples.template_choices()) * 2
    assert "Twin start_IN" in totals(rows)["limited_cases"]


def test_reference_and_current_must_both_meet_bounds():
    rows = reference(ARCHIVE.read_bytes())
    case = "Journal_MM"
    row = rows[case]
    different_float = {**rows, case: dict(row, boundary_bound_mm=0.0005, diameter_bound_mm=0.001)}
    assert differences(different_float, rows) == []
    for field, value in [
        ("moves", True),
        ("checkpoints", 0),
        ("limitation", None),
        ("diameter_bound_mm", 0.002),
        ("path_bound_mm", 0.00011),
        ("boundary_bound_mm", float("nan")),
        ("draft_sha256", "invalid"),
    ]:
        changed = {**rows, case: {**row, field: value}}
        with pytest.raises(ValueError, match=case):
            differences(rows, changed)
        with pytest.raises(ValueError, match=case):
            differences(changed, rows)
    with pytest.raises(ValueError, match="Duplicate"):
        reference(b'{"a":1,"a":2}')
    with pytest.raises(ValueError, match="differences"):
        reference(b'{"templates":{},"template_differences":["old failure"]}')


def test_saved_record_compare_and_report_drift(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(examples, "template_choices", lambda: {"Journal": examples.journal})
    output = tmp_path / "linux.json"
    ini = tmp_path / "machine.ini"
    ini.write_bytes(b"[TRAJ]\nCOORDINATES = X Z\nLINEAR_UNITS = inch\n[AXIS_X]\nMAX_VELOCITY = 1\n")

    def invoke(*args):
        monkeypatch.setattr(sys, "argv", ["turning-check", *map(str, args)])
        environment.main()
        return json.loads(capsys.readouterr().out)

    summary = invoke(
        "--templates", "--record", output, "--ini", ini, "--linuxcnc-version", "2.9.10"
    )
    assert summary["machine_qualification"] == "unverified"
    assert summary["template_totals"]["cases"] == 2
    assert summary["ini_copy"]["x_mm_s"] == pytest.approx(25.4)
    assert summary["ini_copy"]["source_sha256"] == sha256(ini.read_bytes()).hexdigest()
    original = output.read_bytes()
    assert "templates" not in summary and str(tmp_path) not in original.decode()
    assert not invoke("--compare-templates", output)["template_differences"]
    with pytest.raises(SystemExit) as exit_code:
        invoke("--record", output)
    assert exit_code.value.code == 2 and output.read_bytes() == original
    with pytest.raises(SystemExit):
        invoke("--linuxcnc-version", "2.9.10")
    capsys.readouterr()
    rows = reference(original)
    rows["Journal_MM"]["draft_sha256"] = "0" * 64
    rows["Other_IN"] = rows.pop("Journal_IN")
    altered = tmp_path / "altered.json"
    altered.write_text(json.dumps(rows))
    with pytest.raises(SystemExit) as mismatch:
        invoke("--compare-templates", altered)
    assert mismatch.value.code == 1
    drift = json.loads(capsys.readouterr().out)
    assert drift["template_differences"] == [
        "Journal_IN added",
        "Journal_MM changed draft_sha256",
        "Other_IN missing",
    ]
    assert drift["machine_qualification"] == "unverified"


def test_template_factory_runs_without_importing_desktop():
    import subprocess

    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            (
                "from turning.audit import inputs; import sys; assert list(inputs(None,True)); "
                "assert not {'PySide6','turning.desktop.app','linuxcnc','hal'} & sys.modules.keys()"
            ),
        ],
        check=True,
    )


def test_saved_input_audit_is_still_distinct_from_templates(tmp_path):
    from turning.audit import audit
    from turning.storage import dumps

    source = tmp_path / "examples"
    source.mkdir()
    (source / "tools.json").write_text("ignored")
    raw = dumps(examples.journal()).replace("\n", "\r\n").encode()
    (source / "fixture.json").write_bytes(raw)
    seen = []
    actual = audit(tmp_path, progress=seen.append)
    assert set(seen) == set(actual) == {"fixture_IN", "fixture_MM"}
    assert actual["fixture_IN"]["input_sha256"] == sha256(raw).hexdigest()
    assert actual["fixture_IN"]["moves"] == actual["fixture_MM"]["moves"]
    assert actual["fixture_IN"]["draft_sha256"] != actual["fixture_MM"]["draft_sha256"]


def test_saved_evidence_identifies_checked_out_files():
    """File evidence covers actual bytes, including the repository LF convention."""
    rows = reference(ARCHIVE.with_name("stock-boundaries.json").read_bytes())
    expected = {
        f"{name}_{unit}": sha256(raw).hexdigest()
        for name, raw in inputs(ARCHIVE.parents[1], False)
        for unit in ("MM", "IN")
    }
    assert expected == {key: r["input_sha256"] for key, r in rows.items()}


@pytest.mark.parametrize("name", ["Journal", "Twin start"])
def test_current_post_matches_reference_for_posted_and_simulated_jobs(name):
    from dataclasses import replace

    from turning.domain import Units
    from turning.planner import generate
    from turning.post import draft

    job = examples.template_choices()[name]()
    rows = reference(ARCHIVE.read_bytes())
    for unit in Units:
        listing = draft(generate(replace(job, units=unit)))
        assert listing.review_only == (name == "Twin start")
        assert (
            sha256(listing.text.encode()).hexdigest() == rows[f"{name}_{unit.name}"]["draft_sha256"]
        )
