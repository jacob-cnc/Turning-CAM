"""Operator input fixtures only. No motions or stock results."""

from dataclasses import replace

from .domain import (
    Cutting,
    Division,
    Job,
    Kind,
    Operation,
    Point,
    Profile,
    Role,
    Stock,
    Tool,
    Units,
    Vertex,
)
from .geometry import resolve


def journal() -> Job:
    u = Units.IN

    def v(name, x, z, cut=True):
        return Vertex(Point.display(x, z, u), Role.CONTOUR if cut else Role.BOUNDARY, id=name)

    p = Profile(
        "Journal",
        (
            v("A", 0, 0.015, False),
            v("B", 0, 0, False),
            v("C", 0.25, 0),
            v("J", 0.25, -0.25),
            v("D", 0.25, -0.5),
            v("E", 0.375, -0.5),
            v("K", 0.375, -0.25, False),
            v("H", 0.375, 0, False),
            v("F", 0.375, 0.015, False),
        ),
        (Division("C", "H", "face"), Division("J", "K", "half")),
        "journal",
    )
    t = Tool(1, "CNMG", Kind.TURN, 2, 0.8, 12.7, 80, 5, 6, 6)
    o = Operation(
        "Face and turn", p.id, Cutting(1, 0.12, 600), Cutting(1, 0.06, 800), face=True, id="turn"
    )
    return Job(Stock(u.mm(0.375), -20, u.mm(0.015)), (t,), (p,), (o,), u, name="Journal")


def face_taper(reverse=False):
    """A straight taper from the face to the shoulder, without a cylindrical land."""
    from .domain import Strategy

    j = journal()
    p = j.profiles[0]
    a, b = (0.33, 0.1) if reverse else (0.1, 0.33)
    vertices = list(p.vertices)
    for i, x in [(2, a), (3, (a + b) / 2), (4, b)]:
        v = vertices[i]
        vertices[i] = replace(v, point=Point(v.point.z, j.units.mm(x) / 2))
    name = "Reverse taper" if reverse else "Face to taper"
    tool = Tool(1, "Button", Kind.BUTTON, 2, 0.4)
    op = replace(
        j.operations[0], name=name, strategy=Strategy.X if reverse else Strategy.Z, doc=0.7
    )
    return replace(
        j,
        name=name,
        tools=(tool,),
        profiles=(replace(p, name=name, vertices=tuple(vertices)),),
        operations=(op,),
    )


def bushing() -> Job:
    tools = (
        Tool(1, "Button", Kind.BUTTON, 2, 0.4),
        Tool(
            2, "Bore", Kind.BORE, 3, 0.4, 6.35, 55, 4, 3, 3, length=40, bar_diameter=8, projection=1
        ),
        Tool(3, "Blade", Kind.BLADE, 6, 0.2, width=3, length=16),
        Tool(4, "Pilot", Kind.DRILL, 9, width=10),
    )
    profiles = []
    ops = []

    def add(name, points, contours, t, inside=False):
        p = Profile(
            name,
            tuple(
                Vertex(
                    Point(z, r), Role.CONTOUR if i in contours else Role.BOUNDARY, id=f"{name}.{i}"
                )
                for i, (z, r) in enumerate(points)
            ),
            id=name,
        )
        profiles.append(p)
        ops.append(
            Operation(
                name,
                name,
                Cutting(t, 0.1, 500),
                Cutting(t, 0.06, 700),
                doc=0.6,
                internal=inside,
                id="op." + name,
            )
        )

    add(
        "Outside",
        [(0.6, 20), (0.6, 16), (0, 16), (-18, 16), (-18, 18), (-35, 18), (-35, 20)],
        {3, 4, 5},
        1,
    )
    add("Through", [(0.6, 0), (0.6, 6), (-37, 6), (-37, 0)], {2}, 2, True)
    add("Counterbore", [(0.6, 0), (0.6, 9), (-12, 9), (-12, 6), (-12, 0)], {2, 3}, 2, True)
    return Job(
        Stock(40, -46, 0.6, pilot_diameter=10),
        tools,
        tuple(profiles),
        tuple(ops),
        name="Bushing • profile subset",
    )


