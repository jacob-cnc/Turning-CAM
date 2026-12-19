"""Generate reviewable strokes, with no implicit travel between cuts."""

import itertools
from cmath import phase
from dataclasses import dataclass
from math import ceil, pi, sqrt

from . import kernel as k
from .domain import Cutting, Job, Kind, Operation, Role, Strategy, issues
from .geometry import incoming, resolve, stock_face
from .stock import Command, Rejected, StockState
from .tooling import mount


def levels(span, doc=None, count=None):
    if span < 0 or (doc is None) == (count is None):
        raise ValueError("Invalid schedule")
    if count is not None and (type(count) != int or count <= 0):
        raise ValueError("Invalid pass count")
    if doc is not None and doc <= 0:
        raise ValueError("Invalid DOC")
    if not span:
        return ()
    n = count or max(1, ceil(span / doc - 1e-12))
    if n > 10000:
        raise Rejected("Excessive pass count")
    step = doc if doc is not None else span / n
    return tuple(step * i for i in range(1, n)) + (span,)


def schedule(span, op, t):
    depths = levels(span, op.doc, op.count)
    if depths and t.kind == Kind.BUTTON and depths[0] > 2 * t.nose + k.EPS:
        action = (
            f"increase count to at least {ceil(span / (2 * t.nose))}"
            if op.count
            else "reduce physical DOC"
        )
        raise Rejected(f"Button spacing leaves uncut strips. Please {action}.")
    return depths


def crossings(c, r):
    if c.center is None:
        dy = (c.b - c.a).imag
        if abs(dy) < k.EPS:
            if abs(c.a.imag - r) < k.EPS:
                yield from (c.a.real, c.b.real)
        else:
            f = (r - c.a.imag) / dy
            if -k.EPS <= f <= 1 + k.EPS:
                yield c.point(f).real
        return
    y = r - c.center.imag
    sq = abs(c.a - c.center) ** 2 - y * y
    if sq < -1e-10:
        return
    for x in (-sqrt(max(0, sq)), sqrt(max(0, sq))):
        p = complex(x, y) + c.center
        angle = (phase((p - c.center) / (c.a - c.center)) * (1 if c.sweep > 0 else -1)) % (2 * pi)
        if angle <= abs(c.sweep) + 1e-10 or abs(p - c.a) < k.EPS:
            yield p.real


def chain_between(shape, start, end, tangent):
    """Find an oriented, connected path between two named, resolved tangent points."""
    for loop in k.loops(shape):
        for edges in (loop, tuple(c.reversed() for c in reversed(loop))):
            for i, c in enumerate(edges):
                if abs(c.a - start) > k.EPS or abs(c.tangent(0) - tangent) > 1e-5:
                    continue
                path = []
                for e in edges[i:] + edges[:i]:
                    path.append(e)
                    if abs(e.b - end) < k.EPS:
                        return tuple(path)
    raise Rejected("Offset lost an endpoint. Review profile boundaries or nose radius.")


@dataclass(frozen=True)
class Stroke:
    key: str
    settings: Cutting
    first: int
    stop: int


@dataclass(frozen=True)
class Result:
    job: Job
    stock: StockState
    strokes: tuple[Stroke, ...]
    residuals: tuple[tuple[str, k.Shape], ...]


@dataclass(frozen=True)
class Clearance:
    radial: float = 1.27
    axial: float = 1.27
    approach: float = 0.635
    cushion: float = 0.254

    def __post_init__(self):
        if (
            min(self.radial, self.axial) < self.approach
            or self.approach < self.cushion
            or self.cushion < 0.254
        ):
            raise ValueError("Need positioning >= approach >= cushion >= 0.254 mm")


