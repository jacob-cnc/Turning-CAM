"""Fixed clipped-mouth jobs shared by stock and interpreter checks."""

from dataclasses import replace

from turning.domain import Kind, Point, Profile, Role, Strategy, Vertex
from turning.examples import bushing
from turning.geometry import corner


def button_opening(inside, rounded, delta, strategy=Strategy.Z):
    j = bushing()
    side = -1 if inside else 1
    r = 9 if inside else 16
    rim = 6 if inside else 20
    job = replace(j, stock=replace(j.stock, front=0, pilot_diameter=12 if inside else 0))
    points = [(2, rim), (2, r - side * 2), (delta, r - side * 2), (delta, r), (-10, r), (-10, rim)]
    p = Profile(
        "Opening",
        tuple(
            Vertex(Point(z, y), Role.CONTOUR if i in (2, 3, 4, 5) else Role.BOUNDARY, id=str(i))
            for i, (z, y) in enumerate(points)
        ),
        id="open",
    )
    p = corner(p, "3", 1.0, rounded=rounded)
    op = replace(
        j.operations[0],
        profile=p.id,
        internal=inside,
        doc=None,
        count=6,
        allow_corrections=True,
        strategy=strategy,
    )
    return replace(
        job,
        tools=(
            replace(
                j.tools[0],
                kind=Kind.ID_BUTTON if inside else Kind.BUTTON,
                bar_diameter=6,
                length=40,
                projection=1,
            ),
        ),
        profiles=(p,),
        operations=(op,),
    )
