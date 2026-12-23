from concurrent.futures import CancelledError, ThreadPoolExecutor

import pytest

from turning import kernel as k
from turning.cancellation import cancellable, checkpoint
from turning.examples import journal
from turning.planner import generate
from turning.post import draft
from turning.replay import replay


def test_interrupt_is_local_and_resets_after_unwind():
    stopped = False
    with pytest.raises(CancelledError), cancellable(lambda: stopped):
        stopped = True
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(checkpoint).result() is None
        k.common(k.box(0, 0, 2, 2), k.box(1, 1, 3, 3))
    checkpoint()


def test_post_and_replay_can_be_interrupted():
    result = generate(journal())
    listing = draft(result)
    for run in (lambda: draft(result), lambda: replay(result, listing)):
        calls = 0

        def stop():
            nonlocal calls
            calls += 1
            return calls >= 4

        with pytest.raises(CancelledError), cancellable(stop):
            run()
        assert calls == 4
    assert replay(result, listing).difference_mm2 == 0
