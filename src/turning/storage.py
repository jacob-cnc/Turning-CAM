"""Closed schema. No dynamic imports, executable data or legacy migration."""

import json
import math
import os
import stat
import tempfile
from dataclasses import is_dataclass
from enum import StrEnum
from functools import cache
from hashlib import sha256
from pathlib import Path
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from .domain import Block, GrooveFinish, Job, Motion, Operation, Thread, Tool, Vertex, issues


@cache
def _schema(cls):
    return get_type_hints(cls)


def _convert(t, v, where, reading):
    origin = get_origin(t)
    if origin is UnionType:
        x, none = get_args(t)
        if none is not type(None):
            raise TypeError("Unsupported union")
        return None if v is None else _convert(x, v, where, reading)
    if origin is tuple:
        if type(v) is not (list if reading else tuple):
            raise ValueError(f"{where} requires an array")
        tp = get_args(t)[0]
        parts = [_convert(tp, x, f"{where}[{i}]", reading) for i, x in enumerate(v)]
        return tuple(parts) if reading else parts
    if is_dataclass(t):
        spec = _schema(t)
        if reading:
            # Preserve earlier alpha jobs without opting them into new motion.
            if t is Tool and type(v) is dict:
                v = {
                    "shoulder_to_tip": 0,
                    "first_cut_min": None,
                    "first_cut_max": None,
                    "cutting_arcs": 15,
                    "tap_pitch": 0,
                    "tap_pilot": 0,
                    "tap_lead": 0,
                    "tap_left": False,
                    **v,
                }
            if t is Thread and type(v) is dict:
                v = {"shoulder_z": None, "shoulder_clearance": 0.254, **v}
            if t is Vertex and type(v) is dict:
                v = {"corner": None, **v}
            if t is Block and type(v) is dict:
                v = {"event": None, "keep_incoming": False, **v}
            if t is Job and type(v) is dict:
                v = {
                    "limits": None,
                    "chuck_z": None,
                    "change_position": None,
                    "changes": [],
                    "park": None,
                    **v,
                }
            if t is Motion and type(v) is dict:
                v = {"air_only": False, "chip_pause": False, **v}
            if t is Operation and type(v) is dict:
                v = {
                    "rough_zone_order": [],
                    "front_to_back": False,
                    "rough_peck": 0,
                    "trim_cleanup": False,
                    "tap_reserve": 0,
                    "allow_corrections": False,
                    "groove_finish": GrooveFinish.PATTERN.value,
                    **v,
                }
            if type(v) is not dict or set(v) != set(spec):
                raise ValueError(f"{where} fields do not match schema 1")
        elif type(v) is not t:
            raise ValueError(f"Expected {t.__name__} at {where}")
        values = {
            k: _convert(tp, v[k] if reading else getattr(v, k), where + "." + k, reading)
            for k, tp in spec.items()
        }
        if not reading and t is Tool and not v.shoulder_to_tip:
            values.pop("shoulder_to_tip")
        if not reading and t is Thread and v.shoulder_z is None and v.shoulder_clearance == .254:
            values.pop("shoulder_z")
            values.pop("shoulder_clearance")
        if not reading and t is Operation and not v.rough_zone_order:
            values.pop("rough_zone_order")
        if not reading and t is Operation and not v.front_to_back:
            values.pop("front_to_back")
        if not reading and t is Tool and v.first_cut_min is None and v.first_cut_max is None:
            values.pop("first_cut_min")
            values.pop("first_cut_max")
        if not reading and t is Motion and not v.chip_pause:
            values.pop("chip_pause")
        if not reading and t is Operation and not v.rough_peck:
            values.pop("rough_peck")
        if not reading and t is Operation and not v.trim_cleanup:
            values.pop("trim_cleanup")
        if not reading and t is Vertex and v.corner is None:
            values.pop("corner")
        return t(**values) if reading else values
    if issubclass(t, StrEnum):
        if reading:
            return t(v)
        if type(v) is not t:
            raise ValueError(f"{where} invalid enum")
        return v.value
    if t is float and type(v) in (int, float):
        try:
            number = float(v)
        except OverflowError as exc:
            raise ValueError(f"Invalid {where}") from exc
        if math.isfinite(number):
            return number
    if type(v) is t and t in (str, bool, int):
        return v
    raise ValueError(f"Invalid {where}")


def _unique(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key {k}")
        out[k] = v
    return out


def checked(job):
    problems = issues(job)
    if problems:
        raise ValueError("; ".join(f"{v.source} {v.code} {v.reason}" for v in problems))
    return job


def validated_fields(job: Job) -> dict:
    """One input contract for files, desktop edits and direct planner calls."""
    raw = _convert(Job, job, "job", False)
    checked(job)
    return raw


def dumps(job: Job) -> str:
    raw = validated_fields(job)
    if job.limits is None:
        raw.pop("limits")
    return json.dumps(raw, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def loads(data: str) -> Job:
    return checked(_convert(Job, json.loads(data, object_pairs_hook=_unique), "job", True))


def regular_bytes(path: Path) -> bytes:
    """Read a disk file. Refuse special devices and avoid waiting on a FIFO."""
    if not stat.S_ISREG(path.stat().st_mode):
        raise OSError(f"Choose a regular file: {path}")

    def opener(name, flags):
        # The path could change to a pipe between stat and open.
        return os.open(name, flags | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise OSError(f"Choose a regular file: {path}")
        return source.read()


def regular_text(path: Path, encoding: str) -> str:
    """Use the same universal line endings as Path.read_text."""
    return regular_bytes(path).decode(encoding).replace("\r\n", "\n").replace("\r", "\n")


def check_destination(path: Path):
    try:
        previous = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(previous.st_mode):
        raise ValueError("Destination is a symbolic link. Choose another name.")
    if not stat.S_ISREG(previous.st_mode):
        raise ValueError("Choose a regular file as the destination.")
    return previous


def save(path: Path, job: Job, *, expected: str | None = None):
    content = dumps(job).encode("utf8")
    previous = check_destination(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(content)
            if os.name == "posix" and previous:
                # Copy only ordinary access bits, never setuid/setgid or sticky bits.
                handle.flush()
                os.fchmod(handle.fileno(), previous.st_mode & 0o777)
        current = check_destination(path)
        if expected is not None and (
            current is None or sha256(regular_bytes(path)).hexdigest() != expected
        ):
            raise ValueError(
                "Project moved or changed on disk. Reopen it or use Save as to keep a separate copy."
            )
        os.replace(tmp, path)
        return sha256(content).hexdigest()
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
