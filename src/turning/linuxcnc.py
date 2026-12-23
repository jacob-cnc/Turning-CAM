"""Small read-only subset of the LinuxCNC INI. Never follows includes or runs a controller."""

import re
from dataclasses import dataclass
from hashlib import sha256
from math import isfinite


@dataclass(frozen=True, slots=True)
class Limits:
    source_sha256: str
    version: str
    linear_units: str
    x_mm_s: float | None
    z_mm_s: float | None
    path_mm_s: float | None
    forward_rpm: float | None
    reverse_rpm: float | None

    def __post_init__(self):
        if not re.fullmatch("[a-f0-9]{64}", self.source_sha256) or self.linear_units not in (
            "mm",
            "inch",
        ):
            raise ValueError("Invalid LinuxCNC configuration digest or units")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+~:_-]{0,63}", self.version):
            raise ValueError("Use a LinuxCNC version identifier or unknown")
        speeds = (self.x_mm_s, self.z_mm_s, self.path_mm_s)
        if any(v is not None and (not isfinite(v) or v <= 0) for v in speeds):
            raise ValueError("Axis and path rates must be positive")
        if any(
            v is not None and (not isfinite(v) or v < 0)
            for v in (self.forward_rpm, self.reverse_rpm)
        ):
            raise ValueError("Spindle limits must be nonnegative")
        if all(v is None for v in (*speeds, self.forward_rpm, self.reverse_rpm)):
            raise ValueError("No explicit X, Z, coordinated or spindle velocity limits found")

    def describe(self):
        def show(v):
            return "unknown" if v is None else f"{v:.9g}"

        return (
            f"LinuxCNC {self.version} · INI {self.source_sha256[:12]} · machine units {self.linear_units}\n"
            f"Configured mm/s   X radial {show(self.x_mm_s)}   Z {show(self.z_mm_s)}   Path {show(self.path_mm_s)}\n"
            f"Spindle rpm   Forward {show(self.forward_rpm)}   Reverse {show(self.reverse_rpm)}"
        )


def read_ini(path, version="unknown"):
    raw = path.read_bytes()
    fields = {
        "TRAJ": {"LINEAR_UNITS", "MAX_LINEAR_VELOCITY", "COORDINATES"},
        "AXIS_X": {"MAX_VELOCITY"},
        "AXIS_Z": {"MAX_VELOCITY"},
        "SPINDLE_0": {"MAX_FORWARD_VELOCITY", "MAX_REVERSE_VELOCITY"},
    }
    section = None
    values = {}
    for number, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        line = line.strip()
        if re.match(r"#\s*include\b", line, re.IGNORECASE):
            raise ValueError(
                f"INI line {number} includes another file. Review a self-contained copy instead."
            )
        if not line or line.startswith(("#", ";")):
            continue
        if line.endswith("\\"):
            raise ValueError(f"Unsupported INI continuation at line {number}")
        if line.startswith("["):
            match = re.fullmatch(r"\[([^\[\]]+)\]", line)
            if not match:
                raise ValueError(f"Unclear INI section at line {number}")
            section = match[1].strip().upper()
            continue
        key, sep, value = line.partition("=")
        key = key.strip().upper()
        if key not in fields.get(section, ()):
            continue
        if not sep or (section, key) in values:
            raise ValueError(f"Invalid or repeated [{section}] {key} at line {number}")
        values[section, key] = value.strip()
    units = values.get(("TRAJ", "LINEAR_UNITS"), "").lower()
    if units not in ("mm", "inch"):
        raise ValueError("Expected [TRAJ] LINEAR_UNITS = mm or inch")
    coords = values.get(("TRAJ", "COORDINATES"))
    if coords is not None and not set("XZ") <= set(coords.upper()):
        raise ValueError("The selected configuration must include X and Z")
    scale = 25.4 if units == "inch" else 1.0

    def rate(section, key="MAX_VELOCITY"):
        field = values.get((section, key))
        if field is None:
            return None
        if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", field):
            raise ValueError(f"Expected a literal velocity in [{section}] {key}")
        value = float(field)
        return value if section == "SPINDLE_0" else value * scale

    forward = rate("SPINDLE_0", "MAX_FORWARD_VELOCITY")
    reverse = rate("SPINDLE_0", "MAX_REVERSE_VELOCITY")
    return Limits(
        sha256(raw).hexdigest(),
        version,
        units,
        rate("AXIS_X"),
        rate("AXIS_Z"),
        rate("TRAJ", "MAX_LINEAR_VELOCITY"),
        forward,
        forward if reverse is None else abs(reverse),
    )
