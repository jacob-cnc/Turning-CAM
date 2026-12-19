"""Reproduce stock comparison evidence from an installed build, without a controller."""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from turning.domain import Units
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.storage import loads


def audit(root):
    results = {}
    for source in sorted((root / "examples").glob("*.json")):
        if source.name == "tools.json":
            continue
        raw = source.read_bytes()
        job = loads(raw.decode("utf-8-sig"))
        plan = generate(job)
        for units in Units:
            current = replace(plan, job=replace(job, units=units))
            listing = draft(current)
            evidence = replay(current, listing)
            if not evidence.boundary_checks or 2 * evidence.max_boundary_bound_mm > 0.001:
                raise ValueError(f"Missing or excessive boundary bound for {source}")
            results[f"{source.stem}_{units.name}"] = {
                "input_sha256": sha256(raw).hexdigest(),
                "draft_sha256": sha256(listing.text.encode()).hexdigest(),
                "moves": evidence.movement_count,
                "checkpoints": evidence.boundary_checks,
                "path_bound_mm": evidence.max_path_bound_mm,
                "boundary_bound_mm": evidence.max_boundary_bound_mm,
                "diameter_bound_mm": 2 * evidence.max_boundary_bound_mm,
                "limitation": evidence.limitation,
            }
    if not results:
        raise ValueError("No example jobs")
    return results


if __name__ == "__main__":
    print(json.dumps(audit(Path(__file__).resolve().parents[1]), indent=2, sort_keys=True))
