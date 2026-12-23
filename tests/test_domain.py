import json
import os
import stat
from dataclasses import replace

import pytest

from turning.domain import Point, Quantity, Units, issues
from turning.examples import bushing, journal
from turning.storage import dumps, loads, save


@pytest.mark.parametrize("fixture", [journal, bushing])
@pytest.mark.parametrize("units", list(Units))
def test_roundtrip(tmp_path, fixture, units):
    job = replace(fixture(), units=units)
    path = tmp_path / "fixture.json"
    save(path, job)
    assert loads(path.read_text(encoding="utf-8")) == job
    assert dumps(loads(dumps(job))) == dumps(job)
    assert replace(job, units=Units.MM).stock == fixture().stock


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions")
@pytest.mark.parametrize("mode", [0o640, 0o664])
def test_project_replacement_preserves_permissions(tmp_path, mode):
    path = tmp_path / "project.json"
    digest = save(path, journal())
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.chmod(mode)
    revised = replace(journal(), name="Revised")
    save(path, revised, expected=digest)
    assert loads(path.read_text(encoding="utf8")) == revised
    assert stat.S_IMODE(path.stat().st_mode) == mode


@pytest.mark.skipif(os.name != "posix", reason="POSIX symbolic links")
def test_project_replacement_refuses_link(tmp_path):
    target = tmp_path / "project.json"
    digest = save(target, journal())
    original = target.read_bytes()
    link = tmp_path / "alias.json"
    link.symlink_to(target.name)
    for expected in (None, digest):
        with pytest.raises(ValueError, match="symbolic link"):
            save(link, bushing(), expected=expected)
        assert link.is_symlink() and target.read_bytes() == original


def test_dimensions():
    assert Point.display(0.25, -0.5, Units.IN) == Point(-12.7, 3.175)
    assert Quantity.RADIAL.physical(0.05, Units.IN) == 1.27
    assert Quantity.TPI.physical(20, Units.IN) == 20


def test_snapshot():
    j = journal()
    t = replace(j.tools[0], nose=0.4)
    assert j.tools[0].nose == 0.8 and t.nose == 0.4
    with pytest.raises(AttributeError):
        j.tools[0].nose = 0.4


@pytest.mark.parametrize(
    "field,value",
    [("schema", 2), ("units", "ft"), ("other", 1), ("operations", {}), ("schema", True)],
)
def test_unknown(field, value):
    data = json.loads(dumps(journal()))
    data[field] = value
    with pytest.raises(ValueError):
        loads(json.dumps(data))


def test_numbers_and_duplicates():
    j = journal()
    for bad in ("Infinity", "NaN", "true", '"1"'):
        with pytest.raises(ValueError):
            loads(dumps(j).replace('"nose": 0.8', '"nose": ' + bad))
    with pytest.raises(ValueError):
        loads('{"units":"in","units":"mm"}')
    with pytest.raises(ValueError):
        dumps(replace(j, stock=replace(j.stock, front=float("nan"))))


def test_refs_and_failed_save(tmp_path):
    j = journal()
    bad = replace(j, operations=(replace(j.operations[0], profile="missing", count=4),))
    assert {f.code for f in issues(bad)} == {"PROFILE_REF", "SCHEDULE"}
    path = tmp_path / "file"
    save(path, j)
    with pytest.raises(ValueError):
        save(path, bad)
    assert loads(path.read_text(encoding="utf8")) == j


def test_clearance_override_belongs_to_reviewed_revision():
    from hashlib import sha256

    from turning.planner import generate
    from turning.post import draft
    from turning.replay import replay
    from turning.report import setup

    job = journal()
    override = replace(job.clearance, radial=2)
    result = generate(job, override)
    assert result.job == replace(job, clearance=override)
    assert job.clearance.radial == 1.27
    listing = draft(result)
    proof = replay(result, listing)
    assert proof.project_sha256 == sha256(dumps(result.job).encode()).hexdigest()
    assert listing.text == draft(generate(loads(dumps(result.job)))).text
    original = generate(job)
    assert draft(original).text != listing.text
    with pytest.raises(ValueError, match="another plan"):
        setup(original, proof)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize("field", ["radial", "axial", "approach", "cushion"])
def test_clearance_requires_finite_dimensions(field, value):
    with pytest.raises(ValueError):
        replace(journal().clearance, **{field: value})


def test_in_memory_plans_obey_file_schema_before_kernel(monkeypatch):
    from turning import planner
    from turning.stock import Rejected

    def unexpected(*args):
        pytest.fail("Invalid input reached geometry")

    monkeypatch.setattr(planner, "stock_face", unexpected)
    j = journal()
    o = j.operations[0]
    for invalid in (
        replace(j, stock=replace(j.stock, diameter=float("inf"))),
        replace(j, tools=(replace(j.tools[0], nose=float("nan")),)),
        replace(j, operations=(replace(o, rough=replace(o.rough, feed=float("inf"))),)),
        replace(j, operations=(replace(o, doc=None, count=True),)),
        replace(j, operations=(replace(o, doc=None, count=2.5),)),
        replace(j, operations=list(j.operations)),
    ):
        with pytest.raises(Rejected):
            planner.generate(invalid)


def test_oversized_dimension_diagnoses_field():
    raw = json.loads(dumps(journal()))
    raw["stock"]["diameter"] = 10**400
    with pytest.raises(ValueError, match="job.stock.diameter"):
        loads(json.dumps(raw))


@pytest.mark.skipif(os.name != "posix", reason="POSIX named pipe")
def test_project_save_refuses_fifo(tmp_path):
    destination = tmp_path / "part.json"
    os.mkfifo(destination)
    with pytest.raises(ValueError, match="regular file"):
        save(destination, journal())
    assert destination.is_fifo()


@pytest.mark.skipif(os.name != "posix", reason="POSIX named pipes")
def test_reader_refuses_pipe_substituted_during_open(tmp_path, monkeypatch):
    from turning.storage import regular_bytes

    source = tmp_path / "part.ngc"
    source.write_bytes(b"ordinary")
    original = os.open

    def switch(name, flags, *args, **kwargs):
        if os.fspath(name) == str(source):
            assert flags & os.O_NONBLOCK
            source.unlink()
            os.mkfifo(source)
        return original(name, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", switch)
    with pytest.raises(OSError, match="regular file"):
        regular_bytes(source)
    assert source.is_fifo()
