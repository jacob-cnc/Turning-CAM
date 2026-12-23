import os
from dataclasses import replace
from pathlib import Path

import pytest

from turning.planner import generate


@pytest.fixture(scope="module")
def desktop():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    if Path("C:/Windows/Fonts").exists():
        os.environ["QT_QPA_FONTDIR"] = "C:/Windows/Fonts"
    pytest.importorskip("PySide6")
    from turning.desktop import app

    instance = app.QApplication.instance() or app.QApplication([])
    return app, instance


def test_forms(desktop, monkeypatch):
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
    w.tree.setCurrentItem(w.tree.topLevelItem(2).child(1))
    monkeypatch.setattr(app.create.Start, "exec", lambda d: 1)

    def accept(d):
        d.result_job = d.build()
        return 1

    monkeypatch.setattr(app.Editor, "exec", accept)
    app.create.operation(w)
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
    assert e.grid.vertex_count() == len(w.job.profiles[0].vertices)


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


def test_operation_scope_picks(desktop):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QTabWidget

    from turning.desktop.scene import ACTIVE, FINISH, INACTIVE, xy
    from turning.storage import dumps, loads

    app, instance = desktop
    w = app.Window()
    j = app.journal()
    dlg = app.Editor(w, j, "operations", 0)
    dlg.show()
    tabs = dlg.findChild(QTabWidget)
    coverage = dlg.coverage
    zones, edges = coverage.maps
    z, e = coverage.forms

    def pick(view, point):
        tabs.setCurrentIndex(3 if view is zones else 4)
        instance.processEvents()
        pixel = view.mapFromScene(xy(point))
        assert view.viewport().rect().contains(pixel)
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pixel)
        instance.processEvents()

    pick(zones, -3 + 4j)
    key = coverage.owners["J"]
    assert dlg.build().operations[0].zones == (key,)
    assert z.readers[key]() and not z.readers["all"]()
    assert e.readers["edge:J"]() and not e.readers["edge:D"]()
    assert zones.zones[key].brush().color().name() == ACTIVE
    assert edges.edges["J"].pen().color().name() == FINISH
    pick(edges, -6.35 + 3.175j)
    assert dlg.build().operations[0].finish_edges is None
    pick(edges, -10 + 3.175j)
    assert coverage.conflicts == {"D"}
    assert "outside" in coverage.labels[1].text()
    with pytest.raises(ValueError, match="permission"):
        dlg.build()
    z.controls[coverage.owners["D"]].click()
    assert not coverage.conflicts
    pick(edges, -3 + 3.175j)
    result = loads(dumps(dlg.build()))
    assert result.operations[0].finish_edges == ("J", "D")
    assert set(result.operations[0].zones) == {key, coverage.owners["D"]}
    dlg.reject()
    assert w.job == j and dlg.result_job is None
    w.revise(result)
    w.tree.setCurrentItem(w.tree.topLevelItem(3).child(0))
    items = w.preview.scene().items()
    assert len([x for x in items if x.toolTip().startswith("Requested finish")]) == 2
    assert {x.brush().color().name() for x in items if x.data(0)} == {ACTIVE, INACTIVE}
    w.tree.setCurrentItem(w.tree.topLevelItem(2).child(0))
    assert not any(x.toolTip().startswith("Requested finish") for x in w.preview.scene().items())
    w.undo()
    assert w.job == w.saved
    w.close()


def test_pick_true_arc_after_zoom(desktop):
    from PySide6.QtWidgets import QTabWidget

    from turning.desktop.scene import xy
    from turning.examples import stepped
    from turning.geometry import incoming

    app, instance = desktop
    j = stepped()
    idx = next(i for i, op in enumerate(j.operations) if op.name == "OD lip")
    p = next(p for p in j.profiles if p.id == j.operations[idx].profile)
    curve = incoming(p, 1)
    w = app.Window()
    dlg = app.Editor(w, j, "operations", idx)
    dlg.findChild(QTabWidget).setCurrentIndex(4)
    dlg.show()
    instance.processEvents()
    view = dlg.coverage.maps[1]
    view.scale(1.7, 1.7)
    view.centerOn(xy(curve.point(0.5)))
    assert view.hit(view.mapFromScene(xy(curve.point(0.5)))) == p.vertices[1].id
    assert view.hit(view.mapFromScene(xy((curve.a + curve.b) / 2))) is None
    dlg.reject()


def test_inspect_success_error_cancel(desktop):
    from turning import kernel as k
    from turning.geometry import resolve

    app, instance = desktop
    w = app.Window()
    w.show()
    instance.processEvents()
    j = w.job
    m = resolve(j.profiles[0]).contour_owners()
    op = j.operations[0]
    cap = replace(op, name="Cap", id="cap", zones=(m["C"],))
    land = replace(op, name="Land", face=False, zones=(m["J"], m["D"]), finish_edges=("J", "D"))

    def run():
        w.plan()
        worker = w.worker
        assert worker.wait(30000)
        instance.processEvents()
        return worker

    w.revise(replace(j, operations=(cap, land)))
    review = w.inspection
    run()
    assert len(review.records) == 2 and w.export_action.isEnabled()
    assert k.area(review.records["cap"][0]) > k.area(review.records[op.id][0])
    assert not review.zoom.isEnabled()
    w.tree.setCurrentItem(w.tree.topLevelItem(3).child(1))
    assert review.choice.currentData() == op.id
    w.plan()
    assert not review.records and not w.result and not w.export_action.isEnabled()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert not w.result and not w.code.toPlainText() and not w.times

    partial = replace(cap, finish_edges=("C",))
    w.revise(replace(j, operations=(partial,)))
    run()
    assert review.zoom.isEnabled() and "Section bounds" in review.info.text()
    cap_end = review.records["cap"][0]
    w.revise(replace(j, operations=(partial, land)))
    assert not review.records
    diagnostic = run().diagnostic
    assert w.tabs.currentWidget() == review and not w.result
    assert not w.export_action.isEnabled() and not w.slider.isEnabled()
    assert not w.code.toPlainText() and not w.sheet.toPlainText()
    assert diagnostic.operation == op.id and diagnostic.tool == 1
    assert k.symmetric_area(diagnostic.stock, cap_end) < 1e-7
    assert k.faces(diagnostic.witness)
    assert "Outside stage permission" in review.info.text()
    assert "Land" in review.choice.currentText()
    original = review.view.transform().m11()
    review.zoom.click()
    assert review.view.transform().m11() > original
    assert list(review.records) == ["cap"] and review.choice.count() == 2
    review.choice.setCurrentIndex(0)
    assert "Partial plan" in review.choice.currentText()
    assert "Section bounds" in review.info.text()
    assert k.symmetric_area(review.records["cap"][0], cap_end) < 1e-7
    review.choice.setCurrentIndex(1)
    assert "Outside stage permission" in review.info.text() and review.zoom.isEnabled()
    assert not w.export_action.isEnabled() and not w.times and not w.result
    w.undo()
    assert not review.records and review.failure is None
    assert not review.zoom.isEnabled() and not review.view.scene().items()
    w.undo()
    w.undo()
    assert w.job == w.saved
    w.close()


def test_radial_doc_editor(desktop):
    from turning.domain import Strategy
    from turning.examples import recesses

    app, _ = desktop
    w = app.Window()
    e = app.Editor(w, recesses(True), "operations", 0)
    f = e.form
    assert e.radial_note.isHidden()
    f.controls["strategy"].setCurrentText("X")
    assert not e.radial_note.isHidden()
    assert e.stages[0].labelForField(f.controls["doc"]).text() == "Axial DOC"
    assert e.build().operations[0].strategy == Strategy.X


def test_corrective_layer_consent(desktop):
    from turning.examples import recesses

    app, _ = desktop
    w = app.Window()
    e = app.Editor(w, recesses(), "operations", 0)
    f = e.form.controls
    f["strategy"].setCurrentText("contour")
    assert "allow_corrections" not in f
    f["counted"].click()
    f["count"].setText("5")
    assert f["cleanup"].isHidden()
    assert not e.build().operations[0].allow_corrections
    e.by_depth.click()
    assert not f["cleanup"].isHidden()


def test_snapshot_session_and_batch_recovery(desktop, tmp_path, monkeypatch):
    from turning.catalog import decode, write_snapshot
    from turning.desktop.exchange import Exchange

    app, instance = desktop
    w = app.Window()
    initial = w.job
    path = tmp_path / "machine.json"
    tools = app.stepped().tools
    write_snapshot(path, tools)
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(Exchange, "exec", lambda self: 0)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    before = w.sheet.toPlainText()
    listing = w.code.toPlainText()
    w.load_snapshot()
    assert w.job == initial and w.result and w.export_action.isEnabled()
    assert "machine.json" in w.sheet.toPlainText() and "T1   Check" in w.sheet.toPlainText()
    assert w.tree.topLevelItem(1).child(0).text(0).startswith("!")
    assert listing == w.code.toPlainText()

    def choose(dlg):
        assert not dlg.confirm.isEnabled()
        assert dlg.details.item(0, 0).text() == "Kind"
        assert dlg.details.item(1, 1).text().endswith(" in")
        dlg.fill()
        assert not dlg.numbers[1].text()
        for bad in ("1", "2", "0", "T7"):
            dlg.numbers[1].setText(bad)
            assert not dlg.confirm.isEnabled()
            assert dlg.result_data is None
        dlg.numbers[1].setText("7")
        assert dlg.confirm.isEnabled()
        return 1

    monkeypatch.setattr(Exchange, "exec", choose)
    w.exchange(False)
    assert not w.result and not w.export_action.isEnabled()
    assert w.job.tools[0] == initial.tools[0]
    assert w.job.operations == initial.operations
    assert tuple(t.number for t in w.job.tools) == (1, 7, 2, 3, 4, 5)
    w.undo()
    assert w.job == initial
    w.redo()
    assert len(w.job.tools) == 6
    w.undo()
    saved = tmp_path / "new.json"
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *a: (str(saved), ""))

    def outward(dlg):
        dlg.numbers[1].setText("8")
        return 1

    monkeypatch.setattr(Exchange, "exec", outward)
    w.exchange(True)
    assert decode(saved.read_text(encoding="utf8")) == (*tools, replace(initial.tools[0], number=8))
    assert decode(path.read_text(encoding="utf8")) == tools and w.job == initial
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert "machine.json" in w.sheet.toPlainText()
    w.disconnect_snapshot()
    assert w.sheet.toPlainText() == before
    assert w.result and w.code.toPlainText() == listing


def test_append_conflict_and_undo(desktop, tmp_path, monkeypatch):
    from turning.desktop.exchange import Exchange

    app, _ = desktop
    w = app.Window()
    initial = w.job
    incoming = replace(initial, tools=(replace(initial.tools[0], nose=0.4),))
    path = tmp_path / "append.json"
    app.save(path, incoming)
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(Exchange, "exec", lambda self: 0)
    w.append()
    assert w.job == initial and not w.undo_stack

    def accept(dlg):
        dlg.numbers[1].setText("7")
        return 1

    monkeypatch.setattr(Exchange, "exec", accept)
    w.append()
    assert [op.rough.tool for op in w.job.operations] == [1, 7]
    assert w.job.tools[1].nose == 0.4
    w.undo()
    assert w.job == initial


def test_block_without_dummy_tool(desktop):
    from turning.catalog import advisories
    from turning.domain import Block, Family

    app, _ = desktop
    w = app.Window()
    j = w.job
    block = replace(
        j.operations[0], family=Family.BLOCK, block=Block("M0", j.units), rough=None, finish=None
    )
    job = replace(j, operations=(block,), tools=())
    w.revise(job)
    assert not advisories(job, ())
    result = app.Editor(w, job, "operations", 0).build()
    assert result.operations[0].rough is result.operations[0].finish is None
    assert generate(result).events[0][-1] == "M0"


def test_offline_project_launch_and_snapshot_reload(desktop, tmp_path, monkeypatch):
    from turning.catalog import write_snapshot

    app, _ = desktop
    job = app.stepped()
    p = tmp_path / "stepped part.json"
    catalog = tmp_path / "lathe tools.json"
    app.save(p, job)
    write_snapshot(catalog, job.tools[:1])
    args = [str(p), "--catalog", str(catalog)]
    loaded, reference, machine_path = app.startup(args)
    assert machine_path is None
    w = app.Window(loaded)
    w.attach_snapshot(reference)
    assert w.job == w.saved == job and not w.undo_stack
    assert w.worker is w.result is None
    assert "to check" in w.tree.topLevelItem(1).text(0)
    snap = w.snapshot
    warnings = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda _p, title, msg: warnings.append(title))
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *a: (str(catalog), ""))
    w.save_file()
    assert warnings == ["Save failed"]
    assert catalog.read_text(encoding="utf8") != p.read_text(encoding="utf8")
    invalid = tmp_path / "invalid.json"
    invalid.write_text("{}", encoding="utf8")
    w.attach_snapshot(invalid)
    assert w.snapshot == snap and warnings[-1] == "Cannot load"
    full = tmp_path / "complete.json"
    write_snapshot(full, job.tools)
    w.attach_snapshot(full)
    assert w.snapshot != snap and "Compared" in w.tree.topLevelItem(1).text(0)
    assert w.saved == job and not w.undo_stack
    with pytest.raises(SystemExit) as error:
        app.startup([str(invalid)])
    assert error.value.code == 2


def test_scan_uses_attached_snapshot_or_project(desktop, tmp_path, monkeypatch):
    from turning.catalog import write_snapshot

    app, _ = desktop
    w = app.Window()
    tool = w.job.tools[0]
    path = tmp_path / "lathe.json"
    write_snapshot(path, (replace(tool, nose=0.4),))
    w.attach_snapshot(path)
    code = tmp_path / "sample.txt"
    code.write_text(app.draft(generate(w.job)).text, encoding="utf8")
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *a: (str(code), ""))
    messages = []
    monkeypatch.setattr(app.QMessageBox, "information", lambda _p, title, msg: messages.append(msg))
    w.check_file()
    assert "lathe.json" in messages[-1] and "T1 missing or mismatched" in messages[-1]
    edited = code.read_text(encoding="utf8").replace("T1 M6", "T9 M6")
    w.check_file(edited)
    assert "lathe.json" in messages[-1] and "selects T9" in messages[-1]
    assert "snapshot matches" in messages[-1]
    attached = w.snapshot
    path.write_text("external update")
    w.check_file()
    assert "snapshot changed on disk" in messages[-1] and "T1 missing" in messages[-1]
    path.unlink()
    w.check_file()
    assert "snapshot unavailable" in messages[-1] and "T1 missing" in messages[-1]
    assert w.snapshot is attached
    w.disconnect_snapshot()
    w.check_file(edited)
    assert "Project tools" in messages[-1] and "selects T9" in messages[-1]
    w.check_file()
    assert "Project tools" in messages[-1] and "No conflicting" in messages[-1]
    code.write_text("G20 T1 M6 ; (TC_TOOL T1 Q2 SIG00000000000000000000)", encoding="utf8")
    w.check_file()
    assert "No conflicting" in messages[-1]


def test_thread_controls(desktop, monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QTabWidget

    from turning.domain import FormType
    from turning.examples import bore_thread, tapered_thread, twin_start

    app, _ = desktop
    w = app.Window()
    for j in (bore_thread(), tapered_thread(), twin_start()):
        e = app.Editor(w, j, "operations", len(j.operations) - 1)
        assert e.build() == j
        tabs = e.findChild(QTabWidget)
        assert not tabs.isTabVisible(1) and tabs.tabText(2) == "Thread tool"
    assert "180" in e.thread_note.text() and "0.125 in/rev" in e.thread_note.text()
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *args: (20, True))
    e.tpi.click()
    assert e.build().operations[-1].finish.feed == pytest.approx(2.54)
    assert "0.1 in/rev" in e.thread_note.text()
    th = e.thread_form
    for form, angle in ((FormType.ACME, 29), (FormType.TRAPEZOID, 30), (FormType.NPT, 60)):
        th.controls["form"].setCurrentIndex(list(FormType).index(form))
        assert th.readers["angle"]() == angle
    assert th.readers["taper"]() == 0.0625
    th.controls["form"].setCurrentIndex(list(FormType).index(FormType.CUSTOM))
    th.controls["angle"].setText("52")
    assert e.build().operations[-1].thread.angle == 52


def test_prepared_taper_inspection(desktop):
    from turning.examples import tapered_thread

    app, _ = desktop
    j = tapered_thread()
    w = app.Window(j)
    result = generate(j)
    panel = w.inspection
    panel.snapshots(result, j.operations[0])
    assert "Quick Moves" in panel.info.text()
    panel.choice.setCurrentIndex(1)
    assert "Nominal stock" in panel.info.text()
    assert not panel.zoom.isEnabled()
    assert panel.records["thread"][1] is None


def test_clock_and_kernel_pause(desktop, monkeypatch):
    from turning import kernel as k
    from turning.desktop.scene import section, xy
    from turning.stock import Record

    app, instance = desktop
    w = app.Window()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    history = w.result.stock.history
    i = next(
        i for i, r in enumerate(history) if k.faces(r.removed) and r.command.path.center is not None
    )
    mid = (w.times[i - 1] + w.times[i]) / 2
    w.slider.setValue(round(100000 * mid / w.times[-1]))
    line = w.review.listing.motion_lines[i]
    block = w.review.listing.text.splitlines()[line - 1]
    assert block.startswith(("G2 ", "G3 "))
    assert w.source.text() == f"Draft L{line}   {block}"
    w.show_code.setChecked(True)
    assert w.code.textCursor().blockNumber() == line - 1
    marks = w.code.extraSelections()
    assert marks[0].cursor.block().text() == block
    w.tabs.setCurrentIndex(0)
    calls = []
    original = Record.frame

    def exact(self, t):
        calls.append(t)
        return original(self, t)

    w.paths.setCurrentText("Programmed X/Z")
    monkeypatch.setattr(Record, "frame", exact)
    now = [10.0]
    monkeypatch.setattr(app, "monotonic", lambda: now[0])
    start = w.cursor
    insert = w.preview.tool_items[0]
    w.speed.setCurrentIndex(w.speed.findData(2))
    w.toggle()
    now[0] += 0.01
    w.tick()
    assert w.cursor == pytest.approx(start + 2000 / w.times[-1])
    assert not calls
    n, f = w.timeline.locate(w.times[-1] * w.cursor / 100000)
    assert n == i
    assert w.preview.tool_items[0] is insert
    assert insert.pos() == xy(history[i].command.path.point(f))
    w.pause()
    assert calls == pytest.approx([f])
    assert w.preview.stock_item.path() == section(original(history[i], f))
    w.slider.setValue(99999)
    w.toggle()
    now[0] += 2
    w.tick()
    assert not w.timer.isActive() and w.slider.value() == 100000
    assert w.preview.stock_item.path() == section(history[-1].after)
    w.toggle()
    assert w.cursor == 0
    w.refresh()
    assert not w.timer.isActive() and w.preview.stock_item is None
    assert not w.code.extraSelections() and not w.source.text() and w.source.isHidden()
    w.close()


