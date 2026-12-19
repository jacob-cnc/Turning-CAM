"""Sample display cost offscreen using a fixed number of slider updates per job."""

import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter

from PySide6.QtCore import QPointF, qVersion
from PySide6.QtWidgets import QApplication

from turning import kernel as k
from turning.desktop.app import Window
from turning.desktop.scene import section, xy
from turning.examples import journal, split_relief, stepped, twin_start


def compare(w):
    """Independent frame positions, including cuts shorter than a timer tick."""
    view = w.preview
    mismatch = []
    for i, record in enumerate(w.result.stock.history):
        view.frame(w.result, i, 0.5, playing=True)
        if view.tool_items[0].pos() != xy(record.command.path.point(0.5)):
            raise RuntimeError(f"Wrong tool position at move {i + 1}")
        mask = view.stock_item.path()
        view.frame(w.result, i, 0.5)
        ref = view.stock_item.path()
        if not k.faces(record.removed):
            if ref != mask:
                raise RuntimeError(f"Display changed stock in air at move {i + 1}")
            continue
        b = section(record.removed).boundingRect()
        count = 0
        for x in range(32):
            for y in range(32):
                point = QPointF(
                    b.left() + (x + 0.5) * b.width() / 32, b.top() + (y + 0.5) * b.height() / 32
                )
                count += mask.contains(point) != ref.contains(point)
        mismatch.append(count)
    return {
        "cut_midpoints": len(mismatch),
        "different_samples": sum(mismatch),
        "max_per_cut": max(mismatch, default=0),
    }


def sample(app, job, count=240):
    w = Window(job)
    w.show()
    app.processEvents()
    w.plan()
    try:
        worker = w.worker
        worker.wait()
        app.processEvents()
        if worker.error or not w.result or not w.export_action.isEnabled():
            raise RuntimeError(worker.error or "Generation did not finish")
        if count == 0:
            if job.operations[0].internal and "split at center" not in w.sheet.toPlainText():
                raise RuntimeError("ID relief finish not in setup")
            return {"moves": len(w.times), "comparison": compare(w)}
        # The normal slider slot chooses the moving mask while the timer is active.
        # Supply deterministic sample positions without any automatic intervening ticks.
        w.timer.start(600_000)
        costs = []
        for i in range(1, count + 1):
            start = perf_counter()
            w.slider.setValue(i * 100000 // count)
            app.processEvents()
            costs.append(1000 * (perf_counter() - start))
            if not w.timer.isActive() or not w.preview.stock_item.isVisible():
                raise RuntimeError(w.statusBar().currentMessage())
        w.pause()
        return {
            "moves": len(w.times),
            "comparison": compare(w),
            "nominal_seconds": w.times[-1],
            "samples": len(costs),
            "median_ms": median(costs),
            "p95_ms": sorted(costs)[ceil(0.95 * count) - 1],
            "max_ms": max(costs),
            "over_24_ms": sum(t > 24 for t in costs),
        }
    finally:
        w.close()


if __name__ == "__main__":
    import argparse
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--midpoints", action="store_true", help="Check journal and ID split relief without timing"
    )
    options = parser.parse_args()

    if Path("C:/Windows/Fonts").exists():
        os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    application = QApplication(["preview-cost", "-platform", "offscreen"])
    if options.midpoints:
        records = {
            name: sample(application, job, 0)
            for name, job in (("journal", journal()), ("id_relief", split_relief(True)))
        }
    else:
        records = {
            example.__name__: sample(application, example())
            for example in (journal, stepped, twin_start)
        }
    print(
        json.dumps(
            {
                "qt": qVersion(),
                "platform": application.platformName(),
                "samples": records,
            },
            indent=2,
        )
    )
