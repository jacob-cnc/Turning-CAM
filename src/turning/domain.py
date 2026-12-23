"""Immutable authored data. Storage uses mm regardless of display or output units."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from uuid import uuid4

from .linuxcnc import Limits


def uid() -> str:
    return uuid4().hex


class Units(StrEnum):
    MM = "mm"
    IN = "in"

    def mm(self, n: float) -> float:
        if not isfinite(n):
            raise ValueError("nonfinite length")
        return float(Decimal(str(n)) * (Decimal("25.4") if self == Units.IN else 1))

    def display(self, mm: float) -> float:
        return mm / self.mm(1)


class Quantity(StrEnum):
    X_DIAMETER = "diameter"
    RADIAL = "radius"
    AXIAL = "axial"
    FEED = "length/rev"
    LEAD = "lead"
    TPI = "tpi"
    RPM = "rpm"
    DEGREES = "angle"

    def physical(self, n: float, units: Units) -> float:
        if not isfinite(n):
            raise ValueError("nonfinite quantity")
        if self in (Quantity.TPI, Quantity.RPM, Quantity.DEGREES):
            return n
        return units.mm(n) / (2 if self == Quantity.X_DIAMETER else 1)


@dataclass(frozen=True, slots=True)
class Point:
    z: float
    r: float

    @classmethod
    def display(cls, x_dia: float, z: float, units: Units = Units.MM):
        return cls(units.mm(z), Quantity.X_DIAMETER.physical(x_dia, units))

    @property
    def zx(self) -> complex:
        return complex(self.z, self.r)


class Role(StrEnum):
    CONTOUR = "contour"
    BOUNDARY = "boundary"


@dataclass(frozen=True, slots=True)
class CornerBreak:
    original: Point
    size: float
    rounded: bool
    attach_end: bool = False


@dataclass(frozen=True, slots=True)
class Vertex:
    """Role and optional arc center refer to the incoming edge, including the closing edge."""

    point: Point
    role: Role = Role.CONTOUR
    center: Point | None = None
    clockwise: bool = False
    id: str = field(default_factory=uid)
    # Only on the generated second endpoint, immediately after the trimmed vertex.
    corner: CornerBreak | None = None


@dataclass(frozen=True, slots=True)
class Division:
    start: str
    end: str
    id: str = field(default_factory=uid)


@dataclass(frozen=True, slots=True)
class Profile:
    name: str
    vertices: tuple[Vertex, ...]
    divisions: tuple[Division, ...] = ()
    id: str = field(default_factory=uid)


@dataclass(frozen=True, slots=True)
class Stock:
    diameter: float
    rear: float
    front: float
    pilot_diameter: float = 0
    pilot_bottom: float | None = None


class Kind(StrEnum):
    TURN = "turn"
    BORE = "bore"
    BUTTON = "button"
    ID_BUTTON = "id_button"
    BLADE = "blade"
    ID_BLADE = "id_blade"
    FACE_BLADE = "face_blade"
    DRILL = "drill"
    TAP = "tap"


@dataclass(frozen=True, slots=True)
class Tool:
    number: int
    name: str
    kind: Kind
    q: int
    nose: float = 0
    ic: float = 0
    included: float = 0
    mount: float = 0
    primary: float = 0
    secondary: float = 0
    width: float = 0
    length: float = 0
    bar_diameter: float = 0
    projection: float = 0
    lateral: bool = False
    tip_angle: float = 118
    tap_pitch: float = 0
    tap_pilot: float = 0
    tap_lead: float = 0
    tap_left: bool = False
    cutting_arcs: int = 15  # button quadrants, CCW from +Z toward +X
    first_cut_min: float | None = None
    first_cut_max: float | None = None
    shoulder_to_tip: float = 0


class Family(StrEnum):
    PROFILE = "profile"
    SPOT = "spot"
    DRILL = "drill"
    TAP = "tap"
    REAM = "ream"
    GROOVE = "groove"
    RELIEF = "relief"
    PART = "part"
    THREAD = "thread"
    QUICK = "quick move"
    BLOCK = "custom block"


class GrooveFinish(StrEnum):
    PATTERN = "repeat pattern"
    WALLS = "walls only"
    FLOOR = "floor only"
    CONTINUOUS = "continuous"
    SPLIT = "split at center"
    SEPARATE = "separate walls and floor"


class Grooving(StrEnum):
    PLUNGE = "progressive"
    STAGGER = "staggered"
    TRAVERSE = "traverse"


class FormType(StrEnum):
    INCH = "inch"
    METRIC = "metric"
    ACME = "acme"
    TRAPEZOID = "metric trapezoid"
    NPT = "NPT"
    CUSTOM = "custom"


@dataclass(frozen=True, slots=True)
class Thread:
    form: FormType
    diameter: float
    pitch_diameter: float
    pitch: float
    depth: float
    z_start: float
    z_end: float
    entry: float
    runout: float
    starts: int = 1
    passes: int = 6
    taper: float = 0
    angle: float = 60
    equal_depth: bool = False
    left: bool = False
    shoulder_z: float | None = None
    shoulder_clearance: float = 0.254


class Strategy(StrEnum):
    Z = "Z"
    X = "X"
    CONTOUR = "contour"


@dataclass(frozen=True, slots=True)
class Cutting:
    tool: int
    feed: float
    rpm: int


@dataclass(frozen=True, slots=True)
class Motion:
    end: Point
    rapid: bool = False
    center: Point | None = None
    clockwise: bool = False
    air_only: bool = False  # feed without cutting permission
    chip_pause: bool = False  # stationary after this feed, timed from programmed RPM


class Event(StrEnum):
    PAUSE = "M0"
    OPTIONAL_STOP = "M1"
    MIST_ON = "M7"
    FLOOD_ON = "M8"
    COOLANT_OFF = "M9"

    @property
    def title(self):
        return self.name.replace("_", " ").capitalize()


@dataclass(frozen=True, slots=True)
class Block:
    text: str
    units: Units
    restored_pose: Point | None = None
    restored_stock: Stock | None = None
    modes_confirmed: bool = False
    event: Event | None = None
    keep_incoming: bool = False

    def unconfirmed(self):
        return Block(self.text, self.units, event=self.event)


@dataclass(frozen=True, slots=True)
class Operation:
    name: str
    profile: str
    rough: Cutting | None
    finish: Cutting | None
    leave_dia: float = 0.254
    doc: float | None = 1.27
    count: int | None = None
    strategy: Strategy = Strategy.Z
    cleanup: bool = True
    allow_corrections: bool = False
    internal: bool = False
    face: bool = False
    early_face: bool = False
    zones: tuple[str, ...] | None = None
    finish_edges: tuple[str, ...] | None = None
    spring: int = 0
    finish_passes: int = 1
    family: Family = Family.PROFILE
    peck: float = 0
    cycle83: bool = False
    tap_reserve: float = 0
    step: float = 0
    step_percent: float = 0
    overlap: float = 0
    plunges: int = 0
    chip_break: float = 0
    part_stop: float | None = None  # physical diameter, blank follows the selected region
    grooving: Grooving = Grooving.PLUNGE
    groove_finish: GrooveFinish = GrooveFinish.PATTERN
    thread: Thread | None = None
    moves: tuple[Motion, ...] = ()
    block: Block | None = None
    id: str = field(default_factory=uid)
    rough_peck: float = 0
    trim_cleanup: bool = False
    front_to_back: bool = True
    rough_zone_order: tuple[str, ...] = ()


@dataclass(frozen=True)
class Clearance:
    radial: float = 1.27
    axial: float = 1.27
    approach: float = 0.635
    cushion: float = 0.254
    trial_exit: bool = False

    def __post_init__(self):
        if not all(isfinite(x) for x in (self.radial, self.axial, self.approach, self.cushion)):
            raise ValueError("Clearances must be finite")
        if (
            min(self.radial, self.axial) < self.approach
            or self.approach < self.cushion
            or self.cushion < 0.254
        ):
            raise ValueError("Need positioning >= approach >= cushion >= 0.254 mm")


@dataclass(frozen=True, slots=True)
class Change:
    operation: str
    occurrence: int
    previous: int
    incoming: int
    position: Point

    @property
    def key(self):
        return self.operation, self.occurrence, self.previous, self.incoming


@dataclass(frozen=True, slots=True)
class Job:
    stock: Stock
    tools: tuple[Tool, ...]
    profiles: tuple[Profile, ...]
    operations: tuple[Operation, ...]
    units: Units = Units.MM
    target: str = "offline"
    name: str = "Untitled"
    schema: int = 1
    clearance: Clearance = Clearance()
    chuck_z: float | None = None  # work coordinates, advisory only
    change_position: Point | None = None
    changes: tuple[Change, ...] = ()
    park: Point | None = None
    limits: Limits | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    source: str
    reason: str


def issues(job: Job) -> tuple[Finding, ...]:
    errors = []

    def require(test, code, src, msg):
        if not test:
            errors.append(Finding(code, src, msg))

    require(job.schema == 1, "VERSION", "job", "Unsupported project revision")
    s = job.stock
    require(
        len({c.key for c in job.changes}) == len(job.changes),
        "CHANGE",
        "job",
        "Duplicate change override",
    )
    for p in (job.change_position, job.park, *(c.position for c in job.changes)):
        require(
            p is None or (isfinite(p.r) and isfinite(p.z) and p.r >= 0),
            "POSITION",
            "job",
            "Enter work Z and nonnegative X diameter",
        )
    require(job.chuck_z is None or isfinite(job.chuck_z), "CHUCK", "job", "Invalid chuck face Z")
    require(
        0 <= s.pilot_diameter < s.diameter and s.rear < s.front,
        "STOCK",
        "stock",
        "Invalid radial or axial extents",
    )
    if s.pilot_bottom is not None:
        require(
            s.pilot_diameter > 0 and s.rear <= s.pilot_bottom < s.front,
            "PILOT",
            "stock",
            "Pilot bottom must be inside stock",
        )
    ids = set()

    def register(key):
        require(bool(key.strip()) and key not in ids, "ID", key, "Missing or duplicate identity")
        ids.add(key)

    catalog = set()
    for t in job.tools:
        ref = f"T{t.number}"
        require(t.number > 0 and t.number not in catalog, "TOOL", ref, "Duplicate or invalid T")
        catalog.add(t.number)
        require(0 <= t.q <= 9 and t.nose >= 0, "MOUNT", ref, "Invalid Q or nose radius")
        require(not t.shoulder_to_tip or (
            t.shoulder_to_tip > 0 and t.kind == Kind.TURN and t.q == 6
        ), "MOUNT", ref, "Left shoulder touch-off requires an OD insert, Q6 and a positive Z distance")
        if t.kind in (Kind.TURN, Kind.BORE):
            require(
                0 < t.included < 180
                and t.ic > 2 * t.nose
                and t.nose > 0
                and min(t.primary, t.secondary) >= 0
                and max(t.primary, t.secondary) > 0,
                "EDGE",
                ref,
                "Define the mounted insert and usable lengths",
            )
        if t.kind in (Kind.BLADE, Kind.ID_BLADE, Kind.FACE_BLADE):
            require(
                t.width > 2 * t.nose > 0 and t.length > 2 * t.nose,
                "BLADE",
                ref,
                "Invalid blade dimensions",
            )
        if t.first_cut_min is not None or t.first_cut_max is not None:
            require(
                t.kind == Kind.FACE_BLADE
                and t.first_cut_min is not None
                and t.first_cut_max is not None
                and t.width <= t.first_cut_min <= t.first_cut_max,
                "FIRST_CUT",
                ref,
                "Enter both face blade center diameters in order, minimum at least the blade width, or leave both blank",
            )
        if t.kind in (Kind.BUTTON, Kind.ID_BUTTON):
            require(t.nose > 0, "RADIUS", ref, "Button needs radius")
        require(
            type(t.cutting_arcs) is int
            and (
                1 <= t.cutting_arcs <= 15
                if t.kind in (Kind.BUTTON, Kind.ID_BUTTON)
                else t.cutting_arcs == 15
            ),
            "ARCS",
            ref,
            "Select at least one button cutting arc",
        )
        if t.kind == Kind.TAP:
            require(
                0 < t.tap_pilot < t.width and 0 < t.tap_lead < t.length and t.tap_pitch > 0,
                "TAP",
                ref,
                "Tap needs pilot < major diameter, positive pitch and usable lead length",
            )
        if t.kind == Kind.DRILL:
            require(t.width > 0, "DRILL", ref, "Drill needs diameter")
        if t.kind in (Kind.BORE, Kind.ID_BLADE, Kind.ID_BUTTON):
            require(
                t.bar_diameter > 0 and t.length > 0 and t.projection > 0,
                "BAR",
                ref,
                "Specify functional bar dimensions",
            )
    profiles = {}
    for p in job.profiles:
        register(p.id)
        keys = {v.id for v in p.vertices}
        profiles[p.id] = {v.id for v in p.vertices if v.role == Role.CONTOUR}
        require(
            len(keys) >= 3 and bool(profiles[p.id]),
            "PROFILE",
            p.id,
            "Need a closed loop with a contour",
        )
        for i, v in enumerate(p.vertices):
            register(v.id)
            require(
                v.point.r >= 0 and v.point != p.vertices[i - 1].point,
                "VERTEX",
                v.id,
                "Negative radius or zero length edge",
            )
            require(
                v.center is not None or not v.clockwise, "ARC", v.id, "Direction requires an arc"
            )
        pairs = set()
        for d in p.divisions:
            register(d.id)
            pair = frozenset((d.start, d.end))
            require(
                len(pair) == 2 and pair <= keys and pair not in pairs,
                "DIVISION",
                d.id,
                "Duplicate or unresolved endpoints",
            )
            pairs.add(pair)
    for o in job.operations:
        register(o.id)
        if o.family == Family.TAP:
            require(
                o.finish
                and not o.rough
                and o.tap_reserve > 0
                and not o.peck
                and not o.spring
                and o.finish_passes == 1,
                "TAP",
                o.id,
                "Tapping needs one finish setting and a positive reversal reserve",
            )
        else:
            require(o.tap_reserve == 0, "TAP", o.id, "Reversal reserve applies only to tapping")
        require(
            not o.cycle83 or (o.family == Family.DRILL and o.peck > 0),
            "G83",
            o.id,
            "G83 requires a positive drill peck",
        )
        require(
            (o.family == Family.QUICK) == bool(o.moves),
            "QUICK",
            o.id,
            "Quick Move requires a starting point and moves",
        )
        require(
            (o.family == Family.BLOCK) == bool(o.block),
            "BLOCK",
            o.id,
            "Provide block text only for custom blocks",
        )
        if o.block:
            b = o.block
            require(bool(b.text.strip()), "BLOCK", o.id, "Enter block text")
            if b.event is not None:
                require(
                    isinstance(b.event, Event) and b.text == b.event.value and b == b.unconfirmed(),
                    "EVENT",
                    o.id,
                    "Structured event does not match its command",
                )
            if b.keep_incoming:
                require(
                    b.restored_stock is None and b.modes_confirmed and b.restored_pose is not None,
                    "RECOVERY",
                    o.id,
                    "Removal-only recovery needs a confirmed pose and modes without a replacement blank",
                )
        require(
            (o.family == Family.THREAD) == (o.thread is not None),
            "THREAD",
            o.id,
            "Specify threading dimensions for thread toolpaths only",
        )
        require(
            o.peck >= 0 and o.step >= 0, "STEP", o.id, "Peck and width step must be nonnegative"
        )
        require(
            not o.rough_peck
            or (o.family == Family.PROFILE and o.rough is not None and o.rough_peck > 1e-7),
            "ROUGH_PECK",
            o.id,
            "Choose a positive peck length for profile roughing only",
        )
        blade = o.family in (Family.GROOVE, Family.RELIEF, Family.PART)
        require(
            isinstance(o.groove_finish, GrooveFinish)
            and (
                o.groove_finish == GrooveFinish.PATTERN
                or (o.family in (Family.GROOVE, Family.RELIEF) and o.finish is not None)
            ),
            "GROOVE_FINISH",
            o.id,
            "Groove finish requires an enabled groove or relief finisher",
        )
        widths = (o.step, o.step_percent, o.overlap, o.plunges)
        require(
            o.rough is not None
            or o.groove_finish == GrooveFinish.PATTERN
            or not (any(widths) or o.peck or o.chip_break),
            "GROOVE_SPACING",
            o.id,
            "Pecks and spacing apply only to the groove pattern",
        )
        require(
            o.part_stop is None
            or (o.family == Family.PART and isfinite(o.part_stop) and o.part_stop >= 0),
            "PART_STOP",
            o.id,
            "Stop diameter requires parting and a nonnegative diameter",
        )
        require(
            o.family != Family.PART or (not any(widths) and o.grooving == Grooving.PLUNGE),
            "PART_WIDTH",
            o.id,
            "Parting uses one blade track per stage. Use Groove for multiple stations.",
        )
        require(
            min(widths) >= 0
            and o.step_percent <= 100
            and type(o.plunges) is int
            and sum(x > 0 for x in widths) <= 1
            and (not any(widths) or (blade and o.grooving != Grooving.TRAVERSE)),
            "WIDTH",
            o.id,
            "Choose one spacing method for plunge or staggered grooves",
        )
        require(
            not o.chip_break
            or (blade and o.grooving != Grooving.TRAVERSE and 0 < o.chip_break < o.peck),
            "BREAK",
            o.id,
            "Chip break requires a plunge and a withdrawal shorter than the peck",
        )
        require(
            o.family != Family.PART or o == job.operations[-1], "PART", o.id, "Place parting last"
        )
        require(o.profile in profiles, "PROFILE_REF", o.id, "Missing profile")
        require(
            o.family == Family.BLOCK or o.rough or o.finish, "STAGE", o.id, "Enable rough or finish"
        )
        require(
            o.leave_dia >= 0 and o.spring >= 0 and o.finish_passes > 0,
            "LEAVE",
            o.id,
            "Invalid finish settings",
        )
        require(
            not o.allow_corrections
            or (o.family == Family.PROFILE and o.rough and o.count and o.cleanup),
            "CORRECTIONS",
            o.id,
            "Corrective layer permission requires counted profile roughing with cleanup",
        )
        if o.rough:
            require(
                (o.doc is None) != (o.count is None)
                and (o.doc if o.doc is not None else o.count) > 0,
                "SCHEDULE",
                o.id,
                "Choose positive DOC or count",
            )
        for c in (o.rough, o.finish):
            if c:
                require(
                    c.tool in catalog and c.feed > 0 and c.rpm > 0,
                    "CUTTING",
                    o.id,
                    "Missing program tool or nonpositive cutting data",
                )
        for refs in (o.zones, o.finish_edges):
            if refs is not None:
                require(
                    refs and len(set(refs)) == len(refs),
                    "SELECTION",
                    o.id,
                    "Empty or duplicate selection",
                )
        if o.finish_edges is not None:
            require(
                o.family == Family.PROFILE
                and o.finish is not None
                and set(o.finish_edges) <= profiles.get(o.profile, set()),
                "FINISH",
                o.id,
                "Unresolved contour edge",
            )
    return tuple(errors)
