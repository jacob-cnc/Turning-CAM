"""Run from the repository root with python -m research.pilot. Offline diagnostics only."""

import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from turning import kernel as k
from turning.geometry import resolve, stock_face
from turning.longitudinal import extrema
from turning.planner import generate
from turning.playback import Timeline
from turning.post import decode, draft
from turning.replay import replay
from turning.stock import _leading
from turning.tooling import dot

from .cases import cases, variant
from .contact import engagement


def width(record):
    """Exact support span perpendicular to the feed at command midpoint."""
    n = 1j * record.command.path.tangent(0.5)
    shape = record.removed
    values = [dot(x, n) for x in extrema(shape)]
    for edge in k.boundary(shape):
        if edge.center is not None:
            for unit in (n, -n):
                p = edge.center + abs(edge.a - edge.center) * unit
                if k.fraction(edge, p) is not None:
                    values.append(dot(p, n))
    return max(values) - min(values)


def check_returns(strokes, history, internal):
    """Count returns to the stage anchor and check shortened bore links."""
    index = strokes[0].first
    tool = history[index].command.tool
    anchor = pose = history[index].command.path.a
    returns = 0
    for stroke in strokes:
        if stroke.first != index or stroke.stop <= index:
            raise ValueError("Discontinuous benchmark stroke indices")
        while index < stroke.stop:
            cmd = history[index].command
            if cmd.tool != tool or abs(cmd.path.a - pose) > k.EPS:
                raise ValueError("Discontinuous benchmark movement")
            pose = cmd.path.b
            index += 1
        if abs(pose - anchor) <= k.EPS:
            returns += 1
        elif not internal or abs(pose.real - anchor.real) > k.EPS:
            raise ValueError("Pass did not retract to the front clearance plane")
    if abs(pose - anchor) > k.EPS or index != len(history):
        raise ValueError("Missing final benchmark return")
    return returns


def metrics(r, name, reference):
    op = r.job.operations[-1]
    strokes = [s for s in r.strokes if s.key.startswith(op.id + "/")]
    history = r.stock.history
    returns = check_returns(strokes, history, op.internal)
    timeline = Timeline.build(r)
    first = strokes[0].first
    before = history[first].before
    after = r.stock.shape
    p = next(p for p in r.job.profiles if p.id == op.profile)
    zone = resolve(p).select(op.zones)
    if k.faces(k.subtract(before, reference)) or k.faces(k.subtract(reference, before)):
        raise ValueError("Unequal stock before benchmark stage")
    blank = stock_face(r.job.stock)
    if name == "cross-zone":
        # The separate cap operation owns the face. Check its result against
        # the independent plane at Z0 before assigning rough leave to the OD.
        blank = k.box(-20, 0, 0, 0.375 * 25.4 / 2)
        if k.faces(k.subtract(before, blank)) or k.faces(k.subtract(blank, before)):
            raise ValueError("Expected full face to Z0 before roughing")
    keep = k.offset(k.subtract(blank, zone), op.leave_dia / 2)
    wanted = k.subtract(zone, keep)
    removed = k.subtract(before, after)
    missing = k.subtract(removed, wanted)
    listing = draft(r)
    verification = replay(r, listing)
    rows = list(decode(listing.text))[first:]
    stats = {
        "entries": len(strokes),
        "corrections": sum("/correction-" in s.key for s in strokes),
        "returns": returns,
        "linked_passes": len(strokes) - returns,
        "motion_s": sum(timeline.duration(s) for s in strokes),
        "engagement_advisories": [s.key for s in strokes if s.engagement != ()],
        "exits": 0,
        "feed_mm": 0.0,
        "rapid_mm": 0.0,
        "feed_s": 0.0,
        "engaged_min_mm": 0.0,
        "engaged_max_mm": 0.0,
        "changed_edge_sets": 0,
        "arcs": 0,
        "posted_arcs": sum(c.center is not None for *_, c in rows),
        "overlap_mm2": 0.0,
        "missing_mm2": k.area(missing),
        "excess_mm2": k.area(k.common(wanted, after)),
        "replay_mm2": verification.difference_mm2,
        "worst_span_mm": 0.0,
    }
    for stroke in strokes:
        prior = None
        for i in range(stroke.first, stroke.stop):
            rec = history[i]
            cmd = rec.command
            path = cmd.path
            stats["arcs"] += int(path.center is not None)
            stats["exits"] += int(cmd.label == "local exit")
            if not cmd.feed_motion:
                stats["rapid_mm"] += path.length
                continue
            stats["feed_mm"] += path.length
            stats["feed_s"] += 60 * path.length / (stroke.settings.feed * stroke.settings.rpm)
            if not k.faces(rec.removed):
                continue
            stats["overlap_mm2"] += k.area(k.subtract(rec.removed, cmd.allowed))
            low, high = engagement(rec)
            stats["engaged_min_mm"] += low
            stats["engaged_max_mm"] += high
            span = width(rec)
            if span > stats["worst_span_mm"]:
                stats.update(worst_span_mm=span, at=[stroke.key, i - stroke.first])
            roles = {
                e.role
                for e in cmd.tool.edges
                if e.role != "body"
                and any(
                    k.faces(k.common(rec.removed, ribbon)) for ribbon in _leading(e.curve, path)
                )
            }
            if prior is not None and roles != prior:
                stats["changed_edge_sets"] += 1
            prior = roles
    end = rows[-1][-1].b
    stats.update(
        end_zr_mm=[end.real, end.imag],
        air_min_mm=stats["feed_mm"] - stats["engaged_max_mm"],
        air_max_mm=stats["feed_mm"] - stats["engaged_min_mm"],
    )
    if stats["arcs"] != stats["posted_arcs"] or k.faces(missing) or stats["overlap_mm2"]:
        raise ValueError("Failed geometric comparison")
    return stats


def run():
    report = {}
    for name, j in cases():
        reference = (
            stock_face(j.stock)
            if len(j.operations) == 1
            else generate(replace(j, operations=j.operations[:-1])).stock.shape
        )
        for mode in ("base", "short", "flip"):
            for method in "ABCD":
                job = variant(j, mode, method)
                key = f"{name}/{mode}/{method}"
                start = perf_counter()
                try:
                    result = generate(job)
                except (ValueError, k.GeometryError) as exc:
                    row = {"failed": "plan", "reason": str(exc)}
                else:
                    # An audit failure invalidates the comparison. Preserve the
                    # last evidence file instead of scoring it as a rejected cut.
                    elapsed = perf_counter() - start
                    row = metrics(result, name, reference)
                    row["plan_s"] = elapsed
                print(key, row.get("reason", "ok"), flush=True)
                report[key] = row
    return report


if __name__ == "__main__":
    report = run()
    Path("evidence/roughing-pilot.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
