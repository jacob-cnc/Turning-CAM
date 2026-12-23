from dataclasses import InitVar, dataclass, field
from hashlib import sha256

from . import __version__
from . import kernel as k
from .advisory import chuck_notes
from .build_info import source_id
from .center import axial_depths
from .domain import Family, GrooveFinish, Kind, Strategy
from .planner import Result
from .playback import Timeline, clock_text, time_basis
from .post import Listing
from .rates import Demand, describe_peaks, peaks
from .remaining import ChangeView, changes, extent_text, sections
from .replay import Evidence
from .storage import dumps, regular_bytes, regular_text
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


def blank_description(s, units):
    def d(value):
        return f"{units.display(value):.12g}"

    pilot = "Solid blank"
    if s.pilot_diameter:
        hole = (
            "through"
            if s.pilot_bottom in (None, s.rear)
            else (f"blind to Z{d(s.pilot_bottom)} · depth {d(s.front - s.pilot_bottom)}")
        )
        pilot = f"Pilot Ø{d(s.pilot_diameter)} {hole}"
    return f"Blank Ø{d(s.diameter)}   Z {d(s.front)} to {d(s.rear)}   {pilot}   {units.value}"


def tool_rows(t, units):
    def d(value):
        n = units.display(value)
        shown = f"{n:.7f}".rstrip("0").rstrip(".")
        return f"{n:.7g}" if n and shown in ("0", "-0") else shown

    kind = t.kind.value.replace("id_", "ID ").replace("_", " ")
    suffix = "" if t.name.casefold() == kind.casefold() else f"    {kind}"
    bar = t.kind in (Kind.BORE, Kind.ID_BUTTON, Kind.ID_BLADE)
    if t.kind == Kind.DRILL:
        model = "point and flute envelope"
    elif t.kind == Kind.TAP:
        model = "nominal tap envelope"
    elif bar:
        model = "insert and simplified bar"
    else:
        model = "insert only"
    yield f"T{t.number}   {t.name}{suffix}    Q{t.q}    Model · {model}"
    if t.kind in (Kind.BUTTON, Kind.ID_BUTTON):
        yield f"    R{d(t.nose)}   Cutting arcs   " + arc_names(t.cutting_arcs)
    elif t.kind in (Kind.TURN, Kind.BORE):
        yield f"    Nose R{d(t.nose)}   IC {d(t.ic)}   Included {t.included:g}°   Mount {t.mount:g}°"
        yield f"    Usable edges   Primary {d(t.primary)}   Secondary {d(t.secondary)}"
    elif t.kind == Kind.DRILL:
        yield f"    Ø{d(t.width)}   Point {t.tip_angle:.7g}°   Flute length {d(t.length)}"
    elif t.kind == Kind.TAP:
        hand = "Left" if t.tap_left else "Right"
        yield f"    {hand} hand   Ø{d(t.width)}   Pitch {d(t.tap_pitch)}   Pilot Ø{d(t.tap_pilot)}"
        yield f"    Lead length {d(t.tap_lead)}   Reach {d(t.length)}"
    elif t.kind in (Kind.BLADE, Kind.ID_BLADE, Kind.FACE_BLADE):
        side = "enabled" if t.lateral else "disabled"
        yield f"    Width {d(t.width)}   Corner R{d(t.nose)}   Length {d(t.length)}   Side cutting {side}"
    if t.kind == Kind.FACE_BLADE:
        interval = (
            "unset" if t.first_cut_min is None else f"Ø{d(t.first_cut_min)} to {d(t.first_cut_max)}"
        )
        yield f"    First cut at blade center   {interval}   Verify shank curvature separately."
    if bar:
        yield f"    Bar Ø{d(t.bar_diameter)}   Length {d(t.length)}   Projection {d(t.projection)}"


