"""Single OCCT adapter. Complex values encode Z + i * physical radius in mm."""

from __future__ import annotations

from cmath import phase, rect
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import isfinite, pi

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import (
    BRepAlgoAPI_Common,
    BRepAlgoAPI_Cut,
    BRepAlgoAPI_Fuse,
    BRepAlgoAPI_Splitter,
)
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakeVertex,
    BRepBuilderAPI_MakeWire,
    BRepBuilderAPI_Transform,
)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepGProp import BRepGProp
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffset
from OCP.BRepTools import BRepTools, BRepTools_WireExplorer
from OCP.collections import List_TopoDS_Shape
from OCP.GC import GC_MakeArcOfCircle
from OCP.GeomAbs import GeomAbs_Arc, GeomAbs_Circle, GeomAbs_Line
from OCP.gp import gp_Dir, gp_Pln, gp_Pnt, gp_Trsf, gp_Vec
from OCP.GProp import GProp_GProps
from OCP.TopAbs import (
    TopAbs_EDGE,
    TopAbs_FACE,
    TopAbs_FORWARD,
    TopAbs_IN,
    TopAbs_ON,
    TopAbs_VERTEX,
    TopAbs_WIRE,
)
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

Shape = TopoDS_Shape
# Construction consistency only. Never erode or grow authority by this value.
EPS = 1e-7


class GeometryError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Curve:
    a: complex
    b: complex
    center: complex | None = None
    sweep: float = 0.0

    def __post_init__(self):
        if not all(isfinite(abs(p)) for p in (self.a, self.b, self.sweep, self.center or 0)):
            raise GeometryError("Nonfinite geometry")
        if abs(self.a - self.b) <= EPS:
            raise GeometryError("Collapsed edge. Use two arcs for a full circle.")
        if self.center is None:
            if self.sweep:
                raise GeometryError("Line cannot have sweep")
        elif not 0 < abs(self.sweep) < 2 * pi or abs(self.point(1) - self.b) > EPS:
            raise GeometryError("Inconsistent arc endpoints")

    @classmethod
    def arc(cls, a: complex, b: complex, center: complex, clockwise: bool = False):
        if abs(a - center) < EPS:
            raise GeometryError("Invalid arc radius")
        angle = phase((b - center) / (a - center)) % (2 * pi)
        return cls(a, b, center, angle - 2 * pi if clockwise else angle)

    @classmethod
    def rotate(cls, a: complex, c: complex, sweep: float):
        return cls(a, c + (a - c) * rect(1, sweep), c, sweep)

    def point(self, f: float) -> complex:
        if self.center is None:
            return self.a + (self.b - self.a) * f
        return self.center + (self.a - self.center) * rect(1, self.sweep * f)

    def reversed(self):
        return Curve(self.b, self.a, self.center, -self.sweep)

    def quarter_turn(self):
        """Map Z + iR to −R + iZ for exact axial station queries."""
        return Curve(
            1j * self.a, 1j * self.b, None if self.center is None else 1j * self.center, self.sweep
        )

    def translate(self, v):
        return Curve(
            self.a + v, self.b + v, None if self.center is None else self.center + v, self.sweep
        )

    @property
    def length(self):
        return (
            abs(self.b - self.a)
            if self.center is None
            else abs(self.a - self.center) * abs(self.sweep)
        )

    def portion(self, start, end):
        if not 0 <= start < end <= 1:
            raise GeometryError("Invalid trim")
        return Curve(self.point(start), self.point(end), self.center, (end - start) * self.sweep)

    def tangent(self, f: float):
        d = (
            self.b - self.a
            if self.center is None
            else (self.point(f) - self.center) * 1j * self.sweep
        )
        return d / abs(d)


def _pt(z: complex):
    return gp_Pnt(z.real, z.imag, 0.0)


def _val(p):
    return complex(p.X(), p.Y())


