"""Inputs for the chapter 1 comparative pilot. Last operation is measured."""

from dataclasses import replace

from turning.domain import Family, Kind, Point, Profile, Role, Strategy, Tool, Vertex
from turning.examples import bushing, journal, taper_trial
from turning.geometry import resolve


def cases():
    j = taper_trial()
    yield "ramp", j
    # A real blade cuts a gap across the land before the measured pass.
    rim = j.stock.diameter / 2
    blade = Tool(3, "Groove", Kind.BLADE, 6, 0.2, width=3, length=12)
    p = Profile(
        "Gap",
        tuple(
            Vertex(Point(z, r), Role.CONTOUR if i == 1 else Role.BOUNDARY, id=f"G{i}")
            for i, (z, r) in enumerate([(-5, 10.2), (-2, 10.2), (-2, rim), (-5, rim)])
        ),
        id="gap",
    )
    op = j.operations[0]
    prep = replace(
        op,
        id="prep",
        name="Gap",
        profile=p.id,
        family=Family.GROOVE,
        rough=None,
        finish=replace(op.rough, tool=3),
    )
    yield (
        "interrupted",
        replace(j, tools=(*j.tools, blade), profiles=(p, *j.profiles), operations=(prep, op)),
    )
    b = bushing()
    bore = replace(b.operations[2], finish=None, doc=0.6)
    yield "floor", replace(b, stock=replace(b.stock, pilot_diameter=12), operations=(bore,))
    # R1.5 internal blend at the rear of an OD undercut, closed on the stock.
    points = [(-3, rim), (-3, 10), (-11.5, 10), (-13, 11.5), (-13, rim)]
    v = tuple(
        Vertex(
            Point(z, r),
            Role.CONTOUR if i else Role.BOUNDARY,
            center=Point(-11.5, 11.5) if i == 3 else None,
            clockwise=i == 3,
            id=f"U{i}",
        )
        for i, (z, r) in enumerate(points)
    )
    yield (
        "undercut",
        replace(
            j, profiles=(Profile("Undercut", v, id=op.profile),), operations=(replace(op, doc=0.6),)
        ),
    )
    yield (
        "counterbore-first",
        replace(
            b,
            stock=replace(b.stock, pilot_diameter=10),
            operations=(
                replace(b.operations[2], doc=0.6),
                replace(b.operations[1], finish=None, doc=0.6),
            ),
        ),
    )
    j = journal()
    owner = resolve(j.profiles[0]).contour_owners()
    cap = replace(j.operations[0], id="cap", zones=(owner["C"],))
    land = replace(j.operations[0], zones=(owner["J"], owner["D"]), face=False, finish=None)
    yield "cross-zone", replace(j, operations=(cap, land))


def variant(j, mode, method):
    op = j.operations[-1]
    t = next(x for x in j.tools if x.number == op.rough.tool)
    tool = {"base": t, "short": replace(t, secondary=0.1), "flip": replace(t, q={2: 3, 3: 2}[t.q])}[
        mode
    ]
    op = replace(
        op, cleanup=method in ("C", "D"), strategy=Strategy.CONTOUR if method == "D" else Strategy.Z
    )
    return replace(
        j,
        tools=tuple(tool if x == t else x for x in j.tools),
        operations=(*j.operations[:-1], op),
        clearance=replace(j.clearance, trial_exit=method == "B"),
    )
