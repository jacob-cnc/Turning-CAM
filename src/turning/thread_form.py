"""Ideal flat-ended axial thread geometry in mm. No fit class or gauge table."""

from dataclasses import dataclass, replace
from math import hypot, isclose, isfinite, radians, tan

from . import kernel as k
from .domain import FormType, Kind
from .stock import Rejected
from .tooling import Body, mount


@dataclass(frozen=True)
class Flats:
    crest: float
    root: float


def included(form):
    return {FormType.ACME: 29, FormType.TRAPEZOID: 30, FormType.CUSTOM: None}.get(form, 60)


def _slope(pitch, angle):
    if not isfinite(pitch) or pitch <= 0 or not 0 < angle < 180:
        raise Rejected("Enter positive pitch and an included angle between 0 and 180 degrees")
    return tan(radians(angle / 2))


def basic_flats(form, pitch, internal):
    """Starting proportions only. See 04-Reuse-and-evidence.md for references."""
    angle = included(form)
    if angle is None:
        raise Rejected("Enter both flats for a custom thread")
    slope = _slope(pitch, angle)
    if form in (FormType.METRIC, FormType.INCH):
        return Flats(pitch / 4, pitch / 8) if internal else Flats(pitch / 8, pitch / 4)
    height = (0.8 if form == FormType.NPT else 0.5) * pitch
    width = pitch / 2 - height * slope
    return Flats(width, width)


def widths(t, internal):
    """At pitch diameter both the tooth and space have axial width P/2."""
    slope = _slope(t.pitch, t.angle)
    to_pitch = (-1 if internal else 1) * (t.diameter - t.pitch_diameter) / 2
    if not 0 < to_pitch < t.depth:
        raise Rejected("Pitch diameter outside thread form")
    crest = t.pitch / 2 - 2 * to_pitch * slope
    root = t.pitch / 2 - 2 * (t.depth - to_pitch) * slope
    if min(crest, root) <= 0:
        raise Rejected("Pitch diameter leaves no crest or root flat")
    return Flats(crest, root)


def from_flats(t, internal, flats, *, major=None, pitch_at=None):
    """Specify one diameter datum. Default to the entered crest at usable Z start."""
    if major is not None and pitch_at is not None:
        raise Rejected("Choose one diameter reference")
    slope = _slope(t.pitch, t.angle)
    if not all(0 < w < t.pitch / 2 for w in (flats.crest, flats.root)):
        raise Rejected("Each flat must be positive and less than half a pitch")
    sign = -1 if internal else 1
    depth = (t.pitch - flats.crest - flats.root) / (2 * slope)
    difference = (t.pitch / 2 - flats.crest) / slope
    crest = t.diameter
    if major is not None:
        crest = major - 2 * depth if internal else major
    if pitch_at is not None:
        z, diameter = pitch_at
        if not all(map(isfinite, (z, diameter, t.taper, t.z_start))) or diameter <= 0:
            raise Rejected("Enter the measured pitch diameter and its Z")
        crest = diameter + (z - t.z_start) * t.taper + sign * difference
    if not isfinite(crest) or min(crest, crest - sign * 2 * depth) <= 0:
        raise Rejected("Thread crosses axis at usable start")
    return replace(t, diameter=crest, pitch_diameter=crest - sign * difference, depth=depth)


def label(t, internal):
    """Describe the current dimensions, without assuming a particular edit history."""
    actual = widths(t, internal)
    if t.form != FormType.CUSTOM:
        basic = basic_flats(t.form, t.pitch, internal)
        if all(
            isclose(a, b, rel_tol=1e-10, abs_tol=1e-10)
            for a, b in [(basic.crest, actual.crest), (basic.root, actual.root)]
        ):
            return "Basic proportions"
    return "Operator dimensions"


@dataclass(frozen=True)
class InsertSection:
    insert: Body
    anchor: float
    slope: float
    limits: tuple[float, float]

    def note(self, t, tool, units):
        lo, hi = self.limits
        difference = hi - lo - t.pitch / 2
        if abs(difference) <= k.EPS:
            description = "Same width at pitch Ø"
        elif difference < 0:
            description = "Insert narrower than target"
        else:
            description = "Insert wider than target"
        d = units.display
        return (
            f"T{tool.number} axial width at pitch Ø {d(hi - lo):.7g} · Target {d(t.pitch / 2):.7g} · "
            f"Difference {d(difference):+.6g} {units.value}\n{description} at final depth · Planar only"
        )


def insert_section(t, internal, tool):
    """Intersect the mounted insert at final depth with the pitch line in local Z,R."""
    if tool.kind != (Kind.BORE if internal else Kind.TURN) or not isclose(tool.included, t.angle):
        raise Rejected("Choose a thread tool with matching side and angle")
    sign = -1 if internal else 1
    insert = mount(tool).insert
    if not isclose(insert.support(-1j * sign), tool.nose):
        raise Rejected("Check the mounted thread tip")
    slope = t.taper / 2
    anchor = t.diameter / 2 + sign * (tool.nose * hypot(1, slope) - t.depth)

    def point(z):
        return complex(z, t.pitch_diameter / 2 - anchor - z * slope)

    probe = k.Curve(point(-insert.support(-1) - 1), point(insert.support(1) + 1))
    hits = k.clip_line(insert.at(0j), probe)
    if len(hits) != 1:
        raise Rejected("No single insert section at pitch diameter")
    return InsertSection(insert, anchor, slope, (hits[0].a.real, hits[0].b.real))


def pitch_section(t, internal, tool):
    return insert_section(t, internal, tool).limits


def section_review(t, internal, tool, units):
    try:
        section = insert_section(t, internal, tool)
    except (ValueError, RuntimeError, ArithmeticError) as exc:
        return None, f"T{tool.number} section unavailable. {exc}"
    return section, section.note(t, tool, units)


def section_note(t, internal, tool, units):
    return section_review(t, internal, tool, units)[1]