def _edge(c: Curve):
    if c.center is None:
        return BRepBuilderAPI_MakeEdge(_pt(c.a), _pt(c.b)).Edge()
    ar = GC_MakeArcOfCircle(_pt(c.a), _pt(c.point(0.5)), _pt(c.b))
    if not ar.IsDone():
        raise GeometryError("Arc construction failed")
    result = BRepBuilderAPI_MakeEdge(ar.Value()).Edge()
    if BRepAdaptor_Curve(result).GetType() != GeomAbs_Circle:
        raise GeometryError("Lost circular support")
    return result


def _walk(s, kind):
    ex = TopExp_Explorer(s, kind)
    while ex.More():
        yield ex.Current()
        ex.Next()


def faces(s) -> tuple[Shape, ...]:
    return tuple(TopoDS.Face(f) for f in _walk(s, TopAbs_FACE))


def _decode(edge) -> Curve:
    g = BRepAdaptor_Curve(TopoDS.Edge(edge))
    a, b = g.FirstParameter(), g.LastParameter()
    if edge.Orientation() != TopAbs_FORWARD:
        a, b = b, a
    p, q = _val(g.Value(a)), _val(g.Value(b))
    if g.GetType() == GeomAbs_Line:
        return Curve(p, q)
    if g.GetType() != GeomAbs_Circle:
        raise GeometryError("Unsupported non-circular kernel edge")
    circle = g.Circle()
    t = (b - a) * (1 if circle.Axis().Direction().Z() > 0 else -1)
    return Curve(p, q, _val(circle.Location()), t)


def loops(s) -> Iterator[tuple[Curve, ...]]:
    for w in _walk(s, TopAbs_WIRE):
        it = BRepTools_WireExplorer(TopoDS.Wire(w))
        edges = []
        visited = 0
        while it.More():
            visited += 1
            e = it.Current()
            g = BRepAdaptor_Curve(e)
            if (
                g.GetType() == GeomAbs_Circle
                and abs(g.LastParameter() - g.FirstParameter() - 2 * pi) < 1e-12
            ):
                a = _val(g.Value(g.FirstParameter()))
                c = _val(g.Circle().Location())
                sign = (1 if g.Circle().Axis().Direction().Z() > 0 else -1) * (
                    1 if e.Orientation() == TopAbs_FORWARD else -1
                )
                edges.extend([Curve.rotate(a, c, sign * pi), Curve.rotate(2 * c - a, c, sign * pi)])
            else:
                edges.append(_decode(e))
            it.Next()
        if not edges or visited != sum(1 for _ in _walk(w, TopAbs_EDGE)):
            raise GeometryError("Unresolved wire")
        yield tuple(edges)


def clip_line(s, probe: Curve):
    """Ordered portions of a straight probe in a section, including its boundary."""
    if probe.center is not None:
        raise GeometryError("Expected a straight section probe")
    clipped = common(_edge(probe), s)
    unit = (probe.b - probe.a) / probe.length
    spans = []
    for edge in _walk(clipped, TopAbs_EDGE):
        line = _decode(edge)
        if line.center is not None:
            raise GeometryError("Nonlinear section of a line")
        coords = [(p - probe.a) * unit.conjugate() for p in (line.a, line.b)]
        a, b = sorted(z.real for z in coords)
        if a < -EPS or b > probe.length + EPS or max(abs(z.imag) for z in coords) > EPS:
            raise GeometryError("Section escaped probe")
        spans.append((max(0.0, a), min(probe.length, b)))
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return tuple(Curve(probe.a + a * unit, probe.a + b * unit) for a, b in merged)


def face_loops(face):
    """Keep each hole with its parent instead of flattening all material boundaries."""
    outer = BRepTools.OuterWire_s(face)
    if outer.IsNull():
        raise GeometryError("Missing exterior material boundary")
    holes = tuple(next(loops(w)) for w in _walk(face, TopAbs_WIRE) if not w.IsSame(outer))
    return next(loops(outer)), holes


def boundary(s):
    return tuple(c for w in loops(s) for c in w)


def tolerance(shape):
    """Largest tolerance stored by OCCT, separate from actual path error."""
    return max(
        (
            BRep_Tool.Tolerance_s(cast(ent))
            for kind, cast in (
                (TopAbs_FACE, TopoDS.Face),
                (TopAbs_EDGE, TopoDS.Edge),
                (TopAbs_VERTEX, TopoDS.Vertex),
            )
            for ent in _walk(shape, kind)
        ),
        default=0.0,
    )