def test_display_mask_tracks_kernel(desktop):
    from math import pi

    from PySide6.QtCore import QPointF

    from turning import kernel as k
    from turning.center import Drill
    from turning.desktop.scene import display_sweep, section
    from turning.engagement import sweep
    from turning.tooling import mount

    app, _ = desktop
    for body in (mount(app.journal().tools[0]).insert, mount(app.bushing().tools[0]).insert):
        for motion in (
            k.Curve(0, 3 + 2j),
            k.Curve.rotate(3, 0, pi / 2),
            k.Curve.rotate(-1j, 0, -pi),
            k.Curve.rotate(0.2, 0, 1.5 * pi),
        ):
            mask = display_sweep(body, motion)
            ref = section(sweep(body, motion))
            bounds = ref.boundingRect().united(mask.boundingRect())
            missed = 0
            for i in range(60):
                for j in range(60):
                    p = QPointF(
                        bounds.left() + bounds.width() * (i + 0.5) / 60,
                        bounds.top() + bounds.height() * (j + 0.5) / 60,
                    )
                    missed += mask.contains(p) != ref.contains(p)
            # Display-only raster comparison. Paused review uses kernel geometry.
            assert missed < 18
    drill = Drill(2, 118, 12)
    c = k.Curve(1, -4)
    assert display_sweep(drill, c) == section(drill.sweep(c))


def test_failed_partial_frame_hides_old_stock_and_recovers(desktop, monkeypatch):
    from turning import kernel as k
    from turning.stock import Record

    app, instance = desktop
    w = app.Window()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    i = next(i for i, r in enumerate(w.result.stock.history) if k.faces(r.removed))
    target = (w.times[i - 1] + w.times[i]) / 2

    def fail(*_args):
        raise k.GeometryError("partial sweep")

    with monkeypatch.context() as m:
        m.setattr(Record, "frame", fail)
        w.slider.setValue(round(100000 * target / w.times[-1]))
        assert not w.preview.stock_item.isVisible()
        assert not w.preview.tool_items[0].isVisible()
        assert "partial sweep" in w.statusBar().currentMessage()
    w.slider.setValue(100000)
    assert w.preview.stock_item.isVisible()
    assert w.preview.tool_items[0].isVisible()
    w.close()


def test_groove_finish_editor(desktop):
    from turning.domain import GrooveFinish
    from turning.examples import face_groove

    app, _ = desktop
    j = face_groove()
    w = app.Window(j)
    e = app.Editor(w, j, "operations", 0)
    assert e.build() == j
    control = e.form.controls["groove_finish"]
    control.setCurrentIndex(list(GrooveFinish).index(GrooveFinish.SPLIT))
    assert e.build().operations[0].groove_finish == GrooveFinish.SPLIT
    assert "center" in e.finish_note.text()
    o = replace(j.operations[0], rough=None, peck=0, groove_finish=GrooveFinish.FLOOR)
    candidate = replace(j, operations=(o,))
    f = app.Editor(w, candidate, "operations", 0)
    assert f.build() == candidate
    assert not f.form.isRowVisible(f.form.controls["peck"])
    assert f.stages[1].isRowVisible(f.form.controls["groove_finish"])
    w.close()


def test_profile_groove_desktop_and_residual_warning(desktop):
    from turning.examples import profile_groove

    app, instance = desktop
    job = profile_groove()
    w = app.Window(job)
    for key in ["operations", "tools", "profiles"]:
        assert app.Editor(w, job, key, 0).build() == job
    editor = app.Editor(w, job, "operations", 0)
    assert editor.stages[0].isRowVisible(editor.form.controls["cleanup"])
    editor.form.controls["cleanup"].setChecked(False)
    wide = replace(editor.build(), tools=(replace(job.tools[0], width=6.1),))
    w.revise(wide)
    w.plan()
    assert w.worker.wait(60000)
    instance.processEvents()
    assert w.result and "Stock remains" in w.statusBar().currentMessage()
    assert "Stock remains" in w.sheet.toPlainText()
    w.undo()
    assert w.job == job and not w.result
    w.close()


def test_render_overlapping_plunges_and_blends(desktop):
    """Check the actual pixels. A failed Qt subtraction used to drop entire sections."""
    from PySide6.QtGui import QColor, QImage, QPainter
    from PySide6.QtWidgets import QStyleOptionGraphicsItem

    from turning.desktop.scene import section
    from turning.examples import profile_groove

    app, instance = desktop
    w = app.Window(profile_groove())
    w.plan()
    assert w.worker.wait(90000)
    instance.processEvents()
    view = w.preview

    def pixels(moving):
        view.frame(w.result, index, 0.5, playing=moving)
        image = QImage(384, 384, QImage.Format.Format_RGB32)
        image.fill(QColor("#101b26"))
        painter = QPainter(image)
        painter.scale(384 / b.width(), 384 / b.height())
        painter.translate(-b.left(), -b.top())
        view.stock_item.paint(painter, QStyleOptionGraphicsItem())
        painter.end()
        return [
            image.pixel(x, y) == QColor("#334758").rgb()
            for x in range(3, 384, 6)
            for y in range(3, 384, 6)
        ]

    h = w.result.stock.history
    arc = next(
        i
        for i, rec in enumerate(h)
        if rec.command.path.center is not None
        and abs(rec.command.path.a - rec.command.path.center) > 0.7
    )
    for index in (23, 35, arc):
        b = section(h[index].removed).boundingRect()
        assert not b.isEmpty()
        moving = pixels(True)
        paused = pixels(False)
        assert sum(a != b for a, b in zip(moving, paused, strict=True)) < 0.02 * len(paused)
        if index != arc:
            assert 0.1 * len(paused) < sum(paused) < 0.9 * len(paused)
    w.close()


def test_all_saved_jobs_editor_roundtrip(desktop):
    """Opening a tab must never commit its rounded display text."""
    app, _ = desktop
    for source in sorted((Path(__file__).resolve().parents[1] / "examples").glob("*.json")):
        if source.name == "tools.json":
            continue
        j = app.loads(source.read_text(encoding="utf8"))
        w = app.Window(j)
        for group in ("stock", "tools", "profiles", "operations"):
            for i in range(1 if group == "stock" else len(getattr(j, group))):
                e = app.Editor(w, j, group, i)
                if group == "profiles":
                    assert e.section.region is not None, source.name
                    assert set(e.section.region.zones) == set(app.resolve(j.profiles[i]).zones)
                    e.section.ids.click()
                    e.section.blank.click()
                    e.section.view.fit()
                    assert not e.grab().isNull()
                assert e.build() == j, (source.name, group, i)
        w.close()


def test_cell_precision_moves_with_row(desktop):
    from turning.desktop.edit import grid_point
    from turning.examples import tapered_thread

    app, _ = desktop
    j = tapered_thread()
    w = app.Window(j)
    e = app.Editor(w, j, "profiles", 0)
    original = j.profiles[0].vertices[1].point
    e.grid.removeRow(0)
    assert grid_point(e.grid, 0, 1, j.units) == original
    e.grid.item(0, 1).setText(".25")
    edited = grid_point(e.grid, 0, 1, j.units)
    assert edited.z == original.z and edited.r == 3.175
    quick = app.Editor(w, j, "operations", 0)
    quick.move_grid.item(0, 2).setText(".5")
    changed = quick.build().operations[0].moves[0].end
    assert changed.r == j.operations[0].moves[0].end.r
    assert changed.z == 12.7
    w.close()


def test_detach_dialog_and_undo(desktop, monkeypatch):
    from turning.examples import profile_groove

    app, _ = desktop
    job = profile_groove()
    w = app.Window(job)
    w.detach_operation(0)
    assert "Generate" in w.statusBar().currentMessage()
    w.result = generate(job)
    box = app.QMessageBox
    monkeypatch.setattr(box, "question", lambda *args: box.StandardButton.No)
    w.detach_operation(0)
    assert w.job == job and w.result is not None
    monkeypatch.setattr(box, "question", lambda *args: box.StandardButton.Yes)
    w.detach_operation(0)
    fixed = w.job
    assert w.result is None and not w.export_action.isEnabled()
    assert len(fixed.operations) == 2
    for i, op in enumerate(fixed.operations):
        e = app.Editor(w, fixed, "operations", i)
        assert e.build() == fixed
        for n, move in enumerate(op.moves):
            assert e.move_grid.item(n, 0).text().endswith(" air") == move.air_only
    w.undo()
    assert w.job == job
    w.redo()
    assert w.job == fixed
    w.close()


def test_optional_chuck_guides_and_reminder(desktop):
    from turning.domain import Units

    app, instance = desktop
    w = app.Window(app.journal())
    bounds = w.preview.bounds

    def guides():
        return [i for i in w.preview.scene().items() if i.toolTip().startswith("Chuck ")]

    assert not guides()
    editor = app.Editor(w, w.job, "stock", 0)
    editor.form.controls["chuck_z"].setText("-0.6")
    w.revise(editor.build())
    assert len(guides()) == 2 and w.preview.bounds == bounds
    assert w.job.chuck_z == pytest.approx(-15.24)
    assert "Chuck Z-0.6" in w.tree.topLevelItem(0).text(0)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and w.export_action.isEnabled() and len(guides()) == 2
    tab = w.tabs.indexOf(w.sheet)
    assert "Check chuck" in w.tabs.tabText(tab) and "Check chuck" in w.sheet.toPlainText()
    w.revise(replace(w.job, units=Units.MM))
    assert w.tabs.tabText(tab) == "Setup"
    e = app.Editor(w, w.job, "stock", 0)
    assert float(e.form.controls["chuck_z"].text()) == pytest.approx(-15.24)
    e.form.controls["chuck_z"].clear()
    w.revise(e.build())
    assert not guides() and w.job.chuck_z is None
    w.revise(replace(w.job, chuck_z=-10000))
    assert not guides() and w.preview.bounds == bounds
    w.revise(w.saved)
    w.close()


def test_event_insert_edit_repeat_and_cancel(desktop, monkeypatch):
    from turning.domain import Event

    app, _ = desktop
    w = app.Window()
    job = w.job

    def pick(editor):
        assert editor.pages.currentWidget() is editor.block_page
        editor.event_picker.setCurrentIndex(editor.event_picker.findData("M8"))
        editor.result_job = editor.build()
        return True

    monkeypatch.setattr(app.Editor, "exec", pick)
    w.insert_block(1)
    assert w.job.operations[1].block.event == Event.FLOOD_ON
    assert w.job.operations[1].name == "Flood on"
    e = app.Editor(w, w.job, "operations", 1)
    assert e.build() == w.job
    e.event_picker.setCurrentIndex(0)
    e.block_text.setPlainText("o<routine> call")
    e.restore.controls["confirm"].setChecked(True)
    e.restore.controls["retain"].setChecked(True)
    with pytest.raises(ValueError, match="restored X"):
        e.build()
    e.restore.controls["x"].setText("0.5")
    e.restore.controls["z"].setText("0")
    w.revise(e.build())
    assert w.job.operations[1].block.keep_incoming
    e = app.Editor(w, w.job, "operations", 1)
    assert e.build() == w.job
    e.block_text.setPlainText("o<different> call")
    assert not e.build().operations[1].block.modes_confirmed
    w.modify("operations", 1, "duplicate")
    a, b = w.job.operations[1:]
    assert a.id != b.id and a.block.keep_incoming and b.block == a.block.unconfirmed()
    w.undo()
    w.undo()
    w.undo()
    assert w.job == job
    monkeypatch.setattr(app.Editor, "exec", lambda editor: False)
    w.insert_block(0)
    assert w.job == job
    w.close()


def test_inactive_block_unit_confirmation_is_revision_specific(desktop):
    from turning.domain import Block, Family, Units

    app, _ = desktop
    j = app.journal()
    op = replace(
        j.operations[0],
        family=Family.BLOCK,
        block=Block("G1 Z25.4", Units.MM),
        rough=None,
        finish=None,
    )
    j = replace(j, operations=(op,))
    w = app.Window(j)
    e = app.Editor(w, j, "operations", 0)
    verify = e.restore.controls["current"]
    assert not verify.isChecked() and not verify.isHidden()
    assert e.build().operations[0].block.units == Units.MM
    verify.setChecked(True)
    e.block_text.setPlainText("G1 Z1")
    assert not verify.isChecked()
    verify.setChecked(True)
    changed = e.build()
    assert changed.operations[0].block == Block("G1 Z1", Units.IN)
    e2 = app.Editor(w, changed, "operations", 0)
    assert e2.restore.controls["current"].isHidden()
    w.close()


def test_tap_editor_and_inspection(desktop):
    from turning.center import Tap
    from turning.examples import tapped_hole

    app, instance = desktop
    j = tapped_hole()
    w = app.Window(j)
    e = app.Editor(w, j, "operations", 2)
    assert e.build() == j
    assert "Z-13" in e.tap_note.text()
    e.form.controls["tap_reserve"].setText("3")
    assert "Z-12" in e.tap_note.text()
    assert e.build().operations[2].tap_reserve == 3
    tool = app.Editor(w, j, "tools", 2)
    tool.form.controls["tap_pitch"].setText("1.25")
    assert tool.build().operations[2].finish.feed == 1.25
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and w.export_action.isEnabled()
    w.inspection.choice.setCurrentIndex(2)
    assert "Z-16" in w.inspection.info.text()
    w.slider.setValue(100000)
    assert isinstance(w.preview.mounted.insert, Tap)
    tap = next(
        i for i, s in enumerate(w.code.toPlainText().splitlines(), 1) if s.startswith("(TAP ")
    )
    children = w.review.listing.children(tap)
    assert len(children) == 2
    for i in children:
        w.seek(50000 * (w.times[i - 1] + w.times[i]) / w.times[-1])
        assert w.source_line == tap and "(TAP " in w.source.text()
    w.close()


def test_peck_cycle_source(desktop):
    app, instance = desktop
    j = app.stepped()
    w = app.Window(replace(j, operations=(replace(j.operations[2], cycle83=True, peck=5),)))
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert "G83 " in w.source.text()
    line = w.source_line
    assert len(w.review.listing.children(line)) > 4
    w.next_line.click()
    assert w.current_motion == (len(w.times) - 1, 1.0)
    assert not w.next_line.isEnabled()
    w.prev_line.click()
    assert w.cursor == 0 and not w.prev_line.isEnabled()
    w.slider.setValue(100000)
    assert w.source_line == line
    marks = w.code.extraSelections()
    assert marks[0].cursor.blockNumber() == line - 1
    w.close()


def test_station_editor_and_typed_renumber(desktop):
    from turning.domain import Point, Units
    from turning.examples import center_work

    app, _ = desktop
    j = center_work()
    w = app.Window(j)
    w.result = generate(j)
    e = app.Editor(w, j, "stock", 0)
    fields = e.positions.entries
    assert len(fields) == 4
    fields["default"][0].setText("70")
    with pytest.raises(ValueError, match="both X"):
        e.build()
    fields["default"][1].setText("20")
    key = (j.operations[2].id, 1, 2, 3)
    fields[key][0].setText("72")
    fields[key][1].setText("22")
    updated = e.build()
    assert updated.change_position == Point(20, 35) and updated.changes[0].position == Point(22, 36)
    w.revise(updated)
    assert w.result is None
    t = app.Editor(w, w.job, "tools", 1)
    t.form.controls["number"].setText("7")
    moved = t.build()
    assert moved.changes[0].previous == 7
    w.revise(replace(moved, units=Units.IN))
    w.result = generate(w.job)
    check = app.Editor(w, w.job, "stock", 0)
    assert check.build() == w.job
    assert list(check.positions.entries)[-1] == (j.operations[2].id, 1, 7, 3)
    check.positions.clear_overrides()
    assert not check.build().changes
    w.undo()
    w.undo()
    w.close()


def test_machine_defaults_workflow(desktop, monkeypatch, tmp_path):
    from turning.desktop import machine
    from turning.examples import manual_changes
    from turning.machine import read

    app, _ = desktop
    source = manual_changes()
    w = app.Window(source)
    path = tmp_path / "machine.json"
    monkeypatch.setattr(app.QInputDialog, "getText", lambda *a, **kw: ("Lathe", True))
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *a: (str(path), ""))
    machine.save(w)
    original = path.read_bytes()
    assert w.job == source and w.machine == (path, read(path))
    assert "Check defaults" in w.tree.topLevelItem(0).text(0)
    project = tmp_path / "part.json"
    app.save(project, app.journal())
    job, _, machine_path = app.startup([str(project), "--machine", str(path)])
    assert job.target == "offline" and job.change_position is None
    assert machine_path == path
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *a: (str(project), ""))
    w.open_file()
    assert w.job == job and w.saved == job and w.machine[0] == path
    buttons = app.QMessageBox.StandardButton
    monkeypatch.setattr(app.QMessageBox, "question", lambda *a: buttons.No)
    assert machine.choose(w, job) == job
    monkeypatch.setattr(app.QMessageBox, "question", lambda *a: buttons.Yes)
    w.revise(machine.choose(w, job))
    assert "Check defaults" not in w.tree.topLevelItem(0).text(0)
    assert w.job.target == "Lathe" and w.job.park == source.park
    w.undo()
    assert w.job == job
    monkeypatch.setattr(app.templates, "choose", lambda w, choices: choices["Manual changes"]())
    w.templates()
    assert w.job.target == "Lathe" and w.job.changes[0].position == source.changes[0].position
    notes = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda p, title, msg: notes.append(title))
    w.save_file()
    machine.attach(w, project)
    assert notes == ["Save failed", "Cannot load machine"]
    assert path.read_bytes() == original and w.machine[0] == path
    machine.disconnect(w)
    assert w.machine is None and w.job.target == "Lathe"
    assert "Lathe" in w.windowTitle()
    menu = app.QMenu(w)
    machine.menu(w, menu)
    menu.actions()[-1].trigger()
    assert w.job.target == "offline" and w.job.park == source.park
    w.undo()
    assert w.job.target == "Lathe"


