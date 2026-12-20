"""Single OCCT adapter. Complex values encode Z + i * physical radius in mm."""

from __future__ import annotations

from cmath import phase, rect
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import isfinite, pi

from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Builder, BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.BRepAlgoAPI import (
    BRepAlgoAPI_Common,
    BRepAlgoAPI_Cut,
    BRepAlgoAPI_Fuse,
    BRepAlgoAPI_Splitter,
)
from OCP.BRepBndLib import BRepBndLib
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
from OCP.TopoDS import TopoDS, TopoDS_Compound, TopoDS_Shape

from .cancellation import checkpoint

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


def curve_extrema(c):
    yield c.a
    yield c.b
    if c.center is None:
        return
    for unit in (1, -1, 1j, -1j):
        angle = (phase(unit / (c.a - c.center)) * (1 if c.sweep > 0 else -1)) % (2 * pi)
        if angle < abs(c.sweep):
            yield c.center + unit * abs(c.a - c.center)


def fraction(c, p):
    if abs(p - c.a) < EPS:
        return 0.0
    if abs(p - c.b) < EPS:
        return 1.0
    if c.center is None:
        f = (p - c.a) / (c.b - c.a)
        if abs(f.imag) * c.length > EPS:
            return None
        return f.real if 0 < f.real < 1 else None
    if abs(abs(p - c.center) - abs(c.a - c.center)) > EPS:
        return None
    angle = (phase((p - c.center) / (c.a - c.center)) * (1 if c.sweep > 0 else -1)) % (2 * pi)
    return angle / abs(c.sweep) if angle < abs(c.sweep) else None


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


def tangent_arc(a, b, direction):
    """Circle through a and b with the specified forward tangent at a."""
    chord = Curve(a, b)
    if abs(direction) <= EPS or not isfinite(abs(direction)):
        raise GeometryError("Missing tangent direction")
    unit = direction / abs(direction)
    if abs((unit.conjugate() * chord.tangent(0)).imag) < 1e-10:
        raise GeometryError("Chord and tangent are collinear. No finite arc.")
    try:
        maker = GC_MakeArcOfCircle(_pt(a), gp_Vec(unit.real, unit.imag, 0), _pt(b))
        if not maker.IsDone():
            raise GeometryError("No tangent circle")
        circle = maker.Value().BasisCurve().Circ()
        arc = Curve.arc(a, b, _val(circle.Location()), circle.Axis().Direction().Z() < 0)
    except RuntimeError as exc:
        raise GeometryError("Cannot construct the tangent circle") from exc
    if abs(arc.tangent(0) - unit) > EPS:
        raise GeometryError("Circle does not follow the selected tangent")
    return arc


def curved_fillet(first, second, radius):
    """Find a local minor fillet. Reject tangencies on extensions or reversed supports."""
    from OCP.GccAna import GccAna_Circ2d2TanRad
    from OCP.GccEnt import GccEnt
    from OCP.gp import gp_Ax2d, gp_Circ2d, gp_Dir2d, gp_Lin2d, gp_Pnt2d

    def support(c):
        if c.center is None:
            t = c.tangent(0)
            shape = gp_Lin2d(gp_Pnt2d(c.a.real, c.a.imag), gp_Dir2d(t.real, t.imag))
        else:
            axis = gp_Ax2d(gp_Pnt2d(c.center.real, c.center.imag), gp_Dir2d(1, 0))
            shape = gp_Circ2d(axis, abs(c.a - c.center))
        return GccEnt.Unqualified_s(shape)

    turn = (first.tangent(1).conjugate() * second.tangent(0)).imag
    if not isfinite(radius) or radius <= EPS or abs(turn) < 1e-10:
        raise GeometryError("Need a positive radius and distinct corner")
    swap = first.center is None
    a, b = (second, first) if swap else (first, second)
    valid = []
    try:
        solver = GccAna_Circ2d2TanRad(support(a), support(b), radius, EPS / 10)
        if not solver.IsDone():
            raise GeometryError("Tangent circle construction failed")
        for idx in range(1, 1 + solver.NbSolutions()):
            if solver.IsTheSame1(idx) or solver.IsTheSame2(idx):
                continue
            p, q = gp_Pnt2d(), gp_Pnt2d()
            solver.Tangency1(idx, p)
            solver.Tangency2(idx, q)
            if swap:
                p, q = q, p
            x, y = complex(p.X(), p.Y()), complex(q.X(), q.Y())
            f, g = fraction(first, x), fraction(second, y)
            if f is None or g is None or not (0 < f < 1 and 0 < g < 1) or abs(x - y) <= EPS:
                continue
            c = solver.ThisSolution(idx).Location()
            center = complex(c.X(), c.Y())
            if max(abs(abs(v - center) - radius) for v in (x, y)) > EPS:
                continue
            arc = Curve.arc(x, y, center, turn < 0)
            if (
                abs(arc.sweep) <= pi
                and abs(first.tangent(f) - arc.tangent(0)) <= EPS
                and abs(second.tangent(g) - arc.tangent(1)) <= EPS
                and all(abs(other.center - center) > EPS for other in valid)
            ):
                valid.append(arc)
    except RuntimeError as exc:
        raise GeometryError("Cannot resolve corner tangencies") from exc
    if len(valid) != 1:
        raise GeometryError(
            "No unique tangent round fits both edges. Reduce radius or split the edges."
        )
    return valid[0]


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
    checkpoint()
    alg = cls()
    alg.SetNonDestructive(True)
    alg.SetArguments(_collection([s]))
    alg.SetTools(_collection(others))
    alg.Build()
    checkpoint()
    if not alg.IsDone():
        raise GeometryError("Boolean failed")
    alg.SimplifyResult(True, True)
    return valid(alg.Shape())


