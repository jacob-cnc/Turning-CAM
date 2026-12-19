"""Operator input fixtures only. No motions or stock results."""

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
        Stock(40, -46, 0.6), tools, tuple(profiles), tuple(ops), name="Bushing • profile subset"
    )