def test_scope_reselection_transaction(desktop, monkeypatch):
    from turning.desktop.edit import CancelledEdit, Reselect, change_profile
    from turning.geometry import insert_vertex, resolve

    app, _ = desktop
    j = app.journal()
    p = j.profiles[0]
    old = resolve(p)

    def op(key):
        return replace(
            j.operations[0],
            id="op-" + key,
            name=key,
            zones=(old.contour_owners()[key],),
            finish_edges=(key,),
        )

    job = replace(j, operations=(op("J"), op("D")))
    w = app.Window(job)
    split = insert_vertex(p, "J", 0.5)
    changed = change_profile(w, job, p, split)
    assert len(changed.operations[0].finish_edges) == 2
    assert changed.operations[1] == job.operations[1]
    merged = replace(p, divisions=p.divisions[:1])
    owners = resolve(merged).contour_owners()
    steps = iter(["J", None, "J", "D"])

    def choose(d):
        key = next(steps)
        if not key:
            return 0
        with pytest.raises(ValueError):
            d.selection()
        d.coverage.pick(0, owners[key])
        d.coverage.pick(1, "C")
        with pytest.raises(ValueError):
            d.selection()
        d.coverage.pick(1, "C")
        d.coverage.pick(1, key)
        return 1

    monkeypatch.setattr(Reselect, "exec", choose)
    with pytest.raises(CancelledEdit):
        w.revise(change_profile(w, job, p, merged))
    assert w.job == job and not w.undo_stack
    w.revise(change_profile(w, job, p, merged))
    assert [o.finish_edges for o in w.job.operations] == [("J",), ("D",)]
    assert all(o.zones == (owners["J"],) for o in w.job.operations)
    w.undo()
    assert w.job == job


def test_button_arcs(desktop):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from turning.desktop.exchange import field_value

    app, instance = desktop
    j = app.bushing()
    w = app.Window(j)
    e = app.Editor(w, j, "tools", 0)
    e.show()
    instance.processEvents()
    arcs = e.form.controls["cutting_arcs"]
    assert arcs.isVisible() and arcs.value() == 15
    for i, (x, y) in enumerate(((92, 92), (28, 92), (28, 28), (92, 28))):
        QTest.mouseClick(arcs.dial, Qt.MouseButton.LeftButton, pos=QPoint(x, y))
        assert not arcs.boxes[i].isChecked()
    with pytest.raises(ValueError, match="cutting arc"):
        e.build()
    arcs.boxes[2].click()
    copy = e.build()
    assert copy.tools[0].cutting_arcs == 4
    assert field_value(copy.tools[0], "cutting_arcs", j.units).endswith("X")
    assert app.Editor(w, copy, "tools", 0).build() == copy
    e.close()


@pytest.mark.parametrize("unit", ["in", "mm"])
def test_designation_and_mounted_view(desktop, unit):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.designations import REFERENCES
    from turning.domain import Units
    from turning.storage import dumps, loads

    app, instance = desktop
    j = replace(app.journal(), units=Units(unit))
    # The shortest CCGT reference has less than 6 mm of straight edge.
    j = replace(j, tools=(replace(j.tools[0], primary=5, secondary=5),))
    w = app.Window(j)
    e = app.Editor(w, j, "tools", 0)
    e.show()
    instance.processEvents()
    original = j.tools[0]
    s = e.suggestion
    s.code.setEditText("CNMG")
    assert not s.use.isEnabled() and e.build() == j
    for ref in REFERENCES:
        s.code.setEditText(ref.ansi.lower())
        assert s.use.isEnabled()
        s.use.click()
        t = e.build().tools[0]
        assert t == replace(
            original, name=ref.ansi, ic=ref.ic, nose=ref.nose, included=ref.included
        )
        assert not s.use.isEnabled()
    s.code.setEditText("DNMG442")
    QTest.keyClick(s.code.lineEdit(), Qt.Key.Key_Return)
    assert e.isVisible() and e.build().tools[0].name == "DNMG442"
    f = e.form.controls
    f["nose"].setText(".013" if unit == "in" else ".31")
    f["name"].setText("Ground nose")
    edited = e.build()
    assert edited.tools[0].nose == j.units.mm(float(f["nose"].text()))
    assert edited == loads(dumps(edited))
    assert app.Editor(w, edited, "tools", 0).build() == edited
    view = e.mount_view.view
    for role in ("primary", "secondary"):
        item = next(i for i in view.scene().items() if i.data(0) == role)
        p = view.mapFromScene(item.path().pointAtPercent(0.5))
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=p)
        assert f[role].hasSelectedText()
    f["primary"].setText("100")
    assert not view.scene().items() and "Check dimensions" in e.mount_view.status.text()
    f["primary"].setText("0")
    assert view.scene().items() and e.build().tools[0].primary == 0
    e.close()


def test_blank_to_journal(desktop, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    from turning.geometry import resolve
    from turning.replay import replay
    from turning.storage import dumps, loads

    app, instance = desktop
    w = app.Window()
    w.show()
    instance.processEvents()
    before = w.job

    def add_row(grid):
        button = next(
            b for b in grid.parentWidget().findChildren(QPushButton) if b.text() == "Add row"
        )
        button.click()

    def accept(d):
        if hasattr(d, "grid"):
            grid = d.grid
            assert grid.rowCount() == 1
            for i, (x, z) in enumerate(
                [
                    (0, 0.015),
                    (0, 0),
                    (0.25, 0),
                    (0.25, -0.25),
                    (0.25, -0.5),
                    (0.375, -0.5),
                    (0.375, -0.25),
                    (0.375, 0),
                    (0.375, 0.015),
                ]
            ):
                assert grid.item(i, 0).text() == f"V{i + 1}"
                grid.item(i, 1).setText(str(x))
                grid.item(i, 2).setText(str(z))
                if i not in (2, 3, 4, 5):
                    grid.item(i, 3).setText("boundary")
            assert grid.rowCount() == 10
            d.close_wire.click()
            assert grid.vertex_count() == 9 and d.section.region
            for i, (a, b) in enumerate([("V3", "V8"), ("V4", "V7")]):
                add_row(d.divisions)
                d.divisions.item(i, 1).setText(a)
                d.divisions.item(i, 2).setText(b)
        elif "diameter" in d.form.controls:
            d.form.controls["diameter"].setText(".375")
            d.form.controls["front"].setText(".015")
        d.result_job = d.build()
        return 1

    monkeypatch.setattr(app.Editor, "exec", lambda d: 0)
    app.create.project(w)
    assert w.job == before and not w.undo_stack
    monkeypatch.setattr(app.Editor, "exec", accept)
    app.create.project(w)
    assert not w.job.tools and not w.job.profiles and not w.job.operations
    w.plan()
    assert w.worker is None
    assert loads(dumps(w.job)) == w.job
    app.create.profile(w)
    accept(w.profile_editor)
    w.profile_editor.apply()
    assert len(resolve(w.job.profiles[0]).zones) == 3
    app.create.operation(w)
    assert not w.job.operations
    monkeypatch.setattr(app.QInputDialog, "getItem", lambda *a: ("OD turning", True))
    app.create.tool(w)

    def select(d):
        d.face.setCurrentIndex(1)
        return 1

    monkeypatch.setattr(app.create.Start, "exec", select)
    app.create.operation(w)
    assert len(w.job.operations) == 1 and w.job.operations[0].face
    result = generate(loads(dumps(w.job)))
    assert len(result.stock.history) == 33
    assert replay(result, app.draft(result)).difference_mm2 == 0
    for _ in range(4):
        w.undo()
    assert w.job == before


def test_new_tool_seeds_and_operation_sides(desktop):
    from turning.domain import Family, Kind

    app, _ = desktop
    seeds = tuple(replace(t, number=i) for i, t in enumerate(app.create.samples().values(), 1))
    j = replace(app.journal(), tools=seeds, operations=())
    w = app.Window(j)
    for i, tool in enumerate(seeds):
        dialog = app.Editor(w, j, "tools", i)
        assert dialog.build() == j
    start = app.create.Start(w, 0)
    assert start.family.findData(Family.TAP.value) == -1
    for f in Family:
        if f in (Family.BLOCK, Family.TAP):
            continue
        start.family.setCurrentIndex(start.family.findData(f.value))
        assert start.ok.isEnabled()
        for i in range(start.tool.count()):
            start.tool.setCurrentIndex(i)
            op = start.candidate()
            assert op.family == f
            assert (op.rough or op.finish).tool == start.tool.currentData().number
            if f == Family.PROFILE:
                assert op.internal == (start.tool.currentData().kind in (Kind.BORE, Kind.ID_BUTTON))
                assert not op.face
                start.face.setCurrentIndex(1)
                assert start.candidate().face
            if f in (Family.GROOVE, Family.RELIEF):
                assert op.face == (start.tool.currentData().kind == Kind.FACE_BLADE)


def test_add_before_part_and_cancel(desktop, monkeypatch):
    from turning.domain import Family

    app, _ = desktop
    j = app.stepped()
    w = app.Window(j)
    assert j.operations[-1].family == Family.PART
    monkeypatch.setattr(app.create.Start, "exec", lambda d: 1)
    monkeypatch.setattr(app.Editor, "exec", lambda d: 0)
    app.create.operation(w)
    assert w.job == j and not w.undo_stack

    def accept(d):
        d.result_job = d.build()
        return 1

    monkeypatch.setattr(app.Editor, "exec", accept)
    app.create.operation(w)
    assert w.job.operations[-1] == j.operations[-1]
    assert w.job.operations[-2].profile == j.profiles[0].id
    assert w.tree.currentItem() == w.tree.topLevelItem(3).child(len(j.operations) - 1)

    def part(d):
        d.family.setCurrentIndex(d.family.findData(Family.PART.value))
        return 1

    monkeypatch.setattr(app.create.Start, "exec", part)
    app.create.operation(w)
    assert "already" in w.statusBar().currentMessage()
    w.undo()
    assert w.job == j


def test_remove_last_and_recreate(desktop, monkeypatch):
    app, _ = desktop
    j = app.journal()
    w = app.Window(j)
    w.modify("tools", 0, "remove")
    w.modify("profiles", 0, "remove")
    assert w.job == j
    for group in ("operations", "tools", "profiles"):
        w.modify(group, 0, "remove")
    assert not w.job.operations and not w.job.tools and not w.job.profiles
    monkeypatch.setattr(app.QInputDialog, "getItem", lambda *a: ("OD turning", True))

    def accept(d):
        d.result_job = d.build()
        return 1

    monkeypatch.setattr(app.Editor, "exec", accept)
    app.create.tool(w)
    assert w.job.tools == j.tools
    w.revise(replace(j, tools=(*j.tools, replace(j.tools[0], number=3))))
    app.create.tool(w)
    assert [t.number for t in w.job.tools] == [1, 3, 2]


def test_live_profile_picking(desktop):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.desktop.scene import xy

    app, instance = desktop
    j = app.journal()
    p = replace(j.profiles[0], divisions=())
    j = replace(j, profiles=(p,))
    w = app.Window(j)
    e = app.Editor(w, j, "profiles", 0)
    e.show()
    instance.processEvents()
    sec = e.section
    view = sec.view

    def click(row, by_label=False):
        instance.processEvents()
        at = (
            view.labels[row].center().toPoint()
            if by_label
            else view.mapFromScene(xy(view.points[row]))
        )
        QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=at)
        instance.processEvents()

    assert len(sec.region.zones) == 1
    click(3)
    assert e.grid.currentRow() == 3 and "Row 4" in sec.message.text()
    sec.ids.click()
    instance.processEvents()
    assert not view.names
    sec.ids.click()
    instance.processEvents()
    for i, r in view.labels.items():
        assert not any(r.intersects(s) for n, s in view.labels.items() if n != i)
    sec.divide.click()
    # A and B are closer than the pick tolerance in this view.
    view.auto = False
    view.scale(0.5, 0.5)
    click(0)
    assert sec.pending is None and "Zoom" in sec.message.text()
    view.fit()
    click(2)
    click(3)
    assert sec.pending == 2 and not e.divisions.rowCount()
    click(7, True)
    assert len(sec.region.zones) == 2 and e.pages.currentIndex() == 1
    sec.divide.click()
    click(3)
    click(6)
    assert len(sec.region.zones) == 3
    assert [(d.start, d.end) for d in e.build().profiles[0].divisions] == [("C", "H"), ("J", "K")]
    sec.divide.click()
    click(3)
    sec.divide.click()
    assert sec.pending is None and e.divisions.rowCount() == 2
    e.reject()
    assert w.job == j and not w.undo_stack


def test_profile_preview_invalidation(desktop):
    from PySide6.QtTest import QTest

    app, instance = desktop
    j = app.journal()
    w = app.Window(j)
    e = app.Editor(w, j, "profiles", 0)
    e.show()
    instance.processEvents()
    s = e.section
    s.divide.click()
    s.pick(2)
    e.grid.item(3, 1).setText("")
    assert s.pending is None and s.region is None and not s.view.points
    QTest.qWait(250)
    assert s.region is None and s.divide.isEnabled()
    assert 3 not in s.curves and 4 not in s.curves and 0 not in s.curves
    assert "Row 4" in s.message.text()
    e.grid.item(3, 1).setText(".25")
    s.refresh()
    assert len(s.region.zones) == 3
    e.divisions.item(1, 1).setText("bad")
    s.refresh()
    assert s.region is None and s.divide.isEnabled()
    e.divisions.removeRow(1)
    s.refresh()
    assert len(s.region.zones) == 2
    s.blank.click()
    assert len(s.region.zones) == 2 and not s.blank.isChecked()
    e.close()


def test_trim_defers_scope_review(desktop, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    from turning.desktop.edit import CancelledEdit, Reselect

    app, instance = desktop
    base = app.journal()
    j = replace(base, operations=(replace(base.operations[0], finish_edges=("D",)),))
    w = app.Window(j)
    e = app.Editor(w, j, "profiles", 0)
    e.show()
    instance.processEvents()
    e.grid.setCurrentCell(4, 1)
    calls = []
    monkeypatch.setattr(Reselect, "exec", lambda d: calls.append(d) or 0)
    monkeypatch.setattr(app.QInputDialog, "getDouble", lambda *a: (0.01, True))
    next(b for b in e.findChildren(QPushButton) if b.text().startswith("Radius blend")).click()
    e.section.refresh()
    assert e.section.curves[5].center is not None and not calls
    with pytest.raises(CancelledEdit):
        e.build()
    assert len(calls) == 1 and w.job == j
    e.close()


@pytest.mark.parametrize("side", ["OD", "ID", "face"])
def test_paired_groove_visibility(desktop, side):
    from turning.examples import paired_grooves

    app, _ = desktop
    job = paired_grooves(side)
    w = app.Window(job)
    editor = app.Editor(w, job, "operations", 0)
    assert editor.build() == job
    control = editor.form.controls["cleanup"]
    assert not control.isHidden()
    blended = job.operations[0].zones[1]
    editor.coverage.pick(0, blended)
    assert control.isHidden()
    assert editor.build().operations[0].zones == job.operations[0].zones[:1]
    editor.coverage.pick(0, blended)
    assert not control.isHidden()
    assert editor.build() == job


def test_thread_size_calculator(desktop, monkeypatch):
    from PySide6.QtWidgets import QDialog

    from turning.desktop.thread_size import ThreadSize
    from turning.domain import FormType
    from turning.examples import bore_thread, tapered_thread

    app, instance = desktop
    w = app.Window()
    j = bore_thread()
    e = app.Editor(w, j, "operations", 0)
    th = e.thread_form

    def calculate(d):
        d.show()
        instance.processEvents()
        d.mode.setCurrentIndex(1)
        d.entries["major"].setText("22")
        d.basic.click()
        assert d.apply.isEnabled() and not d.grab().isNull()
        assert "Basic proportions" in d.result_text.text()
        assert "T7 axial width" in d.section_note.text()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(ThreadSize, "exec", lambda d: QDialog.DialogCode.Rejected)
    e.thread_size.click()
    assert e.build() == j
    monkeypatch.setattr(ThreadSize, "exec", calculate)
    th.controls["pitch_diameter"].clear()
    e.thread_size.click()
    t = e.build().operations[0].thread
    assert t.diameter == pytest.approx(20.37620237)
    assert t.pitch_diameter == pytest.approx(21.02572142)
    assert t.left and t.starts == 1 and t.pitch == 1.5
    th.controls["pitch_diameter"].setText("21.04")
    assert e.build().operations[0].thread.pitch_diameter == 21.04
    assert "Operator dimensions" in e.thread_note.text()
    th.controls["form"].setCurrentIndex(list(FormType).index(FormType.NPT))
    assert th.readers["taper"]() == -0.0625
    th.controls["form"].setCurrentIndex(list(FormType).index(FormType.METRIC))
    assert th.readers["taper"]() == 0
    j = tapered_thread()
    d = ThreadSize(w, j.operations[-1].thread, False, j.units)
    assert d.mode.currentIndex() == 2
    d.entries["pitch"].setText(".8")
    d.entries["z"].setText("-.5")
    d.basic.click()
    assert d.candidate.pitch_diameter == pytest.approx((0.8 - 0.5 / 16) * 25.4)
    assert "Pitch Ø0.76875 " in d.result_text.text()
    assert "Pitch Ø0.83125 " in d.result_text.text()
    d.entries["top"].setText("nan")
    assert d.candidate is None and not d.apply.isEnabled()
    w.close()


def test_machine_ini_review_is_explicit_and_reversible(desktop, tmp_path, monkeypatch):
    from turning.desktop import machine

    app, instance = desktop
    j = app.journal()
    w = app.Window(j)
    path = tmp_path / "shop.ini"
    path.write_text("[TRAJ]\nLINEAR_UNITS=mm\n[AXIS_X]\nMAX_VELOCITY=2.5\n")
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    monkeypatch.setattr(app.QInputDialog, "getText", lambda *a: ("Lathe", True))
    buttons = app.QMessageBox.StandardButton
    monkeypatch.setattr(app.QMessageBox, "question", lambda *a: buttons.No)
    machine.attach_ini(w)
    assert w.job == j
    monkeypatch.setattr(app.QMessageBox, "question", lambda *a: buttons.Yes)
    machine.attach_ini(w)
    assert w.job.limits.x_mm_s == 2.5
    assert "radial X 2.5" in w.clock.toolTip()
    assert "1500 mm/min" in w.speed.toolTip()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.speed.toolTip() in w.sheet.toPlainText()
    assert w.job.target == "Lathe" and replace(w.job, target="offline", limits=None) == j
    menu = app.QMenu(w)
    machine.menu(w, menu)
    next(a for a in menu.actions() if "Remove configured" in a.text()).trigger()
    assert w.job.limits is None and w.job.target == "Lathe"
    assert "radial X" not in w.clock.toolTip()
    w.undo()
    assert "radial X 2.5" in w.clock.toolTip()
    assert w.job.limits.x_mm_s == 2.5
    w.undo()
    assert w.job == j
    w.close()


def test_export_uses_verified_listing_and_live_advisories(desktop, tmp_path, monkeypatch):
    from turning.catalog import write_snapshot
    from turning.report import main
    from turning.storage import save

    app, instance = desktop
    w = app.Window()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result
    project = tmp_path / "part.json"
    save(project, w.job)
    snapshot = tmp_path / "compare.json"
    write_snapshot(snapshot, (replace(w.job.tools[0], nose=0.4),))
    w.attach_snapshot(snapshot)
    dest = tmp_path / "report.txt"
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *a: (str(dest), ""))
    w.code.setPlainText("Stale view")
    w.export()
    assert "Stale view" not in dest.read_text(encoding="utf8")
    main([str(project), str(dest), "--check", "--catalog", str(snapshot)])
    full = dest.read_text(encoding="utf8")
    for note in ("Check full holders, jaws and fixtures separately", "Model · insert only"):
        assert note in w.sheet.toPlainText() and note in full
    sheet = tmp_path / "setup.txt"

    def save_setup(_parent, _title, _path, filters):
        setup_filter, review_filter = filters.split(";;")
        assert "Full review" in review_filter and "Setup sheet only" in setup_filter
        return str(sheet), setup_filter

    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", save_setup)
    w.sheet.setPlainText("Stale view")
    w.export()
    assert sheet.read_text(encoding="utf8") == full.split("\n\nDraft listing\n\n")[0] + "\n"
    args = [str(project), str(sheet), "--check", "--catalog", str(snapshot)]
    main([*args, "--setup-only"])
    with pytest.raises(SystemExit):
        main(args)
    w.close()


