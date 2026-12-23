import json
from dataclasses import replace

import pytest

from turning.domain import Point, Units
from turning.examples import journal, manual_changes
from turning.machine import capture, describe, read
from turning.planner import generate
from turning.report import setup
from turning.storage import dumps, loads


def test_machine_defaults(tmp_path):
    source = replace(manual_changes(), chuck_z=-40)
    path = tmp_path / "shop.json"
    machine = capture(source, "Bench lathe")
    machine.save(path)
    with pytest.raises(FileExistsError):
        capture(journal(), "Other").save(path)
    assert read(path) == machine
    assert json.loads(path.read_text()) == {
        "name": "Bench lathe",
        "units": "mm",
        "schema": "turning-machine-1",
        "change": {"x_diameter": 70, "z": 20},
        "park": {"x_diameter": 72, "z": 24},
    }
    j = journal()
    copy = machine.apply(j)
    assert copy == replace(
        j, target="Bench lathe", change_position=Point(20, 35), park=Point(24, 36)
    )
    assert copy.units == Units.IN and "X diameter 2.7559" in describe(copy)
    assert loads(dumps(copy)) == copy
    assert "Bench lathe" in setup(generate(copy))
    clear = capture(j, "Other").apply(source)
    assert clear == replace(source, target="Other", change_position=None, park=None)
    assert clear.changes and clear.chuck_z == -40


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "offline"},
        {"name": " "},
        {"name": "invalid\nname"},
        {"offsets": []},
        {"units": "in"},
        {"schema": "other"},
        {"park": {"x_diameter": -1, "z": 0}},
        {"change": {"x_diameter": 2, "z": float("inf")}},
    ],
)
def test_invalid_machine(tmp_path, bad):
    p = tmp_path / "bad.json"
    capture(journal(), "Test").save(p)
    p.write_text(json.dumps(json.loads(p.read_text()) | bad))
    with pytest.raises(ValueError):
        read(p)
