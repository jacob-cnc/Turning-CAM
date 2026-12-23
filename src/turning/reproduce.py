"""Reduce a repeatable rejection to a local, reviewable offline project."""

import argparse
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from . import kernel as k
from .controller import program_units
from .domain import Units
from .environment import probe
from .manual import operator_event
from .planner import generate
from .post import deviation, draft
from .replay import ReplayDivergence, replay
from .stock import Rejected
from .storage import dumps, loads


def _block(b, units):
    if not b or b.event:
        return b
    # Handwritten commands stay out of the bundle, including comments.
    if program_units(b.text) - {units}:
        text = "G21" if units == Units.IN else "G20"
    else:
        text = "; omitted" if operator_event(b) else "REDACTED"
    return replace(b, text=text)


def redact(job):
    # Division orientation and zone keys depend on lexicographic ID order.
    keys = [o.id for o in job.operations]
    for p in job.profiles:
        keys.extend([p.id, *(v.id for v in p.vertices), *(d.id for d in p.divisions)])
    names = {key: f"ref{i:08d}" for i, key in enumerate(sorted(keys), 1)}

    def zone(key):
        profile, sides = json.loads(key)
        if any(type(side) is not bool for _, side in sides):
            raise ValueError("Invalid zone identity")
        return json.dumps(
            [names[profile], [[names[d], side] for d, side in sides]], separators=(",", ":")
        )

    profiles = tuple(
        replace(
            p,
            name=f"Profile {i}",
            id=names[p.id],
            vertices=tuple(replace(v, id=names[v.id]) for v in p.vertices),
            divisions=tuple(
                replace(d, id=names[d.id], start=names[d.start], end=names[d.end])
                for d in p.divisions
            ),
        )
        for i, p in enumerate(job.profiles, 1)
    )
    ops = tuple(
        replace(
            o,
            id=names[o.id],
            name=f"Operation {i}",
            profile=names[o.profile],
            block=_block(o.block, job.units),
            rough_zone_order=tuple(map(zone, o.rough_zone_order)),
            zones=tuple(map(zone, o.zones)) if o.zones else None,
            finish_edges=tuple(names[x] for x in o.finish_edges) if o.finish_edges else None,
        )
        for i, o in enumerate(job.operations, 1)
    )
    return replace(
        job,
        name="Diagnostic copy",
        target="offline",
        limits=None,
        chuck_z=None,
        tools=tuple(replace(t, name=f"Tool {t.number}") for t in job.tools),
        profiles=profiles,
        operations=ops,
        changes=tuple(replace(c, operation=names[c.operation]) for c in job.changes),
    ), names


def _trim(job, ops):
    profiles = {o.profile for o in ops}
    ids = {o.id for o in ops}
    tools = {s.tool for o in ops for s in (o.rough, o.finish) if s}
    return replace(
        job,
        operations=ops,
        profiles=tuple(p for p in job.profiles if p.id in profiles),
        tools=tuple(t for t in job.tools if t.number in tools),
        changes=tuple(c for c in job.changes if c.operation in ids),
    )


def _curve(c):
    if c is None:
        return None

    def point(p):
        return [p.real, p.imag]

    return {
        "start": point(c.a),
        "end": point(c.b),
        "center": point(c.center) if c.center is not None else None,
        "sweep_rad": c.sweep,
    }


def _section(shape):
    if shape is None:
        return None
    parts = []
    for face in k.faces(shape):
        outer, holes = k.face_loops(face)
        parts.append(
            {"outer": list(map(_curve, outer)), "holes": [list(map(_curve, h)) for h in holes]}
        )
    return parts


def observe(job):
    """Never generate a report or runnable output from a partial result."""
    try:
        result = generate(job)
    except Rejected as exc:
        d = exc.diagnostic
        return {
            "phase": "plan",
            "reason": d.reason,
            "operation": d.operation,
            "stage": d.stage,
            "tool": d.tool,
            "movement": d.movement,
            "attempted_anchor": _curve(d.curve),
            "limiting_edge": _curve(d.limiting_edge),
            "incoming": _section(d.stock),
            "conflict": _section(d.witness),
            "completed_operations": [key for key, _, _ in d.completed],
        }
    listing = draft(result)
    try:
        replay(result, listing)
    except ReplayDivergence as e:
        return {
            "phase": "replay",
            "reason": e.reason,
            "operation": e.operation,
            "stage": e.stroke.key,
            "tool": e.stroke.settings.tool,
            "movement": e.planned.command.label,
            "attempted_anchor": _curve(e.planned.command.path),
            "decoded_anchor": _curve(e.decoded.path),
            "expected_incoming": _section(e.planned.before),
            "incoming": _section(e.incoming),
            "conflict": _section(e.diagnostic.witness),
            "limiting_edge": _curve(e.diagnostic.limiting_edge),
            "failed_move_bound_mm": deviation(e.planned.command.path, e.decoded.path),
            "prior_boundary_bound_mm": e.prior_boundary_bound_mm,
            "checked_states": e.checked_states,
            "stroke_log": [
                {
                    "line": listing.motion_lines[i],
                    "move": i + 1,
                    "movement": result.stock.history[i].command.label,
                }
                for i in range(e.stroke.first, e.move)
            ],
            "expected_after": _section(e.planned.after),
            "observed_after": _section(e.observed),
            "max_path_bound_mm": e.path_bound_mm,
            "line": e.line,
            "move": e.move,
            "draft_line": listing.text.splitlines()[e.line - 1],
        }
    return None