@pytest.mark.skipif(os.name != "posix", reason="POSIX symbolic links")
def test_export_refuses_linked_reports(desktop, tmp_path, monkeypatch):
    app, instance = desktop
    w = app.Window()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.review
    target = tmp_path / "project.json"
    original = app.dumps(w.job).encode()
    target.write_bytes(original)
    link = tmp_path / "report.txt"
    link.symlink_to(target.name)
    warnings = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda *args: warnings.append(args[-1]))
    for choice in ("Setup sheet only (*.txt)", "Full review (*.txt)"):
        monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *_, c=choice: (str(link), c))
        w.export()
        assert target.read_bytes() == original and link.is_symlink()
    target.unlink()
    w.export()
    assert link.is_symlink() and not target.exists()
    link.unlink()
    target.write_bytes(original)

    class LinkDuringWrite(app.QSaveFile):
        def write(self, raw):
            link.symlink_to(target.name)
            return super().write(raw)

    monkeypatch.setattr(app, "QSaveFile", LinkDuringWrite)
    w.export()
    assert link.is_symlink() and target.read_bytes() == original
    assert len(warnings) == 4 and all("link" in msg.lower() for msg in warnings)
    w.close()


def test_pick_tangent_arc_in_profile_editor(desktop, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton

    from turning.desktop.arcs import Selector
    from turning.geometry import corner, incoming

    app, instance = desktop
    j = app.journal()
    p = corner(replace(j.profiles[0], divisions=()), "C", 0.4, rounded=False)
    j = replace(j, profiles=(p,))
    w = app.Window(j)
    e = app.Editor(w, j, "profiles", 0)
    e.show()
    instance.processEvents()
    grid = e.grid
    grid.setCurrentCell(3, 1)
    action = next(
        button for button in e.findChildren(QPushButton) if button.text() == "Tangent arc…"
    )
    monkeypatch.setattr(Selector, "exec", lambda dlg: 0)
    action.click()
    assert e.build() == j

    def pick(d):
        d.show()
        instance.processEvents()
        assert len(d.views) == 1
        assert "Both" in d.findChild(QPushButton).text()
        view = d.views[0][0]
        QTest.mouseClick(
            view.viewport(), Qt.MouseButton.LeftButton, pos=view.viewport().rect().center()
        )
        return d.result()

    monkeypatch.setattr(Selector, "exec", pick)
    action.click()
    e.section.refresh()
    assert grid.item(3, 6).text() == "CCW"
    assert float(grid.item(3, 4).text()) == pytest.approx(2 * 2.775 / 25.4)
    assert float(grid.item(3, 5).text()) == pytest.approx(-0.4 / 25.4)
    assert incoming(e.build().profiles[0], 3).center == pytest.approx(complex(-0.4, 2.775))
    assert w.job == j
    e.close()
    w.close()


def test_inspect_individual_sections(desktop):
    from turning.desktop.inspection import Inspection
    from turning.domain import GrooveFinish
    from turning.examples import undercut_groove
    from turning.remaining import ChangeView

    _app, instance = desktop
    j = undercut_groove()

    rough = replace(j.operations[0], id="first", finish=None, groove_finish=GrooveFinish.PATTERN)
    panel = Inspection()
    panel.snapshots(
        generate(replace(j, operations=(rough, j.operations[0]))),
        j.operations[0],
        {j.operations[0].id: ChangeView(counts=(1, 2))},
    )
    panel.show()
    instance.processEvents()
    assert panel.section.count() == 3 and panel.section.isVisible()
    assert "2 sections extend" in panel.info.text()
    all_width = panel.detail.width()
    panel.section.setCurrentIndex(1)
    assert "toward +Z" in panel.info.text()
    assert not panel.view.auto and panel.detail.width() < all_width
    panel.section.setCurrentIndex(2)
    assert "toward −Z" in panel.info.text()
    assert panel.info.text().count("remaining wall") == 1
    panel.section.setCurrentIndex(0)
    assert panel.detail.width() == pytest.approx(all_width)
    panel.section.setCurrentIndex(1)
    panel.choice.setCurrentIndex(0)
    assert panel.section.currentIndex() in (-1, 0)
    panel.reset()
    assert panel.section.isHidden() and not panel.parts and not panel.section.count()
    panel.close()


def test_template_browser_search_and_preview(desktop, monkeypatch):
    app, instance = desktop
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.storage import dumps, loads

    def no_motion(*args):
        pytest.fail("Browsing ran the planner")

    monkeypatch.setattr(app, "generate_cached", no_motion)
    w = app.Window()
    initial = w.job
    d = app.templates.Browser(w, w.template_choices())
    d.show()
    instance.processEvents()
    assert d.matches.count() == len(w.template_choices()) and d.job == initial
    for i in range(d.matches.count()):
        d.matches.setCurrentRow(i)
        assert loads(dumps(d.job)) == d.job
        for n in range(d.operation.count()):
            d.operation.setCurrentIndex(n)
            assert not d.preview.bounds.isEmpty() and d.preview.scene().items()
            assert d.job.operations[n].name in d.operation.currentText()
    d.search.setText("groove")
    assert "groove" in d.matches.currentItem().text().lower()
    d.search.setText("BUSHING groove")
    assert "groove" in d.operation.currentText()
    d.search.setText("CNMG")
    assert d.matches.currentItem().text() == "Journal"
    d.search.setText("thread")
    assert "ideal thread" in d.caption.text()
    QTest.keyClick(d.search, Qt.Key.Key_Down)
    assert d.matches.currentRow() == 1
    QTest.keyClick(d.search, Qt.Key.Key_Up)
    assert d.matches.currentRow() == 0
    d.search.setText("no such example")
    assert d.job is None and d.empty.isVisible() and not d.apply_button.isEnabled()
    QTest.keyClick(d.search, Qt.Key.Key_Return)
    assert d.isVisible()
    d.search.setText("undercut")
    assert d.matches.count() == 1
    d.reject()
    assert w.job is initial and not w.undo_stack
    d.close()
    w.close()


def test_use_template_and_undo(desktop, monkeypatch):
    app, _instance = desktop
    w = app.Window()
    original = w.job

    def choose(d):
        d.search.setText("paired face")
        assert d.matches.count() == 1 and d.job.operations[0].face
        d.apply_button.click()
        return d.result()

    monkeypatch.setattr(app.templates.Browser, "exec", choose)
    w.templates()
    assert w.job.operations[0].face and w.job != original
    w.undo()
    assert w.job == original
    w.close()


def test_annulus_scope_picker_keeps_floor_unselected(desktop):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.desktop.scene import xy
    from turning.examples import faced_bore
    from turning.storage import dumps, loads

    app, instance = desktop
    j = faced_bore()
    w = app.Window(j)
    dlg = app.Editor(w, j, "operations", 0)
    dlg.show()
    tabs = dlg.findChild(app.QTabWidget)
    tabs.setCurrentIndex(4)
    view = dlg.coverage.maps[1]
    instance.processEvents()
    for point in (14j, -6 + 9j):
        QTest.mouseClick(
            view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(xy(point))
        )
        instance.processEvents()
    dlg.form.controls["early_face"].setChecked(True)
    op = loads(dumps(dlg.build())).operations[0]
    assert op.finish_edges == ("v2", "v3") and op.early_face and op.internal and op.face
    assert not dlg.coverage.conflicts
    dlg.reject()
    assert w.job == j
    w.close()


def test_form_checkbox_caption_keyboard_and_accessibility(desktop):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    app, instance = desktop
    w = app.Window()
    d = app.Editor(w, w.job, "operations", 0)
    d.show()
    instance.processEvents()
    form = d.form
    box = form.controls["early_face"]
    caption = form.labelForField(box)
    assert box.accessibleName() == caption.text()
    assert not box.isChecked() and box.height() >= 24
    QTest.mouseClick(caption, Qt.MouseButton.LeftButton)
    assert box.isChecked() and box.hasFocus()
    QTest.keyClick(box, Qt.Key.Key_Space)
    assert not box.isChecked()
    box.setDisabled(True)
    QTest.mouseClick(caption, Qt.MouseButton.LeftButton)
    assert not box.isChecked()
    caption.setText("New mode")
    assert box.accessibleName() == "New mode"
    d.reject()
    w.close()


def test_click_blended_entry_labels(desktop):
    app, instance = desktop
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtTest import QTest

    from turning.examples import blended_bore

    w = app.Window(blended_bore())
    w.resize(1280, 800)
    w.show()
    w.ids.setChecked(True)
    w.redraw()
    instance.processEvents()
    v = w.preview
    v.auto = False
    v.fitInView(QRectF(-3, 8, 5, 4), Qt.AspectRatioMode.KeepAspectRatio)
    instance.processEvents()
    v.grab()
    assert len(set(v.names.values())) == len(v.names)
    assert {"v2", "v2.break", "v2.break2", "v2.break.break"} <= v.labels.keys()
    for name, rect in v.labels.items():
        assert all(not rect.intersects(other) for key, other in v.labels.items() if key != name)
    QTest.mouseClick(
        v.viewport(), Qt.MouseButton.LeftButton, pos=v.labels["v2.break2"].center().toPoint()
    )
    instance.processEvents()
    assert w.profile_editor.grid.currentRow() == next(
        i for i, vertex in enumerate(w.job.profiles[0].vertices) if vertex.id == "v2.break2"
    )
    w.profile_editor.reject()
    w.ids.setChecked(False)
    w.redraw()
    instance.processEvents()
    assert not v.names and not v.points and not v.labels
    w.close()


def test_finish_captions_match_long_vertex_labels(desktop):
    app, _instance = desktop
    from turning.desktop.edit import scope_forms
    from turning.geometry import resolve

    j = app.journal()
    p = j.profiles[0]
    vs = tuple(replace(v, id=f"shared-prefix-long-vertex-{i}") for i, v in enumerate(p.vertices))
    p = replace(p, vertices=vs, divisions=())
    _, extent = scope_forms(resolve(p), j.units, j.operations[0])
    w = app.Window(replace(j, profiles=(p,)))
    w.ids.setChecked(True)
    w.redraw()
    for i, v in enumerate(vs):
        assert w.preview.names[v.id] == f"#{i + 1}"
        box = extent.controls.get("edge:" + v.id)
        if box is None:
            continue
        caption = extent.labelForField(box)
        assert caption.text().split()[::2] == [w.preview.names[vs[i - 1].id], w.preview.names[v.id]]
        assert caption.toolTip().split()[::2] == [vs[i - 1].id, v.id]
    w.close()


def test_face_blade_diameter_limits_are_optional_and_in_job_units(desktop):
    from turning.desktop.exchange import field_value
    from turning.domain import Units
    from turning.examples import face_groove

    app, instance = desktop
    j = replace(face_groove(), units=Units.IN)
    w = app.Window(j)
    dlg = app.Editor(w, j, "tools", 0)
    dlg.show()
    instance.processEvents()
    controls = dlg.form.controls
    low, high = controls["first_cut_min"], controls["first_cut_max"]
    assert low.isVisible() and high.isVisible()
    assert not low.text() and not high.text()
    assert field_value(j.tools[0], "first_cut_min", j.units) == "unset"
    assert "No first-cut range" in dlg.mount_view.legend.text()
    low.setText("0.5")
    assert "Enter both" in dlg.mount_view.legend.text()
    high.setText("1")
    assert "Inner edge Ø0.42125984" in dlg.mount_view.legend.text()
    assert "Outer edge Ø0.57874016" in dlg.mount_view.legend.text()
    tool = dlg.build().tools[0]
    assert (tool.first_cut_min, tool.first_cut_max) == (12.7, 25.4)
    assert field_value(tool, "first_cut_min", j.units) == "0.5 in"
    dlg.reject()
    changed = replace(j, tools=(tool,))
    dlg = app.Editor(w, changed, "tools", 0)
    dlg.show()
    instance.processEvents()
    controls = dlg.form.controls
    for key in ("first_cut_min", "first_cut_max"):
        controls[key].clear()
    assert dlg.build() == j
    controls["kind"].setCurrentText("blade")
    assert controls["first_cut_min"].isHidden()
    dlg.reject()
    w.close()


def test_wall_check_shared_by_review_inspection_and_setup(desktop):
    from test_overlap_views import opposing

    app, instance = desktop
    w = app.Window(opposing(False))
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and w.ngc_action.isEnabled()
    tab = w.tabs.indexOf(w.inspection)
    assert w.tabs.tabText(tab) == "Inspect · Wall check"
    assert "remaining wall" in w.statusBar().currentMessage()
    assert w.inspection.changes == dict(w.review.stock_changes)
    assert "Toolpath 1" in w.statusBar().currentMessage()
    assert w.inspection.choice.currentData() == "inner-op"
    assert w.inspection.zoom.isEnabled()
    assert w.inspection.detail.center().x() == pytest.approx(-7.5)
    assert w.inspection.detail.center().y() == pytest.approx(7)
    assert w.inspection.detail.height() > 0
    assert "remaining wall" in w.inspection.info.text()
    w.inspection.snapshots(w.result, w.job.operations[0], dict(w.review.stock_changes))
    assert w.inspection.choice.currentData() == w.job.operations[0].id
    assert "XØ 14   Z -9 to -6 mm" in w.sheet.toPlainText()
    assert "Stock sections changed from 1 to 2" in w.review.text(w.job, setup_only=True)
    w.clear_review()
    assert w.tabs.tabText(tab) == "Inspect"
    w.close()


def test_inspect_earlier_contour_loss(desktop):
    app, instance = desktop
    w = app.Window()
    w.revise(app.stepped())
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and w.export_action.isEnabled()
    panel = w.inspection
    panel.choice.setCurrentIndex(panel.choice.findData("op.ID groove"))
    assert "earlier contour removed" in panel.info.text()
    assert "Counterbore" in panel.info.text()
    panel.choice.setCurrentIndex(panel.choice.findData("op.Kerf"))
    assert "earlier contour removed" not in panel.info.text()
    w.clear_review()
    assert not panel.changes
    w.revise(w.saved)
    w.close()


def test_inspect_drill_point_and_flat_depth(desktop):
    from turning.desktop.inspection import Inspection
    from turning.examples import center_work

    j = center_work()
    panel = Inspection()
    panel.snapshots(generate(j), j.operations[1])
    assert "Tip Z-24" in panel.info.text() and "Z-21.1459121" in panel.info.text()
    assert "5/5 feeds" in panel.info.text()
    panel.choice.setCurrentIndex(0)
    assert "Point only in blank" in panel.info.text() and "5/5 feeds" not in panel.info.text()
    panel.choice.setCurrentIndex(2)
    assert "Tip Z-18" in panel.info.text() and "at Z-18 mm" in panel.info.text()
    panel.reset()
    assert not panel.axial and not panel.view.scene().items()
    panel.close()


@pytest.mark.parametrize("action", ["cancel", "undo", "close", "keep", "division"])
def test_cooperative_cancel_during_geometry(desktop, monkeypatch, action):
    import threading

    from turning import kernel as k

    app, instance = desktop
    w = app.Window()
    w.show()
    instance.processEvents()
    if action == "keep":
        w.revise(replace(w.job, name="Unsaved test"))
        monkeypatch.setattr(
            app.QMessageBox, "question", lambda *a: app.QMessageBox.StandardButton.No
        )
    entered = threading.Event()
    release = threading.Event()
    original = k._boolean
    main = threading.get_ident()
    calls = []

    def gate(*args):
        if threading.get_ident() != main:
            calls.append("attempt")
            entered.set()
            assert release.wait(10)
        out = original(*args)
        if threading.get_ident() != main:
            calls.append("completed")
        return out

    monkeypatch.setattr(k, "_boolean", gate)
    w.plan()
    worker = w.worker
    try:
        assert entered.wait(10)
        if action == "cancel":
            w.plan()
            instance.processEvents()
            assert w.statusBar().currentMessage() == "Discarding pending result"
        elif action == "undo":
            w.revise(replace(w.job, name="Edited"))
            w.undo()
            assert w.job == worker.job
        elif action == "division":
            from turning.desktop.edit import change_profile

            profile = w.job.profiles[0]
            merged = replace(profile, divisions=profile.divisions[:1])
            w.revise(change_profile(w, w.job, profile, merged))
            assert w.job.profiles[0] == merged
        else:
            w.close()
    finally:
        release.set()
        assert worker.wait(15000)
        instance.processEvents()
    assert calls == ["attempt"]
    assert worker.discard and worker.error is None and not hasattr(worker, "result")
    assert w.worker is None and not w.result and not w.inspection.records
    assert not w.export_action.isEnabled() and not w.code.toPlainText()
    assert w.isVisible() == (action != "close")
    if action == "keep":
        assert w.job != w.saved and not w.closing_after_cancel
        w.undo()
    if action in ("cancel", "division"):
        w.plan()
        assert w.worker.wait(30000)
        instance.processEvents()
        assert w.result and w.export_action.isEnabled()
        if action == "division":
            assert w.result.job == w.job != worker.job
            w.undo()
            assert w.job == worker.job and not w.review
            assert not w.ngc_action.isEnabled() and not w.export_action.isEnabled()
    w.close()


def test_save_current_undo_templates_and_save_as(desktop, tmp_path, monkeypatch):
    app, instance = desktop
    w = app.Window()
    first = tmp_path / "one.json"
    other = tmp_path / "two.json"
    copy = tmp_path / "three.json"
    paths = iter([first, other, copy])
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *args: (str(next(paths)), ""))
    assert w.save_action.shortcut().toString() == "Ctrl+S"
    w.save_action.trigger()
    original = w.job
    assert w.document.path == first and first.name in w.windowTitle()
    revised = replace(original, name="Revised")
    w.revise(revised)
    assert w.windowTitle().endswith("*")
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    result = w.result
    w.save_action.trigger()
    assert result is not None and result is w.result and w.export_action.isEnabled()
    assert app.loads(first.read_text(encoding="utf8")) == revised and w.saved == revised
    monkeypatch.setattr(app.templates, "choose", lambda *_: app.stepped())
    w.templates()
    assert w.document.path is None
    w.save_action.trigger()
    assert w.document.path == other and app.loads(other.read_text(encoding="utf8")) == w.job
    w.undo()
    assert w.document.path == first and w.job == w.saved == revised
    w.redo()
    assert w.document.path == other and w.job == w.saved
    w.undo()
    w.undo()
    assert w.job == original and w.saved == revised
    w.save_file()
    assert w.document.path == copy
    w.redo()
    assert w.document.path == copy and w.saved == original
    w.save_current()
    assert w.saved == revised and app.loads(copy.read_text(encoding="utf8")) == revised
    assert app.loads(first.read_text(encoding="utf8")) == revised
    w.close()


