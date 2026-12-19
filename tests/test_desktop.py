import os
from dataclasses import replace
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def desktop():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if Path("C:/Windows/Fonts").exists():
        os.environ["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
    pytest.importorskip("PySide6")
    from turning.desktop import app

    instance = app.QApplication.instance() or app.QApplication([])
    return app, instance


def test_forms(desktop):
    app, _instance = desktop
    w = app.Window()
    for j in (app.journal(), app.bushing()):
        for key in ["stock", "profiles", "tools", "operations"]:
            for i in range(1 if key == "stock" else len(getattr(j, key))):
                e = app.Editor(w, j, key, i)
                assert e.build() == j
    t = app.Editor(w, w.job, "tools", 0)
    t.form.controls["number"].setText("7")
    t.apply()
    assert t.result_job.operations[0].rough.tool == 7
    w.modify("tools", 0, "duplicate")
    w.modify("profiles", 0, "duplicate")
    w.modify("profiles", 1, "operation")
    assert len(w.job.operations) == 2
    w.modify("operations", 1, "earlier")
    assert w.job.operations[0].profile == w.job.profiles[1].id
    w.undo()
    w.redo()
    assert w.job.operations[0].profile == w.job.profiles[1].id


def test_review_invalidation(desktop):
    app, instance = desktop
    w = app.Window()
    w.show()
    instance.processEvents()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and "G3" in w.code.toPlainText()
    w.slider.setValue(50341)
    w.ids.trigger()
    p = w.job.profiles[0]
    w.revise(replace(w.job, profiles=(replace(p, divisions=()),)))
    assert not w.result and not w.slider.isEnabled() and not w.sheet.toPlainText()
    w.undo()
    assert w.job == app.journal() and not w.result
    w.plan()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert not w.result and not w.code.toPlainText()
    w.close()
