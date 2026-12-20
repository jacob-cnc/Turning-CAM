"""Supplied-motion regressions. No planner or links. The drill is a supplied section."""

from dataclasses import replace
from functools import lru_cache
from math import pi

import pytest

from turning import kernel as k
from turning.domain import Kind
from turning.examples import bushing
from turning.stock import Command, Rejected, StockState
from turning.tooling import mount

C = k.Curve
box = k.box
disk = mount(bushing().tools[0])
blade = mount(bushing().tools[2])
inside = mount(
    replace(bushing().tools[2], kind=Kind.ID_BLADE, q=8, length=6, projection=6.45, bar_diameter=2)
)
outer = k.polygon(-35 + 18j, -18 + 18j, -18 + 16j, 0.6 + 16j, 0.6 + 20j, -35 + 20j)
face = box(0, 0, 0.6, 20)


def rough(zone):
    original = box(-46, 0, 0.6, 20)
    return k.subtract(zone, k.offset(k.faces(k.subtract(original, zone))[0], 0.127))


def moves():
    ops = {}

    def register(code, area, paths, t=disk):
        ops[code] = tuple(Command(p, t, area, code) for p in paths)

    def axial(z, *levels):
        return [C(2 + r * 1j, z + r * 1j) for r in levels]

    def radial(z, a, b):
        return C(z + a * 1j, z + b * 1j)

    register("F", rough(face), [radial(0.527, 22, 0)])
    register("A", face, [radial(0.4, 22, 0)])
    register(
        "R",
        rough(outer),
        axial(-34.47, 19.8, 19.2, 18.527) + axial(-17.473, 17.95, 17.4, 16.9, 16.527),
    )
    register("T", outer, axial(-34.6, 18.4) + [radial(-17.6, 18.4, 16.4)] + axial(-17.6, 16.4))
    bore = box(-37, 0, 0.6, 6)
    cb = box(-12, 0, 0.6, 9)
    register("I", rough(bore), axial(-36.473, 5.1, 5.473))
    register("J", bore, axial(-36.6, 5.6))
    ops["s"] = ops["J"]
    register("K", rough(cb), axial(-11.473, 5.15, 5.6, 6.16, 6.75, 7.35, 7.95, 8.473))
    register("L", cb, axial(-11.6, 8.6) + [radial(-11.6, 8.6, 5.5)])
    for code, z, r in [("G", -8, 10.05), ("i", -33.5, 8.8)]:
        register(code, box(z - 1.5, 0, z + 1.5, r + 0.2), [radial(z, 4, r)], inside)
    for code, z, r, limit in [
        ("H", -25, 15.7, 15.5),
        ("E", -15, 15, 14.8),
        ("Z", -8, 10, 9.8),
        ("X", -33.5, 5.4, 0),
        ("o", -33.5, 9.2, 9),
        ("x", -33.5, 8.6, 0),
        ("t", -33.5, 8.6, 9),
        ("W", -25, 15.7, 15.5),
    ]:
        register(
            code,
            box(z - 1.5, limit, z + 1.5, 20),
            [radial(z + (0.2 if code == "W" else 0), 22, r)],
            blade,
        )
    arcs = []
    for code, y, sign in [("U", 15, 1), ("V", 10, -1)]:
        origin = -1 + y * 1j
        a = C.rotate(origin + sign * 1.4j, origin, -sign * pi / 2)
        arcs.append(C.rotate(origin + sign * 1j, origin, -sign * pi / 2))
        ops[code] = [C(a.a - 1, a.a), a, C(a.b, 0.4 + 12.5j)]
    a, b = arcs
    rim = k.face(
        [
            a,
            C(a.b, b.b),
            b.reversed(),
            C(b.a, -1),
            C(-1, 0.6),
            C(0.6, 0.6 + 20j),
            C(0.6 + 20j, -1 + 20j),
            C(-1 + 20j, a.a),
        ]
    )
    for code, zone in [("U", box(-2, 12.5, 1, 20)), ("V", box(-2, 0, 1, 12.5))]:
        register(code, k.common(rim, zone), ops[code])
    register("M", rim, [c.path for c in ops["U"] + ops["V"]])
    register("Q", ops["U"][0].allowed, [radial(0.4, 22, 12.5)])
    register("B", rim, [radial(0.4, 22, 4)])
    ops["N"] = ()
    return ops


@lru_cache(None)
def stage(seq, r=20):
    if not seq:
        return StockState(box(-46, 0, 0.6, r))
    s = stage(seq[:-1], r)
    code = seq[-1]
    if code in "PDY":
        shape = (
            k.polygon(-3, 3j, 0.6 + 3.6j, 0.6)
            if code == "P"
            else k.polygon(
                -42, -39 + (4j if code == "Y" else 5j), 0.6 + (4j if code == "Y" else 5j), 0.6
            )
        )
        return StockState(k.subtract(s.shape, shape), s.history)
    if code in "IJK":
        guard = k.common(s.shape, box(-11 if code == "K" else -36.5, 0, 1, 4.6))
        if k.faces(guard):
            raise Rejected("Bar", guard)
    return s.apply(commands()[code])


commands = lru_cache(None)(moves)
base = "FRPDIJKLGHTAUVEN"


def product(s):
    return k.common(s, box(-32, 0, 1, 21))