@pytest.mark.parametrize("external", ["replace", "missing"])
def test_stale_project_never_overwritten_on_ctrl_s(desktop, tmp_path, monkeypatch, external):
    app, _ = desktop
    file = tmp_path / "source.json"
    file.write_bytes(b"\xef\xbb\xbf" + app.dumps(app.journal()).encode())
    document, _, _ = app.startup([str(file)], with_document=True)
    w = app.Window(document.saved, document=document)
    old = w.saved
    w.revise(replace(old, name="New name"))
    notices = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda w, t, m: notices.append(m))
    if external == "missing":
        file.rename(tmp_path / "relocated.json")
    else:
        file.write_bytes(b"outside edit")
    w.save_action.trigger()
    assert len(notices) == 1 and "changed on disk" in notices[0]
    assert w.saved == old and w.windowTitle().endswith("*")
    if external == "missing":
        assert not file.exists()
    else:
        assert file.read_bytes() == b"outside edit"
    dest = tmp_path / "separate.json"
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *args: (str(dest), ""))
    w.save_file()
    assert w.document.path == dest and w.saved == w.job
    assert len(list(tmp_path.iterdir())) == 2
    w.close()


def test_rejected_park_retains_inspection_only(desktop):
    from turning.domain import Point
    from turning.examples import center_work

    app, instance = desktop
    w = app.Window(replace(center_work(), park=Point(-8, 6)))
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.tabs.currentWidget() is w.inspection
    choice = w.inspection.choice
    assert choice.count() == 4 and "park" in choice.currentText()
    assert "full tool diameter" in w.inspection.info.text()
    assert "axial tool at segment start" in w.inspection.info.text()
    assert "Check full holders" in w.inspection.info.text()
    from turning.desktop.scene import xy

    anchor = xy(w.inspection.failure.curve.a)
    assert anchor.y() != 0
    assert any(
        item.zValue() == 3 and item.pos() == anchor for item in w.inspection.view.scene().items()
    )
    for i, op in enumerate(w.job.operations):
        choice.setCurrentIndex(i)
        assert choice.currentData() == op.id and "Partial plan" in choice.currentText()
        assert w.inspection.info.text()
    assert w.result is None and not w.export_action.isEnabled()
    assert not w.play.isEnabled() and not w.code.toPlainText()
    w.close()


def test_review_progress_follows_operation_and_draft(desktop):
    from turning.examples import center_work

    app, instance = desktop
    w = app.Window(center_work())
    messages = []
    w.statusBar().messageChanged.connect(messages.append)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    planned = [s for s in messages if s.startswith("Planning toolpath ")]
    assert planned == [
        f"Planning toolpath {i}/3 · {op.name}" for i, op in enumerate(w.job.operations, 1)
    ]
    replayed = [s for s in messages if s.startswith("Checking draft stroke ")]
    count = len(w.result.strokes)
    assert replayed[0] == f"Checking draft stroke 1/{count} · {w.job.operations[0].name}"
    assert replayed[-1] == f"Checking draft stroke {count}/{count} · {w.job.operations[-1].name}"
    assert "Verify setup" in w.statusBar().currentMessage()
    w.close()


def test_progress_limits_queued_updates(desktop):
    app, _ = desktop
    worker = app.Worker(app.journal())
    messages = []
    worker.progress.connect(messages.append)
    for i in range(1, 10001):
        worker.replaying(i, 10000, "Long cycle")
    assert len(messages) <= 102
    assert "1/10000 " in messages[0] and "10000/10000 " in messages[-1]


def test_compact_toolbar_keeps_generation_and_save_visible(desktop):
    from PySide6.QtWidgets import QToolBar

    app, instance = desktop
    w = app.Window()
    w.resize(1024, 630)
    w.show()
    instance.processEvents()
    bar = w.findChild(QToolBar)
    for action in (w.save_action, w.run_action, w.export_action):
        assert bar.widgetForAction(action).isVisible()
    w.plan()
    try:
        assert w.run_action.text() == "Cancel"
        assert bar.widgetForAction(w.run_action).isVisible()
    finally:
        assert w.worker.wait(30000)
        instance.processEvents()
    assert w.run_action.text() == "Generate"
    w.close()


@pytest.mark.parametrize("angle", [0.002, 0.73, -1.2, 5.91, -5.91])
def test_display_arc_has_no_connector_or_displaced_end(desktop, angle):
    from turning import kernel as k
    from turning.desktop.scene import path, xy

    c = k.Curve.rotate(301 + 405j, 1 + 5j, angle)
    q = path([c])
    assert q.currentPosition() == xy(c.b)
    assert q.elementAt(0).isMoveTo()
    assert not any(q.elementAt(i).isLineTo() for i in range(1, q.elementCount()))
    for i in range(101):
        p = q.pointAtPercent(i / 100)
        assert abs(abs(complex(p.x(), p.y()) - c.center) - 500) < 0.00001


def test_context_guide_and_search_shortcuts(desktop, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.desktop.guide import TOPICS
    from turning.domain import Family

    app, instance = desktop
    w = app.Window(app.twin_start())
    w.show()
    instance.processEvents()
    g = w.guide
    assert set(TOPICS) == set(Family) - {Family.TAP}
    for prefix in TOPICS.values():
        assert g.topics.findText(prefix, Qt.MatchFlag.MatchStartsWith) >= 0
    assert g.topics.count() >= 30
    w.tree.setCurrentItem(w.tree.topLevelItem(3).child(0))
    QTest.keyClick(w.tree, Qt.Key.Key_F1)
    assert w.tabs.currentWidget() is g
    assert g.topics.currentText().startswith("Twin start")
    assert g.browser.textCursor().block().text().strip() == g.topics.currentText()
    monkeypatch.setattr(app.Editor, "exec", lambda *_: pytest.fail("Search opened an editor"))
    QTest.keyClicks(g.search, "finish")
    QTest.keyClick(g.search, Qt.Key.Key_Return)
    assert g.browser.textCursor().selectedText().lower() == "finish"
    g.search.setText("xyzzy123")
    g.find_next()
    assert g.note.text() == "No match"
    w.tree.setCurrentItem(w.tree.topLevelItem(1).child(0))
    w.open_help()
    assert g.topics.currentText() == "Mounted tool geometry"
    assert not g.search.text() and not g.note.text()
    assert w.job == app.twin_start() and w.worker is None
    w.close()


def test_template_help_targets(desktop):
    app, _ = desktop
    guide = app.Guide()
    for create in app.Window.template_choices().values():
        job = create()
        for index in range(len(job.operations)):
            guide.show_topic(job, ("operations", index))
            title = guide.topics.currentText()
            assert title != "Start a job"
            assert title == guide.browser.textCursor().block().text().strip()
    guide.close()


def test_mask_and_stage_ownership(desktop):
    app, _ = desktop
    w = app.Window()
    original = w.job
    assert "Blind tapped hole" not in w.template_choices()
    from turning.domain import Kind

    tool = app.Editor(w, w.job, "tools", 0)
    assert tool.form.controls["kind"].findData(Kind.TAP) == -1
    tool.close()
    w.unit_mask.setCurrentIndex(w.unit_mask.findData(app.Units.MM))
    assert w.job == replace(original, units=app.Units.MM)
    d = app.Editor(w, w.job, "operations", 0)
    c = d.form.controls
    assert d.pages.widget(1).isAncestorOf(c["cleanup"])
    assert d.pages.widget(2).isAncestorOf(c["spring"])
    assert c["doc"].text() == "1.27" and not c["count"].isEnabled()
    c["leave_dia"].setText("0.24")
    c["doc"].setText("invalid")
    d.by_count.click()
    assert not c["doc"].isEnabled() and c["count"].isEnabled()
    c["count"].setText("3")
    op = d.build().operations[0]
    assert op.count == 3 and op.doc is None and op.leave_dia == 0.24
    d.by_depth.click()
    c["doc"].setText("1.5")
    assert d.build().operations[0].doc == 1.5
    d.close()
    w.undo()
    assert w.job == original and w.unit_mask.currentData() == original.units
    w.close()


def test_quadrant_and_profile_rows(desktop, monkeypatch):
    from math import pi

    from PySide6.QtWidgets import QPushButton

    from turning.desktop.arcs import Quarter

    app, _ = desktop
    w = app.Window()
    q = Quarter(w, 10j, app.Units.MM)
    for mode in [0, 1]:
        q.tangent.setCurrentIndex(mode)
        for (z, x), button in q.buttons.items():
            button.click()
            q.radius.setText("2")
            c = q.choice
            assert abs(c.sweep) == pytest.approx(pi / 2)
            assert c.b == 10j + (2j * x - 2 * z if mode else 2 * z - 2j * x)
            assert abs(c.point(1) - c.b) < 1e-9
    q.radius.setText("nan")
    assert q.choice is None and not q.apply.isEnabled()
    d = app.Editor(w, w.job, "profiles", 0)
    grid = d.grid
    assert all(grid.isColumnHidden(j) for j in (4, 5, 6))

    def press(name):
        next(b for b in grid.parentWidget().findChildren(QPushButton) if b.text() == name).click()

    grid.setCurrentCell(2, 1)
    press("Add row")
    assert grid.currentRow() == 3 and grid.item(4, 0).text() == "J"
    press("Move down")
    assert grid.currentRow() == 4 and grid.item(3, 0).text() == "J"
    press("Move up")
    press("Remove row")
    assert d.build() == w.job

    def choose(dialog):
        dialog.radius.setText("0.01")
        dialog.select((-1, -1))
        return 1

    monkeypatch.setattr(Quarter, "exec", choose)
    grid.setCurrentCell(3, 1)
    press("90° quadrant…")
    assert grid.item(3, 6).text() and grid.item(3, 4).text()
    press("To line")
    assert all(not grid.item(3, j).text() for j in range(4, 7))
    d.close()
    w.close()


def test_code_editor_isolation_and_save(desktop, tmp_path, monkeypatch):
    app, instance = desktop
    w = app.Window()
    e = w.editor
    draft = "M2\nG1 X2\nG1 X3"
    e.update_draft(draft)
    w.tabs.setCurrentWidget(e)
    instance.processEvents()
    assert e.text.toPlainText() == draft
    e.find.setText("G1")
    e.replacement.setText("G10")
    e.replace_all()
    assert e.text.toPlainText() == draft.replace("G1", "G10")
    e.update_draft("M2")
    assert e.text.toPlainText() != e.draft
    w.file_action("undo")
    assert e.text.toPlainText() == draft
    path = tmp_path / "program.ngc"
    path.write_bytes(b"G20\r\nM2\r\n")
    e.read(path)
    e.text.insertPlainText("(test)")
    w.file_action("save")
    assert path.read_bytes() == b"(test)G20\r\nM2\r\n"
    path.write_bytes(b"external")
    messages = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda *args: messages.append(args[-1]))
    assert not e.save() and messages and path.read_bytes() == b"external"
    monkeypatch.setattr(w, "check_file", messages.append)
    e.check()
    assert messages[-1] == e.text.toPlainText()
    e.use_draft()
    assert e.text.toPlainText() == "M2"
    w.close()


def test_replay_failure_opens_inspect_without_an_export(desktop, monkeypatch):
    from turning import kernel as k
    from turning import replay as replay_module

    app, instance = desktop
    w = app.Window()

    def reject(*args):
        raise k.GeometryError("Injected boundary rejection")

    monkeypatch.setattr(replay_module, "boundary_bound", reject)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.tabs.currentWidget() == w.inspection
    assert "Replay line" in w.inspection.info.text()
    assert "Injected boundary rejection" in w.inspection.info.text()
    assert w.inspection.failure.tool == 1
    assert not w.export_action.isEnabled() and not w.play.isEnabled()
    assert not w.code.toPlainText() and not w.editor.draft
    w.close()


@pytest.mark.parametrize("unit", ["in", "mm"])
def test_small_ccgt_requires_measured_lengths(desktop, unit):
    app, _ = desktop
    j = replace(app.journal(), units=app.Units(unit))
    w = app.Window(j)
    d = app.Editor(w, j, "tools", 0)
    s = d.suggestion
    s.code.setCurrentText("CCGT 06 02 04-UM 1515")
    assert s.use.isEnabled()
    s.use.click()
    assert d.form.readers["primary"]() == d.form.readers["secondary"]() == 6
    assert (
        "usable length" in d.mount_view.status.text() and f" {unit}." in d.mount_view.status.text()
    )
    with pytest.raises(ValueError, match="outside straight side"):
        d.build()
    for side in ("primary", "secondary"):
        d.form.controls[side].setText("0.19" if unit == "in" else "4.9")
    t = d.build().tools[0]
    assert (t.ic, t.included, t.nose) == (6.35, 80, 0.3969)
    assert t.q == j.tools[0].q and t.mount == j.tools[0].mount
    assert d.mount_view.view.scene().items()
    d.form.controls["nose"].setText(".008" if unit == "in" else ".2")
    assert d.build().tools[0].nose == j.units.mm(0.008 if unit == "in" else 0.2)
    d.close()
    w.close()


def test_worker_reuses_only_verified_current_document(desktop, monkeypatch):
    from turning import kernel as k
    from turning import replay as replay_module
    from turning.examples import center_work

    app, instance = desktop
    job = center_work()
    w = app.Window(job)

    def run():
        w.plan()
        worker = w.worker
        assert worker.wait(30000)
        instance.processEvents()
        return worker

    assert run().reused == 0
    previous = w.prefix
    a, b, c = job.operations
    updated = replace(job, operations=(a, b, replace(c, finish=replace(c.finish, rpm=712))))
    w.revise(updated)
    assert w.result is None and w.prefix is previous and not w.code.toPlainText()

    def reject(*_):
        raise k.GeometryError("Injected failure while validating reused motion")

    with monkeypatch.context() as mp:
        mp.setattr(replay_module, "boundary_bound", reject)
        assert run().error
        assert w.prefix is previous and not w.export_action.isEnabled()
    w.plan()
    pending = w.worker
    w.undo()
    w.redo()
    assert pending.wait(30000)
    instance.processEvents()
    assert pending.discard and w.result is None and w.prefix is previous
    assert run().reused == 2 and w.result.job == updated
    assert "Reused 2/3" in w.statusBar().currentMessage()
    w.new_document(updated)
    assert w.prefix is None and run().reused == 0
    w.undo()
    assert w.prefix is None
    w.undo()
    assert w.job == job
    w.close()


@pytest.mark.parametrize("rounded", [False, True])
def test_edit_intersection(desktop, monkeypatch, rounded):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.desktop.arcs import RadiusSelector
    from turning.desktop.scene import xy
    from turning.domain import Point, Profile, Role, Units, Vertex
    from turning.storage import dumps, loads

    app, instance = desktop
    w = app.Window()
    u = Units.IN
    points = [(2, 0.015), (1.95, -0.015), (1.95, -0.50), (1.70, -0.50), (1.70, 0.015), (2, 0.015)]
    p = Profile(
        "Demo",
        tuple(
            Vertex(
                Point.display(x, z, u),
                Role.BOUNDARY if i in (0, 4, 5) else Role.CONTOUR,
                id=f"V{i + 1}",
            )
            for i, (x, z) in enumerate(points)
        ),
    )
    job = replace(w.job, units=u, profiles=(replace(p, vertices=p.vertices[:-1]),), operations=())
    e = app.Editor(w, job, "profiles", 0)
    e.show()
    instance.processEvents()
    from PySide6.QtWidgets import QPushButton

    e.grid.setCurrentCell(4, 1)
    next(
        b for b in e.grid.parentWidget().findChildren(QPushButton) if b.text() == "Add row"
    ).click()
    for j, val in enumerate(["V6", "2", ".015", "boundary"]):
        e.grid.item(5, j).setText(val)
    s = e.section
    e.apply()
    assert "V6" in s.error and "V1" in s.error and e.grid.currentRow() == 5
    s.merge.click()
    s.blank.click()
    s.ids.click()
    instance.processEvents()
    view = s.view
    assert view.viewport().cursor().shape() == Qt.CursorShape.ArrowCursor

    def click(i):
        QTest.mouseClick(
            view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(xy(view.points[i]))
        )
        instance.processEvents()

    click(1)
    assert view.highlight == 1 and e.grid.currentRow() == 1
    arc = RadiusSelector(e, view.points[0], view.points[1], u)
    arc.show()
    instance.processEvents()
    for thumbnail in arc.views:
        assert thumbnail.viewport().rect().contains(thumbnail.mapFromScene(arc.rect).boundingRect())
    assert float(arc.radius.text()) == pytest.approx(0.0305)
    arc.radius.setText(".03")
    assert not any(b.isEnabled() for b in arc.buttons)
    arc.radius.setText(".05")
    assert len(arc.curves) == 2
    arc.close()
    monkeypatch.setattr(app.QInputDialog, "getDouble", lambda *args: (0.01, True))
    monkeypatch.setattr(app.QInputDialog, "getItem", lambda *args: (args[3][1], True))
    from turning.desktop.chamfer import Chamfer

    def choose_size(dialog):
        dialog.value.setText(".01")
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(Chamfer, "exec", choose_size)
    (s.radius if rounded else s.chamfer).click()
    assert e.grid.vertex_count() == 5 and view.points[1] == p.vertices[1].point.zx
    assert e.grid.item(1, 7).text() == ("R 0.01" if rounded else "C 0.01")
    s.from_here.click()
    click(4)
    assert len(s.region.zones) == 2
    saved = loads(dumps(e.build()))
    q = saved.profiles[0]
    assert len(q.vertices) == 6 and q.divisions[0].start == q.vertices[2].id
    e.close()
    f = app.Editor(w, saved, "profiles", 0)
    assert f.grid.vertex_count() == 5 and f.build() == saved
    assert f.divisions.item(0, 1).text() == "V2"
    f.section.pick(1)
    f.grid.item(1, 2).setText("-.02")
    f.section.refresh()
    assert f.section.region and f.section.base.vertices[2].corner.original.z == u.mm(-0.02)
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QContextMenuEvent

    f.show()
    instance.processEvents()
    grid = f.grid
    grid.setCurrentCell(1, 2)
    QTest.keyClick(grid, Qt.Key.Key_Delete)
    assert f.get_break(1) and grid.item(1, 2).text() == "-.02"
    grid.setCurrentCell(1, 7)
    QTest.keyClick(grid, Qt.Key.Key_Delete)
    assert not f.get_break(1) and len(f.section.region.profile.vertices) == 5
    f.history.undo.click()
    assert f.get_break(1) and len(f.section.region.profile.vertices) == 6
    grid.setCurrentCell(0, 7)
    pos = grid.visualItemRect(grid.item(1, 7)).center()
    event = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, pos, grid.viewport().mapToGlobal(pos))

    def choose_delete():
        menu = instance.activePopupWidget()
        action = menu.actions()[0]
        QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(action).center())

    QTimer.singleShot(0, choose_delete)
    instance.sendEvent(grid.viewport(), event)
    assert not f.get_break(1) and grid.currentRow() == 1
    f.history.undo.click()
    assert f.get_break(1)
    f.section.clear_break.click()
    assert len(f.section.region.profile.vertices) == 5 and f.section.base.divisions[0].start == "V2"
    f.close()
    w.close()


