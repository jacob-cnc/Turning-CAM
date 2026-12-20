"""Compare actual rough stock at two pass counts. Synthetic jobs only, no output motion files."""

import json
from dataclasses import replace

from turning import kernel as k
from turning.accuracy import boundary_bound
from turning.domain import Strategy
from turning.examples import faced_bore, journal, recesses
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.stock import Rejected

from .cases import cases


def samples():
    yield "journal", journal(), 2
    for name, job in cases():
        if name in ("ramp", "interrupted"):
            yield name, job, 4
    for inside in (False, True):
        yield "windows-id" if inside else "windows-od", recesses(inside), 5
    job = faced_bore()
    yield "slim-bore", replace(job, tools=(replace(job.tools[0], projection=4, bar_diameter=3),)), 6


def trial(job, strategy, count):
    op = replace(
        job.operations[-1],
        strategy=strategy,
        doc=None,
        count=count,
        cleanup=True,
        allow_corrections=False,
        finish=None,
    )
    candidate = replace(job, operations=(*job.operations[:-1], op))
    try:
        result = generate(candidate)
    except Rejected as error:
        return {"count": count, "rejected": str(error)}, None
    evidence = replay(result, draft(result))
    strokes = [s for s in result.strokes if s.key.startswith(op.id + "/")]
    if any("/correction-" in s.key for s in strokes):
        raise ValueError("Unexpected corrective stroke")
    return {
        "count": count,
        "strokes": len(strokes),
        "advisories": sum(len(s.engagement or ()) for s in strokes),
        "unmeasured": sum(s.engagement is None for s in strokes),
        "replay_mm": evidence.max_boundary_bound_mm,
    }, result.stock.shape


def compare(job, strategy, n):
    first, a = trial(job, strategy, n)
    second, b = trial(job, strategy, 2 * n)
    row = {"base": first, "double": second}
    if a is not None and b is not None:
        row["more_at_base_mm2"] = k.area(k.subtract(a, b))
        row["more_at_double_mm2"] = k.area(k.subtract(b, a))
        try:
            row["boundary_mm"] = boundary_bound(a, b)
        except k.GeometryError as exc:
            row["unmatched"] = str(exc)
    return row


def run():
    for name, job, count in samples():
        for strategy in (Strategy.CONTOUR, Strategy.Z, Strategy.X):
            yield {"case": name, "strategy": strategy.value, **compare(job, strategy, count)}

    # Wider station coverage for the three button-tool controls.
    for name, job, _ in samples():
        minimum = {"windows-od": 24, "windows-id": 24, "slim-bore": 16}.get(name)
        if minimum:
            yield {"case": name, "strategy": "X", **compare(job, Strategy.X, minimum)}


if __name__ == "__main__":
    for row in run():
        print(json.dumps(row, sort_keys=True, allow_nan=False), flush=True)
