"""Headless inspection of authored jobs. No target output or executable commands."""

from argparse import ArgumentParser
from html import escape
from math import pi
from pathlib import Path

from . import kernel as k
from .domain import Job
from .examples import bushing, journal
from .geometry import resolve, stock_face
from .storage import loads, save


def svg_path(shape: k.Shape) -> str:
    parts = []
    for loop in k.loops(shape):
        parts.append(f"M{loop[0].a.real},{-loop[0].a.imag}")
        for e in loop:
            if e.center is None:
                parts.append("L")
            else:
                r = abs(e.a - e.center)
                parts.append(f"A{r},{r} 0 {int(abs(e.sweep) > pi)} {int(e.sweep < 0)} ")
            parts.append(f"{e.b.real},{-e.b.imag}")
        parts.append("Z")
    return " ".join(parts)


def render(job: Job) -> str:
    stock = job.stock
    span = stock.front - stock.rear
    height = stock.diameter / 2
    zoom = min(850 / span, 215 / height)
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{310 * len(job.profiles) + 50}" font-family="sans-serif" fill="#d8eef4"><rect width="100%" height="100%" fill="#101a23"/>'
    out = [
        head,
        f'<text x="24" y="29" font-size="18">{escape(job.name)} · geometry only · Z →  X Ø ↑</text>',
    ]
    for i, p in enumerate(job.profiles):
        g = resolve(p)
        out.append(
            f'<text x="24" y="{68 + i * 310}">{escape(p.name)} · {len(g.zones)} zones · {k.area(g.section):.7f} mm²</text>'
        )
        out.append(
            f'<g transform="translate({50 - stock.rear * zoom} {300 + i * 310}) scale({zoom})">'
        )
        for n, s in enumerate([stock_face(stock), *g.zones.values()]):
            color = "#395066" if n == 0 else ("#236c63", "#265791", "#91692e")[n % 3]
            out.append(
                f'<path fill="{color}" fill-rule="evenodd" stroke="#cddedc" vector-effect="non-scaling-stroke" d="{svg_path(s)}"/>'
            )
        out.append("</g>")
    return "".join(out) + "</svg>"


def main():
    parser = ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--example", choices=["journal", "bushing"])
    src.add_argument("--file", type=Path)
    parser.add_argument("--svg", type=Path)
    parser.add_argument("--save", type=Path)
    a = parser.parse_args()
    job = (
        loads(a.file.read_text(encoding="utf-8"))
        if a.file
        else {"journal": journal, "bushing": bushing}[a.example]()
    )
    for profile in job.profiles:
        g = resolve(profile)
        print(profile.name)
        for key, s in g.zones.items():
            print(f"{key} {k.area(s):.8f} mm²")
    if a.svg:
        with a.svg.open("x", encoding="utf-8") as out:
            out.write(render(job))
    if a.save:
        if a.save.exists():
            parser.error("Choose a new project path")
        save(a.save, job)


if __name__ == "__main__":
    main()
