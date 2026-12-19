"""Operator-managed geometry snapshots. The format cannot represent offsets."""

import json
from dataclasses import dataclass, replace

from .controller import add, signature
from .domain import Job, Kind, Stock, Tool
from .storage import _convert, _unique, checked
from .tooling import mount


@dataclass(frozen=True)
class Catalog:
    tools: tuple[Tool, ...]
    schema: str = "turning-tools-1"
    units: str = "mm"


def validate(c):
    if c.schema != "turning-tools-1" or c.units != "mm":
        raise ValueError("Expected millimeter tool catalog v1")
    checked(Job(Stock(1, -1, 0), c.tools, (), ()))
    for t in c.tools:
        if t.kind != Kind.DRILL:
            mount(t)
    return c


def encode(tools):
    c = validate(Catalog(tuple(sorted(tools, key=lambda t: t.number))))
    return (
        json.dumps(
            _convert(Catalog, c, "tools", False),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )


def decode(text):
    return validate(
        _convert(Catalog, json.loads(text, object_pairs_hook=_unique), "tools", True)
    ).tools


def status(project, tool):
    for other in project:
        if other.number == tool.number:
            return "same" if signature(tool) == signature(other) else "occupied"
    return "available"


def import_one(job, tool, number):
    t = replace(tool, number=number)
    validate(Catalog((t,)))
    return replace(job, tools=add(job.tools, t))


# These specific references use published values. Other vendors can differ.
INSERT_DATA = {
    "CNMG 12 04 08-MF 2220": (12.7, 80, 0.7938),
    "DCMT 11 T3 04-UM 235": (9.525, 55, 0.3969),
}