@pytest.mark.parametrize(
    "seq",
    [
        base + "X",
        "FRPDKLIJGHTAUVENX",
        "FRPDGIJKLHTAUVENX",
        "FHRPDIJKLGTAUVENX",
        "FARPDIJKLGHTUVENX",
        "FPDIJKLGRHTAUVENX",
        "FRPDIJKLGHTBMENX",
        base + "sX",
        base + "ix",
    ],
)
def test_equivalent(seq):
    s = stage(seq).shape
    assert k.area(s) == pytest.approx(487.42919057, abs=1e-7)
    assert k.area(product(s)) == pytest.approx(296.840973355, abs=1e-7)
    assert k.symmetric_area(s, stage(base + "X").shape) < 1e-7


@pytest.mark.parametrize(
    "seq,r,delta",
    [
        (base + "it", 20, 0.01716815),
        (base[:11] + "Q", 20, 0.02566314),
        ("FRPYI", 20, 21.9762),
        ("FRI", 20, 168.4842),
        (base + "W", 20, 0.49141593),
        ("F", 20.25, 0.11825),
    ],
)
def test_stop(seq, r, delta):
    with pytest.raises(Rejected) as e:
        stage(seq, r)
    assert k.area(e.value.witness) == pytest.approx(delta, abs=1e-7)


@pytest.mark.parametrize(
    "seq,r,total,part",
    [
        (base + "io", 20, 0.03433629, 0),
        (base + "X", 17.8, 26.4, 2.2),
        (base + "ZX", 20, 17.26716815, 17.26716815),
        ("FRPDIJKLZGHTAUVENX", 20, 17.26716815, 17.26716815),
    ],
)
def test_inspect(seq, r, total, part):
    a = stage(seq, r).shape
    b = stage(base + "X").shape
    assert k.symmetric_area(a, b) == pytest.approx(total, abs=1e-7)
    assert k.symmetric_area(product(a), product(b)) == pytest.approx(part, abs=1e-7)


def check_drawing_sections(result):
    """Drawing radii at independent Z stations, including the discarded tail."""

    def radii(shape, z):
        spans = k.clip_line(shape, C(z - 1j, z + 21j))
        return tuple(value.imag for line in spans for value in (line.a, line.b))

    # At half the length of each R1 lip the section offset is sqrt(1 - .5²).
    lip = (1 - 0.5**2) ** 0.5
    stations = {
        -0.5: (10 - lip, 15 + lip),
        -3: (9, 16),
        -8: (10.25, 16),
        -13: (6, 16),
        -15: (6, 14.8),
        -20: (6, 18),
        -25: (6, 15.5),
        -31: (6, 18),
        -33.5: (),
        -36: (6, 20),
        -40: (10 / 3, 20),
        -43: (0, 20),
    }
    for z, expected in stations.items():
        assert radii(result.stock.shape, z) == pytest.approx(expected, abs=1e-7, rel=0), z

    # Verify chronology at a station later opened by the internal groove.
    checkpoints = {}
    for op, (start, stop) in zip(result.job.operations, result.stroke_ranges, strict=True):
        if start < stop:
            checkpoints[op.name] = result.stock.history[result.strokes[stop - 1].stop - 1].after
    for name, inner in (("Outside", 0), ("Pilot", 5), ("Through", 6), ("Counterbore", 9)):
        assert radii(checkpoints[name], -8) == pytest.approx((inner, 16), abs=1e-7, rel=0)
    assert radii(checkpoints["Relief"], -33.5) == pytest.approx((6, 18), abs=1e-7, rel=0)


def test_generated_bushing():
    from dataclasses import replace

    from turning.examples import stepped
    from turning.planner import generate
    from turning.post import draft

    job = stepped()
    result = generate(job)
    draft(result)
    check_drawing_sections(result)
    supplied = stage(base + "X").shape
    actual = result.stock.shape
    assert k.symmetric_area(product(actual), product(supplied)) < 1e-7
    assert sum(c.center is not None for c in k.boundary(product(actual))) == 10
    # Generated withdrawal squares the blind floor in discarded stock.
    diff = k.subtract(supplied, actual)
    assert k.area(diff) == pytest.approx(0.05388092076, abs=1e-7)
    assert not k.faces(k.subtract(diff, box(-37, 5, -36.8, 5.6)))
    assert not k.faces(k.subtract(actual, supplied))
    ops = list(job.operations)
    groove = next(o for o in ops if o.name == "ID groove")
    ops.remove(groove)
    ops.insert(3, groove)
    other = generate(replace(job, operations=tuple(ops)))
    assert k.symmetric_area(other.stock.shape, actual) < 1e-7


def test_saved_bushing_and_center_templates():
    from pathlib import Path

    from turning.examples import center_work, stepped
    from turning.planner import generate
    from turning.post import draft
    from turning.replay import replay
    from turning.storage import loads

    examples = Path(__file__).resolve().parents[1] / "examples"
    for name, job in [("bushing", bushing()), ("stepped", stepped()), ("center", center_work())]:
        assert job == loads((examples / (name + ".json")).read_text(encoding="utf8"))
    assert stepped().stock.pilot_diameter == 0
    assert bushing().stock.pilot_diameter == 10
    result = generate(bushing())
    assert replay(result, draft(result)).difference_mm2 == 0