class Builder:
    def __init__(self, job, clearance):
        self.job = job
        self.tools = {t.number: t for t in job.tools}
        self.blank = stock_face(job.stock)
        self.state = StockState(self.blank)
        self.strokes = []
        self.residuals = []
        self.clearance = clearance

    def commit(self, key, settings, commands, optional=False):
        begin = len(self.state.history)
        prior = self.strokes[-1] if self.strokes else None
        if (
            prior
            and prior.settings.tool == settings.tool
            and abs(self.state.history[-1].command.path.b - commands[0].path.a) > k.EPS
        ):
            raise Rejected("Missing inter-stroke transfer")
        candidate = self.state.apply(commands)
        if optional and not any(k.faces(r.removed) for r in candidate.history[begin:]):
            return
        self.state = candidate
        self.strokes.append(Stroke(key, settings, begin, len(candidate.history)))

    def outside(self, op: Operation, p):
        if op.internal or op.strategy != Strategy.Z or op.finish_edges is not None:
            raise Rejected("This planner requires full external Z turning")
        region = resolve(p)
        zone = region.select(op.zones)
        kept = k.subtract(self.blank, zone)
        contour = [incoming(p, i) for i, v in enumerate(p.vertices) if v.role == Role.CONTOUR]
        first, last = contour[0], contour[-1]
        R = self.job.stock.diameter / 2
        front = self.job.stock.front
        if (
            not op.face
            or abs(first.a.imag) > k.EPS
            or abs(last.b.imag - R) > k.EPS
            or last.center is not None
            or abs(last.tangent(0) - 1j) > k.EPS
        ):
            raise Rejected("Expected a centerline face and a shoulder returning to stock OD")
        if any(abs(a.b - b.a) > k.EPS for a, b in itertools.pairwise(contour)):
            raise Rejected("Interrupted authored contour")
        z0 = first.a.real
        cl = self.clearance

        from .longitudinal import limits

        rear, window_front, _ = limits(zone, 1)
        face_only = abs(rear - z0) < k.EPS and window_front > z0
        if face_only and not k.faces(k.subtract(k.box(z0, 0, window_front, R), zone)):
            contour = []
        elif face_only:
            raise Rejected("Select the entire front face")

        def stage(settings, leave):
            t = self.tools[settings.tool]
            if t.kind not in (Kind.TURN, Kind.BUTTON):
                raise Rejected("External turning tool required")
            m = mount(t)
            allowance = k.offset(kept, leave)
            mask = k.subtract(zone, allowance)
            extra = t.nose + leave
            start = z0 + extra + 0j
            end = complex(last.b.real + extra, R)
            path = (
                ()
                if face_only
                else chain_between(k.offset(kept, extra), start, complex(rear + extra, R), 1j)
            )
            if path:
                end = path[-1].b
            zsafe = front + m.insert.support(-1) + cl.axial
            rsafe = R + m.insert.support(-1j) + cl.radial
            home = complex(zsafe, rsafe)

            def stroke(label, waypoints, optional=False):
                cur = home
                cmds = []
                for target, role in [*waypoints, (home, "return")]:
                    if isinstance(target, k.Curve):
                        if abs(target.a - cur) > k.EPS:
                            raise Rejected("Discontinuous path")
                        c = target
                    elif abs(target - cur) < k.EPS:
                        continue
                    else:
                        c = k.Curve(cur, target)
                    cmds.append(Command(c, m, mask if role in ("cut", "withdraw") else None, role))
                    cur = c.b
                self.commit(op.id + "/" + label, settings, cmds, optional)

            def face(z, label):
                stroke(
                    label,
                    [
                        (complex(z, rsafe), "position"),
                        (complex(z, rsafe - cl.radial + cl.approach), "approach"),
                        (complex(z, 0), "cut"),
                        (complex(zsafe, 0), "withdraw"),
                    ],
                )

            def trace(label, optional=False, skip_face=False):
                steps = [
                    (complex(zsafe, 0), "position"),
                    (complex(zsafe - cl.axial + cl.approach, 0), "approach"),
                    (start, "cut"),
                ]
                if skip_face:
                    steps = [
                        (complex(zsafe, path[0].b.imag), "position"),
                        (complex(zsafe - cl.axial + cl.approach, path[0].b.imag), "approach"),
                        (path[0].b, "cut"),
                    ]
                steps.extend((c, "cut") for c in path[int(skip_face) :])
                stroke(label, [*steps, (complex(end.real, rsafe), "withdraw")], optional)

            def rough():
                floor = min(c.b.imag for c in path if c.tangent(0.5).real < -0.99)
                span = max(0, R + t.nose - floor)
                for i, d in enumerate(schedule(span, op, t)):
                    r = R + t.nose - d
                    hits = [end.real] if r > R else [z for c in path for z in crossings(c, r)]
                    if not hits:
                        raise Rejected("No terminus for depth")
                    z = max(hits) if r > floor + k.EPS else min(hits)
                    stroke(
                        f"rough-{i + 1}",
                        [
                            (complex(zsafe, r), "position"),
                            (complex(zsafe - cl.axial + cl.approach, r), "approach"),
                            (complex(z, r), "cut"),
                            (complex(z, rsafe), "withdraw"),
                        ],
                        True,
                    )
                if op.cleanup:
                    trace("cleanup", True)

            return face, trace, rough, t.nose

        leave = op.leave_dia / 2
        if op.rough:
            face, _, rough, nose = stage(op.rough, leave)
            depth = max(0, front - z0 - leave)
            for i, d in enumerate(schedule(depth, op, self.tools[op.rough.tool])):
                face(front - d + nose, f"face-rough-{i + 1}")
        if face_only:
            if op.finish:
                for i in range(op.finish_passes + op.spring):
                    left = max(0, op.finish_passes - 1 - i) * leave / op.finish_passes
                    face, _, _, nose = stage(op.finish, left)
                    face(z0 + nose + left, f"face-finish-{i + 1}")
            self.residuals.append((op.id, k.common(self.state.shape, zone)))
            return
        if op.finish and op.early_face:
            face, _, _, nose = stage(op.finish, 0)
            face(z0 + nose, "face-finish")
        if op.rough:
            rough()
        if op.finish:
            for i in range(op.finish_passes + op.spring):
                left = max(0, op.finish_passes - 1 - i) * leave / op.finish_passes
                _, trace, _, _ = stage(op.finish, left)
                trace(f"finish-{i + 1}", False, op.early_face)
        self.residuals.append((op.id, k.common(self.state.shape, zone)))


def generate(job: Job, clearance=Clearance()):
    errors = issues(job)
    if errors:
        raise Rejected(errors[0].reason)
    b = Builder(job, clearance)
    profiles = {p.id: p for p in job.profiles}
    for op in job.operations:
        if op.face:
            b.outside(op, profiles[op.profile])
        else:
            from .longitudinal import plan

            plan(b, op, profiles[op.profile])
    return Result(job, b.state, tuple(b.strokes), tuple(b.residuals))