def valid(s: Shape) -> Shape:
    if s.IsNull() or not BRepCheck_Analyzer(s).IsValid():
        raise GeometryError("Invalid OCCT result")
    if tolerance(s) > 0.0001:
        raise GeometryError("OCCT entity tolerance exceeded 0.0001 mm")
    for e in _walk(s, TopAbs_EDGE):
        if BRepAdaptor_Curve(TopoDS.Edge(e)).GetType() not in (GeomAbs_Line, GeomAbs_Circle):
            raise GeometryError("Lost analytic curve")
    return s


def area(s):
    prop = GProp_GProps()
    BRepGProp.SurfaceProperties_s(s, prop)
    return abs(prop.Mass())


def face(cs: Iterable[Curve]) -> Shape:
    cs = tuple(cs)
    if len(cs) < 2 or any(abs(a.b - b.a) > EPS for a, b in zip(cs, cs[1:] + cs[:1])):
        raise GeometryError("Open or disconnected loop")
    wire = BRepBuilderAPI_MakeWire()
    for c in cs:
        wire.Add(_edge(c))
        if not wire.IsDone():
            raise GeometryError("Wire construction failed")
    maker = BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), wire.Wire(), True)
    if not maker.IsDone():
        raise GeometryError("Invalid planar region")
    out = valid(maker.Face())
    if not area(out) > 0:
        raise GeometryError("Zero area")
    return out


def polygon(*pts):
    return face(Curve(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))


def box(z0, r0, z1, r1):
    if not z0 < z1 or not r0 < r1:
        raise GeometryError("Inverted rectangle")
    return polygon(complex(z0, r0), complex(z1, r0), complex(z1, r1), complex(z0, r1))


def translated(s, offset):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(offset.real, offset.imag, 0))
    return BRepBuilderAPI_Transform(s, t, True).Shape()


def location(s, point):
    """Use global coordinates. Translated faces may have a different local UV origin."""
    states = [BRepClass_FaceClassifier(f, _pt(point), EPS).State() for f in faces(s)]
    return "inside" if TopAbs_IN in states else "contact" if TopAbs_ON in states else "free"


def edge_distance(s, point):
    v = BRepBuilderAPI_MakeVertex(_pt(point)).Vertex()
    return min(BRepExtrema_DistShapeShape(v, e).Value() for e in _walk(s, TopAbs_EDGE))


def _collection(shapes):
    a = List_TopoDS_Shape()
    for s in shapes:
        a.Append(s)
    return a


def _boolean(cls, s, others):
    alg = cls()
    alg.SetNonDestructive(True)
    alg.SetArguments(_collection([s]))
    alg.SetTools(_collection(others))
    alg.Build()
    if not alg.IsDone():
        raise GeometryError("Boolean failed")
    alg.SimplifyResult(True, True)
    return valid(alg.Shape())


def common(a, b):
    return _boolean(BRepAlgoAPI_Common, a, [b])


def subtract(a, b):
    return _boolean(BRepAlgoAPI_Cut, a, [b])


def union(shapes):
    parts = [s for s in shapes if faces(s)]
    if not parts:
        raise GeometryError("No material to unite")
    return parts[0] if len(parts) == 1 else _boolean(BRepAlgoAPI_Fuse, parts[0], parts[1:])


def symmetric_area(a, b):
    return area(subtract(a, b)) + area(subtract(b, a))


def disk(center, radius):
    return face(
        Curve.rotate(rect(radius, i * pi / 2), 0j, pi / 2).translate(center) for i in range(4)
    )


def disk_arc_patch(c: Curve, r: float):
    """Profile of a disk carried on an arc of at most half a turn.

    Tight arcs also need both end disks to complete the swept region.
    """
    z = c.center
    v = (c.a - z) / abs(c.a - z)
    left = Curve.rotate(c.a + r * v, z, c.sweep)
    if abs(c.a - z) <= r + EPS:
        return (left, Curve(left.b, z), Curve(z, left.a)), True
    right = Curve.rotate(c.a - r * v, z, c.sweep).reversed()
    angle = pi if c.sweep > 0 else -pi
    return (left, Curve.rotate(left.b, c.b, angle), right, Curve.rotate(right.b, c.a, angle)), False


