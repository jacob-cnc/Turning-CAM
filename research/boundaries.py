"""Reproduce stock comparison evidence from an installed build, without a controller."""

import json
from argparse import ArgumentParser
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from turning.domain import Units
from turning.planner import generate
from turning.post import draft
from turning.replay import replay
from turning.storage import dumps, loads


def inputs(root, templates):
    if templates:
        from turning.desktop.app import Window

        for name, build in Window.template_choices().items():
            job = build()
            raw = dumps(job).encode()
            if loads(raw.decode()) != job or build() != job:
                raise ValueError(f"Unstable example {name}")
            yield name, raw
    else:
        for source in sorted((root / "examples").glob("*.json")):
            if source.name != "tools.json":
                yield source.stem, source.read_bytes()


def audit(root, templates=False):
    results = {}
    for name, raw in inputs(root, templates):
        job = loads(raw.decode("utf-8-sig"))
        plan = None if templates else generate(job)
        for units in Units:
            authored = replace(job, units=units)
            current = generate(authored) if templates else replace(plan, job=authored)
            listing = draft(current)
            evidence = replay(current, listing)
            if not evidence.boundary_checks or 2 * evidence.max_boundary_bound_mm > 0.001:
                raise ValueError(f"Missing or excessive boundary bound for {name}")
            results[f"{name}_{units.name}"] = {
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
    parser = ArgumentParser()
    parser.add_argument(
        "--templates",
        action="store_true",
        help="Regenerate each built-in desktop job separately in both units",
    )
    print(
        json.dumps(
            audit(Path(__file__).resolve().parents[1], parser.parse_args().templates),
            indent=2,
            sort_keys=True,
        )
    )