def outer_bounds(section):
    """Conservative OCCT bounds, including entity tolerances, without display meshes."""
    box = Bnd_Box()
    BRepBndLib.Add_s(section, box, False)
    low, high = box.CornerMin(), box.CornerMax()
    return low.X(), high.X(), low.Y(), high.Y()


def common(a, b):
    return _boolean(BRepAlgoAPI_Common, a, [b])


# Investigation band for nearly coincident supports after an empty Boolean.
# This never changes OCCT tolerances or permits a known intersection.
_CONTACT_BAND_MM = 0.001


def _near_support(point, edges):
    # Only investigate near-coincidence. Distance to the entire supporting
    # line or circle is a lower bound on distance to a bounded edge.
    for edge in edges:
        if edge.center is None:
            distance = abs(((point - edge.a) / (edge.b - edge.a)).imag) * abs(edge.b - edge.a)
        else:
            distance = abs(abs(point - edge.center) - abs(edge.a - edge.center))
        if distance <= _CONTACT_BAND_MM:
            return True
    return False


def _contact_points(edge, others):
    yield from curve_extrema(edge)
    yield edge.point(0.5)
    if edge.center is None:
        return
    # At an interior extremum of separation the normal is perpendicular
    # to the opposing line or joins the centers of the two circles.
    radius = abs(edge.a - edge.center)
    for other in others:
        if other.center is None:
            direction = 1j * other.tangent(0)
            separation = abs(((edge.center - other.a) / direction).real)
            if abs(separation - radius) > _CONTACT_BAND_MM:
                continue
        else:
            delta = other.center - edge.center
            if not delta:
                continue
            r = abs(other.a - other.center)
            if (
                min(abs(abs(delta) - radius - r), abs(abs(delta) - abs(radius - r)))
                > _CONTACT_BAND_MM
            ):
                continue
            direction = delta / abs(delta)
        for sign in (-1, 1):
            point = edge.center + sign * radius * direction
            if fraction(edge, point) is not None:
                yield point


def conflict_point(a, b, *, difference=False):
    """Find evidence contradicting an empty common or cut. Absence proves nothing.

    OCCT may merge nearly coincident edges in a Boolean even when the face
    classifier resolves a boundary point strictly inside the other section.
    Probe both ways so a short contact need not span the longer edge's midpoint.
    """
    first, second = outer_bounds(a), outer_bounds(b)
    for i in (0, 2):
        if first[i + 1] < second[i] or second[i + 1] < first[i]:
            return None
    left, right = boundary(a), boundary(b)
    # A minus B can only be empty if A's boundary never leaves B.
    # In both operations a boundary of B strictly inside A is suspect.
    for edges, opposite, other, bounds, conflict in (
        (left, right, b, second, "free" if difference else "inside"),
        (right, left, a, first, "inside"),
    ):
        z0, z1, r0, r1 = bounds
        for edge in edges:
            for p in dict.fromkeys(_contact_points(edge, opposite)):
                if (
                    (conflict == "free" or (z0 <= p.real <= z1 and r0 <= p.imag <= r1))
                    and _near_support(p, opposite)
                    and location(other, p) == conflict
                    and edge_distance(other, p) > EPS
                ):
                    return p
    return None


def empty_section() -> Shape:
    """A fresh valid empty compound for a known unchanged section."""
    section = TopoDS_Compound()
    BRep_Builder().MakeCompound(section)
    return valid(section)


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
    checkpoint()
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
    # OCCT can report a valid wire at the exact collapse of an inward offset.
    size = area(result)
    if not isfinite(size) or size <= 0:
        raise GeometryError("Offset vanished or has invalid area")
    if (size - area(region)) * distance <= 0:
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


def boundary_spans(curve, stock):
    """Positive-length portions coincident with a stock boundary, including holes."""
    probe = _edge(curve)
    return tuple(
        _decode(edge)
        for wire in _walk(stock, TopAbs_WIRE)
        for edge in _walk(common(probe, wire), TopAbs_EDGE)
    )


def removed_spans(curve, stock):
    """Portions of an earlier boundary no longer contained in stock."""
    return tuple(_decode(edge) for edge in _walk(subtract(_edge(curve), stock), TopAbs_EDGE))


def edge_conflict(a: Curve, b: Curve):
    """Locate non-joint contact for diagnostics on a rejected wire."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Section

    section = BRepAlgoAPI_Section(_edge(a), _edge(b))
    if not section.IsDone():
        raise GeometryError("Could not isolate edge contact")
    shape = section.Shape()
    if any(True for _ in _walk(shape, TopAbs_EDGE)):
        return "overlap"
    for v in _walk(shape, TopAbs_VERTEX):
        p = _val(BRep_Tool.Pnt_s(TopoDS.Vertex(v)))
        if min(abs(p - a.a), abs(p - a.b)) > EPS or min(abs(p - b.a), abs(p - b.b)) > EPS:
            return "cross or touch"
    return None
