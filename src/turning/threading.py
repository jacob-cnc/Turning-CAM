"""Offline spindle phase intent. No target phase capability is inferred."""

import itertools
from dataclasses import replace
from math import ceil, hypot, isclose, isfinite, radians, sqrt, tan

from . import kernel as k
from .domain import Family, FormType, Kind, Role
from .geometry import resolve
from .stock import Command, Record, Rejected, StockState, Sync
from .thread_form import included, label, widths
from .tooling import mount


def depths(t, spring=0):
    if not 1 <= t.passes <= 500 or not 1 <= t.starts <= 100 or not 0 <= spring <= 100:
        raise Rejected("Invalid thread pass schedule")
    return (
        tuple(
            t.depth * (i / t.passes if t.equal_depth else sqrt(i / t.passes))
            for i in range(1, t.passes + 1)
        )
        + (t.depth,) * spring
    )


def check(t, internal):
    if not all(
        map(
            isfinite,
            (
                t.pitch,
                t.diameter,
                t.pitch_diameter,
                t.z_start,
                t.z_end,
                t.taper,
                t.depth,
                t.entry,
                t.runout,
            ),
        )
    ):
        raise Rejected("Thread dimensions must be finite")
    sign = -1 if internal else 1
    angle = included(t.form) or t.angle
    if not isclose(t.angle, angle) or not 0 < angle < 180:
        raise Rejected("Confirm thread flank angle")
    if t.form == FormType.NPT and not isclose(abs(t.taper), 1 / 16):
        raise Rejected("NPT requires 1 in 16 diameter taper")
    if (
        min(t.pitch, t.depth, t.entry, t.runout, t.diameter, t.pitch_diameter, t.z_start - t.z_end)
        <= 0
    ):
        raise Rejected("Confirm pitch, depth, span, entry and pullout")
    if not 0 < sign * (t.diameter - t.pitch_diameter) / 2 < t.depth:
        raise Rejected("Pitch diameter outside thread form")
    if t.diameter + min(-t.entry * t.taper, (t.z_start - t.z_end + t.runout) * t.taper) <= (
        0 if internal else 2 * t.depth
    ):
        raise Rejected("Thread crosses axis")
    if t.depth * 2 * tan(radians(t.angle / 2)) >= t.pitch:
        raise Rejected("Adjacent flanks overlap")
    depths(t)


def contour(t, internal):
    """An axial inspection section only. Never used as clearance."""
    check(t, internal)
    sign = -1 if internal else 1

    def p(z, d=0):
        return complex(z, (t.diameter + (t.z_start - z) * t.taper) / 2 - sign * d)

    flats = widths(t, internal)
    slot = flats.root / 2
    half = (t.pitch - flats.crest - flats.root) / 2
    count = ceil((t.z_start - t.z_end) / t.pitch)
    if count > 10000:
        raise Rejected("Thread preview exceeds 10000 pitches. Check pitch and usable length.")
    points = [p(t.z_start)]
    for i in range(count):
        z = t.z_start - t.pitch * (i + 0.5)
        points.extend(
            [p(z + half + slot), p(z + slot, t.depth), p(z - slot, t.depth), p(z - half - slot)]
        )
    # Trim the last flank or flat at the specified end, including partial pitches.
    if points[-1].real > t.z_end:
        points.append(p(t.z_end))
    edges = []
    for a, b in itertools.pairwise(points):
        if a.real <= t.z_end + k.EPS:
            break
        if b.real < t.z_end:
            b = a + (b - a) * ((t.z_end - a.real) / (b.real - a.real))
        if abs(a - b) > k.EPS:
            edges.append(k.Curve(a, b))
    return tuple(edges)


def prepared(stock, zone, t, internal):
    """Verify the declared full-form span, excluding entry and runout."""
    sign = -1 if internal else 1
    a = complex(t.z_start, t.diameter / 2)
    b = complex(t.z_end, (t.diameter + (t.z_start - t.z_end) * t.taper) / 2)
    depth = sign * 1j * t.depth
    band = k.polygon(a, b, b - depth, a - depth)
    for authority, reason in (
        (zone, "Thread depth extends outside the selected zone"),
        (stock, "Missing material in usable thread span. Check crest diameter and usable Z limits"),
    ):
        missing = k.subtract(band, authority)
        if k.faces(missing):
            raise Rejected(reason, missing)
    # Clip to the axial interval only. Relief and any shoulder beyond the
    # usable end are verified by the actual withdrawal and return sweeps.
    if internal:
        air = 0
    else:
        from .longitudinal import limits

        air = max(limits(stock, 1)[2], a.imag, b.imag) + 1
    excess = k.common(stock, k.polygon(a, b, complex(b.real, air), complex(a.real, air)))
    if k.faces(excess):
        raise Rejected(
            "Prepare the crest or bore to the specified diameter and taper first", excess
        )