def faced_bore():
    """Annular face and a square counterbore over an existing through pilot."""
    j = bushing()
    points = [(0.6, 20), (0, 20), (0, 9), (-12, 9), (-12, 5), (-12, 0), (0.6, 0)]
    p = Profile(
        "Annular face and bore",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i in (2, 3, 4) else Role.BOUNDARY, id=f"v{i}")
            for i, (z, r) in enumerate(points)
        ),
        id="annulus",
    )
    t = Tool(2, "ID button", Kind.ID_BUTTON, 3, 0.4, length=40, bar_diameter=8, projection=1)
    op = Operation(
        "Face and bore",
        p.id,
        Cutting(2, 0.1, 500),
        Cutting(2, 0.06, 700),
        doc=0.35,
        internal=True,
        face=True,
        id="bore",
    )
    return Job(j.stock, (t,), (p,), (op,), name="Face and bore")


def blended_bore():
    """Blend both ends of a 1.5 mm chamfer at an ID entrance."""
    from .geometry import corner

    job = faced_bore()
    p = corner(job.profiles[0], "v2", 1.5, rounded=False)
    for key in ("v2", "v2.break"):
        p = corner(p, key, 0.35, rounded=True)
    return replace(
        job, name="Blended bore entrance", profiles=(replace(p, name="Blended entrance"),)
    )


def stepped():
    """Full bushing from dimensions. Every operation owns an independent section."""
    from dataclasses import replace
    from math import atan, degrees

    from .domain import Family

    j = bushing()
    tools = (
        *j.tools[:3],
        replace(j.tools[3], length=50, tip_angle=degrees(2 * atan(5 / 3))),
        Tool(
            5,
            "Inside blade",
            Kind.ID_BLADE,
            8,
            0.2,
            width=3,
            length=6,
            projection=6.45,
            bar_diameter=2,
        ),
    )
    profiles = []
    ops = []

    def section(name, points, tool, family, inside=False, face=False, peck=0):
        vs = tuple(
            Vertex(Point(z, r), Role.CONTOUR if i == 1 else Role.BOUNDARY, id=f"{name}.{i}")
            for i, (z, r) in enumerate(points)
        )
        profiles.append(Profile(name, vs, id=name))
        finish = family not in (Family.SPOT, Family.DRILL)
        c = Cutting(tool, 0.08, 650)
        ops.append(
            Operation(
                name,
                name,
                c if not finish or face else None,
                c if finish else None,
                doc=0.6,
                internal=inside,
                face=face,
                family=family,
                peck=peck,
                id="op." + name,
            )
        )

    section("Face", [(0, 0), (0, 20), (0.6, 20), (0.6, 0)], 1, Family.PROFILE, face=True)

    def turning(i):
        profiles.append(j.profiles[i])
        ops.append(j.operations[i])

    turning(0)
    section("Pilot", [(-42, 0), (-39, 5), (0.6, 5), (0.6, 0)], 4, Family.DRILL, peck=5)
    turning(1)
    turning(2)

    def groove(name, z, a, b, kind=Family.GROOVE, inside=False):
        section(
            name,
            [(z - 1.5, a), (z + 1.5, a), (z + 1.5, b), (z - 1.5, b)],
            5 if inside else 3,
            kind,
            inside,
        )

    for name, y, sign in [("OD lip", 15, 1), ("ID lip", 10, -1)]:
        section(name, [(0, y), (-1, y + sign), (0, y + sign)], 1, Family.PROFILE, sign < 0)
        p = profiles[-1]
        a, b, c = p.vertices
        profiles[-1] = replace(
            p, vertices=(a, replace(b, center=Point(-1, y), clockwise=sign < 0), c)
        )
    groove("ID groove", -8, 0, 10.25, inside=True)
    groove("OD groove", -25, 15.5, 20)
    groove("Relief", -15, 14.8, 20, Family.RELIEF)
    groove("Kerf", -33.5, 5.2, 20, Family.PART)
    return Job(
        replace(j.stock, pilot_diameter=0),
        tools,
        tuple(profiles),
        tuple(ops),
        name="Stepped bushing",
    )