def _identity(record):
    # Reduction may move a failure earlier in the listing. Retain the
    # physical state, failed operation, stage, tool and reason exactly.
    return {
        k: v
        for k, v in record.items()
        if k
        not in (
            "line",
            "move",
            "completed_operations",
            "max_path_bound_mm",
            "checked_states",
            "prior_boundary_bound_mm",
            "stroke_log",
        )
    }


def reduce_job(job):
    original = observe(job)
    if original is None:
        raise ValueError("No planning rejection or replay divergence")
    clean, names = redact(job)
    expected = _identity(original)
    source = expected["operation"]
    if source:
        expected["operation"] = names[source]
        key = expected["stage"]
        if key == source or key.startswith(source + "/"):
            expected["stage"] = names[source] + key[len(source) :]

    tried = {}

    def matches(candidate):
        try:
            data = dumps(candidate)
            key = sha256(data.encode("utf8")).digest()
            if key not in tried:
                seen = observe(loads(data))
                tried[key] = seen is not None and _identity(seen) == expected
            return tried[key]
        except (ValueError, RuntimeError):
            return False

    if not matches(clean):
        raise ValueError("Redacted project did not reproduce the same failure")
    job = clean
    # Drop the suffix in one trial where possible. Some transfer failures
    # require the following operation to trigger the outgoing change.
    if source:
        stop = next(i for i, o in enumerate(job.operations, 1) if o.id == names[source])
        candidate = _trim(job, job.operations[:stop])
        if matches(candidate):
            job = candidate

    # Long programs often fail independently of the entire preceding setup.
    # Test the isolated operation before attempting individual deletions.
    if source and len(job.operations) > 1:
        candidate = _trim(job, tuple(o for o in job.operations if o.id == expected["operation"]))
        if matches(candidate):
            job = candidate
    changed = True
    while changed:
        changed = False
        for op in reversed(job.operations):
            if op.id == expected["operation"] or len(job.operations) == 1:
                continue
            candidate = _trim(job, tuple(o for o in job.operations if o.id != op.id))
            if matches(candidate):
                job = candidate
                changed = True
    candidate = _trim(job, job.operations)
    if candidate != job and matches(candidate):
        job = candidate
    reduced = loads(dumps(job))
    failure = observe(reduced)
    if failure is None or _identity(failure) != expected:
        raise ValueError("Failure unstable after reduction")
    return reduced, failure


def write_bundle(project, directory):
    if directory.exists():
        raise FileExistsError("Choose a new diagnostic directory")
    raw = project.read_bytes()
    job = loads(raw.decode("utf-8-sig"))
    reduced, failure = reduce_job(job)
    data = dumps(reduced).encode("utf8")
    report = {
        "schema": 1,
        "build": probe(),
        "source_file_sha256": sha256(raw).hexdigest(),
        "project_sha256": sha256(data).hexdigest(),
        "source_operations": len(job.operations),
        "remaining_operations": len(reduced.operations),
        "coordinates": "Physical [Z, radius] in mm. Sweeps in radians. Job display units are separate.",
        "caution": "Contains actual dimensions, tooling and work positions. Review before sharing. Offline only.",
        "failure": failure,
    }
    encoded = (json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf8")
    directory.mkdir(mode=0o700)
    for name, payload in (("job.json", data), ("failure.json", encoded)):
        with (directory / name).open("xb") as stream:
            stream.write(payload)
    return report


def check_bundle(directory):
    from .storage import _unique

    report = json.loads(
        (directory / "failure.json").read_text(encoding="utf8"), object_pairs_hook=_unique
    )
    raw = (directory / "job.json").read_bytes()
    if (
        not isinstance(report, dict)
        or report.get("schema") != 1
        or sha256(raw).hexdigest() != report.get("project_sha256")
    ):
        raise ValueError("Unsupported record or changed diagnostic project")
    job = loads(raw.decode("utf8"))
    if report["remaining_operations"] != len(job.operations):
        raise ValueError("Incorrect diagnostic operation count")
    current = observe(job)
    if current is None or current != report["failure"]:
        raise ValueError("Recorded failure no longer matches")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, nargs="?")
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--check", action="store_true", help="Reproduce a saved case instead of creating one"
    )
    args = parser.parse_args(argv)
    if args.check == bool(args.project):
        parser.error("Provide PROJECT NEW_DIRECTORY or --check DIRECTORY")
    try:
        report = (
            check_bundle(args.directory)
            if args.check
            else write_bundle(args.project, args.directory)
        )
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, IndexError) as exc:
        parser.error(str(exc))
    print(
        f"Reproduced {report['failure']['phase']} failure with {report['remaining_operations']} of {report['source_operations']} operations."
    )
    print("Local offline case. Review dimensions, tooling and work positions before sharing.")


if __name__ == "__main__":
    main()
