from hashlib import sha256

from . import kernel as k
from .advisory import chuck_notes
from .domain import Family, GrooveFinish, Kind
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


def setup(r, evidence=None):
    j = r.job
    u = j.units
    s = j.stock
    rows = [
        j.name + "   /   " + u.value + "   /   Offline review",
        sha256(dumps(j).encode()).hexdigest()[:16],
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
        rows.extend(
            [
                f"Full-path formatting bound {evidence.max_path_bound_mm:.4g} mm",
                *(
                    [
                        f"Stock boundary checks {evidence.boundary_checks}   Z / radius bound {evidence.max_boundary_bound_mm:.4g} mm   X diameter bound {2 * evidence.max_boundary_bound_mm:.4g} mm"
                    ]
                    if evidence.boundary_checks
                    else []
                ),
                f"Largest recorded OCCT tolerance {evidence.max_shape_tolerance_mm:.4g} mm",
                evidence.limitation or "Offline resweep matched final stock at kernel resolution",
                "Native interpreter replay outstanding",
                "",
            ]
        )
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
    for op in unfinished_grooves(r):
        rows.append(
            f"{op.name} · Stock remains after groove finish. Check blade width, corners and access under Inspect."
        )
    for key, remaining in r.residuals:
        rows.append(
            f"{key} remaining section at operation end   {k.area(remaining) / u.mm(1) ** 2:.8g} {u.value}²"
        )
    rows.append("Initial poses, machine limits and offsets require separate qualification.")
    return "\n".join(rows)


def review_text(r):
    from .post import draft
    from .replay import replay

    listing = draft(r)
    return setup(r, replay(r, listing)) + "\n\nDraft listing\n\n" + listing.text


def main():
    import argparse
    from pathlib import Path

    from .planner import generate
    from .storage import loads

    parser = argparse.ArgumentParser(description="Create an inert setup and motion review")
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".txt":
        parser.error("Choose a .txt review destination")
    text = review_text(generate(loads(args.project.read_text(encoding="utf-8"))))
    with args.output.open("x", encoding="utf-8") as f:
        f.write(text)


if __name__ == "__main__":
    main()