def corrective_strokes(r):
    """Indices of realized extra strokes, excluding skipped attempts and transfer travel."""
    for op, (first, stop) in zip(r.job.operations, r.stroke_ranges, strict=True):
        if op.family != Family.PROFILE:
            continue
        for i in range(first, stop):
            step = r.strokes[i]
            if not step.transfer and step.key.startswith(op.id + "/correction-"):
                yield i


def sequence_rows(r, stock_changes=None):
    """Summarize realized strokes, including repeated tools and empty operations."""
    from itertools import groupby

    j = r.job
    tools = {t.number: t for t in j.tools}
    used = dict.fromkeys(s.settings.tool for s in r.strokes if not s.transfer)
    yield f"Program tools in first-use order ({j.units.value})"
    for number in used:
        yield from tool_rows(tools[number], j.units)
    if spare := [f"T{n}" for n in tools if n not in used]:
        yield "No planned strokes   " + ", ".join(spare)
    if r.events:
        yield "Check custom blocks separately for handwritten tool calls."
    yield ""
    timeline = Timeline.build(r)
    if timeline.ends:
        yield f"Estimated motion time   {clock_text(timeline.ends[-1])}"
        travel = sum(timeline.duration(s) for s in r.strokes if s.transfer)
        if travel:
            yield f"    Includes {travel:.2f} s of tool station and park travel"
        yield "    " + time_basis(j.limits)
        yield ""
    yield "Toolpath order · excludes manual-change travel and park"
    if stock_changes is None:
        stock_changes = changes(r)
    faces = {s.operation: s for s in r.face_schedules}
    skips = dict(r.rough_skips)
    axial = axial_depths(r)
    extra = set(corrective_strokes(r))
    for index, (op, (first, stop)) in enumerate(zip(j.operations, r.stroke_ranges, strict=True), 1):
        prefix = f"{index}. {op.name}   ·   {op.family.value}"
        if op.family == Family.BLOCK:
            event = op.block.event
            yield prefix + (f"   ·   {event.value}" if event else "   ·   see block notes")
            continue
        cuts = [s for s in r.strokes[first:stop] if not s.transfer]
        if not cuts:
            yield prefix + "   ·   no generated strokes"
        else:
            run = " → ".join(f"T{key}" for key, _ in groupby(s.settings.tool for s in cuts))
            yield f"{prefix}   ·   {run}   ·   {len(cuts)} stroke{'s' if len(cuts) != 1 else ''}"
            elapsed = sum(timeline.duration(s) for s in cuts)
            yield f"    Toolpath motion   {elapsed:.2f} s"
        if view := stock_changes.get(op.id):
            for line in view.message(j.units, setup=True).splitlines():
                yield f"    {line}"
        if op.family == Family.PROFILE and op.rough:
            if op.rough_peck:
                pauses = [
                    r.stock.history[i].command.dwell
                    for stroke in cuts
                    for i in range(stroke.first, stroke.stop)
                    if r.stock.history[i].command.dwell
                ]
                yield (
                    f"    Rough peck every {j.units.display(op.rough_peck):.8g} {j.units.value} of feed travel · "
                    f"{len(pauses)} chip pauses at {150 / op.rough.rpm:.7g} s · {sum(pauses):.3f} s total · No retraction"
                )
            count = sum(i in extra for i in range(first, stop))
            if op.count:
                yield f"    Requested roughing levels {op.count}   ·   Extra corrective strokes {count}"
                if op.cleanup and op.strategy == Strategy.Z:
                    yield "    Z cleanup replaces the last requested roughing level"
            elif count:
                yield f"    Extra corrective strokes {count}"
        for depth in axial.get(op.id, ()):
            yield "    " + depth.description(j)
        if reason := skips.get(op.id):
            yield "    Profile roughing skipped · " + reason
        if face := faces.get(op.id):
            d = j.units.display
            if not face.levels:
                yield "    Face roughing skipped · no stock above rough target in selected region"
            else:
                yield (
                    f"    Face roughing   Z{d(face.front):.9g} to Z{d(face.target):.9g} {j.units.value}"
                    f"   Cuts {face.cuts}   Levels {face.levels}"
                )
    yield ""


