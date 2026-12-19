"""Replay real saved diagnostics and force the normally unreachable mismatch paths."""

import json
from dataclasses import replace

import pytest

from turning import kernel as k
from turning import replay as replay_module
from turning.domain import Block, Family
from turning.examples import journal
from turning.geometry import resolve
from turning.planner import generate
from turning.post import draft
from turning.reproduce import check_bundle, main, reduce_job, write_bundle
from turning.storage import dumps, loads


def partial_face():
    j = journal()
    m = resolve(j.profiles[0]).contour_owners()
    op = j.operations[0]
    cap = replace(op, name="PRIVATE cap", id="PRIVATE first", zones=(m["C"],), finish_edges=("C",))
    land = replace(
        op, name="PRIVATE land", face=False, zones=(m["J"], m["D"]), finish_edges=("J", "D")
    )
    return replace(
        j,
        name="PRIVATE job",
        target="PRIVATE machine",
        tools=(replace(j.tools[0], name="PRIVATE insert"),),
        operations=(cap, land, replace(op, id="PRIVATE suffix")),
    )


def test_real_partial_face_bundle(tmp_path):
    job = partial_face()
    path = tmp_path / "PRIVATE part.json"
    original = dumps(job)
    path.write_text(original, encoding="utf8")
    dest = tmp_path / "case"
    record = write_bundle(path, dest)
    assert path.read_text(encoding="utf8") == original
    assert {f.name for f in dest.iterdir()} == {"job.json", "failure.json"}
    for f in dest.iterdir():
        assert "PRIVATE" not in f.read_text(encoding="utf8")
    reduced = loads((dest / "job.json").read_text(encoding="utf8"))
    assert len(reduced.operations) == 2 and len(reduced.profiles) == 1
    assert record["build"]["source_sha256"]
    fault = record["failure"]
    assert fault["operation"] == reduced.operations[1].id
    assert fault["completed_operations"] == [reduced.operations[0].id]
    assert fault["reason"] == "Outside stage permission"
    assert fault["conflict"] and fault["incoming"] and fault["attempted_anchor"]
    assert fault["tool"] == 1 and fault["movement"] == "cut"
    main(["--check", str(dest)])
    with pytest.raises(FileExistsError):
        write_bundle(path, dest)
    fault["tool"] = 2
    (dest / "failure.json").write_text(json.dumps(record), encoding="utf8")
    with pytest.raises(ValueError, match="no longer matches"):
        check_bundle(dest)
    (dest / "job.json").write_text(original, encoding="utf8")
    with pytest.raises(ValueError, match="changed diagnostic"):
        check_bundle(dest)


def test_unknown_block_remains_a_barrier():
    j = journal()
    op = j.operations[0]
    secret = replace(
        op, id="PRIVATE macro", family=Family.BLOCK, block=Block("o<PRIVATE> call", j.units)
    )
    stop = replace(secret, id="stop", block=Block("(PRIVATE comment) M0", j.units))
    case, fault = reduce_job(replace(j, operations=(stop, secret, op)))
    assert "PRIVATE" not in dumps(case)
    assert len(case.operations) == 2 and case.operations[0].block.text == "REDACTED"
    assert fault["operation"] == case.operations[-1].id
    assert "Restore stock" in fault["reason"]


def test_valid_job_has_no_bundle(tmp_path):
    file = tmp_path / "ok.json"
    file.write_text(dumps(journal()), encoding="utf8")
    with pytest.raises(ValueError, match="No planning rejection"):
        write_bundle(file, tmp_path / "good")
    assert not (tmp_path / "good").exists()


def test_replay_mismatch_bundle(tmp_path, monkeypatch):
    job = journal()

    def fail(*args):
        raise k.GeometryError("Injected stock mismatch")

    monkeypatch.setattr(replay_module, "boundary_bound", fail)
    path = tmp_path / "copy.json"
    path.write_text(dumps(job), encoding="utf8")
    dest = tmp_path / "case"
    main([str(path), str(dest)])
    f = check_bundle(dest)["failure"]
    assert f["phase"] == "replay" and f["move"] == 1
    assert f["stroke_log"] == [{"line": f["line"], "move": 1, "movement": f["movement"]}]
    assert f["incoming"] and f["expected_after"] and f["observed_after"]
    assert f["decoded_anchor"] and f["attempted_anchor"]
    assert f["failed_move_bound_mm"] <= 0.0001
    monkeypatch.undo()
    with pytest.raises(ValueError, match="no longer matches"):
        check_bundle(dest)


def test_rejected_replay_identifies_incoming_and_move(monkeypatch):
    from turning.stock import Rejected

    result = generate(journal())
    listing = draft(result)

    def reject(self, commands):
        raise Rejected("Injected contact", self.shape, commands[0].path)

    monkeypatch.setattr(replay_module.StockState, "apply", reject)
    with pytest.raises(replay_module.ReplayDivergence) as error:
        replay_module.replay(result, listing)
    fault = error.value
    assert fault.observed is None
    d = fault.diagnostic
    assert d.operation == result.job.operations[0].id
    assert d.tool == 1 and d.stock is fault.incoming and d.witness is d.stock
    assert d.curve == fault.decoded.path
    assert f"Replay line {listing.motion_lines[0]}" in d.reason
