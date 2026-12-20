"""Match selected authored surfaces to analytic compensated path intervals."""

from itertools import pairwise, product

from . import kernel as k
from .engagement import sweep
from .geometry import incoming
from .peck import rough_pecks
from .stock import Command, Rejected


def finish_levels(op):
    """One-based pass and remaining physical allowance. Keep all spring passes."""
    leave = op.leave_dia / 2
    for index in range(1, op.finish_passes + op.spring + 1):
        yield index, max(0, op.finish_passes - index) * leave / op.finish_passes


def selected_runs(profile, keys, path, side, offset, *, require_all=True):
    """Split merged OCCT edges at projected authored vertices.

    A convex connector belongs to a pair of adjacent selected surfaces.
    Unselected construction returns never contribute to a finish stroke.
    """
    source = {v.id: incoming(profile, i) for i, v in enumerate(profile.vertices) if v.id in keys}
    if set(source) != set(keys):
        raise Rejected("Finish references have changed")
    found = set()
    runs = []
    run = []
    for c in path:
        if run and abs(run[-1].b - c.a) > k.EPS:
            runs.append(tuple(run))
            run = []

        # Map anchor back onto the requested surface. At a convex vertex
        # the contact point is constant along the entire connector.
        def contact(t, c=c):
            return c.point(t) + side * 1j * c.tangent(t) * offset

        a, b = contact(0), contact(1)
        if abs(a - b) < k.EPS:
            owners = [key for key, e in source.items() if min(abs(e.a - a), abs(e.b - a)) < k.EPS]
            if len(owners) == 2:
                run.append(c)
            elif run:
                runs.append(tuple(run))
                run = []
            continue
        footprint = k.Curve(a, b, c.center, c.sweep)
        splits = {0.0, 1.0}
        for e in source.values():
            for p in (e.a, e.b):
                t = k.fraction(footprint, p)
                if t is not None:
                    splits.add(t)
        for lo, hi in pairwise(sorted(splits)):
            if (hi - lo) * c.length <= k.EPS:
                continue
            mid = footprint.point((lo + hi) / 2)
            owners = [
                key
                for key, e in source.items()
                if (e.center is None) == (footprint.center is None)
                and (e.center is None or abs(e.center - footprint.center) < k.EPS)
                and k.fraction(e, mid) is not None
                and k.fraction(e, footprint.point(lo)) is not None
                and k.fraction(e, footprint.point(hi)) is not None
            ]
            if len(owners) > 1:
                raise Rejected("Ambiguous finish ownership")
            if owners:
                found.update(owners)
                run.append(c.portion(lo, hi))
            elif run:
                runs.append(tuple(run))
                run = []
    if run:
        runs.append(tuple(run))
    missing = set(keys) - found
    if missing and require_all:
        raise Rejected("No reachable finish span for " + ", ".join(sorted(missing)))
    return tuple(runs)


def clip_runs(runs, side, outer):
    """Keep the portion of each anchor run within radial reach of stock."""
    from .planner import crossings

    for run in runs:
        kept = []
        for c in run:
            splits = {0.0, 1.0}
            for z in crossings(c, side * outer):
                fraction = k.fraction(c, complex(z, side * outer))
                if fraction is not None:
                    splits.add(fraction)
            for a, b in pairwise(sorted(splits)):
                if (b - a) * c.length <= k.EPS:
                    continue
                if side * c.point((a + b) / 2).imag < outer - k.EPS:
                    kept.append(c.portion(a, b))
                elif kept:
                    yield tuple(kept)
                    kept = []
        if kept:
            yield tuple(kept)


def face_runs(runs, z, early):
    """Separate the compensated face after resolving adjoining edge ownership.

    The transition arc stays with the profile. Disjoint runs stay disjoint.
    """
    for run in runs:
        count = 0
        for edge in run:
            if edge.center is not None or max(abs(edge.a.real - z), abs(edge.b.real - z)) > k.EPS:
                break
            count += 1
        selected = run[:count] if early else run[count:]
        if selected:
            yield selected


