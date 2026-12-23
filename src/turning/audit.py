"""Reproduce stock comparison evidence from an installed build, without a controller."""

from dataclasses import replace
from hashlib import sha256

from .domain import Units
from .planner import generate
from .post import draft
from .replay import replay
from .storage import dumps, loads


def inputs(root, templates):
    if templates:
        from .examples import template_choices

        for name, build in template_choices().items():
            job = build()
            raw = dumps(job).encode()
            if loads(raw.decode()) != job or build() != job:
                raise ValueError(f"Unstable example {name}")
            yield name, raw
    else:
        for source in sorted((root / "examples").glob("*.json")):
            if source.name != "tools.json":
                yield source.stem, source.read_bytes()


def audit(root, templates=False, progress=None):
    results = {}
    for name, raw in inputs(root, templates):
        job = loads(raw.decode("utf-8-sig"))
        plan = None if templates else generate(job)
        for units in Units:
            if progress:
                progress(f"{name}_{units.name}")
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
    validate(results)
    return results


IDENTITY = ("input_sha256", "draft_sha256", "moves", "checkpoints", "limitation")
BOUNDS = ("path_bound_mm", "boundary_bound_mm", "diameter_bound_mm")


def validate(rows):
    """Apply the same absolute limits to reference and observed data."""
    import re
    from math import isfinite

    if not isinstance(rows, dict) or not rows:
        raise ValueError("Expected a nonempty template evidence map")
    for key, row in rows.items():
        if not isinstance(row, dict) or set(row) != set(IDENTITY + BOUNDS):
            raise ValueError(f"Invalid fields for {key}")
        if any(
            not isinstance(row[f], str) or not re.fullmatch("[0-9a-f]{64}", row[f])
            for f in IDENTITY[:2]
        ):
            raise ValueError(f"Invalid digest for {key}")
        if not isinstance(row["limitation"], str) or any(
            type(row[f]) is not int or row[f] <= 0 for f in ("moves", "checkpoints")
        ):
            raise ValueError(f"Invalid evidence for {key}")
        if any(
            type(row[f]) not in (int, float) or not isfinite(row[f]) or row[f] < 0 for f in BOUNDS
        ):
            raise ValueError(f"Invalid comparison bound for {key}")
        if (
            row["diameter_bound_mm"] != 2 * row["boundary_bound_mm"]
            or row["path_bound_mm"] > 0.0001
            or row["diameter_bound_mm"] > 0.001
        ):
            raise ValueError(f"Inconsistent or excessive comparison bound for {key}")


def reference(raw):
    import json

    from .storage import _unique

    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique)
    if isinstance(data, dict) and "templates" in data:
        if data.get("template_differences"):
            raise ValueError("Reference run reported template differences")
        data = data["templates"]
    validate(data)
    return data


def differences(expected, observed):
    validate(expected)
    validate(observed)
    findings = []
    for key in sorted(expected.keys() | observed.keys()):
        if key not in expected:
            findings.append(f"{key} added")
        elif key not in observed:
            findings.append(f"{key} missing")
        elif changed := [
            field for field in IDENTITY if expected[key][field] != observed[key][field]
        ]:
            findings.append(f"{key} changed {', '.join(changed)}")
    return findings


def totals(rows):
    validate(rows)
    return {
        "cases": len(rows),
        "moves": sum(r["moves"] for r in rows.values()),
        "stock_checkpoints": sum(r["checkpoints"] for r in rows.values()),
        "max_path_bound_mm": max(r["path_bound_mm"] for r in rows.values()),
        "max_diameter_bound_mm": max(r["diameter_bound_mm"] for r in rows.values()),
        "limited_cases": [key for key in sorted(rows) if rows[key]["limitation"]],
    }
