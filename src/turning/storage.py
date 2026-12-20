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

from .domain import Block, GrooveFinish, Job, Motion, Operation, Tool, Vertex, issues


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
                    "first_cut_min": None,
                    "first_cut_max": None,
                    "cutting_arcs": 15,
                    "tap_pitch": 0,
                    "tap_pilot": 0,
                    "tap_lead": 0,
                    "tap_left": False,
                    **v,
                }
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


def save(path: Path, job: Job, *, expected: str | None = None):
    content = dumps(job).encode("utf8")
    try:
        previous = path.lstat()
    except FileNotFoundError:
        previous = None
    if previous and stat.S_ISLNK(previous.st_mode):
        raise ValueError("Project path is a symbolic link. Choose another name.")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            tmp = Path(handle.name)
            handle.write(content)
            if os.name == "posix" and previous and stat.S_ISREG(previous.st_mode):
                # Copy only ordinary access bits, never setuid/setgid or sticky bits.
                handle.flush()
                os.fchmod(handle.fileno(), previous.st_mode & 0o777)
        if expected is not None and (
            not path.is_file()
            or path.is_symlink()
            or sha256(path.read_bytes()).hexdigest() != expected
        ):
            raise ValueError(
                "Project moved or changed on disk. Reopen it or use Save as to keep a separate copy."
            )
        os.replace(tmp, path)
        return sha256(content).hexdigest()
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