def twin_start():
    from .domain import Family, FormType, Thread

    t = Tool(6, "60 degree", Kind.TURN, 6, 0.1, 6.35, 60, 60, 4, 4)
    spec = Thread(FormType.INCH, 20, 19.1, 1.5875, 0.9, 0, -25.4, 6.35, 3.175, starts=2)
    p = Profile(
        "Thread window",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i == 1 else Role.BOUNDARY, id=f"tw{i}")
            for i, (z, r) in enumerate([(0, 10), (-29, 10), (-29, 9), (0, 9)])
        ),
        id="window",
    )
    o = Operation(
        "Two start",
        p.id,
        None,
        Cutting(6, 3.175, 200),
        family=Family.THREAD,
        thread=spec,
        spring=1,
        id="thread",
    )
    return Job(Stock(20, -40, 0), (t,), (p,), (o,), Units.IN, name="Twin start review")


def face_groove():
    from .domain import Family

    t = Tool(7, "Face blade", Kind.FACE_BLADE, 7, 0.2, width=2, length=12, lateral=True)
    p = Profile(
        "Annular recess",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i else Role.BOUNDARY, id=f"fg{i}")
            for i, (z, r) in enumerate([(0, 6), (-4, 6), (-4, 11), (0, 11)])
        ),
        id="groove",
    )
    o = Operation(
        "Face groove",
        p.id,
        Cutting(7, 0.08, 450),
        Cutting(7, 0.04, 600),
        face=True,
        family=Family.GROOVE,
        peck=2,
        id="ring",
    )
    return Job(Stock(30, -20, 0), (t,), (p,), (o,), name="Face groove")


def recesses(internal=False):
    points = [(-3, 10), (-3, 7), (-9, 7), (-9, 9), (-14, 9), (-14, 7), (-22, 7), (-22, 10)]
    vs = tuple(
        Vertex(
            Point(z, 15 - r if internal else r), Role.CONTOUR if i else Role.BOUNDARY, id=f"V{i}"
        )
        for i, (z, r) in enumerate(points)
    )
    name = "ID recesses" if internal else "OD recesses"
    p = Profile(name, vs, id="windows")
    t = (
        Tool(3, "Boring button", Kind.ID_BUTTON, 8, 0.4, length=30, bar_diameter=3, projection=3.5)
        if internal
        else Tool(3, "Button", Kind.BUTTON, 6, 0.4)
    )
    s = Stock(24, -28, 0, 10) if internal else Stock(20, -28, 0)
    return Job(
        s,
        (t,),
        (p,),
        (
            Operation(
                name,
                p.id,
                Cutting(3, 0.2, 400),
                Cutting(3, 0.1, 500),
                doc=0.6,
                internal=internal,
                id="recess",
            ),
        ),
        name=name,
    )


def divided_recesses(internal=False):
    """Select both outer pockets while reserving the entire central land."""
    job = recesses(internal)
    p = job.profiles[0]
    rim = 5 if internal else 10
    p = replace(
        p,
        vertices=(
            *p.vertices,
            Vertex(Point(-14, rim), Role.BOUNDARY, id="A"),
            Vertex(Point(-9, rim), Role.BOUNDARY, id="B"),
        ),
        divisions=(Division("A", "V4", "left"), Division("B", "V3", "right")),
    )
    owner = resolve(p).contour_owners()
    op = replace(job.operations[0], zones=(owner["V1"], owner["V7"]))
    return replace(job, name="Divided " + job.name, profiles=(p,), operations=(op,))


def taper_trial(internal=False, *, blend=False):
    """The full 0.137 inch reference ramp, closed directly at the stock rim."""
    sign = -1 if internal else 1
    rim = 10 + sign * 0.137 * 25.4
    points = [(0, 10), (-6.35, 10), (-0.798 * 25.4, rim), (0, rim)]
    p = Profile(
        "Ramp",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i in (1, 2) else Role.BOUNDARY, id=f"V{i}")
            for i, (z, r) in enumerate(points)
        ),
        id="ramp",
    )
    if blend:
        a, b, c, d = p.vertices
        v = replace(
            c,
            point=Point(b.point.z - abs(rim - b.point.r), rim),
            center=Point(b.point.z, rim),
            clockwise=not internal,
        )
        p = replace(p, vertices=(a, b, v, d))
    tool = (
        Tool(
            1, "Bore", Kind.BORE, 3, 0.8, 6.35, 55, 4, 2, 2, length=40, bar_diameter=6, projection=1
        )
        if internal
        else journal().tools[0]
    )
    s = Stock(24, -32, 0, rim * 2) if internal else Stock(rim * 2, -32, 0)
    op = Operation(
        "Ramp", p.id, Cutting(1, 0.12, 600), None, internal=internal, leave_dia=0, id="turn"
    )
    return Job(s, (tool,), (p,), (op,), Units.IN, name="Reference ramp")


