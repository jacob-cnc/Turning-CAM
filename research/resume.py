"""Compare editing the last kerf with complete regeneration, including draft replay."""

import json
from dataclasses import asdict, replace
from time import perf_counter

from turning import kernel as k
from turning.accuracy import boundary_bound
from turning.environment import probe
from turning.examples import manual_changes
from turning.planner import generate, generate_cached
from turning.post import draft
from turning.replay import replay
from turning.report import setup


def run(job, previous=None, *, cold=False):
    start = perf_counter()
    if cold:
        plan, cache, reused = generate(job), None, 0
    else:
        plan, cache, reused = generate_cached(job, previous)
    planned = perf_counter()
    code = draft(plan)
    evidence = replay(plan, code)
    sheet = setup(plan, evidence)
    finished = perf_counter()
    return (
        plan,
        cache,
        (code, evidence, sheet),
        {
            "reused": reused,
            "plan_s": round(planned - start, 4),
            "review_s": round(finished - planned, 4),
            "total_s": round(finished - start, 4),
        },
    )


def main():
    j = manual_changes()
    part = j.operations[-1]
    change = replace(part, finish=replace(part.finish, rpm=part.finish.rpm + 10))
    revised = replace(j, operations=(*j.operations[:-1], change))
    _, previous, original, baseline = run(j)
    fresh, _, expected, cold = run(revised, cold=True)
    resumed, _, actual, warm = run(revised, previous)
    if warm["reused"] != len(j.operations) - 1 or actual != expected or expected[0] == original[0]:
        raise ValueError("Unexpected reuse, unchanged program or different review")
    if fresh.stroke_ranges != resumed.stroke_ranges:
        raise ValueError("Stroke map changed")
    bounds = []
    for left, right in zip(fresh.stock.history, resumed.stock.history, strict=True):
        if left.command.path != right.command.path or left.command.label != right.command.label:
            raise ValueError("Planner movement changed")
        for a, b in (
            (left.before, right.before),
            (left.after, right.after),
            (left.removed, right.removed),
        ):
            if bool(k.faces(a)) != bool(k.faces(b)):
                raise ValueError("Air classification changed")
            if k.faces(a):
                bounds.append(boundary_bound(a, b))
    print(
        json.dumps(
            {
                "build": probe(),
                "initial": baseline,
                "fresh": cold,
                "resumed": warm,
                "edit_rpm": [part.finish.rpm, change.finish.rpm],
                "operations": len(j.operations),
                "review": asdict(actual[1]),
                "max_section_bound_mm": max(bounds),
                "compared_nonempty_sections": len(bounds),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
