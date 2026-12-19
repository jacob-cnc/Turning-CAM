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