def bore_thread():
    """Left-hand metric ID geometry. Illustrative dimensions, no fit class."""
    from .domain import Family, FormType, Thread

    t = Tool(
        7,
        "ID 60 degree",
        Kind.BORE,
        8,
        0.1,
        3.175,
        60,
        60,
        2.5,
        2.5,
        length=40,
        bar_diameter=4,
        projection=1,
    )
    spec = Thread(FormType.METRIC, 20, 20.9, 1.5, 0.9, 0, -24, 7, 3, left=True)
    p = _thread_window("ID", 10, 11)
    op = Operation(
        "ID thread",
        p.id,
        None,
        Cutting(7, 1.5, 180),
        internal=True,
        family=Family.THREAD,
        thread=spec,
        id="bore-thread",
    )
    return Job(Stock(26, -40, 0, 20), (t,), (p,), (op,), name="Metric ID review")


def _thread_window(name, r1, r2):
    return Profile(
        name,
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i == 1 else Role.BOUNDARY, id=f"{name}{i}")
            for i, (z, r) in enumerate([(0, r1), (-33, r1), (-33, r2), (0, r2)])
        ),
        id=name,
    )


def tapered_thread():
    """Prepare a true 1:16 diameter taper before threading. No standards claim."""
    from math import hypot

    from .domain import Family, FormType, Motion

    j = twin_start()
    prep = _thread_window("Taper", 11, 9.9)
    p = _thread_window("Thread", 11, 9)
    button = Tool(1, "Taper button", Kind.BUTTON, 6, 0.8)
    # Q6 theoretical point sits one nose radius below the anchor.
    correction = button.nose * (hypot(1, 1 / 32) - 1)
    moves = tuple(Motion(Point(z, 10 - z / 32 + correction)) for z in (2, -32))
    rough = Operation(
        "Prepare taper",
        prep.id,
        None,
        Cutting(1, 0.1, 300),
        family=Family.QUICK,
        moves=(*moves, Motion(Point(-32, 13))),
        id="prepare",
    )
    op = j.operations[0]
    spec = replace(op.thread, form=FormType.NPT, starts=1, taper=1 / 16, pitch=25.4 / 14)
    thread = replace(
        op, name="Tapered OD", profile=p.id, thread=spec, finish=replace(op.finish, feed=spec.pitch)
    )
    return Job(
        Stock(22, -40, 0),
        (button, *j.tools),
        (prep, p),
        (rough, thread),
        Units.IN,
        name="Tapered OD review",
    )


def split_relief(inside=False):
    """Separate rough and finish blades with two finish cuts and a spring pass."""
    from .domain import Family, GrooveFinish

    j = face_groove()
    t = replace(
        j.tools[0],
        name="Rough blade",
        kind=Kind.ID_BLADE if inside else Kind.BLADE,
        q=8 if inside else 6,
        length=6,
        projection=6.45,
        bar_diameter=2,
        lateral=False,
    )
    f = replace(t, name="Finish blade", number=8, width=1.6, lateral=True)
    p = j.profiles[0]
    corners = [(-5, 6), (-10, 6), (-10, 10), (-5, 10)]
    p = replace(
        p,
        name="Relief window",
        vertices=tuple(
            replace(v, point=Point(*xy)) for v, xy in zip(p.vertices, corners, strict=True)
        ),
    )
    o = j.operations[0]
    o = replace(
        o,
        name="Split relief",
        face=False,
        family=Family.RELIEF,
        internal=inside,
        finish=replace(o.finish, tool=8),
        groove_finish=GrooveFinish.SPLIT,
        finish_passes=2,
        spring=1,
    )
    return replace(
        j,
        name="ID split relief" if inside else "OD split relief",
        stock=replace(j.stock, diameter=26 if inside else 20, pilot_diameter=12 if inside else 0),
        profiles=(p,),
        tools=(t, f),
        operations=(o,),
    )


