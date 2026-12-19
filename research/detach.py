"""Offline matrix for full-job conversion of saved projects and divided recesses."""

from pathlib import Path

from turning import kernel as k
from turning.domain import Family
from turning.examples import divided_recesses
from turning.manual import detach
from turning.planner import generate
from turning.post import decode, deviation, draft
from turning.replay import replay
from turning.storage import dumps, loads


def cases():
    for path in sorted((Path(__file__).resolve().parents[1] / "examples").glob("*.json")):
        if path.name != "tools.json":
            yield path.stem, loads(path.read_text(encoding="utf8"))
    yield "divided_od", divided_recesses()
    yield "divided_id", divided_recesses(True)


def compare(job):
    targets = [
        i
        for i, o in enumerate(job.operations)
        if o.family in (Family.PROFILE, Family.GROOVE, Family.RELIEF, Family.SPOT, Family.DRILL)
    ]
    if not targets:
        return None
    original = result = generate(job)
    # Work backwards so earlier operation indexes remain stable after splits.
    for i in reversed(targets):
        job = loads(dumps(detach(job, result, i)))
        result = generate(job)
    listing = draft(result)
    rows = list(decode(listing.text))
    worst = 0.0
    for a, b in zip(decode(draft(original).text), rows, strict=True):
        assert a[1:4] == b[1:4], (a, b)
        worst = max(worst, deviation(a[4], b[4]))
    assert worst < 1e-8, worst
    area = k.symmetric_area(original.stock.shape, result.stock.shape)
    assert area < 1e-7, area
    evidence = replay(result, listing)
    taps = sum(o.family == Family.TAP for o in job.operations)
    if taps:
        assert evidence.tap_cycles == taps
        assert evidence.difference_mm2 is None
        assert "nominal stock" in evidence.limitation
    else:
        assert evidence.difference_mm2 == 0
    return len(targets), len(rows), worst, area


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    print("job operations moves max_mm difference_mm2")
    for name, job in cases():
        if metrics := compare(job):
            print(name, *metrics, flush=True)