@pytest.mark.parametrize("rounded", [False, True])
def test_break_scope_uses_authored_names_and_physical_keys(desktop, rounded):
    from turning.desktop.corners import expand
    from turning.desktop.coverage import Coverage
    from turning.desktop.edit import scope_forms
    from turning.domain import CornerBreak, Units
    from turning.geometry import resolve

    app, _ = desktop
    j = app.journal()
    p = replace(j.profiles[0], divisions=())
    i = next(i for i, v in enumerate(p.vertices) if v.id == "C")
    spec = CornerBreak(p.vertices[i].point, 0.254, rounded)
    q = expand(p, {i: ("C.break", spec)})
    r = resolve(q)
    forms = scope_forms(r, Units.IN, j.operations[0])
    scope = Coverage(r, *forms)
    edges = forms[1]
    b = edges.controls["edge:C.break"]
    assert edges.labelForField(b).text() == ("C · R 0.01" if rounded else "C · C 0.01")
    assert all(
        ".break" not in item.toolTip() for view in scope.maps for item in view.edges.values()
    )
    assert scope.maps[1].edges[p.vertices[i + 1].id].toolTip() == f"C → {p.vertices[i + 1].id}"
    scope.pick(1, "C.break")
    assert b.isChecked() and not edges.controls["edge:C"].isChecked()
    assert not scope.conflicts


def test_pan_from_fit_and_beyond_scene_does_not_pick(desktop):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtTest import QTest

    from turning.desktop.scene import xy

    app, instance = desktop
    w = app.Window()
    e = app.Editor(w, w.job, "profiles", 0)
    e.show()
    instance.processEvents()
    s = e.section
    view = s.view
    view.fit()
    instance.processEvents()

    def drag(start, delta, button):
        before = view.mapFromScene(QPointF())
        QTest.mousePress(view.viewport(), button, pos=start)
        QTest.mouseMove(view.viewport(), start + delta)
        QTest.mouseRelease(view.viewport(), button, pos=start + delta)
        instance.processEvents()
        shift = view.mapFromScene(QPointF()) - before
        assert (shift - delta).manhattanLength() <= 2

    s.pick(0)
    original = view.mapFromScene(xy(view.points[3]))
    delta = QPoint(62, 34)
    if not view.viewport().rect().contains(original + delta):
        delta = -delta
    drag(original, delta, Qt.MouseButton.LeftButton)
    assert e.grid.currentRow() == 0 and not view.auto
    s.refresh()
    assert (view.mapFromScene(xy(view.points[3])) - original - delta).manhattanLength() <= 2
    view.scale(0.02, 0.02)
    for i in range(8):
        drag(view.viewport().rect().center(), QPoint(80, -50), Qt.MouseButton.MiddleButton)
    view.fit()
    instance.processEvents()
    assert view.auto and (view.mapFromScene(xy(view.points[3])) - original).manhattanLength() <= 2
    e.close()
    w.close()


def test_datum_lines_independent_of_minor_grid(desktop):
    from PySide6.QtCore import QPointF, QRectF

    from turning.desktop.scene import Preview
    from turning.domain import Units

    _, instance = desktop
    view = Preview()
    view.units = Units.IN
    view.resize(460, 300)
    view.bounds = QRectF(-10, -10, 20, 20)
    view.scene().setSceneRect(view.bounds)
    view.show()
    instance.processEvents()
    view.fit()
    for grid in (False, True):
        view.grid = grid
        image = view.viewport().grab().toImage()
        ratio = image.devicePixelRatio()
        x, y = view.mapFromScene(QPointF()).toTuple()

        def rgb(i, j, image=image, ratio=ratio):
            return image.pixelColor(int(i * ratio), int(j * ratio))

        assert any(rgb(i, y).green() > 130 and rgb(i, y).blue() > 185 for i in range(80, 160))
        assert any(rgb(x, i).red() > 130 and rgb(x, i).blue() > 185 for i in range(40, 120))
    view.close()


@pytest.mark.parametrize("unit", ["in", "mm"])
def test_add_tool_ccgt_from_popup(desktop, monkeypatch, unit):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.build_info import source_id
    from turning.desktop import create
    from turning.domain import Units

    app, instance = desktop
    w = app.Window(replace(app.journal(), units=Units(unit)))
    assert source_id()[:8] in w.windowTitle()
    monkeypatch.setattr(create.QInputDialog, "getItem", lambda *args: ("OD turning", True))

    def select(editor):
        editor.show()
        instance.processEvents()
        suggestion = editor.suggestion
        code = suggestion.code
        code.setEditText("ccgt")
        assert "5 CCGT" in suggestion.note.text() and not suggestion.use.isEnabled()
        rows = [i for i in range(code.count()) if code.itemText(i).startswith("CCGT")]
        assert len(rows) == 5
        for i in rows:
            code.showPopup()
            instance.processEvents()
            menu = code.view()
            idx = code.model().index(i, 0)
            menu.scrollTo(idx)
            QTest.mouseClick(
                menu.viewport(), Qt.MouseButton.LeftButton, pos=menu.visualRect(idx).center()
            )
            instance.processEvents()
            assert code.currentText() == code.itemText(i) and suggestion.use.isEnabled()
            suggestion.use.click()
            assert editor.form.controls["name"].text() == code.itemText(i)
        editor.apply()
        return editor.result()

    monkeypatch.setattr(create.Editor, "exec", select)
    create.tool(w)
    insert = w.job.tools[-1]
    assert insert.name.startswith("CCGT 09 T3 08")
    assert (insert.included, insert.ic, insert.nose) == (80, 9.525, 0.7938)
    w.undo()
    w.close()


def test_open_wire_entry_local_history_and_partial_close(desktop, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from turning.desktop.arcs import Quarter
    from turning.domain import Profile

    app, instance = desktop
    w = app.Window()
    j = replace(w.job, profiles=(Profile("New", ()),), operations=())
    e = app.Editor(w, j, "profiles", 0)
    e.show()
    instance.processEvents()
    t = e.grid

    def undo():
        t.setFocus()
        QTest.keyClick(t, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        instance.processEvents()

    def redo():
        t.setFocus()
        QTest.keyClick(t, Qt.Key.Key_Y, Qt.KeyboardModifier.ControlModifier)
        instance.processEvents()

    def input_point(i, x, z):
        t.item(i, 1).setText(x)
        t.item(i, 2).setText(z)
        assert t.rowCount() == i + 2

    input_point(0, "1", "0")
    input_point(1, "1", "-.5")
    input_point(2, ".5", "-.5")
    e.section.refresh()
    assert t.open_wire and not e.section.error and not e.section.region
    assert set(e.section.curves) == {1, 2}
    t.item(3, 1).setText(".5")
    e.close_wire.click()
    assert t.open_wire and "Row 4" in e.section.error and t.item(3, 1).text() == ".5"
    undo()
    assert t.rowCount() == 4 and t.item(3, 1).text() == ""
    redo()
    assert t.rowCount() == 5 and t.item(3, 1).text() == ".5"
    t.item(3, 2).setText("0")
    e.close_wire.click()
    assert t.vertex_count() == 4 and not t.open_wire and e.section.region
    undo()
    assert t.open_wire and t.rowCount() == 5 and 0 not in e.section.curves
    redo()
    assert not t.open_wire and t.vertex_count() == 4 and 0 in e.section.curves
    e.section.divide.click()
    e.section.pick(0)
    e.section.pick(2)
    assert len(e.section.region.zones) == 2
    undo()
    assert not e.divisions.rowCount() and len(e.section.region.zones) == 1
    redo()
    assert len(e.section.region.zones) == 2
    undo()
    e.close_wire.click()
    assert t.open_wire and t.currentRow() == 4

    def select(d):
        d.radius.setText(".02")
        d.select((-1, -1))
        return 1

    monkeypatch.setattr(Quarter, "exec", select)
    from PySide6.QtWidgets import QPushButton

    next(b for b in e.findChildren(QPushButton) if "quadrant" in b.text()).click()
    assert t.rowCount() == 6 and t.item(4, 6).text()
    undo()
    assert t.rowCount() == 5 and all(not t.item(4, j).text() for j in (1, 2, 4, 5, 6))
    t.item(4, 1).setText(".45")
    assert not e.history.redo.isEnabled()
    assert not w.undo_stack
    e.reject()
    w.close()


@pytest.mark.parametrize("inch", [False, True])
def test_max_chamfer_accounts_for_adjacent_break_and_undo(desktop, inch, monkeypatch):
    from turning.desktop.chamfer import Chamfer
    from turning.domain import Point, Profile, Units, Vertex

    app, instance = desktop
    w = app.Window()
    u = Units.IN if inch else Units.MM
    p = Profile(
        "Box",
        tuple(
            Vertex(Point(z, r), id=str(i))
            for i, (z, r) in enumerate(((0, 1), (0, 6), (-9, 6), (-9, 1)))
        ),
    )
    j = replace(w.job, units=u, profiles=(p,), operations=())
    e = app.Editor(w, j, "profiles", 0)
    e.show()
    instance.processEvents()

    def choose(d):
        if d.row == 0:
            d.value.setText(str(u.display(1.25)))
        else:
            assert d.limit == pytest.approx(3.75)
            d.maximum.click()
            assert u.mm(float(d.value.text())) == pytest.approx(
                3.75 - u.mm(d.step), abs=u.mm(d.step) * 1.001
            )
        d.accept()
        return d.result()

    monkeypatch.setattr(Chamfer, "exec", choose)
    for i in (0, 1):
        e.section.pick(i)
        e.section.chamfer.click()
        assert e.section.region and e.grid.vertex_count() == 4
    result = e.build()
    assert len(result.profiles[0].vertices) == 6
    e.history.undo.click()
    assert not e.grid.item(1, 7).text() and e.grid.item(0, 7).text()
    e.history.redo.click()
    assert e.build() == result
    e.reject()
    w.close()


@pytest.mark.parametrize("divided", [False, True])
def test_max_chamfer_stops_at_nonadjacent_corner(desktop, divided):
    from turning.desktop.chamfer import Chamfer
    from turning.domain import Division, Point, Profile, Units, Vertex

    app, _ = desktop
    w = app.Window()
    points = ((0, 1), (0, 11), (10, 11), (10, 10), (1, 10), (1, 1))
    wire = Profile(
        "L",
        tuple(Vertex(Point(z, r), id=str(i)) for i, (z, r) in enumerate(points)),
        divisions=(Division("1", "4"),) if divided else (),
    )
    dlg = Chamfer(w, wire, 1, {}, "break", Units.MM, False)
    assert dlg.limit == 10
    dlg.maximum.click()
    assert dlg.value.text() == "1.9999"
    with pytest.raises(ValueError):
        dlg.candidate(2)
    dlg.accept()
    assert dlg.result_entry[1].size == 1.9999
    w.close()


def test_inspect_finish_contacts(desktop):
    from turning.desktop.inspection import Inspection
    from turning.examples import journal

    job = journal()
    panel = Inspection()
    panel.snapshots(generate(job), job.operations[0])
    assert "J→D" in panel.info.text() and "D→E" in panel.info.text()
    assert "0.0314961 in" in panel.info.text()
    panel.close()


def test_cleanup_exit_control(desktop):
    app, _ = desktop
    j = app.journal()
    w = app.Window(j)
    editor = app.Editor(w, j, "operations", 0)
    option = editor.form.controls["trim_cleanup"]
    assert not option.isChecked()
    option.setChecked(True)
    assert editor.build().operations[0].trim_cleanup
    editor.form.controls["cleanup"].setChecked(False)
    assert not editor.build().operations[0].trim_cleanup
    w.close()


def test_step_lines_and_playback_focus(desktop):
    from turning.playback import clock_text

    app, instance = desktop
    w = app.Window()
    w.resize(1240, 740)
    w.show()
    w.show_code.click()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.preview.path_mode == "Cutting edge"
    w.paths.setCurrentText("Programmed X/Z")
    assert w.preview.path_mode == "Programmed X/Z"
    assert w.clock.text() == f"Est. 00:00:00 / {clock_text(w.times[-1])}"
    assert "Toolpath 1" in w.readout.toolTip()
    original = w.centralWidget().sizes()
    lines = w.review.listing.motion_lines
    for i in range(3):
        w.next_line.click()
        assert w.current_motion == (i, 1.0)
        assert w.source_line == lines[i]
        assert w.code.textCursor().blockNumber() == lines[i] - 1
    w.prev_line.click()
    assert w.current_motion == (1, 1.0)
    w.paths.setCurrentText("Off")
    assert w.current_motion == (1, 1.0) and w.preview.path_mode == "Off"
    w.play.click()
    assert w.navigator.isHidden() and w.focus.isChecked()
    w.next_line.click()
    assert not w.timer.isActive() and w.current_motion == (2, 1.0)
    assert not w.navigator.isHidden() and not w.focus.isChecked()
    assert original == w.centralWidget().sizes()
    w.focus.trigger()
    w.play.click()
    w.pause()
    assert w.navigator.isHidden()
    w.focus.trigger()
    w.play.click()
    w.refresh()
    assert not w.navigator.isHidden()
    assert not w.next_line.isEnabled() and not w.clock.text()
    w.close()


def test_comment_colors_in_preview_and_editor(desktop):
    app, _ = desktop
    w = app.Window()
    for pane in (w.code, w.editor.text):
        pane.setPlainText("G1 X2 (Feed along X) ; check F0.01")
        pane.syntax.rehighlight()
        block = pane.document().firstBlock()
        colors = {
            block.text()[span.start : span.start + span.length]: span.format.foreground()
            .color()
            .name()
            for span in block.layout().formats()
        }
        assert colors["(Feed along X)"] == colors["; check F0.01"] == "#e8e4d9"
        assert colors["G1"] == "#76d698" and colors["X2"] == "#edb85f"
        pane.document().setModified(False)
    w.close()


def test_project_column_recovers_after_focus_and_playback(desktop):
    app, instance = desktop
    w = app.Window()
    w.resize(1220, 740)
    w.show()
    w.show_code.click()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    split = w.centralWidget()
    split.moveSplitter(0, 1)
    instance.processEvents()
    assert 0 < split.sizes()[0] <= 16
    assert split.handle(1).isVisible() and split.handle(1).width() >= 8
    assert w.navigator.buttons.isHidden()
    w.focus.trigger()
    w.focus.trigger()
    instance.processEvents()
    assert 0 < split.sizes()[0] <= 16
    split.moveSplitter(340, 1)
    instance.processEvents()
    assert w.navigator.buttons.isVisible()
    wanted = split.sizes()[0]
    w.play.click()
    assert w.navigator.isHidden()
    w.resize(1350, 760)
    instance.processEvents()
    w.focus.trigger()
    instance.processEvents()
    assert split.sizes()[0] == wanted
    w.pause()
    assert not w.focus.isChecked() and w.navigator.width() == wanted

    # Reproduce an already collapsed pane independently of the drag guard.
    split.setCollapsible(0, True)
    split.setSizes([0, 1200])
    assert not w.navigator.isHidden() and split.sizes()[0] == 0
    w.focus.trigger()
    w.focus.trigger()
    assert w.navigator.width() == wanted
    w.play.click()
    w.focus.trigger()
    w.focus.trigger()
    w.pause()
    assert w.navigator.isHidden() and w.focus.isChecked()
    w.focus.trigger()
    instance.processEvents()
    assert split.sizes()[0] == wanted
    w.close()


def test_workspace_tab_order(desktop):
    app, _ = desktop
    w = app.Window()
    assert w.tree.topLevelItem(3).text(0) == "Toolpaths"
    assert [w.tabs.tabText(i) for i in range(w.tabs.count())] == [
        "Section",
        "Edit",
        "Setup",
        "Inspect",
        "Info/Help",
    ]
    assert [w.tabs.widget(i) for i in range(1, 5)] == [w.editor, w.sheet, w.inspection, w.guide]
    assert w.tabs.currentIndex() == 0
    w.close()


def test_project_rows_share_header_margin(desktop):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    app, instance = desktop
    w = app.Window()
    w.show()
    instance.processEvents()
    tree = w.tree
    view = tree.viewport()
    for i in range(4):
        root = tree.topLevelItem(i)
        entry = root.child(0)
        rect = tree.visualItemRect(root)
        # Spanned group rows include the disclosure gutter in visualItemRect.
        if root.isFirstColumnSpanned():
            rect.setLeft(rect.left() + tree.indentation())
        gutter = QPoint(rect.left() // 2, rect.center().y())
        QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=gutter)
        assert not root.isExpanded()
        QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=gutter)
        assert root.isExpanded()
        y = tree.visualItemRect(entry).center().y()
        QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPoint(rect.left() + 4, y))
        assert tree.currentItem() == entry
        # Ink should appear in the former extra indent, before the old text origin.
        strip = tree.visualItemRect(entry)
        strip.setLeft(rect.left())
        strip.setWidth(tree.indentation())
        pixels = view.grab(strip).toImage()
        assert any(
            pixels.pixelColor(x, y).lightness() > 150
            for x in range(pixels.width())
            for y in range(pixels.height())
        )
    w.close()


def test_inspect_reports_local_edge_reach_in_project_units(desktop):
    from turning import kernel as k
    from turning.domain import Units
    from turning.stock import Command, Rejected, StockState
    from turning.tooling import mount

    app, _ = desktop
    original = app.journal()
    tool = replace(original.tools[0], primary=0.2)
    job = replace(original, tools=(tool,))
    block = k.box(-10, 0, 0, 10)
    cmd = Command(k.Curve(2 + 8j, -6 + 8j), mount(tool), block)
    with pytest.raises(Rejected, match="Nonproductive") as caught:
        StockState(block).apply([cmd])
    w = app.Window(job)
    for units in (Units.MM, Units.IN):
        w.inspection.rejected(replace(job, units=units), caught.value.diagnostic)
        text = w.inspection.info.text()
        assert "Teal usable" in text and "Pink noncutting" in text
        assert f"Primary usable length {units.display(0.2):.6g} {units.value}" in text
        assert f"segment reaches {units.display(1.937648744):.6g} {units.value}" in text
        assert w.inspection.zoom.isEnabled()
    assert w.job == job and not w.export_action.isEnabled()
    w.close()


