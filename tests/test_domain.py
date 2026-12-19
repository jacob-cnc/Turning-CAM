import json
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
