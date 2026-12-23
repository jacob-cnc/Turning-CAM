"""Decode and resweep the formatted control path without executing controller code."""

from collections import defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
from math import remainder

from . import kernel as k
from .accuracy import boundary_bound
from .cancellation import checkpoint
from .domain import Family
from .geometry import resolve, stock_face
from .planner import operation_ranges
from .post import TapWords, decode, verify
from .stock import Diagnostic, Rejected, StockState
from .storage import dumps
from .tooling import mount


@dataclass(frozen=True)
class Evidence:
    movement_count: int
    max_path_bound_mm: float
    max_shape_tolerance_mm: float
    difference_mm2: float | None
    limitation: str = ""
    sync_segments: int = 0
    max_registration_error_mm: float = 0.0
    tap_cycles: int = 0
    boundary_checks: int = 0
    max_boundary_bound_mm: float = 0.0
    project_sha256: str = ""
    draft_sha256: str = ""
    assumed_starts: int = 0
    peck_cycles: int = 0
    max_thread_depth_error_mm: float = 0.0


class ReplayDivergence(k.GeometryError):
    """First failed resweep. The observed shape is absent if the move was rejected."""

    def __init__(
        self,
        reason,
        *,
        line,
        move,
        operation,
        stroke,
        planned,
        decoded,
        incoming,
        observed,
        bound,
        checkpoints,
        previous_bound,
    ):
        super().__init__(f"Replay line {line} failed. {reason}")
        self.reason = str(reason)
        self.line = line
        self.move = move
        self.operation = operation
        self.stroke = stroke
        self.planned = planned
        self.decoded = decoded
        self.incoming = incoming
        self.observed = observed
        self.checked_states = checkpoints
        self.prior_boundary_bound_mm = previous_bound
        # A rejected re-sweep may already carry a narrower collision witness.
        detail = reason.diagnostic if isinstance(reason, Rejected) else None
        self.diagnostic = Diagnostic(
            reason=str(self),
            stage=stroke.key,
            movement=decoded.label,
            operation=operation,
            tool=stroke.settings.tool,
            mount=decoded.tool,
            curve=decoded.path,
            stock=incoming,
            witness=detail.witness if detail else None,
            contact_point=detail.contact_point if detail else None,
            limiting_edge=detail.limiting_edge if detail else None,
        )
        self.path_bound_mm = bound


def thread_depth_error(op, step, tool, path):
    """Measure radial infeed against the specified crest at both ends of the feed.

    Signed line-to-nose distance is affine over a straight tapered cut. Recover
    radial penetration from perpendicular distance, independently of the planner.
    """
    from math import hypot, sqrt

    t = op.thread
    if path.center is not None:
        raise k.GeometryError("Thread depth replay requires a straight drive")
    side = -1 if op.internal else 1
    progress = min(step + 1, t.passes) / t.passes
    expected = t.depth * (progress if t.equal_depth else sqrt(progress))
    slope = t.taper / 2
    scale = hypot(1, slope)

    def measured(point):
        crest = t.diameter / 2 + (t.z_start - point.real) * slope
        separation = side * (point.imag - crest) / scale
        return (tool.nose - separation) * scale

    error = max(abs(measured(p) - expected) for p in (path.a, path.b))
    if not error <= 0.0001:
        raise k.GeometryError(f"Thread radial depth differs by {error:.8g} mm at pass {step + 1}")
    return error


def registration(thread, start_index, command, anchor, words):
    """Axial-equivalent phase error relative to the common usable Z datum.

    Read the posted drive distance per turn independently of Sync.distance.
    On each straight segment the unwrapped error is affine in travel.
    """
    distance, phase, left = words
    if distance <= 0 or left != int(thread.left) or not 0 <= phase <= 360:
        raise k.GeometryError("Invalid synchronization words")
    z0, z1 = (
        (thread.z_start + thread.entry, thread.z_end)
        if command.label == "thread"
        else (thread.z_end, thread.z_end - thread.runout)
    )
    if (
        abs(anchor.a.real - z0) > 0.0001
        or abs(anchor.b.real - z1) > 0.0001
        or anchor.a.real <= anchor.b.real
    ):
        raise k.GeometryError("Thread entry, extent or pullout changed")
    lead = thread.pitch * thread.starts
    direction = -1 if thread.left else 1
    turns = (
        phase / 360
        - start_index / thread.starts
        - direction * (thread.z_start - anchor.a.real) / lead
    )
    initial = remainder(turns, 1) * lead
    drift = direction * (anchor.length / distance * lead - (anchor.a.real - anchor.b.real))
    bound = max(abs(initial), abs(initial + drift))
    if not bound <= 0.0001:
        raise k.GeometryError("Phase or accumulated axial lead differs")
    return bound


