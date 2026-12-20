"""Compare offscreen Generate latency with and without prefix reuse after the same edit."""

import argparse
import itertools
import json
import sys
from dataclasses import replace
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter

from PySide6.QtCore import QEventLoop, Qt, QTimer, qVersion
from PySide6.QtWidgets import QApplication

from turning.accuracy import boundary_bound
from turning.desktop.app import Window
from turning.environment import probe
from turning.examples import center_work, manual_changes

CASES = {"center": center_work, "bushing": manual_changes}


class TimedWindow(Window):
    def ready(self):
        start = perf_counter()
        super().ready()
        self.publish_ms = (perf_counter() - start) * 1000


def generate(app, window, expected):
    """Include the event loop, plan, replay, publication and a synchronous preview grab."""
    app.processEvents()
    loop = QEventLoop()
    timer = QTimer()
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    ticks = []

    def observe():
        ticks.append(perf_counter())
        if window.worker is None:
            loop.quit()

    timer.timeout.connect(observe)
    timer.start(16)
    start = perf_counter()
    window.plan()
    worker = window.worker
    worker.finished.connect(loop.quit)
    loop.exec()
    worker.wait()
    app.processEvents()
    image = window.preview.grab()
    stop = perf_counter()
    timer.stop()
    if worker.error or worker.discard or not window.result or window.worker:
        raise RuntimeError(worker.error or "Missing Generate result")
    if worker.reused != expected or image.isNull() or not window.export_action.isEnabled():
        raise RuntimeError("Unexpected prefix length or missing preview")
    if window.code.toPlainText() != window.review.listing.text:
        raise RuntimeError("Displayed G-code differs from replay")
    times = [start, *ticks, stop]
    return {
        "elapsed_ms": (stop - start) * 1000,
        "publish_ms": window.publish_ms,
        "longest_ui_gap_ms": 1000 * max(b - a for a, b in itertools.pairwise(times)),
    }


def compare(left, right):
    a, b = left.result, right.result
    if a.job != b.job or a.stroke_ranges != b.stroke_ranges or a.strokes != b.strokes:
        raise ValueError("Stroke sequence changed")
    for key in ("listing", "evidence", "sheet"):
        if getattr(left.review, key) != getattr(right.review, key):
            raise ValueError(f"Different {key} after reuse")
    worst = 0.0
    for l, r in zip(a.stock.history, b.stock.history, strict=True):
        if l.command.path != r.command.path or l.command.label != r.command.label:
            raise ValueError("Planned motion changed")
        for x, y in ((l.before, r.before), (l.removed, r.removed), (l.after, r.after)):
            worst = max(worst, boundary_bound(x, y))
    return worst


def summary(rows):
    results = {}
    for key in rows[0]:
        values = sorted(row[key] for row in rows)
        results[key] = {"median": round(median(values), 2), "max": round(values[-1], 2)}
        if len(values) >= 20:
            results[key]["p95"] = round(values[ceil(0.95 * len(values)) - 1], 2)
    return results


def linux_memory():
    """Read current and peak process RSS in KiB outside the timed interval."""
    fields = {}
    for line in Path("/proc/self/status").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in ("VmRSS", "VmHWM"):
            amount, unit = value.split()
            if unit != "kB":
                raise ValueError("Unexpected process memory units")
            fields[key] = int(amount)
    return {"resident_kib": fields["VmRSS"], "peak_kib": fields["VmHWM"]}


def measure(app, name, repeats, memory=False):
    job = CASES[name]()
    fresh, reused = TimedWindow(job), TimedWindow(job)
    for w in (fresh, reused):
        w.resize(1200, 780)
        w.show()
    first = generate(app, reused, 0)
    usage = [linux_memory()] if memory else []
    last = job.operations[-1]
    baseline = reused.review.evidence.draft_sha256
    rows = {"fresh": [], "resumed": []}
    worst = 0.0
    for index in range(repeats):
        rpm = last.finish.rpm + index + 1
        edit = replace(last, finish=replace(last.finish, rpm=rpm))
        revised = replace(job, operations=(*job.operations[:-1], edit))
        order = [("fresh", fresh, 0), ("resumed", reused, len(job.operations) - 1)]
        if index % 2:
            order.reverse()
        for key, w, n in order:
            w.revise(revised)
            if w is fresh:
                w.prefix = None
            rows[key].append(generate(app, w, n))
        worst = max(worst, compare(fresh, reused))
        digest = reused.review.evidence.draft_sha256
        if digest == baseline:
            raise ValueError("RPM edit missing from draft")
        baseline = digest
        if memory:
            usage.append(linux_memory())
        print(name, index + 1, flush=True, file=sys.stderr)
    for w in (fresh, reused):
        w.hide()
        w.deleteLater()
    return {
        "initial_ms": round(first["elapsed_ms"], 2),
        "operations": len(job.operations),
        "moves": reused.review.evidence.movement_count,
        "max_boundary_mm": worst,
        "samples": repeats,
        **({"process_memory": usage} if memory else {}),
        **{key: summary(values) for key, values in rows.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES))
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument(
        "--memory", action="store_true", help="record Linux process RSS after each pair"
    )
    args = parser.parse_args()
    if args.memory and not sys.platform.startswith("linux"):
        parser.error("--memory requires Linux procfs")
    if not 1 <= args.samples <= 100:
        parser.error("Choose 1 to 100 samples")
    app = QApplication(["regeneration", "-platform", "offscreen"])
    data = {"environment": probe(), "qt": qVersion(), "platform": app.platformName()}
    for case in [args.case] if args.case else CASES:
        data[case] = measure(app, case, args.samples, args.memory)
    print(json.dumps(data, indent=2))
