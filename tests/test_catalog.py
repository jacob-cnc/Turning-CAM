from dataclasses import replace

import pytest

from turning.catalog import decode, encode, import_one, status
from turning.examples import journal, stepped


def test_snapshot():
    tools = stepped().tools
    data = encode(tools)
    assert decode(data) == tools
    assert data == encode(reversed(tools))
    with pytest.raises(ValueError):
        decode(data.replace('"units": "mm"', '"units": "inch"'))
    with pytest.raises(ValueError):
        decode(data.replace('"number": 1', '"number": 1, "offset": 0'))


def test_reconciliation():
    j = journal()
    t = j.tools[0]
    assert status(j.tools, replace(t, name="other")) == "same"
    assert status(j.tools, replace(t, nose=0.2)) == "occupied"
    assert status(j.tools, replace(t, number=2)) == "available"
    with pytest.raises(ValueError):
        import_one(j, t, 1)
    assert import_one(j, t, 2).tools[-1].number == 2
    assert j.tools == (t,)


def test_batch_conflicts_are_atomic(tmp_path):
    from turning.catalog import transfer, write_snapshot

    here = journal().tools
    incoming = stepped().tools
    with pytest.raises(ValueError, match="T1 already occupied"):
        transfer(here, incoming, {2: 2, 1: 1})
    with pytest.raises(ValueError, match="T7 already occupied"):
        transfer(here, incoming, {2: 7, 1: 7})
    for mapping in ({True: 5}, {1: True}, {1: 0}, {1: 1.5}, {9: 6}):
        with pytest.raises(ValueError):
            transfer(here, incoming, mapping)
    result = transfer(here, incoming, {2: 2, 1: 7})
    assert result == (*here, incoming[1], replace(incoming[0], number=7))
    path = tmp_path / "tools.json"
    write_snapshot(path, here)
    with pytest.raises(FileExistsError):
        write_snapshot(path, result)
    assert decode(path.read_text(encoding="utf8")) == here
    assert here == journal().tools


def test_append_maps_only_incoming_structured_references():
    from turning.catalog import reconcile_append
    from turning.domain import Block, Family
    from turning.manual import append_job

    j = journal()
    t = replace(j.tools[0], nose=0.4)
    other = replace(t, number=2)
    op = j.operations[0]
    text = "T1 M6"
    block = replace(
        op, id="manual", family=Family.BLOCK, rough=None, finish=None, block=Block(text, j.units)
    )
    incoming = replace(j, tools=(t, other), operations=(op, block))
    with pytest.raises(ValueError, match="reserved"):
        reconcile_append(j, incoming, {1: 2})
    with pytest.raises(ValueError, match="Resolve"):
        reconcile_append(j, incoming, {})
    fixed = reconcile_append(j, incoming, {1: 7})
    merged = append_job(j, fixed)
    first, second, manual = merged.operations
    assert first == op
    assert second.rough.tool == second.finish.tool == 7
    assert manual.block.text == text
    assert merged.tools == (*j.tools, replace(t, number=7), other)
    assert incoming.operations[0].rough.tool == 1


def test_advisory_tool_numbers_only_referenced_differences():
    from turning.catalog import advisories

    j = journal()
    t = j.tools[0]
    project = tuple(replace(t, number=i, name=f"Job {i}") for i in range(1, 6))
    ops = tuple(
        replace(
            j.operations[0], id=f"op{i}", rough=replace(j.operations[0].rough, tool=i), finish=None
        )
        for i in range(1, 5)
    )
    j = replace(j, tools=project, operations=ops)
    machine = (
        replace(project[0], nose=0.4),
        replace(project[1], included=55),
        replace(project[3], name="Local"),
    )
    assert advisories(j, machine) == {
        1: "Check nose",
        2: "Check included",
        3: "Missing from snapshot",
    }
