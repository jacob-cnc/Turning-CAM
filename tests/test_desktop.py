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


def test_arc_choices(desktop):
    app, instance = desktop
    import math

    from turning.desktop.arcs import Selector
    from turning.geometry import arc_solutions

    w = app.Window()
    choices = arc_solutions(3j, -3 + 4j, 2)
    assert len(choices) == 4 and sum(abs(c.sweep) > math.pi for c in choices) == 2
    assert len(arc_solutions(0, 2, 1)) == 2
    with pytest.raises(ValueError):
        arc_solutions(0, 2, 0.99)
    dlg = Selector(w, choices, w.job.units)
    dlg.show()
    instance.processEvents()
    for view, _ in dlg.views:
        assert (
            view.viewport()
            .rect()
            .contains(view.mapFromScene(view.scene().itemsBoundingRect()).boundingRect())
        )
    dlg.pick(choices[1])
    assert dlg.choice == choices[1]
    e = app.Editor(w, w.job, "profiles", 0)
    assert e.grid.rowCount() == len(w.job.profiles[0].vertices)


def test_blade_controls(desktop):
    from turning.examples import face_groove

    app, _ = desktop
    w = app.Window()
    j = face_groove()
    editor = app.Editor(w, j, "operations", 0)
    assert editor.build() == j
    c = editor.form.controls
    c["spacing"].setCurrentText("Blade width %")
    c["step_percent"].setText("75")
    c["chip_break"].setText("0.2")
    op = editor.build().operations[0]
    assert op.step_percent == 75 and op.chip_break == 0.2
    c["step_percent"].setText("unfinished")
    c["spacing"].setCurrentText("Plunge count")
    c["plunges"].setText("4")
    op = editor.build().operations[0]
    assert op.plunges == 4 and not op.step_percent
    c["grooving"].setCurrentText("traverse")
    op = editor.build().operations[0]
    assert not op.plunges and not op.chip_break


def test_part_editor(desktop):
    from turning.examples import stepped

    app, _ = desktop
    w = app.Window()
    j = stepped()
    e = app.Editor(w, j, "operations", len(j.operations) - 1)
    assert "Retained face Z-32" in e.kerf.text()
    assert "Q6 program Z-33.5" in e.kerf.text()
    assert e.build() == j
    e.form.controls["part_stop"].setText("12")
    assert e.build().operations[-1].part_stop == 12
    e.form.controls["part_stop"].setText("9")
    assert "outside" in e.kerf.text()
    with pytest.raises(ValueError, match="outside"):
        e.build()
    e.form.controls["part_stop"].setText("12")
    modified = e.build()
    edit = app.Editor(w, modified, "operations", len(j.operations) - 1)
    edit.form.controls["part_stop"].clear()
    assert edit.build() == j