def profile_groove(side="OD"):
    """Matched 8 mm openings, 1 mm chamfers and R1 floor blends."""
    from .domain import Family, GrooveFinish

    if side not in ("OD", "ID", "face"):
        raise ValueError("Choose OD, ID or face")
    job = face_groove() if side == "face" else split_relief(side == "ID")

    def point(z, r):
        if side == "face":
            return Point(r - 10, 18 + z)
        return Point(z, 16 - r if side == "ID" else r)

    data = [
        (-12, 10, None),
        (-11, 9, None),
        (-11, 7, None),
        (-10, 6, (-10, 7)),
        (-6, 6, None),
        (-5, 7, (-6, 7)),
        (-5, 9, None),
        (-4, 10, None),
    ]
    vertices = tuple(
        Vertex(
            point(z, r),
            Role.CONTOUR if i else Role.BOUNDARY,
            center=point(*c) if c else None,
            clockwise=c is not None and side != "OD",
            id=f"G{i + 1}",
        )
        for i, (z, r, c) in enumerate(data)
    )
    p = Profile("Blended floor", vertices, id="blended")
    t = replace(job.tools[0], name=f"{side} profile blade", lateral=True)
    op = Operation(
        "Profile groove",
        p.id,
        Cutting(7, 0.08, 450),
        Cutting(7, 0.04, 600),
        family=Family.GROOVE,
        face=side == "face",
        internal=side == "ID",
        groove_finish=GrooveFinish.CONTINUOUS,
        peck=1.5,
        id="slot",
    )
    return Job(
        Stock(34, -20, 0) if side == "face" else job.stock,
        (t,),
        (p,),
        (op,),
        name=f"{side} profile groove",
    )


def undercut_groove(side="OD"):
    """Narrow opening with 2 mm hidden on either side. Expect residual stock."""
    j = profile_groove(side)

    def vertex(i, z, r):
        if side == "face":
            z, r = r - 10, 18 + z
        elif side == "ID":
            r = 16 - r
        return Vertex(Point(z, r), Role.CONTOUR if i else Role.BOUNDARY, id=f"U{i}")

    vertices = tuple(
        vertex(i, z, r) for i, (z, r) in enumerate(((-10, 10), (-12, 6), (-4, 6), (-6, 10)))
    )
    profile = replace(j.profiles[0], name="Restricted opening", vertices=vertices)
    return replace(j, name=f"{side} undercut review", profiles=(profile,))


def paired_grooves(side="OD"):
    """Two selected windows. Preserve a 5 mm land between square and blended floors."""
    from .geometry import corner

    recipe = profile_groove(side)
    j = divided_recesses(side == "ID")
    p = j.profiles[0]
    if side == "face":
        p = replace(
            p,
            vertices=tuple(
                replace(v, point=Point(v.point.r - 10, 27 + v.point.z)) for v in p.vertices
            ),
        )
        j = replace(j, stock=Stock(54, -10, 0))
    for vertex in ("V5", "V6"):
        p = corner(p, vertex, 1, rounded=True)
    owners = resolve(p).contour_owners()
    op = replace(
        recipe.operations[0],
        profile=p.id,
        zones=(owners["V1"], owners["V7"]),
        peck=0,
        name="Paired grooves",
    )
    return replace(
        j,
        name=f"{side} paired grooves",
        profiles=(replace(p, name="Two openings"),),
        tools=recipe.tools,
        operations=(op,),
    )


def interrupted_groove(side="OD"):
    """One open region that splits below a 5 mm central shelf."""
    from .domain import Grooving

    j = paired_grooves(side)
    op = replace(
        j.operations[0],
        zones=None,
        grooving=Grooving.TRAVERSE,
        peck=0.5,
        name="Interrupted traverse",
    )
    return replace(j, name=f"{side} interrupted groove", operations=(op,))