def diameter_rows(t, internal, u):
    """Ideal diameters at full-form limits, excluding entry and pullout."""

    def row(where, z):
        delta = (t.z_start - z) * t.taper
        crest = t.diameter + delta
        root = crest + (2 if internal else -2) * t.depth
        return (
            f"{where} Z{u.display(z):.9g} · Crest Ø{u.display(crest):.9g} · "
            f"Pitch Ø{u.display(t.pitch_diameter + delta):.9g} · Root Ø{u.display(root):.9g} {u.value}"
        )

    if not t.taper:
        return (row("Usable start", t.z_start),)
    return row("Usable start", t.z_start), row("Usable end", t.z_end)


def summary(t, internal, spring, u):
    check(t, internal)
    flats = widths(t, internal)
    schedule = depths(t, spring)
    hand = "Left" if t.left else "Right"
    side = "ID" if internal else "OD"
    lead = t.pitch * t.starts
    spacing = (
        "Single start"
        if t.starts == 1
        else f"{t.starts} starts · {360 / t.starts:.7g}° spacing at usable start"
    )
    return (
        f"{side} · {hand} hand · {25.4 / t.pitch:.7g} TPI · Lead {u.display(lead):.8g} {u.value}/rev",
        f"Entry Z{u.display(t.z_start + t.entry):.8g} · Usable Z{u.display(t.z_start):.8g} to Z{u.display(t.z_end):.8g} · Pullout ends at Z{u.display(t.z_end - t.runout):.8g}",
        *diameter_rows(t, internal, u),
        f"{label(t, internal)} · Crest / root flats {u.display(flats.crest):.7g} / {u.display(flats.root):.7g} {u.value}",
        f"{spacing} · Cutting passes {t.passes} · Spring passes {spring} per start",
        f"Total strokes {len(schedule) * t.starts} · First radial depth {u.display(schedule[0]):.8g} {u.value} · Final {u.display(schedule[-1]):.8g} {u.value}",
    )


def shoulder_path(job, op, tool):
    """Resolve the commanded left shoulder and the physical tip independently."""
    t = op.thread
    if not tool.shoulder_to_tip:
        if t.shoulder_z is not None:
            raise Rejected("Set the tool's Z shoulder-to-tip distance or clear Shoulder Z")
        return t, ()
    if op.internal or t.taper or tool.kind != Kind.TURN or tool.q != 6:
        raise Rejected("Shoulder touch-off requires a straight OD thread and Q6 tip")
    if not isfinite(t.shoulder_clearance) or t.shoulder_clearance <= 0:
        raise Rejected("Enter positive shoulder clearance")
    # The threading permission profile may only be a rectangle. Use the
    # actual OD contour from preceding operations, never that rectangle's bounds.
    profiles = {op.profile}
    for prior in job.operations:
        if prior.id == op.id:
            break
        if prior.family == Family.PROFILE and not prior.internal:
            profiles.add(prior.profile)
    candidates = set()
    walls = []
    for profile in job.profiles:
        if profile.id not in profiles:
            continue
        vs = profile.vertices
        for i, v in enumerate(vs):
            wall = vs[(i + 1) % len(vs)]
            a, b, c = vs[i - 1].point, v.point, wall.point
            if (wall.role == Role.CONTOUR and b.z < t.z_end - k.EPS
                    and abs(c.z - b.z) <= k.EPS and c.r > b.r + k.EPS):
                walls.append(b.z)
            if (v.role == wall.role == Role.CONTOUR and not v.center and not wall.center
                    and a.z <= t.z_end + k.EPS and a.z > b.z + k.EPS
                    and abs(a.r - b.r) <= k.EPS and b.r <= t.diameter/2 - t.depth + k.EPS
                    and abs(c.z - b.z) <= k.EPS and c.r > b.r + k.EPS):
                candidates.add((a.z, b.z))
    if not candidates:
        raise Rejected("No flat relief ending at a square OD shoulder behind the usable thread")
    front, shoulder = max(candidates)
    if not walls or abs(max(walls) - shoulder) > k.EPS:
        raise Rejected("An intervening shoulder blocks the selected thread relief")
    if t.shoulder_z is not None and abs(t.shoulder_z - shoulder) > 0.0001:
        raise Rejected("Shoulder Z differs from the first OD relief. Check the profile.")
    programmed = shoulder + t.shoulder_clearance
    tip = programmed + tool.shoulder_to_tip
    if tip >= front - k.EPS:
        raise Rejected("Thread tip cannot reach the relief. Offset plus clearance must be less than relief width.")
    u = job.units
    notes = (
        f"Left shoulder Z{u.display(shoulder):.8g} · Clearance {u.display(t.shoulder_clearance):.8g} {u.value}",
        f"T{tool.number} X tip · Z left shoulder · Offset {u.display(tool.shoulder_to_tip):.8g} {u.value}",
        f"Pullout end · programmed Z{u.display(programmed):.8g} · tip Z{u.display(tip):.8g}",
    )
    return replace(t, runout=t.z_end - tip), notes