def stroke_owners(result):
    """Use authored operation ranges even when an ID resembles a generated stroke key."""
    for op, (start, end) in operation_ranges(result):
        for _ in range(start, end):
            yield op


def tap_intent(job, op, tool, stroke, records, rows):
    from .center import CenterMount, Tap
    from .longitudinal import limits

    profile = next(p for p in job.profiles if p.id == op.profile)
    bottom = limits(resolve(profile).select(op.zones), 1)[0]
    home = job.stock.front + job.clearance.axial
    reversal = bottom + op.tap_reserve
    expected = CenterMount(Tap(tool.width / 2, tool.tap_pilot / 2, tool.tap_lead, tool.length))
    if stroke.settings != op.finish or any(rec.command.tool != expected for rec in records):
        raise k.GeometryError("Tap settings or geometry differ from toolpath")
    for index, (a, b) in enumerate(((home, reversal), (reversal, home)), stroke.first):
        n, number, rpm, words, path = rows[index]
        if (
            number != tool.number
            or rpm != op.finish.rpm
            or not isinstance(words, TapWords)
            or words.left != tool.tap_left
            or abs(words.pitch - tool.tap_pitch) > 1e-9
            or abs(words.reserve - op.tap_reserve) > 1e-9
            or abs(path.a - a) > 0.0001
            or abs(path.b - b) > 0.0001
        ):
            raise k.GeometryError(
                f"Replay line {n} differs from tap pitch, hand, reserve or extent"
            )


