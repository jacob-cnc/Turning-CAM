"""Cooperative checks in the calling context only. No Qt dependency in the planner."""

from collections.abc import Callable
from concurrent.futures import CancelledError
from contextlib import contextmanager
from contextvars import ContextVar

_requested: ContextVar[Callable[[], bool] | None] = ContextVar("turning_cancel", default=None)


def checkpoint():
    stop = _requested.get()
    if stop is not None and stop():
        raise CancelledError()


@contextmanager
def cancellable(requested):
    token = _requested.set(requested)
    try:
        checkpoint()
        yield
        checkpoint()
    finally:
        _requested.reset(token)