def test_compare_saved_review_and_project(desktop, tmp_path, monkeypatch):
    from turning.catalog import write_snapshot

    app, instance = desktop
    w = app.Window()
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.review
    messages = []
    monkeypatch.setattr(app.QMessageBox, "information", lambda *args: messages.append(args[2]))
    monkeypatch.setattr(app.QMessageBox, "warning", lambda *args: messages.append(args[2]))
    file = tmp_path / "sheet.txt"
    monkeypatch.setattr(app.QFileDialog, "getOpenFileName", lambda *args: (str(file), ""))
    file.write_text(w.review.text(w.job, setup_only=True), encoding="utf8", newline="\r\n")
    w.check_review()
    assert "Setup sheet matches" in messages[-1] and "no saved file" in messages[-1]
    project = tmp_path / "test.json"
    w.write_project(project)
    snapshot = tmp_path / "tools.json"
    write_snapshot(snapshot, w.job.tools)
    w.attach_snapshot(snapshot)
    w.check_review()
    assert "differs at line 1" in messages[-1]
    full = w.review.text(w.job, w.snapshot)
    file.write_text(full, encoding="utf8")
    w.check_review()
    assert "Full review matches" in messages[-1] and "test.json on disk" in messages[-1]
    assert "snapshot matches" in messages[-1]
    assert "test.ngc matches" in messages[-1]
    companion = project.with_suffix(".ngc")
    altered = w.review.listing.text.replace("G18 G7", "G17 G7")
    companion.write_bytes(altered.encode())
    w.check_review()
    assert "Full review matches" in messages[-1] and "NGC differs" in messages[-1]
    assert "G-code line 3" in messages[-1] and companion.read_bytes() == altered.encode()
    w.check_file(altered)
    assert "G-code line 3" in messages[-1]
    w.check_file(w.review.listing.text)
    assert "Text matches" in messages[-1]
    companion.unlink()
    w.check_review()
    assert "No companion test.ngc" in messages[-1]
    project.write_bytes(b"external")
    snapshot.write_bytes(b"external")
    w.check_review()
    assert "Project file changed" in messages[-1] and "snapshot changed" in messages[-1]
    file.write_text(full.replace("G18 G7", "G17 G7"), encoding="utf8")
    before = file.read_bytes()
    w.check_review()
    assert "G-code line 3" in messages[-1]
    assert (
        file.read_bytes() == before and project.read_bytes() == snapshot.read_bytes() == b"external"
    )

    class FailedCommit(app.QSaveFile):
        def commit(self):
            self.cancelWriting()
            return False

    monkeypatch.setattr(app, "QSaveFile", FailedCommit)
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *args: (str(file), ""))
    count = len(messages)
    w.export()
    assert len(messages) == count + 1 and file.read_bytes() == before
    w.close()


@pytest.mark.parametrize("template", ["thread", "tap"])
def test_unposted_steps_never_replace_an_existing_program(desktop, tmp_path, template):
    from turning.examples import tapped_hole

    app, instance = desktop
    w = app.Window(app.twin_start() if template == "thread" else tapped_hole())
    path = tmp_path / f"{template}.json"
    ngc = path.with_suffix(".ngc")
    ngc.write_bytes(b"existing")
    w.plan()
    assert w.worker.wait(60000)
    instance.processEvents()
    assert w.review.listing.review_only and not w.ngc_action.isEnabled()
    assert all(s.startswith(("(", ";")) for s in w.editor.text.toPlainText().splitlines())
    w.write_project(path)
    assert path.exists() and ngc.read_bytes() == b"existing"
    assert "NGC differs" in w.companion_status()
    ngc.write_bytes(w.review.listing.text.encode())
    assert "Simulation only" in w.companion_status()
    assert not w.ngc_action.isEnabled()
    w.close()


def test_save_paired_review_ngc(desktop, tmp_path, monkeypatch):
    app, instance = desktop
    w = app.Window()
    path = tmp_path / "my.project.json"
    ngc = path.with_suffix(".ngc")
    assert not w.ngc_action.isEnabled()
    w.write_project(path)
    assert not ngc.exists()
    w.plan()
    assert w.worker.wait(60000)
    instance.processEvents()
    assert w.ngc_action.isEnabled()
    w.ngc_action.trigger()
    draft = w.review.listing.text
    assert (
        ngc.read_bytes() == draft.encode()
        and draft.splitlines().count("M2") == 1
        and draft.endswith("M5\nM2\n")
    )
    ngc.write_bytes(b"(manual)")
    buttons = app.QMessageBox.StandardButton
    monkeypatch.setattr(app.QMessageBox, "question", lambda *_: buttons.No)
    w.save_current()
    assert ngc.read_bytes() == b"(manual)"
    monkeypatch.setattr(app.QMessageBox, "question", lambda *_: buttons.Yes)
    w.save_current()
    assert ngc.read_bytes() == draft.encode()
    copy = tmp_path / "second"
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *_: (str(copy), ""))
    w.save_file()
    assert copy.with_suffix(".ngc").read_bytes() == draft.encode()
    assert copy.with_suffix(".json").exists()
    w.revise(replace(w.job, name="Changed"))
    assert not w.ngc_action.isEnabled()
    w.save_current()
    assert copy.with_suffix(".ngc").read_bytes() == draft.encode()
    assert "NGC unchanged" in w.statusBar().currentMessage()
    w.close()


@pytest.mark.parametrize("sample", ["twin_start", "bore_thread", "tapered_thread"])
def test_mounted_thread_overlay(desktop, sample):
    from PySide6.QtCore import QPointF

    from turning import examples
    from turning.desktop.thread_size import ThreadSize

    app, instance = desktop
    w = app.Window()
    j = getattr(examples, sample)()
    op, tool = j.operations[-1], j.tools[-1]
    d = ThreadSize(w, op.thread, op.internal, j.units, tool)
    d.show()
    instance.processEvents()
    t, view = d.candidate, d.view
    assert d.overlay.isChecked() and d.overlay.isEnabled()
    assert "narrower than target" in d.section_note.text()
    # Probe the display path on either side of both kernel-measured pitch
    # crossings. X diameter is displayed downward in radius coordinates.
    outline = view.insert_path(100, 0, 0)
    pitch_y = 50 * (t.pitch_diameter - t.diameter)
    lo, hi = view.section.limits
    for x, inside in [
        (lo - 0.001, False),
        (lo + 0.001, True),
        (hi - 0.001, True),
        (hi + 0.001, False),
    ]:
        assert outline.contains(QPointF(x * 100, pitch_y)) == inside
    shown = view.grab().toImage()
    d.overlay.click()
    assert not view.show_insert and view.grab().toImage() != shown and t == d.candidate
    d.entries["bottom"].clear()
    assert view.section is None and not d.overlay.isEnabled()
    d.fill_basic()
    assert view.section and not view.show_insert
    d.close()
    other = ThreadSize(w, op.thread, op.internal, j.units, replace(tool, included=55))
    assert other.view.section is None and not other.overlay.isEnabled()
    assert other.apply.isEnabled() and "unavailable" in other.section_note.text()
    w.close()


def test_rough_peck_editor_and_line_steps(desktop):
    from turning.examples import journal

    app, instance = desktop
    w = app.Window()
    e = app.Editor(w, journal(), "operations", 0)
    box = e.form.controls["rough_peck"]
    assert not box.isEnabled() and float(box.text()) == 0.25
    e.peck_enabled.click()
    assert box.isEnabled() and e.build().operations[0].rough_peck == 6.35
    box.setText("0")
    with pytest.raises(ValueError, match="peck length"):
        e.build()
    box.setText(".175")
    e.stages[0].controls["rpm"].setText("120")
    assert "1.25 s" in e.peck_note.text()
    job = e.build()
    e.stages[0].controls["active"].click()
    assert not box.isEnabled() and not e.build().operations[0].rough_peck
    w.new_document(job)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    lines = w.review.listing.motion_lines
    i = next(i for i, r in enumerate(w.result.stock.history) if r.command.dwell)
    for _ in range(i + 1):
        w.step_line(1)
    assert w.source_line == lines[i] and not w.in_dwell
    w.step_line(1)
    assert w.source_line == lines[i] + 1 and w.in_dwell and "Chip break" in w.readout.text()
    assert w.current_motion == (i, 1)
    w.step_line(1)
    assert w.source_line == lines[i + 1] and not w.in_dwell
    w.step_line(-1)
    assert w.source_line == lines[i] + 1 and w.in_dwell
    w.step_line(-1)
    assert w.source_line == lines[i] and not w.in_dwell
    w.seek(100000 * (w.timeline.arrival(i) + 0.1) / w.times[-1])
    assert w.source_line == lines[i] + 1 and w.current_motion == (i, 1)
    w.document.saved = job
    w.close()


def test_quick_move_peck_edit_round_trip(desktop):
    from turning.domain import Units
    from turning.examples import journal
    from turning.manual import detach
    from turning.playback import Timeline
    from turning.post import draft
    from turning.replay import replay
    from turning.storage import dumps, loads

    app, _ = desktop
    job = journal()
    op = replace(job.operations[0], rough_peck=2.4, count=3, doc=None)
    job = replace(job, operations=(op,))
    original = generate(job)
    fixed = loads(dumps(detach(job, original, 0)))
    w = app.Window(fixed)
    for units in Units:
        current = replace(fixed, units=units)
        editor = app.Editor(w, current, "operations", 0)
        assert editor.build() == current
        movements = current.operations[0].moves
        row = next(i for i, move in enumerate(movements) if move.chip_pause)
        item = editor.move_grid.item(row, 0)
        assert item.text().endswith(" peck")
        item.setText(item.text().removesuffix(" peck"))
        changed = loads(dumps(editor.build()))
        assert changed.operations[0].moves[row] == replace(movements[row], chip_pause=False)
        assert changed.operations[0].moves[row + 1 :] == movements[row + 1 :]
        editor.close()
    regenerated = generate(changed)
    assert Timeline.build(original).ends[-1] - Timeline.build(regenerated).ends[
        -1
    ] == pytest.approx(150 / op.rough.rpm)
    assert replay(regenerated, draft(regenerated)).max_boundary_bound_mm < 0.0005
    w.close()


def test_changed_machine_defaults_need_explicit_reload_and_apply(desktop, monkeypatch, tmp_path):
    from turning.desktop import machine
    from turning.machine import WorkPosition, capture

    app, instance = desktop
    path = tmp_path / "machine.json"
    initial = capture(app.journal(), "Lathe")
    initial.save(path)
    job = initial.apply(app.journal())
    w = app.Window(job)
    machine.attach(w, path)
    root = w.tree.topLevelItem(0)
    assert "Check defaults" not in root.text(0)
    # Whitespace changes do not affect the actual copied setup.
    path.write_bytes(path.read_bytes() + b"\n")
    assert machine.check_file(w) == ""
    revised = replace(initial, park=WorkPosition(16, 22))
    path.unlink()
    revised.save(path)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and w.result.job == job
    assert "Machine defaults changed on disk" in w.statusBar().currentMessage()
    assert "Check defaults" in w.tree.topLevelItem(0).text(0)
    assert "changed on disk" in w.review_status()
    notes = []
    buttons = app.QMessageBox.StandardButton
    monkeypatch.setattr(
        app.QMessageBox, "question", lambda w, title, msg, *a: notes.append(msg) or buttons.No
    )
    other = app.journal()
    assert machine.choose(w, other) == other
    assert "changed on disk" in notes[-1] and "loaded copy" in notes[-1]
    menu = app.QMenu(w)
    machine.menu(w, menu)
    action = next(a for a in menu.actions() if a.text() == "Reload machine defaults")
    action.trigger()
    assert w.machine == (path, revised) and not w.machine_notice
    assert w.job == job and w.result
    assert "Check defaults" in w.tree.topLevelItem(0).text(0)
    monkeypatch.setattr(app.QMessageBox, "question", lambda *args: buttons.Yes)
    w.revise(machine.choose(w, job))
    assert w.job.park == revised.park.point() and w.result is None
    assert "Check defaults" not in w.tree.topLevelItem(0).text(0)
    w.undo()
    assert w.job == job
    monkeypatch.setattr(app.QMessageBox, "warning", lambda *args: notes.append(args[1]))
    path.write_text("bad file")
    action.trigger()
    assert notes[-1] == "Cannot load machine"
    assert w.machine == (path, revised) and w.job == job
    path.unlink()
    assert "unavailable" in w.review_status()
    machine.disconnect(w)
    assert not w.machine_notice and "unavailable" not in w.review_status()
    w.close()


@pytest.mark.parametrize("synchronized", [True, False])
def test_configured_velocity_flags_use_the_review_without_blocking_generation(
    desktop, tmp_path, synchronized
):
    from turning.examples import twin_start
    from turning.linuxcnc import read_ini
    from turning.rates import peaks

    app, instance = desktop
    path = tmp_path / "machine.ini"
    path.write_text(
        "[TRAJ]\nLINEAR_UNITS=mm\nMAX_LINEAR_VELOCITY=12.7\n[AXIS_X]\nMAX_VELOCITY=0.1\n"
    )
    job = twin_start() if synchronized else replace(app.journal(), chuck_z=-15.24)
    w = app.Window(replace(job, limits=read_ini(path), target="Demo"))
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    tab = w.tabs.indexOf(w.sheet)
    assert w.result and w.export_action.isEnabled()
    # Velocity advisories never change export eligibility. Synchronized
    # motions still have no machine post, even with no configured limits.
    assert w.review.listing.review_only is synchronized
    assert w.ngc_action.isEnabled() is (not synchronized)
    warnings = tuple(d for d in peaks(w.result) if d.exceeds)
    assert warnings and w.review.rate_warnings == warnings
    for d in warnings:
        assert d.describe() in w.tabs.tabToolTip(tab)
        assert d.describe() in w.sheet.toPlainText()
    if synchronized:
        assert "Check sync" in w.tabs.tabText(tab)
        sync = next(d for d in warnings if d.mode == "Sync" and d.axis == "X radial")
        assert (
            f"Sync X radial exceeds configured speed at move {sync.move}"
            in w.statusBar().currentMessage()
        )
        assert "Reduce programmed RPM" in w.statusBar().currentMessage()
    else:
        assert "Check chuck" in w.tabs.tabText(tab) and "Check speeds" in w.tabs.tabText(tab)
    w.revise(job)
    assert w.tabs.tabText(tab) == "Setup" and not w.tabs.tabToolTip(tab)
    w.undo()
    w.close()


def test_recover_stale_change_after_reopen(desktop, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QPushButton

    from turning.domain import Change, Point
    from turning.examples import center_work
    from turning.transfers import sites

    app, instance = desktop
    job = center_work()
    stale = Change(job.operations[1].id, 1, 5, 2, Point(13, 19))
    valid = Change(job.operations[2].id, 1, 2, 3, Point(14, 20))
    job = replace(job, change_position=Point(12, 16), park=Point(18, 25), changes=(stale, valid))
    path = tmp_path / "positions.json"
    app.save(path, job)
    document = app.Document.read(path)
    w = app.Window(document.saved)
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert not w.result and not w.ngc_action.isEnabled()
    assert "Toolpath 2" in w.inspection.info.text() and "T5" in w.inspection.info.text()
    assert not w.inspection.review_positions.isHidden()
    pair = (job.operations[1].id, 1, 1, 2)
    assert w.inspection.failure.change_keys == (pair, valid.key)
    accepted = []

    def review(editor):
        assert editor.pages.tabText(editor.pages.currentIndex()) == "Tool changes and park"
        pos = editor.positions
        assert pos.stale == {stale.key}
        assert pos.entries[stale.key][0].accessibleName().startswith("Stale")
        assert not pos.entries[pair][0].text()
        next(
            b for b in editor.findChildren(QPushButton) if b.text() == "Clear stale overrides"
        ).click()
        assert editor.build() == replace(job, changes=(valid,))
        if not accepted:
            return 0
        editor.apply()
        return editor.result()

    monkeypatch.setattr(app.Editor, "exec", review)
    w.inspection.review_positions.click()
    assert w.job == job and w.inspection.failure
    accepted.append(True)
    w.inspection.review_positions.click()
    assert w.job == replace(job, changes=(valid,))
    assert w.inspection.review_positions.isHidden() and w.inspection.failure is None
    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.result and w.ngc_action.isEnabled()
    assert [(s.position, s.custom) for _, s in sites(w.result)] == [
        (job.change_position, False),
        (valid.position, True),
    ]
    w.undo()
    assert w.job == job and w.result is None
    editor = app.Editor(w, w.job, "stock", 0)
    assert not editor.positions.stale and editor.build() == job
    w.close()


@pytest.mark.parametrize(
    "raw",
    [
        b"(first)\r\n(second)\nM2\r\n",
        b"\xef\xbb\xbf(OD\xc2\xa0finish)\r\nM2",
        b"(first)\r(second)\rM2\r",
    ],
)
def test_unchanged_program_preserves_original_bytes(desktop, tmp_path, raw):
    app, _ = desktop
    w = app.Window()
    editor = w.editor
    source = tmp_path / "original.ngc"
    copy = tmp_path / "copy.ngc"
    source.write_bytes(raw)
    editor.read(source)
    editor.text.insertPlainText("(temporary)")
    editor.text.undo()
    assert editor.save() and source.read_bytes() == raw
    assert editor.write(copy) and copy.read_bytes() == raw
    editor.text.insertPlainText("(edited)")
    assert editor.save()
    assert copy.read_bytes() == raw.replace(b"(", b"(edited)(", 1)
    assert source.read_bytes() == raw
    w.close()


@pytest.mark.parametrize("ending", [b"\n", b"\r", b"\r\n"])
def test_editor_new_lines_and_switch_to_generated(desktop, tmp_path, ending):
    app, _ = desktop
    w = app.Window()
    editor = w.editor
    path = tmp_path / "input.ngc"
    path.write_bytes(b"\xef\xbb\xbf(first)" + ending + b"M2")
    editor.read(path)
    editor.text.insertPlainText("(extra)\n")
    assert editor.save()
    assert path.read_bytes() == b"\xef\xbb\xbf" + ending.join([b"(extra)", b"(first)", b"M2"])
    editor.update_draft("(generated)\nM2\n")
    editor.use_draft()
    assert editor.write(tmp_path / "new.ngc")
    assert (tmp_path / "new.ngc").read_bytes() == b"(generated)\nM2\n"
    w.close()


def test_edit_program_destination_and_concurrent_change(desktop, tmp_path, monkeypatch):
    from turning.desktop import code_edit

    app, _ = desktop
    w = app.Window()
    editor = w.editor
    editor.update_draft("M2")
    editor.text.insertPlainText("(edit)")
    destination = tmp_path / "rough.ngc"
    destination.write_bytes(b"original")
    choice = [str(tmp_path / "rough"), "G-code (*.ngc *.nc *.tap)"]
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *args: choice)
    answers = iter([app.QMessageBox.StandardButton.No, app.QMessageBox.StandardButton.Yes])

    def confirm(*args):
        assert destination.name in args[2]
        return next(answers)

    monkeypatch.setattr(app.QMessageBox, "question", confirm)
    warnings = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda *args: warnings.append(args[-1]))
    assert not editor.save_as()
    assert editor.file is None and destination.read_bytes() == b"original"
    assert editor.save_as() and editor.file == destination
    assert destination.read_bytes() == b"(edit)M2"
    editor.text.insertPlainText("(more)")

    class ConcurrentChange(code_edit.QSaveFile):
        def write(self, data):
            result = super().write(data)
            destination.write_bytes(b"external")
            return result

    with monkeypatch.context() as patch:
        patch.setattr(code_edit, "QSaveFile", ConcurrentChange)
        assert not editor.save()
    assert destination.read_bytes() == b"external" and "during save" in warnings[-1]
    assert editor.text.document().isModified()
    choice[:] = [str(tmp_path / "notes"), "Text (*.txt)"]
    assert editor.save_as() and editor.file == tmp_path / "notes.txt"
    assert editor.file.read_bytes() == b"(edit)(more)M2"
    with monkeypatch.context() as patch:
        patch.setattr(type(destination), "is_symlink", lambda path: path == destination)
        assert not editor.write(destination) and "link" in warnings[-1]
    assert destination.read_bytes() == b"external"
    w.close()


