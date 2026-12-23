"""Nominal axial rigid tapping. Reversal travel is an operator-supplied envelope."""

from dataclasses import dataclass

from . import kernel as k
from .center import CenterMount, Tap
from .domain import Kind
from .geometry import resolve
from .longitudinal import limits
from .stock import Command, Rejected, Sync


@dataclass(frozen=True)
class Window:
    front: float
    bottom: float
    reversal: float
    full_end: float


def window(zone, tool, reserve):
    bottom, front, radius = limits(zone, 1)
    if tool.kind != Kind.TAP:
        raise Rejected("Select an axial tap")
    if abs(2 * radius - tool.width) > k.EPS:
        raise Rejected("Match tap major diameter and zone")
    expected = k.box(bottom, tool.tap_pilot / 2, front, tool.width / 2)
    if k.faces(k.subtract(zone, expected)) or k.faces(k.subtract(expected, zone)):
        raise Rejected("Tap zone must be one rectangle from pilot to major diameter")
    reversal = bottom + reserve
    full = reversal + tool.tap_lead
    if reserve <= 0 or full >= front - k.EPS:
        raise Rejected("Tap lead and reversal reserve leave no full thread")
    if front - bottom > tool.length + k.EPS:
        raise Rejected("Insufficient tap reach including reversal reserve")
    return Window(front, bottom, reversal, full)


def check_leg(stock, cmd):
    c = cmd.path
    body = cmd.tool.insert
    reserve = cmd.sync.tap_reserve
    if (
        not isinstance(body, Tap)
        or reserve <= 0
        or min(c.a.real, c.b.real) == max(c.a.real, c.b.real)
    ):
        raise Rejected("Invalid tap stroke")
    if c.center is not None or c.a.imag or c.b.imag:
        raise Rejected("Axial tapping requires X0 throughout")
    bottom = min(c.a.real, c.b.real) - reserve
    top = max(c.a.real, c.b.real) + reserve
    pilot = k.box(bottom, 0, top, body.pilot)
    obstruction = k.common(stock, pilot)
    if k.faces(obstruction):
        raise Rejected("Pilot too small or shallow for reserved tapping travel", obstruction, c)
    extended = k.Curve(complex(top), complex(bottom))
    sweep = body.sweep(extended)
    leak = k.subtract(k.common(stock, sweep), cmd.allowed)
    if k.faces(leak):
        raise Rejected("Tap or approach exceeds selected zone", leak, c)


def plan(builder, op, profile):
    setting = op.finish
    tool = builder.tools[setting.tool]
    zone = resolve(profile).select(op.zones)
    w = window(zone, tool, op.tap_reserve)
    if abs(setting.feed - tool.tap_pitch) > 1e-10:
        raise Rejected("Tap feed per revolution must equal its pitch")
    rear = max(w.full_end, builder.job.stock.rear)
    if rear >= w.front - k.EPS:
        raise Rejected("No supported full thread in stock")
    band = k.box(rear, tool.tap_pilot / 2, w.front, tool.width / 2)
    missing = k.subtract(band, builder.state.shape)
    if k.faces(missing):
        raise Rejected("Missing thread material. Review pilot diameter and face Z", missing)
    body = Tap(tool.width / 2, tool.tap_pilot / 2, tool.tap_lead, tool.length)
    m = CenterMount(body)
    home = builder.job.stock.front + builder.clearance.axial
    if home <= w.front:
        raise Rejected("Tap needs clearance ahead of the face")
    down = k.Curve(complex(home), complex(w.reversal))
    sync = Sync(tool.tap_pitch, 0, tool.tap_left, op.tap_reserve)
    builder.commit(
        op.id,
        setting,
        (
            Command(down, m, zone, "tap in", sync),
            Command(down.reversed(), m, zone, "tap return", sync),
        ),
    )


def description(zone, tool, reserve, units):
    w = window(zone, tool, reserve)
    d = units.display
    return (
        f"{'Left' if tool.tap_left else 'Right'} hand · pitch {d(tool.tap_pitch):.9g} {units.value}/rev · pilot Ø{d(tool.tap_pilot):.8g} · major Ø{d(tool.width):.8g}",
        f"Reverse at tip Z{d(w.reversal):.9g} · nominal full form to Z{d(w.full_end):.9g} within material · deepest reserved tip Z{d(w.bottom):.9g}",
        f"Reserve {d(reserve):.8g} {units.value} at each reversal. Verify actual spindle overtravel. Nominal stock retained.",
    )