def restricted(
    builder,
    op,
    profile,
    settings,
    m,
    path,
    mask,
    extra,
    home,
    clear_r,
    key,
    optional=False,
    *,
    intermediate=False,
    outer=None,
    split_face_z=None,
    early_pass=False,
):
    side = -1 if op.internal else 1
    runs = selected_runs(profile, op.finish_edges, path, side, extra, require_all=not intermediate)
    if outer is not None:
        runs = clip_runs(runs, side, outer)
    if split_face_z is not None:
        runs = face_runs(runs, split_face_z, early_pass)
    for index, run in enumerate(runs, 1):
        # Entry can remove the terminal footprint, but it cannot silently
        # traverse an unrelated land to approach a selected edge.
        envelope = k.union(sweep(m.insert, c) for c in run)
        approach = k.common(mask, envelope)

        def routes(point):
            z = complex(home.real, point.imag)
            radial = complex(point.real, clear_r)
            base = complex(home.real, clear_r)
            shift = builder.clearance.approach
            escape = point + complex(shift, side * shift)
            return [(base, radial), (z,), (base, complex(escape.real, clear_r), escape)]

        first = None
        first_edge = run[0]
        entries = [(route, ()) for route in routes(first_edge.a)]
        tail = run[-1]
        retreat = tail.point(max(0, 1 - builder.clearance.approach / tail.length))
        exits = routes(tail.b)
        if tail.center is None:
            exits.extend((*route, retreat) for route in routes(retreat)[:2])
        # Approach a bounded wall from the pocket side, or plunge inside a
        # straight span and retrace to its start. These feed candidates have
        # the same limited removal envelope as the direct entry.
        shift = builder.clearance.approach
        base = complex(home.real, clear_r)
        if first_edge.center is None:
            pivot = first_edge.point(min(0.5, shift / first_edge.length))
            away = -side * 1j * first_edge.tangent(0)
            inset = pivot + away * shift
            entries.extend(
                [
                    ((base, complex(inset.real, clear_r)), (inset,)),
                    ((base, complex(pivot.real, clear_r)), (pivot,)),
                ]
            )
        if tail.center is None:
            away = -side * 1j * tail.tangent(1)
            inset = retreat + away * shift
            exits.append((base, complex(inset.real, clear_r), inset))
        blocked = set()
        for (entry, lead), exit_points in product(entries, [*exits, None]):
            if (entry, lead) in blocked:
                continue
            cmds = []
            prev = home

            def move(target, label, grant=None, cmds=cmds):
                nonlocal prev
                if abs(target - prev) > k.EPS:
                    cmds.append(Command(k.Curve(prev, target), m, grant, label))
                prev = target

            for point in entry:
                move(point, "position")
            # A rough contour can start with a radial plunge through its
            # own stage. The caller checks the entire level, including that
            # plunge, against the normal band. Finish entries stay local.
            radial_rough = (
                optional
                and outer is not None
                and not lead
                and entry[-1] == complex(first_edge.a.real, clear_r)
            )
            for target in (*lead, run[0].a):
                move(
                    target,
                    "contour entry" if outer is not None else "finish entry",
                    mask if radial_rough else approach,
                )
            cmds.extend(
                Command(c, m, mask, "contour surface" if outer is not None else "finish surface")
                for c in run
            )
            if exit_points is None:
                # A blind end may require backing out through this exact cut.
                # Recheck every segment with zero removal permission.
                cmds.extend(
                    Command(
                        c.path.reversed(), m, None, "feed return" if c.feed_motion else "return"
                    )
                    for c in reversed(tuple(cmds))
                )
            else:
                prev = run[-1].b
                for n, point in enumerate(reversed(exit_points)):
                    radial_out = (
                        optional
                        and outer is not None
                        and n == 0
                        and point == complex(tail.b.real, clear_r)
                    )
                    move(
                        point,
                        "contour withdrawal" if radial_out else "feed return",
                        mask if radial_out else None,
                    )
                move(home, "return")
            try:
                builder.commit(
                    f"{op.id}/{key}/span-{index}", settings, rough_pecks(op, key, cmds), optional
                )
                break
            except Rejected as exc:
                # A different exit cannot repair an identical rejected prefix.
                if exc.diagnostic.movement in {
                    "position",
                    "finish entry",
                    "contour entry",
                    "finish surface",
                    "contour surface",
                }:
                    blocked.add((entry, lead))
                if first is None:
                    first = exc
        else:
            reason = "No verified entry and exit for selected finish. First attempt · " + str(first)
            error = Rejected(reason, first.witness, first.curve)
            error.diagnostic = first.diagnostic
            error.describe(reason=reason)
            raise error from first
