from hashlib import sha256

from . import kernel as k
from .advisory import chuck_notes
from .domain import Family, GrooveFinish, Kind
from .remaining import extent_text, sections
from .storage import dumps
from .tooling import arc_names


def unfinished_grooves(result):
    """Surface residuals after a requested full finish, including blade corners."""
    residuals = dict(result.residuals)
    return [
        op
        for op in result.job.operations
        if op.family in (Family.GROOVE, Family.RELIEF)
        and op.finish
        and op.groove_finish not in (GrooveFinish.WALLS, GrooveFinish.FLOOR)
        and op.id in residuals
        and k.faces(residuals[op.id])
    ]


def replay_notes(evidence, event_count):
    yield f"Draft SHA-256   {evidence.draft_sha256}"
    yield f"Offline replay   Moves {evidence.movement_count} · Assumed starts {evidence.assumed_starts}"
    if evidence.peck_cycles:
        yield f"G83 cycles expanded and compared offline   {evidence.peck_cycles}"
    if event_count:
        yield f"Custom blocks and operator events   {event_count} · Verify actions separately"
    if evidence.sync_segments or evidence.tap_cycles:
        yield f"Synchronization intent only   Thread segments {evidence.sync_segments} · Tap cycles {evidence.tap_cycles}"
    yield f"Full-path formatting bound {evidence.max_path_bound_mm:.4g} mm"
    if evidence.boundary_checks:
        yield (
            f"Stock boundary checks {evidence.boundary_checks}   Z / radius bound {evidence.max_boundary_bound_mm:.4g} mm"
            f"   X diameter bound {2 * evidence.max_boundary_bound_mm:.4g} mm"
        )
    yield f"Largest recorded OCCT tolerance {evidence.max_shape_tolerance_mm:.4g} mm"
    yield evidence.limitation or "Offline resweep matched final stock at kernel resolution"
    yield "Native interpreter replay outstanding · target and operator setup unqualified"
    yield ""


def setup(r, evidence=None):
    j = r.job
    u = j.units
    s = j.stock
    revision = sha256(dumps(j).encode()).hexdigest()
    if evidence and (
        revision != evidence.project_sha256 or len(r.stock.history) != evidence.movement_count
    ):
        raise ValueError("Replay evidence belongs to another plan. Regenerate the review.")
    rows = [
        j.name + "   /   " + u.value + "   /   Offline review",
        f"Project SHA-256   {revision}",
        f"Blank Ø{u.display(s.diameter):g}   Z {u.display(s.front):g} to {u.display(s.rear):g}   Pilot Ø{u.display(s.pilot_diameter):g}",
        "",
    ]
    if j.target != "offline" or j.limits:
        from .machine import describe
        from .rates import review

        rows.extend(["Project work positions", describe(j), *review(r), ""])
    from .transfers import summary as transfer_summary

    rows.extend(chuck_notes(r))
    rows.extend(transfer_summary(r))
    if evidence:
        rows.extend(replay_notes(evidence, len(r.events)))
    for t in j.tools:
        rows.append(f"T{t.number}   {t.name}    Q{t.q}    R{u.display(t.nose):g}")
        if t.kind in (Kind.BUTTON, Kind.ID_BUTTON):
            rows.append("    Cutting arcs   " + arc_names(t.cutting_arcs))
    for op in j.operations:
        if op.family in (Family.GROOVE, Family.RELIEF) and op.finish:
            rows.append(
                f"{op.name}   Groove finish · {op.groove_finish.value}   T{op.finish.tool}   shared leave {u.display(op.leave_dia / 2):g} {u.value} per surface"
            )
        if op.family == Family.QUICK:
            rows.append(
                f"{op.name}   {len(op.moves) - 1} fixed moves · verify coordinates after tool or profile edits"
            )
        if op.family == Family.TAP:
            from .geometry import resolve
            from .tapping import description

            tool = next(t for t in j.tools if t.number == op.finish.tool)
            p = next(p for p in j.profiles if p.id == op.profile)
            rows.append(f"{op.name} · T{tool.number} · nominal tapping only")
            rows.extend(description(resolve(p).select(op.zones), tool, op.tap_reserve, u))
        if op.thread:
            t = op.thread
            from .thread_form import section_note
            from .threading import summary

            rows.append(f"{op.name}   {t.form.value}   synchronization unqualified")
            rows.extend(summary(t, op.internal, op.spring, u))
            tool = next(item for item in j.tools if item.number == (op.finish or op.rough).tool)
            rows.append(section_note(t, op.internal, tool, u))
            rows.append(
                "Check tool form and fit. Root depth drives motion. Pitch diameter alone does not change the cut."
            )
            rows.append(
                f"Crest Ø{u.display(t.diameter):.8g}   Pitch Ø{u.display(t.pitch_diameter):.8g}   Pitch {u.display(t.pitch):.8g}   {t.angle:g}°   Diameter taper {t.taper:g}"
            )
    if evidence and evidence.sync_segments:
        rows.append(
            f"{evidence.sync_segments} synchronized segments · Maximum axial-equivalent phase error in draft {evidence.max_registration_error_mm:.5g} mm"
        )
    blocks = {o.id: o for o in j.operations if o.block}
    for index, key, status, text in r.events:
        op = blocks[key]
        event = op.block.event
        label = f"{event.title} ({event.value})" if event else status
        if not event and status == "operator event":
            label += " · " + text.strip().splitlines()[0]
        rows.append(f"After {index} strokes · {op.name} · {label}")
    part = next((o for o in j.operations if o.family == Family.PART), None)
    for step in r.strokes:
        c = step.settings
        if step.transfer:
            rows.append(f"{step.transfer} · T{c.tool} · rapid · spindle stop requested")
            continue
        rows.append(
            f"{step.key}    T{c.tool}    {c.rpm} RPM    {u.display(c.feed):g} {u.value}/rev"
        )
        if "/correction-" in step.key:
            records = r.stock.history[step.first : step.stop]
            from .longitudinal import extrema

            pts = [p for rec in records for p in extrema(rec.removed)]
            if pts:
                zs = [u.display(p.real) for p in pts]
                xs = [u.display(2 * p.imag) for p in pts]
                rows.append(
                    f"    Extra corrective cut · XØ {min(xs):.7g} to {max(xs):.7g}   Z {min(zs):.7g} to {max(zs):.7g} {u.value}"
                )
        if part and step.key.rsplit("/", 1)[0] == part.id:
            blade = next(t for t in j.tools if t.number == c.tool)
            bottom = min(
                (
                    rec.command
                    for rec in r.stock.history[step.first : step.stop]
                    if rec.command.label == "cut"
                ),
                key=lambda cmd: cmd.path.b.imag,
            )
            anchor = bottom.path.b
            face = anchor.real + blade.width / 2
            stop = max(0.0, anchor.imag - blade.nose)
            core = (
                k.common(
                    r.stock.history[step.stop - 1].after,
                    k.box(face - blade.width + blade.nose, 0, face - blade.nose, stop),
                )
                if stop > k.EPS
                else None
            )
            rows.append(
                f"    Retained edge Z{u.display(face):.8g}   blade center Z{u.display(anchor.real):.8g}   Q{blade.q} program Z{u.display(anchor.real + bottom.tool.control.real):.8g}   stop Ø{u.display(2 * stop):.8g}"
            )
            area = k.area(core) if core is not None else 0.0
            rows.append(
                f"    Material under blade flat {area / u.mm(1) ** 2:.8g} {u.value}² in section. Operator determines separation."
            )
    residuals = dict(r.residuals)
    for op in unfinished_grooves(r):
        rows.append(
            f"{op.name} · Stock remains after groove finish. Check blade width, corners and access under Inspect."
        )
        for i, piece in enumerate(sections(j, op, residuals[op.id]), 1):
            rows.append(f"    {piece.label(i, u)}   {extent_text(piece.shape, u)}")
            if note := piece.note(u):
                rows.append("    " + note)
    for key, remaining in r.residuals:
        rows.append(
            f"{key} remaining section at operation end   {k.area(remaining) / u.mm(1) ** 2:.8g} {u.value}²"
        )
    rows.append("Initial poses, machine limits and offsets require separate qualification.")
    return "\n".join(rows)