def setup(r, evidence=None):
    return _setup(r, evidence, peaks(r), changes(r))


def _setup(r, evidence, demands, stock_changes):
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
        f"Turning CAM {__version__}   Source SHA-256   {source_id()}",
        f"Project SHA-256   {revision}",
        blank_description(s, u),
        "Check full holders, jaws and fixtures separately. See each tool’s modeled section below.",
        "",
    ]
    if j.target != "offline" or j.limits:
        from .machine import describe

        rows.extend(["Project work positions", describe(j), *describe_peaks(demands), ""])
    from .transfers import summary as transfer_summary

    rows.extend(chuck_notes(r))
    rows.extend(transfer_summary(r))
    if evidence:
        rows.extend(replay_notes(evidence, len(r.events)))
    rows.extend(sequence_rows(r, stock_changes))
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
        if op.family == Family.PROFILE and op.rough and op.doc:
            if op.strategy.value == "X":
                rows.append(f"{op.name} · Axial DOC {u.display(op.doc):.8g} {u.value}")
            else:
                direction = "normal" if op.strategy.value == "contour" else "radial"
                rows.append(f"{op.name} · Diametric DOC {u.display(2 * op.doc):.8g} {u.value} · "
                            f"{u.display(op.doc):.8g} {u.value} {direction} step")
        if op.rough_zone_order:
            from .geometry import resolve
            region = resolve(next(item for item in j.profiles if item.id == op.profile))
            sequence = " → ".join(str(tuple(region.zones).index(key) + 1) for key in op.rough_zone_order)
            rows.append(f"{op.name} · Rough zones · {sequence}")
        elif op.family == Family.PROFILE and op.rough and not op.internal and op.strategy.value == "Z":
            order = "Front to back" if op.front_to_back else "By depth across profile"
            rows.append(f"{op.name} · Roughing order · {order}")
        if op.thread:
            from .thread_form import section_note
            from .threading import shoulder_path, summary
            tool = next(item for item in j.tools if item.number == (op.finish or op.rough).tool)
            t, notes = shoulder_path(j, op, tool)
            rows.extend(notes)

            rows.append(f"{op.name}   {t.form.value}   synchronization unqualified")
            rows.extend(summary(t, op.internal, op.spring, u))
            direction = "M4 reverse" if t.left else "M3 forward"
            rows.append(
                f"Draft assumes {direction} toward -Z. Verify spindle direction and tool mounting."
            )
            rows.append(section_note(t, op.internal, tool, u))
            rows.append(
                "Check tool form and fit. Root depth drives motion. Pitch diameter alone does not change the cut."
            )
            rows.append(
                f"Pitch {u.display(t.pitch):.8g} {u.value}   {t.angle:g}°   Diameter taper {t.taper:g} per unit toward -Z"
            )
    if evidence and evidence.sync_segments:
        rows.append(
            f"{evidence.sync_segments} synchronized segments · Maximum axial-equivalent phase error in draft {evidence.max_registration_error_mm:.5g} mm"
        )
        rows.append(
            f"Maximum radial thread depth error in draft {evidence.max_thread_depth_error_mm:.5g} mm"
        )
    blocks = {o.id: o for o in j.operations if o.block}
    for index, key, status, text in r.events:
        op = blocks[key]
        event = op.block.event
        label = f"{event.title} ({event.value})" if event else status
        if not event and status == "operator event":
            label += " · " + text.strip().splitlines()[0]
        rows.append(f"After {index} strokes · {op.name} · {label}")
        b = op.block
        if (
            status != "operator event"
            and b.modes_confirmed
            and b.restored_pose
            and (b.restored_stock or b.keep_incoming)
        ):
            pose = b.restored_pose
            rows.append(
                f"    Declared work position   XØ{u.display(2 * pose.r):.12g}   Z{u.display(pose.z):.12g} {u.value}"
            )
            if b.restored_stock:
                rows.append("    Declared envelope   " + blank_description(b.restored_stock, u))
    part = next((o for o in j.operations if o.family == Family.PART), None)
    extra = set(corrective_strokes(r))
    for step_index, step in enumerate(r.strokes):
        c = step.settings
        if step.transfer:
            rows.append(f"{step.transfer} · T{c.tool} · rapid · spindle stop requested")
            continue
        rows.append(
            f"{step.key}    T{c.tool}    {c.rpm} RPM    {u.display(c.feed):g} {u.value}/rev"
        )
        if step.engagement is None:
            rows.append(
                "    Engagement estimate unavailable · Review this level · Requested count retained"
            )
        for z0, z1, r0, r1 in step.engagement or ():

            def d(value):
                return 0.0 if abs(value) < 1e-10 else u.display(value)

            rows.append(
                f"    Possible increased engagement on this level · XØ {d(2 * r0):.8g} to {d(2 * r1):.8g}"
                f"   Z {d(z0):.8g} to {d(z1):.8g} {u.value} · Requested count retained"
            )
        if "/level-" in step.key and "/stroke-" in step.key:
            for rec in r.stock.history[step.first : step.stop]:
                cmd = rec.command
                if cmd.label == "feed return" and cmd.path.b.real > cmd.path.a.real:
                    station = cmd.path.b + cmd.tool.control
                    rows.append(
                        f"    Feed return along cut to programmed Z{u.display(station.real):.9g} {u.value} before radial withdrawal"
                    )
                    break
        if step.face_entry:
            opening, low, high = step.face_entry
            span = f"Ø{u.display(low):.9g}"
            if high - low > k.EPS:
                span += f" to {u.display(high):.9g}"
            rows.append(f"    Opening {opening} · First removal at blade center {span} {u.value}")
        if step_index in extra:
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
    for op in j.operations:
        if op.family != Family.PROFILE or not op.finish or op.id not in residuals:
            continue
        for i, piece in enumerate(sections(j, op, residuals[op.id]), 1):
            if note := piece.note(u):
                rows.append(f"{op.name} · {piece.label(i, u)}   {extent_text(piece.shape, u)}")
                rows.append("    " + note)
    for key, remaining in r.residuals:
        rows.append(
            f"{key} remaining section at toolpath end   {k.area(remaining) / u.mm(1) ** 2:.8g} {u.value}²"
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


@dataclass(frozen=True)
class Review:
    """Bind the setup text to one plan, replay and listing before UI handoff."""

    result: InitVar[Result]
    listing: Listing
    evidence: Evidence
    sheet: str = field(init=False)
    rate_warnings: tuple[Demand, ...] = field(init=False)
    stock_changes: tuple[tuple[str, ChangeView], ...] = field(init=False)

    def __post_init__(self, result):
        if sha256(self.listing.text.encode()).hexdigest() != self.evidence.draft_sha256:
            raise ValueError("Listing changed after replay. Regenerate the review.")
        demands = peaks(result)
        object.__setattr__(self, "rate_warnings", tuple(d for d in demands if d.exceeds))
        views = changes(result)
        object.__setattr__(self, "stock_changes", tuple(views.items()))
        object.__setattr__(self, "sheet", _setup(result, self.evidence, demands, views))

    def text(self, job, snapshot=None, *, setup_only=False):
        if sha256(dumps(job).encode()).hexdigest() != self.evidence.project_sha256:
            raise ValueError("Project changed after replay. Regenerate the review.")
        text = with_catalog(job, self.sheet, snapshot)
        if setup_only:
            return text + "\n"
        return text + "\n\nDraft listing\n\n" + self.listing.text

    def changed_line(self, actual):
        if self.listing.text != actual:
            return _first_difference(self.listing.text, actual)
        return None

    def match_message(self, message):
        if self.listing.review_only:
            return f"Simulation only · No machining program posted. {message}"
        return message

    def check_ngc(self, raw: bytes):
        """Compare the saved companion to replay, including the header and exact formatting."""
        if sha256(raw).hexdigest() == self.evidence.draft_sha256:
            return
        try:
            actual = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError as exc:
            raise ValueError("NGC is not UTF-8. Cannot compare to the generated draft.") from exc
        line = self.changed_line(actual)
        if line is None:
            raise ValueError(
                "NGC text matches, but encoding or line endings changed the file digest."
            )
        raise ValueError(f"NGC differs from the generated draft at G-code line {line}.")

    def compare(self, actual, job, snapshot=None):
        """Recognize either exact export. Never execute text or trust its headers."""
        expected = self.text(job, snapshot, setup_only=True)
        if actual == expected:
            return "Setup sheet"
        heading = expected + "\nDraft listing\n\n"
        if actual.startswith(heading):
            code = actual[len(heading) :]
            if code == self.listing.text:
                return "Full review"
            line = _first_difference(self.listing.text, code)
            raise ValueError(f"Setup matches, but the draft differs at G-code line {line}.")
        if actual.startswith(expected):
            raise ValueError("Setup matches, but extra or incomplete content follows the sheet.")
        line = _first_difference(expected, actual)
        raise ValueError(
            f"Setup differs at line {line}. Check the project revision, build and tool snapshot."
        )


def _first_difference(expected, actual):
    for n, (left, right) in enumerate(zip(expected.split("\n"), actual.split("\n")), 1):
        if left != right:
            return n
    return min(actual.count("\n"), expected.count("\n")) + 1


def _review(r):
    from .post import draft
    from .replay import replay

    listing = draft(r)
    evidence = replay(r, listing)
    return Review(r, listing, evidence)


def review_text(r, snapshot=None, *, setup_only=False):
    return _review(r).text(r.job, snapshot, setup_only=setup_only)


def _inputs(args):
    files = {
        "project": args.project,
        "review": args.output,
        "ngc": args.project.with_suffix(".ngc"),
        "machine": args.machine,
        "ini": args.ini,
        "catalog": args.catalog,
    }
    return {key: sha256(regular_bytes(path)).hexdigest() for key, path in files.items() if path}


def _record(args, result, review, initial):
    """Tie exact saved artifacts to offline replay. Never apply new defaults to a job."""
    import json
    from dataclasses import asdict

    from .environment import probe
    from .linuxcnc import read_ini
    from .machine import capture, read
    from .planner import operation_ranges

    job = result.job
    machine = read(args.machine)
    if machine.name != job.target:
        raise ValueError("Machine name differs from the project's target.")
    expected = capture(job, machine.name)
    if machine.change != expected.change or machine.park != expected.park:
        raise ValueError("Tool change or park position differs from the machine defaults.")
    if not machine.limits or machine.limits != expected.limits:
        raise ValueError("Machine limits missing or different from the project.")
    limits = read_ini(args.ini, machine.limits.version)
    if machine.limits != limits or limits.source_sha256 != initial["ini"]:
        raise ValueError("INI copy differs from the saved machine limits or digest.")
    toolpaths = []
    for number, (op, (first, stop)) in enumerate(operation_ranges(result), 1):
        runs = [s for s in result.strokes[first:stop] if not s.transfer]
        toolpaths.append(
            {
                "number": number,
                "family": op.family.value,
                "profile_side": ("ID" if op.internal else "OD")
                if op.family == Family.PROFILE
                else None,
                "profile_face": op.face if op.family == Family.PROFILE else None,
                "rough_strategy": op.strategy.value
                if op.family == Family.PROFILE and op.rough
                else None,
                "strokes_excluding_transfers": len(runs),
                "tools": sorted({s.settings.tool for s in runs}),
            }
        )
    data = {
        "schema": "turning-offline-review-1",
        "environment": probe(),
        "file_sha256": initial,
        "setup_only": args.setup_only,
        "review_only": review.listing.review_only,
        "program_units": job.units.value,
        "ini_copy": asdict(limits),
        "version_source": "operator supplied" if limits.version != "unknown" else "unknown",
        "toolpaths": toolpaths,
        "individual_change_positions": len(job.changes),
        "rate_warnings": [
            {"mode": d.mode, "axis": d.axis, "move": d.move, "rate": d.rate, "limit": d.limit}
            for d in review.rate_warnings
        ],
        "replay": asdict(review.evidence),
        "native_replay": "unverified",
        "operator_acceptance": "unverified",
    }
    if args.wheel:
        from .build_info import check_wheel

        data["environment"]["wheel_sha256"] = check_wheel(args.wheel)
    payload = json.dumps(data, sort_keys=True, allow_nan=False, indent=2)
    if initial != _inputs(args) or initial["ngc"] != review.evidence.draft_sha256:
        raise ValueError("An input changed during verification. Check the files and retry.")
    with args.record.open("x", encoding="utf8", newline="\n") as f:
        f.write(payload + "\n")


def main(argv=None):
    import argparse
    from pathlib import Path
    from zipfile import BadZipFile

    from .planner import generate
    from .storage import loads

    parser = argparse.ArgumentParser(description="Create a setup and motion review")
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--setup-only",
        action="store_true",
        help="Omit the draft listing. Keep the setup sheet, warnings and replay digests.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare an existing review with a fresh generation. Never overwrite it.",
    )
    parser.add_argument(
        "--catalog", type=Path, help="Include this advisory snapshot as in the desktop report"
    )
    parser.add_argument(
        "--check-ngc",
        action="store_true",
        help="With --check, also verify the same-name .ngc beside the JSON against replay.",
    )
    parser.add_argument(
        "--record",
        type=Path,
        help="New JSON evidence for --check --check-ngc with --machine and --ini",
    )
    parser.add_argument("--machine", type=Path, help="Saved machine defaults for this project")
    parser.add_argument("--ini", type=Path, help="Self-contained INI copy used for those defaults")
    parser.add_argument(
        "--wheel", type=Path, help="Also verify installed package against this wheel"
    )
    args = parser.parse_args(argv)
    if args.record:
        if not (args.check and args.check_ngc and args.machine and args.ini):
            parser.error("--record requires --check --check-ngc --machine and --ini")
        if args.record.suffix.lower() != ".json" or args.record.exists():
            parser.error("Choose a new JSON file for --record")
    elif args.machine or args.ini or args.wheel:
        parser.error("--machine, --ini and --wheel require --record")
    if args.check_ngc and not args.check:
        parser.error("--check-ngc requires --check")
    if args.output.suffix.lower() != ".txt":
        parser.error("Choose a .txt review destination")
    try:
        initial = _inputs(args) if args.record else None
        snapshot = None
        if args.catalog:
            from .catalog import decode

            raw = regular_bytes(args.catalog)
            snapshot = args.catalog, decode(raw.decode("utf-8-sig")), sha256(raw).hexdigest()[:16]
        result = generate(loads(regular_text(args.project, "utf-8-sig")))
        review = _review(result)
        text = review.text(result.job, snapshot, setup_only=args.setup_only)
        if args.check:
            actual = regular_text(args.output, "utf-8")
            if actual != text:
                parser.error(
                    "Review differs from regeneration. Check project, build, catalog and listing."
                )
            item = "Setup sheet" if args.setup_only else "Review"
            if args.check_ngc:
                review.check_ngc(regular_bytes(args.project.with_suffix(".ngc")))
                print(review.match_message("Companion NGC matches replay byte for byte."))
            if args.record:
                _record(args, result, review, initial)
                print("Recorded offline evidence. LinuxCNC version is operator reported.")
            print(f"{item} matches regeneration. Machine qualification outstanding.")
            return
        with args.output.open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    except (OSError, ValueError, RuntimeError, BadZipFile, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