def plan(b, op, p):
    settings = op.finish or op.rough
    if op.finish and op.rough:
        raise Rejected("Threading uses one pass schedule and tool")
    tool = b.tools[settings.tool]
    t, _ = shoulder_path(b.job, op, tool)
    contour(t, op.internal)
    if tool.kind != (Kind.BORE if op.internal else Kind.TURN) or not isclose(
        t.angle, tool.included
    ):
        raise Rejected("Select a mounted threading insert matching the flank angle")
    m = mount(tool)
    sign = -1 if op.internal else 1
    if not isclose(m.insert.support(-1j * sign), tool.nose):
        raise Rejected("Review mounted thread tip")
    zone = resolve(p).select(op.zones)
    prepared(b.state.shape, zone, t, op.internal)
    lead = t.starts * t.pitch
    settings = replace(settings, feed=lead)
    start = t.z_start + t.entry
    stop = t.z_end - t.runout
    top = max(
        sign * t.diameter / 2,
        sign * (t.diameter + (t.z_start - stop) * t.taper) / 2,
        sign * (t.diameter - t.entry * t.taper) / 2,
    )
    # A disk tangent to the sloping root needs a larger radial intercept.
    support = tool.nose * hypot(1, t.taper / 2)
    clear = sign * (top + support + b.clearance.radial)
    if clear <= 0:
        raise Rejected("No radial clearance inside bore")
    home = complex(start, clear)
    empty = k.empty_section()
    for n in range(t.starts):
        phase = 360 * n / t.starts
        for i, d in enumerate(depths(t, op.spring)):

            def position(z, depth=d):
                return complex(
                    z, (t.diameter + t.taper * (t.z_start - z)) / 2 + sign * (support - depth)
                )

            a = position(start)
            end = position(t.z_end)
            out = complex(stop, clear)
            signed = -1 if t.left else 1
            sync = Sync(lead, (phase - signed * 360 * t.entry / lead) % 360, t.left)
            pull = Sync(lead, (phase + signed * 360 * (t.z_start - t.z_end) / lead) % 360, t.left)
            cmds = [
                Command(k.Curve(home, a), m, None, "infeed"),
                Command(k.Curve(a, end), m, zone, "thread", sync),
                Command(k.Curve(end, out), m, zone, "pullout", pull),
                Command(k.Curve(out, home), m, None, "return"),
            ]
            # Validate one full stroke on scratch stock. Restore nominal crest
            # before the next occurrence, including all spring passes.
            before = b.state
            key = f"{op.id}/start-{n + 1}/pass-{i + 1}"
            try:
                # Never borrow radial clearance from an idealized valley.
                StockState(before.shape).apply([cmds[-1]])
            except Rejected as error:
                error.describe(stage=key, tool=settings.tool)
                raise
            b.commit(key, settings, cmds)
            b.state = StockState(
                before.shape,
                before.history
                + tuple(Record(cmd, before.shape, before.shape, empty) for cmd in cmds),
            )