def center_work():
    from math import radians, tan

    from .domain import Family

    def profile(name, points):
        return Profile(
            name,
            tuple(
                Vertex(Point(z, r), Role.CONTOUR if r else Role.BOUNDARY, id=f"{name}{i}")
                for i, (z, r) in enumerate(points)
            ),
            id=name,
        )

    tools = (
        Tool(1, "90 degree spot", Kind.DRILL, 0, width=6, length=15, tip_angle=90),
        Tool(2, "Pilot", Kind.DRILL, 0, width=9.5, length=30, tip_angle=118),
        Tool(3, "Flat reamer", Kind.DRILL, 0, width=10, length=25, tip_angle=180),
    )
    pilot_radius = tools[1].width / 2
    shoulder = -24 + pilot_radius / tan(radians(tools[1].tip_angle / 2))
    profiles = (
        profile("Spot", [(-1.5, 0), (0, 1.5), (0, 0)]),
        profile("Drill", [(-24, 0), (shoulder, pilot_radius), (0, pilot_radius), (0, 0)]),
        profile("Ream", [(-18, 0), (-18, 5), (0, 5), (0, 0)]),
    )
    operations = (
        Operation("Spot", "Spot", Cutting(1, 0.06, 500), None, family=Family.SPOT, id="spot1"),
        Operation(
            "Drill pilot",
            "Drill",
            Cutting(2, 0.08, 500),
            None,
            peck=5,
            family=Family.DRILL,
            id="pilot2",
        ),
        Operation("Ream", "Ream", None, Cutting(3, 0.1, 250), family=Family.REAM, id="ream3"),
    )
    return Job(Stock(24, -35, 0), tools, profiles, operations, name="Spot, drill and ream")


def tapped_hole():
    from .domain import Family

    j = center_work()
    tool = Tool(
        4,
        "Ø11 × 1.5 tap",
        Kind.TAP,
        0,
        width=11,
        length=24,
        tap_pitch=1.5,
        tap_pilot=9.5,
        tap_lead=3,
    )
    profile = Profile(
        "Tap window",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i == 1 else Role.BOUNDARY, id=f"tap{i}")
            for i, (z, r) in enumerate(((0, 5.5), (-18, 5.5), (-18, 4.75), (0, 4.75)))
        ),
        id="tap-zone",
    )
    op = Operation(
        "Tap after pilot",
        profile.id,
        None,
        Cutting(4, 1.5, 200),
        family=Family.TAP,
        internal=True,
        tap_reserve=2,
        id="tap",
    )
    return replace(
        j,
        tools=(*j.tools[:2], tool),
        profiles=(*j.profiles[:2], profile),
        operations=(*j.operations[:2], op),
        name="Blind tapped hole",
    )


def manual_changes():
    from .domain import Change

    j = stepped()
    return replace(
        j,
        name="Manual changes",
        change_position=Point(20, 35),
        park=Point(24, 36),
        changes=(Change(j.operations[2].id, 1, 1, 4, Point(22, 38)),),
    )


def template_choices():
    """One registry for the operator chooser and the installed offline audit."""
    return {
        "Journal": journal,
        "Face and bore": faced_bore,
        "Blended bore entrance": blended_bore,
        "Face to taper": face_taper,
        "Reverse taper": lambda: face_taper(True),
        "Stepped bushing": stepped,
        "Manual changes": manual_changes,
        "Spot, drill and ream": center_work,
        "Blind tapped hole": tapped_hole,
        "Face groove": face_groove,
        "OD interrupted groove": interrupted_groove,
        "ID interrupted groove": lambda: interrupted_groove("ID"),
        "Face interrupted groove": lambda: interrupted_groove("face"),
        "OD paired grooves": paired_grooves,
        "ID paired grooves": lambda: paired_grooves("ID"),
        "Face paired grooves": lambda: paired_grooves("face"),
        "Undercut review": undercut_groove,
        "OD profile groove": profile_groove,
        "ID profile groove": lambda: profile_groove("ID"),
        "Face profile groove": lambda: profile_groove("face"),
        "OD split relief": split_relief,
        "ID split relief": lambda: split_relief(True),
        "OD recesses": recesses,
        "ID recesses": lambda: recesses(True),
        "Divided OD recesses": divided_recesses,
        "Divided ID recesses": lambda: divided_recesses(True),
        "Twin start": twin_start,
        "Metric ID thread": bore_thread,
        "Tapered OD thread": tapered_thread,
        "Bushing section": bushing,
    }