@pytest.mark.parametrize("whole", [True, False])
def test_compare_scopes_preserves_verified_zone(desktop, monkeypatch, whole):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QPushButton, QTabWidget

    from turning.desktop.edit import Reselect, change_profile
    from turning.desktop.scene import ACTIVE, FINISH
    from turning.geometry import resolve

    app, instance = desktop
    j = app.journal()
    p = replace(j.profiles[0], divisions=j.profiles[0].divisions[:1])
    key = resolve(p).contour_owners()["J"]
    op = replace(j.operations[0], zones=None if whole else (key,), finish_edges=("J",))
    job = replace(j, operations=(op,), profiles=(p,))
    edited = replace(
        p,
        vertices=tuple(
            replace(v, point=replace(v.point, z=-4)) if v.id == "J" else v for v in p.vertices
        ),
    )
    w = app.Window(job)

    def choose(d):
        d.resize(720, 520)
        d.show()
        instance.processEvents()
        assert d.findChild(QTabWidget).currentIndex() == 1
        assert any("C → J changed" in note.text() for note in d.findChildren(app.QLabel))
        old, new = d.coverage.originals[1], d.coverage.maps[1]
        assert old.edges["J"].pen().color().name() == FINISH.lower()
        for panel in (old, new):
            assert panel.zones[key].brush().color().name() == ACTIVE.lower()
        with pytest.raises(ValueError):
            d.selection()
        picks = []
        old.picked.connect(picks.append)

        def pick(view, edge):
            point = view.mapFromScene(view.edges[edge].path().pointAtPercent(0.5))
            assert view.hit(point) == edge
            QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)

        pick(old, "J")
        assert not picks
        with pytest.raises(ValueError):
            d.selection()
        old.scale(2, 2)
        next(
            b for b in d.findChildren(QPushButton) if b.text() == "Fit both" and b.isVisible()
        ).click()
        assert old.bounds == new.bounds
        assert abs(old.transform().m11() - new.transform().m11()) < 0.1
        pick(new, "D")
        assert d.selection() == (op.zones, ("D",))
        assert old.edges["J"].pen().color().name() == FINISH.lower()
        d.accept()
        return 1

    monkeypatch.setattr(Reselect, "exec", choose)
    result = change_profile(w, job, p, edited)
    assert result.operations == (replace(op, finish_edges=("D",)),)
    assert w.job == job
    w.close()


def test_inspect_quick_cut_and_clear_travel(desktop):
    from turning.desktop.inspection import Inspection
    from turning.domain import Family, Motion, Point
    from turning.report import _review

    app, _ = desktop
    j = app.journal()
    start, travel, feed = Motion(Point(2, 5)), Motion(Point(2, 4), True), Motion(Point(0, 4))
    op = replace(j.operations[0], family=Family.QUICK, rough=None, moves=(start, travel, feed))
    result = generate(replace(j, operations=(op,)))
    review = _review(result)
    inspection = Inspection()
    inspection.snapshots(result, op, dict(review.stock_changes))
    assert "1 of 1 feed moves cut stock" in inspection.info.text()
    assert "cutting rows · 3" in inspection.info.text() and "cutting rows · 3" in review.sheet
    assert "Green" in inspection.info.text() and "Dashed" in inspection.info.text()
    assert inspection.detail is not None and inspection.zoom.isEnabled()
    assert not result.residuals and inspection.section.isHidden()
    inspection.focus_area()
    assert not inspection.view.auto
    for return_move in (travel, replace(travel, rapid=False, air_only=True)):
        clear = replace(op, moves=(start, return_move))
        result = generate(replace(j, operations=(clear,)))
        inspection.snapshots(result, clear)
        assert "No stock removed" in inspection.info.text()
        assert "Green" not in inspection.info.text() and "Dashed" not in inspection.info.text()
        assert not inspection.zoom.isEnabled() and inspection.detail is None
    inspection.reset()
    assert not inspection.changes
    inspection.close()


def test_revised_profile_rechecks_fixed_moves(desktop):
    from turning.desktop.edit import change_profile
    from turning.manual import detach
    from turning.stock import Rejected

    app, _ = desktop
    source = app.journal()
    fixed = detach(source, generate(source), 0)
    w = app.Window(fixed)
    p = fixed.profiles[0]
    larger = replace(
        p,
        vertices=tuple(
            replace(v, point=replace(v.point, r=v.point.r + 0.3)) if v.id in ("C", "J", "D") else v
            for v in p.vertices
        ),
    )
    edited = change_profile(w, fixed, p, larger)
    assert edited.operations == fixed.operations
    with pytest.raises(Rejected, match="Outside stage permission") as rejected:
        generate(edited)
    assert rejected.value.diagnostic.operation == fixed.operations[0].id
    assert rejected.value.diagnostic.witness is not None
    assert w.job == fixed
    w.close()


def test_recover_rejected_cut(desktop, monkeypatch):
    from turning.stock import Diagnostic

    app, _ = desktop
    job = app.journal()
    w = app.Window(job)
    op = job.operations[0]
    panel = w.inspection
    opened = []

    def cancel(d):
        opened.append(d.pages.tabText(d.pages.currentIndex()))
        return 0

    monkeypatch.setattr(app.Editor, "exec", cancel)
    for stage, title in (("x-1", "Rough"), ("finish-1", "Finish")):
        panel.rejected(
            job,
            Diagnostic("Contact", operation=op.id, tool=op.rough.tool, stage=f"{op.id}/{stage}"),
        )
        panel.edit_path.click()
        assert opened[-1] == title
        panel.edit_tool.click()
        assert "tool" in opened[-1].lower()
        assert w.job is job and panel.failure
    panel.reset()
    assert panel.edit_path.isHidden() and panel.edit_tool.isHidden()
    w.close()


def test_inspect_stock_contact_uses_diameter_and_project_units(desktop):
    from turning import kernel as k
    from turning.domain import Units
    from turning.examples import bushing
    from turning.stock import Diagnostic
    from turning.tooling import mount

    app, _ = desktop
    job = bushing()
    tool = next(mount(t) for t in job.tools if t.bar_diameter)
    failure = Diagnostic(
        "Unresolved stock penetration near tangency",
        mount=tool,
        curve=k.Curve(2 + 2j, -12 + 2j),
        stock=k.box(-10, 5, 0, 10),
        contact_point=-2.54 - 5.08j,
    )
    w = app.Window(job)
    for units, location in [(Units.MM, "XØ-10.16 Z-2.54 mm"), (Units.IN, "XØ-0.4 Z-0.1 in")]:
        w.inspection.rejected(replace(job, units=units), failure)
        text = w.inspection.info.text()
        assert "simplified bar" in text and "Check full holders" in text
        assert "Stock contact · " + location in text
        assert not w.export_action.isEnabled()
    w.close()


def test_unknown_stock_after_history_edits_cannot_reuse_export(desktop):
    from turning.domain import Block, Family

    app, instance = desktop
    w = app.Window()
    job = w.job
    op = job.operations[0]
    opaque = replace(
        op,
        id="opaque",
        name="Unmodeled action",
        family=Family.BLOCK,
        rough=None,
        finish=None,
        block=Block("M100", job.units),
    )

    def plan():
        w.plan()
        worker = w.worker
        assert worker.wait(30000)
        instance.processEvents()
        assert w.worker is None
        return worker

    def check_invalid():
        assert w.review is None and w.result is None
        assert not w.ngc_action.isEnabled() and not w.export_action.isEnabled()
        assert not w.code.toPlainText() and not w.sheet.toPlainText()

    assert not plan().error and w.ngc_action.isEnabled()
    original = w.review.listing
    w.revise(replace(job, operations=(opaque, op)))
    check_invalid()
    for attempt in range(2):
        assert "Restore stock" in str(plan().error)
        check_invalid()
        w.undo()
        check_invalid()
        assert not plan().error and w.review.listing == original
        assert w.ngc_action.isEnabled()
        if not attempt:
            w.redo()
            check_invalid()
    w.close()


@pytest.mark.skipif(os.name != "posix", reason="POSIX directory links")
def test_stale_project_save_as_through_parent_alias(desktop, tmp_path, monkeypatch):
    app, _ = desktop
    project = tmp_path / "part.json"
    project.write_text(app.dumps(app.journal()), encoding="utf8")
    document, _, _ = app.startup([str(project)], with_document=True)
    w = app.Window(document.saved, document=document)
    old = w.saved
    w.revise(replace(old, name="From editor"))
    alias = tmp_path / "again"
    alias.symlink_to(tmp_path, target_is_directory=True)
    project.write_bytes(b"outside edit")
    notices = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda w, t, m: notices.append(m))
    w.write_project(alias / project.name)
    assert project.read_bytes() == b"outside edit"
    assert w.document.path == project and w.saved == old
    assert len(notices) == 1 and "changed on disk" in notices[0]
    w.undo()
    w.close()


@pytest.mark.skipif(os.name != "posix", reason="POSIX named pipes")
def test_program_and_review_refuse_fifo(desktop, tmp_path, monkeypatch):
    app, instance = desktop
    w = app.Window()
    project = tmp_path / "part.json"
    companion = project.with_suffix(".ngc")
    report = tmp_path / "report.txt"
    for path in (companion, report):
        os.mkfifo(path)
    notices = []
    monkeypatch.setattr(app.QMessageBox, "warning", lambda w, t, m: notices.append(m))
    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", lambda *args: (str(report), ""))

    # A forgotten check must fail promptly instead of waiting on another process.
    original = type(project).read_bytes

    def refuse_read(path):
        if path in (companion, report):
            pytest.fail(f"Attempted an ordinary blocking read of {path.name}")
        return original(path)

    w.plan()
    assert w.worker.wait(30000)
    instance.processEvents()
    assert w.review
    monkeypatch.setattr(type(project), "read_bytes", refuse_read)
    w.write_project(project)
    assert project.is_file() and "regular file" in w.companion_status()
    w.editor.read(companion)
    assert not w.editor.write(companion)
    w.export()
    assert len(notices) == 4 and all("regular file" in msg for msg in notices)
    assert companion.is_fifo() and report.is_fifo()
    w.close()


def test_inline_profile_session_and_project(desktop, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialogButtonBox, QPushButton

    app, gui = desktop
    w = app.Window()
    original = w.job
    w.show()
    w.tree.setCurrentItem(w.tree.topLevelItem(2).child(0))
    w.edit()
    gui.processEvents()
    p = w.profile_editor
    assert not p.isWindow() and p.parentWidget() == w.centralWidget()
    assert w.navigator.isVisible() and not w.tabs.isVisible()
    assert not w.run_action.isEnabled()
    while p.grid.vertex_count() > 1:
        p.grid.removeRow(1)
    p.grid.item(0, 1).setText("3")
    p.grid.item(0, 2).setText("1")
    p.apply()
    assert w.job == original and w.profile_editor is None
    assert w.run_action.isEnabled()
    w.edit()
    p = w.profile_editor
    assert p.grid.rowCount() == 2
    assert p.grid.item(1, 1).text() == p.grid.item(1, 2).text() == ""
    p.grid.item(1, 1).setText("3.017")
    p.grid.item(1, 2).setText("0")
    assert p.grid.rowCount() == 3 and not p.grid.open_wire
    p.apply()
    w.edit()
    p = w.profile_editor
    assert p.grid.vertex_count() == 2 and p.grid.rowCount() == 3
    assert p.grid.item(2, 1).text() == p.grid.item(2, 2).text() == ""
    assert [p.grid.item(0, i).text() for i in (1, 2)] == ["3", "1"]
    next(b for b in p.findChildren(QPushButton) if b.text() == "Discard draft").click()
    w.edit()
    p = w.profile_editor
    gui.processEvents()
    name = p.history.name
    name.setFocus()
    name.selectAll()
    QTest.keyClicks(name, "Revised journal")
    p.grid.setCurrentCell(0, 2)
    p.grid.editItem(p.grid.item(0, 2))
    gui.processEvents()
    QTest.keyClicks(gui.focusWidget(), "0.020")
    ok = p.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
    QTest.mouseClick(ok, Qt.MouseButton.LeftButton)
    assert w.job.profiles[0].name == "Revised journal"
    w.edit()
    assert w.profile_editor.history.name.text() == "Revised journal"
    assert float(w.profile_editor.grid.item(0, 2).text()) == 0.020
    w.profile_editor.reject()
    path = tmp_path / "revised.json"
    w.write_project(path)
    assert app.Document.read(path).saved == w.job
    w.undo()
    assert w.job == original
    w.hide()


def test_inline_new_profile_draft(desktop):
    app, _gui = desktop
    w = app.Window()
    original = w.job
    app.create.profile(w)
    p = w.profile_editor
    p.grid.item(0, 1).setText("3")
    p.grid.item(0, 2).setText("1")
    p.apply()
    assert w.job == original
    app.create.profile(w)
    assert w.profile_editor.grid.item(0, 2).text() == "1"
    w.profile_editor.reject()


@pytest.mark.parametrize("folder", ["G Code", "G Code "])
def test_ngc_as_and_project_folders(desktop, tmp_path, monkeypatch, folder):
    app, instance = desktop
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    root = tmp_path / "Turning-CAM-Bench" / "Projects"
    cam = root / "CAM Files"
    code = root / folder
    cam.mkdir(parents=True)
    code.mkdir()
    w = app.Window()
    assert Path(w.save_location()) == cam
    assert Path(w.save_location(True)) == code
    w.plan()
    assert w.worker.wait(60000)
    instance.processEvents()
    project = cam / "Bore.json"
    w.write_project(project)
    raw = w.review.listing.text.encode()
    assert (code / "Bore.ngc").read_bytes() == raw
    assert not project.with_suffix(".ngc").exists()
    assert "matches" in w.companion_status()
    copy = code / "Bore.rev2"

    def choose(*args):
        assert Path(args[2]) == code / "Bore.ngc"
        return str(copy), ""

    monkeypatch.setattr(app.QFileDialog, "getSaveFileName", choose)
    before = project.stat().st_mtime_ns
    w.ngc_as_action.trigger()
    output = code / "Bore.rev2.ngc"
    assert output.read_bytes() == raw
    assert w.document.path == project and project.stat().st_mtime_ns == before
    output.write_bytes(b"(edited)")
    monkeypatch.setattr(app.QMessageBox, "question", lambda *_: app.QMessageBox.StandardButton.No)
    w.ngc_as_action.trigger()
    assert output.read_bytes() == b"(edited)"
    w.close()


def test_programmed_paths_and_marker_follow_posted_datum(desktop):
    from turning.desktop.scene import Preview, path, section, xy
    from turning.examples import journal

    job = journal()
    result = generate(job)
    view = Preview()
    view.path_mode = "Programmed X/Z"
    view.show_job(job, 0, result=result)
    history = result.stock.history
    from PySide6.QtCore import Qt

    items = [item for item in view.scene().items() if item.zValue() == 1]
    assert all(item.pen().style() == Qt.PenStyle.DashLine for item in items)
    assert view.stock_item.pen().color().name() == "#70e4ef"
    paths = [item.path() for item in items]
    for i, rec in enumerate(history):
        cmd = rec.command
        assert path([cmd.path.translate(cmd.tool.control)]) in paths
        if cmd.path.center is not None and cmd.tool.control:
            view.frame(result, i, 0.5)
            anchor = cmd.path.point(0.5)
            assert view.control_marker.pos() == xy(anchor + cmd.tool.control)
            assert view.tool_items[0].pos() == xy(anchor)
            assert view.stock_item.path() == section(rec.frame(0.5))
            break
    else:
        pytest.fail("Expected a compensated arc")
    view.hide_frame()
    assert not view.control_marker.isVisible()
    view.path_mode = "Off"
    view.show_job(job, 0, result=result)
    assert view.control_marker is None


def test_cut_trace_preserves_pass_boundaries_and_rewinds(desktop):
    from turning import kernel as k
    from turning.desktop.edge_trace import PassTrace, generated_edges
    from turning.examples import journal

    blank = k.box(-10, 3, 0, 10)
    cut = k.subtract(blank, k.box(-4, 2, 1, 5))
    edges = list(generated_edges(blank, cut))
    assert sum(edge.length for edge in edges) == pytest.approx(6)
    assert sum(e.length for e in generated_edges(cut, k.box(-10, 5, 0, 10))) == pytest.approx(6)
    assert not list(generated_edges(blank, k.box(-10, 3, 0, 10)))
    history = generate(journal()).stock.history
    trace = PassTrace(history)
    final = trace.frame(len(history) - 1, history[-1].after)
    assert not final.isEmpty()
    assert trace.frame(0, history[0].before).isEmpty()
    assert trace.frame(len(history) - 1, history[-1].after) == final


def test_grid_ticks_and_separate_tool_titles(desktop):
    from turning.desktop.scene import grid_step, tick_text

    app, instance = desktop
    w = app.Window(app.journal())
    w.show()
    instance.processEvents()
    item = w.tree.topLevelItem(1).child(0)
    tool = w.job.tools[0]
    assert item.text(0) == f"T{tool.number:02}"
    assert item.text(1) == tool.name
    assert item.font(1).pointSizeF() == pytest.approx(w.tree.font().pointSizeF() * 0.8)
    assert w.tree.topLevelItem(0).child(0).isFirstColumnSpanned()
    assert tick_text(-3, 0.1, False) == "Z -0.3"
    assert tick_text(3, 0.1, True) == "XØ 0.6"
    for factor in (1.0, 25.4):
        step = grid_step(20, factor)
        assert step > grid_step(200, factor)
        assert 74 <= step * 20 * factor < 186
    w.close()