def with_catalog(job, sheet, snapshot):
    if snapshot is None:
        return sheet
    from .catalog import advisories

    path, tools, digest = snapshot
    notes = advisories(job, tools)
    return "\n".join(
        [
            f"Tool snapshot   {path.name}   ·   offline copy   {digest}",
            *(f"T{n}   {reason}" for n, reason in notes.items()),
            "Motion uses program definitions. Verify setup and offsets separately.",
            "",
            sheet,
        ]
    )


def assemble(job, sheet, listing, evidence, snapshot=None):
    if (
        sha256(dumps(job).encode()).hexdigest() != evidence.project_sha256
        or sha256(listing.text.encode()).hexdigest() != evidence.draft_sha256
    ):
        raise ValueError("Project or listing changed after replay. Regenerate the review.")
    return with_catalog(job, sheet, snapshot) + "\n\nDraft listing\n\n" + listing.text


def review_text(r, snapshot=None):
    from .post import draft
    from .replay import replay

    listing = draft(r)
    evidence = replay(r, listing)
    return assemble(r.job, setup(r, evidence), listing, evidence, snapshot)


def main(argv=None):
    import argparse
    from pathlib import Path

    from .planner import generate
    from .storage import loads

    parser = argparse.ArgumentParser(description="Create an inert setup and motion review")
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare an existing review with a fresh generation. Never overwrite it.",
    )
    parser.add_argument(
        "--catalog", type=Path, help="Include this advisory snapshot as in the desktop report"
    )
    args = parser.parse_args(argv)
    if args.output.suffix.lower() != ".txt":
        parser.error("Choose a .txt review destination")
    try:
        snapshot = None
        if args.catalog:
            from .catalog import decode

            raw = args.catalog.read_bytes()
            snapshot = args.catalog, decode(raw.decode("utf-8-sig")), sha256(raw).hexdigest()[:16]
        text = review_text(generate(loads(args.project.read_text(encoding="utf-8-sig"))), snapshot)
        if args.check:
            actual = args.output.read_text(encoding="utf-8")
            if actual != text:
                parser.error(
                    "Review differs from regeneration. Check project, build, catalog and listing."
                )
            print("Review matches regenerated setup and draft. Machine qualification outstanding.")
            return
        with args.output.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