def replay(result, listing, *, progress=None):
    bound = verify(result, listing)
    original = result.stock.history
    rows = list(decode(listing.text))
    # A checked air move can retain the identical immutable stock object.
    worst = 0.0
    measured = None
    for record in original:
        if record.after is not measured:
            checkpoint()
            measured = record.after
            worst = max(worst, k.tolerance(measured))
    measured = None
    operations = {op.id: op for op in result.job.operations}
    events = defaultdict(list)
    for index, key, status, _ in result.events:
        events[index].append((operations[key].block, status))
    shape = stock_face(result.job.stock)
    counts = defaultdict(int)
    sync_count = 0
    registration_error = 0.0
    depth_error = 0.0
    tools = {tool.number: tool for tool in result.job.tools}
    processed = 0
    checkpoints = 0
    boundary_error = 0.0
    checked = None
    taps = set()
    for index, (stroke, owner) in enumerate(
        zip(result.strokes, stroke_owners(result), strict=True)
    ):
        checkpoint()
        if progress is not None:
            progress(index + 1, len(result.strokes), owner.name)
        for block, status in events[index]:
            if status == "operator event":
                continue
            if block.keep_incoming:
                if shape is None:
                    raise k.GeometryError("No incoming envelope to retain")
                continue
            if not (block.restored_stock and block.restored_pose and block.modes_confirmed):
                shape = None
            else:
                shape = stock_face(block.restored_stock)
        if shape is None:
            raise k.GeometryError("No restored stock for replay")
        if stroke.first != processed:
            raise k.GeometryError("Missing or repeated stroke range")
        records = original[stroke.first : stroke.stop]
        synchronized = any(rec.command.sync for rec in records)
        nominal = shape
        if not stroke.transfer and owner.family == Family.TAP:
            tap = owner
            if (
                stroke.key != tap.id
                or tap.id in taps
                or [r.command.label for r in records] != ["tap in", "tap return"]
                or not all(r.command.sync and r.command.sync.tap_reserve for r in records)
                or rows[stroke.first][0] != rows[stroke.first + 1][0]
            ):
                raise k.GeometryError("Invalid tapping stroke")
            tap_intent(result.job, tap, tools[tap.finish.tool], stroke, records, rows)
            taps.add(tap.id)
        elif synchronized or (owner.family == Family.THREAD and not stroke.transfer):
            if (
                stroke.transfer
                or owner.family != Family.THREAD
                or any(rec.command.sync and rec.command.sync.tap_reserve for rec in records)
            ):
                raise k.GeometryError("Unexpected synchronized toolpath")
            op = owner
            key = op.id
            t = op.thread
            ordinal = counts[key]
            start, step = divmod(ordinal, t.passes + op.spring)
            if (
                stroke.key != f"{key}/start-{start + 1}/pass-{step + 1}"
                or [r.command.label for r in records] != ["infeed", "thread", "pullout", "return"]
                or [bool(r.command.sync) for r in records] != [False, True, True, False]
            ):
                raise k.GeometryError("Unexpected thread schedule")
            requested = op.finish or op.rough
            tool = tools[requested.tool]
            from .threading import shoulder_path
            t, _ = shoulder_path(result.job, op, tool)
            mounted = mount(tool)
            if (
                stroke.settings.tool != requested.tool
                or stroke.settings.rpm != requested.rpm
                or any(rec.command.tool != mounted for rec in records)
            ):
                raise k.GeometryError("Thread tool or speed differs from toolpath")
            counts[key] += 1
        for i in range(stroke.first, stroke.stop):
            n, _, _, words, path = rows[i]
            rec = original[i]
            cmd = rec.command
            decoded = replace(cmd, path=path.translate(-cmd.tool.control))
            incoming = nominal if synchronized and cmd.label == "return" else shape
            observed = None
            try:
                if cmd.sync and cmd.sync.tap_reserve:
                    drift = path.length * abs(words.pitch - cmd.sync.lead) / words.pitch
                    if drift > 0.0001:
                        raise k.GeometryError("Tap lead drift exceeds budget")
                    decoded = replace(
                        decoded, sync=replace(cmd.sync, lead=words.pitch, tap_reserve=words.reserve)
                    )
                elif cmd.sync:
                    sync_count += 1
                    if cmd.label == "thread":
                        depth_error = max(
                            depth_error, thread_depth_error(op, step, tool, decoded.path)
                        )
                    registration_error = max(
                        registration_error, registration(t, start, cmd, decoded.path, words)
                    )
                # Thread returns use the nominal envelope, not the scratch cut.
                state = StockState(incoming).apply([decoded])
                shape = state.shape
                observed = shape
                if shape is not measured:
                    worst = max(worst, k.tolerance(shape))
                    measured = shape
                if not cmd.sync and bool(k.faces(state.history[-1].removed)) != bool(
                    k.faces(rec.removed)
                ):
                    raise k.GeometryError("Air/contact classification changed")
                # Thread cuts use scratch stock until the return restores the crest.
                # Compare each distinct planned state directly, including air-only
                # stages after a stock reset. Never accumulate a per-motion budget.
                nominal_state = not synchronized or cmd.label in ("return", "tap return")
                if nominal_state and (
                    checked is None or rec.after is not checked[0] or shape is not checked[1]
                ):
                    boundary_error = max(boundary_error, boundary_bound(rec.after, shape))
                    checkpoints += 1
                    checked = (rec.after, shape)
            except k.GeometryError as exc:
                raise ReplayDivergence(
                    exc,
                    line=n,
                    move=i + 1,
                    operation=owner.id,
                    stroke=stroke,
                    planned=rec,
                    decoded=decoded,
                    incoming=incoming,
                    observed=observed,
                    checkpoints=checkpoints,
                    previous_bound=boundary_error,
                    bound=bound,
                ) from exc
            processed += 1
    if processed != len(original):
        raise k.GeometryError("Unmapped motion in replay")
    for op in result.job.operations:
        if op.family == Family.TAP and op.id not in taps:
            raise k.GeometryError("Missing tapping cycle")
        if op.thread and counts[op.id] != op.thread.starts * (op.thread.passes + op.spring):
            raise k.GeometryError("Incomplete thread schedule")
    # A terminal restored or opaque block has no subsequent movement to check.
    terminal_change = any(status != "operator event" for _, status in events[len(result.strokes)])
    if not terminal_change:
        for a, b in ((shape, result.stock.shape), (result.stock.shape, shape)):
            if k.faces(k.subtract(a, b)):
                raise k.GeometryError("Review path changed final stock")
    notes = []
    if taps:
        notes.append(
            "Tap drives replayed on nominal stock. Spindle reversals, overtravel and tracking unqualified."
        )
    if sync_count:
        notes.append(
            "Thread strokes replayed against nominal stock. Spindle phase and tracking unqualified."
        )
    if any(status != "operator event" for _, _, status, _ in result.events):
        notes.append(
            "Recorded moves only. Block effects and supplied recovery states are unverified."
        )
    return Evidence(
        processed,
        bound,
        worst,
        None if notes else 0.0,
        " ".join(notes),
        sync_count,
        registration_error,
        len(taps),
        checkpoints,
        boundary_error,
        sha256(dumps(result.job).encode()).hexdigest(),
        sha256(listing.text.encode()).hexdigest(),
        sum(line.startswith("(ASSUME ") for line in listing.text.splitlines()),
        sum(line.startswith(("G83 ", "; SIM G83 ")) for line in listing.text.splitlines()),
        depth_error,
    )