def disk_sweep(c: Curve, r: float):
    if c.center is None:
        side = 1j * r * c.tangent(0)
        return face(
            [
                c.translate(-side),
                Curve.rotate(c.b - side, c.b, pi),
                c.translate(side).reversed(),
                Curve.rotate(c.a + side, c.a, pi),
            ]
        )
    if abs(c.sweep) > pi + 1e-12:
        return union(disk_sweep(c.portion(a, b), r) for a, b in [(0, 0.5), (0.5, 1)])
    outline, caps = disk_arc_patch(c, r)
    patch = face(outline)
    if caps:
        return union([patch, disk(c.a, r), disk(c.b, r)])
    return patch


def dilate(region, distance):
    """The disk sum equals the original region plus its swept boundary."""
    if not isfinite(distance) or distance <= EPS or not faces(region):
        raise GeometryError("Dilation needs material and a positive resolved radius")
    cover = union([region, *(disk_sweep(c, distance) for c in boundary(region))])
    if faces(subtract(region, cover)) or area(cover) <= area(region):
        raise GeometryError("Offset lost original material or failed to expand")
    return cover


def offset(region, distance):
    """Uniform round offset. Preserve islands and holes under positive growth."""
    if not isfinite(distance):
        raise GeometryError("Nonfinite offset")
    if not distance:
        return region
    ff = faces(region)
    if not ff or abs(distance) <= EPS:
        raise GeometryError("Offset needs material and a resolved distance")
    if len(ff) != 1 or len(list(loops(region))) != 1:
        if distance < 0:
            raise GeometryError("Inward offset requires a single simple loop")
        return dilate(region, distance)
    solver = BRepOffsetAPI_MakeOffset(ff[0], GeomAbs_Arc)
    solver.Perform(distance)
    if not solver.IsDone():
        raise GeometryError("Offset construction failed")
    ws = list(_walk(solver.Shape(), TopAbs_WIRE))
    if len(ws) > 1 and distance > 0:
        return dilate(region, distance)
    if len(ws) != 1:
        raise GeometryError("Offset vanished or inward topology changed")
    result = valid(BRepBuilderAPI_MakeFace(TopoDS.Wire(ws[0]), True).Face())
    if (area(result) - area(region)) * distance <= 0:
        raise GeometryError("Offset changed direction")
    return result


def split_region(region, dividers: dict[str, Curve]):
    if not dividers:
        return [(region, ())]
    lines = {k: _edge(c) for k, c in dividers.items()}
    splitter = BRepAlgoAPI_Splitter()
    splitter.SetNonDestructive(True)
    splitter.SetArguments(_collection([region]))
    splitter.SetTools(_collection(lines.values()))
    splitter.Build()
    if not splitter.IsDone():
        raise GeometryError("Division failed")
    sections = faces(valid(splitter.Shape()))
    if len(sections) != len(lines) + 1:
        raise GeometryError("Each division must split one interior")
    history = {k: [e, *splitter.Modified(e)] for k, e in lines.items()}
    result = []
    for part in sections:
        sides = []
        for edge in _walk(part, TopAbs_EDGE):
            for key, aliases in history.items():
                if any(edge.IsSame(h) for h in aliases):
                    sides.append((key, edge.Orientation() == TopAbs_FORWARD))
        result.append((part, tuple(sorted(sides))))
    return result


def clearance(region, curve):
    d = BRepExtrema_DistShapeShape(region, _edge(curve))
    if not d.IsDone():
        raise GeometryError("Distance query failed")
    return d.Value()


def mirrored(s):
    from OCP.gp import gp_Ax1, gp_Dir

    t = gp_Trsf()
    t.SetMirror(gp_Ax1(_pt(0), gp_Dir(1, 0, 0)))
    return valid(BRepBuilderAPI_Transform(s, t, True).Shape())
