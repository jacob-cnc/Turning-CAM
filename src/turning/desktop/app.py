"""Project editor, revision-bound background planning and offline review."""

from argparse import ArgumentParser
from bisect import bisect_left, bisect_right
from concurrent.futures import CancelledError
from dataclasses import dataclass, field, replace
from hashlib import sha256
from pathlib import Path
from time import monotonic

from PySide6.QtCore import QIODevice, QSaveFile, QSignalBlocker, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QTextEdit,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..advisory import chuck_approaches
from ..build_info import source_id
from ..cancellation import cancellable, checkpoint
from ..domain import Family, Job, Operation, Units, uid
from ..examples import bushing, journal, stepped, template_choices, twin_start
from ..geometry import insert_vertex, resolve
from ..operator_notes import headings, motion_note
from ..planner import generate_cached
from ..playback import Timeline, clock_text, time_basis
from ..post import draft
from ..replay import ReplayDivergence
from ..report import Review, corrective_strokes, unfinished_grooves, with_catalog
from ..stock import Rejected
from ..storage import check_destination, dumps, loads, regular_bytes, regular_text, save
from . import create, templates
from . import machine as defaults
from .code_edit import Code, EditTab, save_program
from .edit import Editor, change_profile
from .guide import Guide
from .inspection import Inspection
from .scene import Preview

__all__ = ["Window", "bushing", "journal", "main", "startup", "stepped", "twin_start"]


@dataclass
class Document:
    """File binding shared only by revisions of the same project."""

    saved: Job | None = None
    path: Path | None = None
    digest: str | None = None
    ngc_digest: str | None = None
    drafts: dict = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def read(cls, path):
        source = path.resolve(strict=True)
        raw = regular_bytes(source)
        return cls(loads(raw.decode("utf-8-sig")), source, sha256(raw).hexdigest())


class Worker(QThread):
    progress = Signal(str)

    def planning(self, ordinal, count, name):
        self.progress.emit(f"Planning toolpath {ordinal}/{count} · {name}")

    def replaying(self, ordinal, count, name):
        # Keep the UI event queue bounded on jobs with thousands of passes.
        if ordinal in (1, count) or ordinal % max(1, count // 100) == 0:
            self.progress.emit(f"Checking draft stroke {ordinal}/{count} · {name}")

    def __init__(self, job, previous=None):
        super().__init__()
        self.job = job
        self.previous = previous
        self.error = None
        self.diagnostic = None
        self.over_speed = ()
        self.zone_failure = None
        self.proposal = None
        self.discard = False

    def cancel(self):
        self.discard = True
        self.requestInterruption()

    def check_job(self, job, *, trial=False):
        from ..replay import replay
        from ..rates import pullout_limits

        result, prefix, reused = generate_cached(
            job, self.previous, progress=None if trial else self.planning
        )
        checkpoint()
        limits = tuple(pullout_limits(result))
        if limits:
            if not trial:
                self.over_speed = limits
            return False
        self.progress.emit("Checking alternative listing…" if trial else "Preparing draft listing…")
        code = draft(result)
        checkpoint()
        evidence = replay(result, code, progress=self.replaying)
        checkpoint()
        self.progress.emit("Preparing setup and stock review…")
        review = Review(result, code, evidence)
        self.prefix, self.reused = prefix, reused
        self.result, self.review = result, review
        return True

    def suggest_order(self, error):
        from itertools import permutations
        from ..longitudinal import limits

        ops = self.job.operations
        index = next((i for i, op in enumerate(ops)
                      if op.id == error.diagnostic.operation and op.rough_zone_order), None)
        if index is None:
            return False
        op = ops[index]
        self.zone_failure = op.name
        region = resolve(next(p for p in self.job.profiles if p.id == op.profile))
        keys = tuple(region.zones)
        selected = keys if op.zones is None else op.zones
        order = op.rough_zone_order
        if set(order) != set(selected) or len(order) != len(selected):
            return False
        def label(seq):
            return " → ".join(str(keys.index(key) + 1) for key in seq)

        def alternatives():
            # Try small edits, then the geometry-based order and its reverse.
            for i in range(min(len(order)-1, 4)):
                yield order[:i] + (order[i+1], order[i]) + order[i+2:]
            forward = tuple(sorted(order, key=lambda key: -limits(region.zones[key], 1)[1]))
            yield forward
            yield forward[::-1]
            if len(order) <= 3:
                yield from permutations(order)
            yield ()  # Standard planner, with the same zone selection.

        seen = {order}
        for candidate in alternatives():
            checkpoint()
            if candidate in seen:
                continue
            seen.add(candidate)
            name = label(candidate) if candidate else "Automatic roughing order"
            self.progress.emit(f"Checking {op.name} · {name}")
            proposed = replace(self.job, operations=ops[:index] + (
                replace(op, rough_zone_order=candidate),) + ops[index+1:])
            try:
                if self.check_job(proposed, trial=True):
                    self.proposal = (proposed, label(order), name, str(error))
                    return True
            except CancelledError:
                raise
            except (ValueError, RuntimeError, ArithmeticError):
                continue
        return False

    def run(self):
        try:
            with cancellable(lambda: self.discard or self.isInterruptionRequested()):
                try:
                    self.check_job(self.job)
                except Rejected as error:
                    if not self.suggest_order(error):
                        raise
                    self.diagnostic = error.diagnostic
        except CancelledError:
            self.discard = True
        except Exception as e:  # noqa: BLE001 - report native kernel errors to UI thread
            self.error = str(e) or type(e).__name__
            if isinstance(e, (Rejected, ReplayDivergence)):
                self.diagnostic = e.diagnostic


class ProjectRow(QStyledItemDelegate):
    """Use one disclosure gutter for both group headings and their entries."""

    def paint(self, painter, option, index):
        if (index.column() == 0 and index.parent().isValid()
                and index.data(Qt.ItemDataRole.CheckStateRole) is None):
            option = QStyleOptionViewItem(option)
            option.rect = option.rect.adjusted(-self.parent().indentation(), 0, 0, 0)
        super().paint(painter, option, index)


class ProjectColumn(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumWidth(12)
        self.buttons = QWidget(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.buttons.setVisible(event.size().width() >= self.buttons.minimumSizeHint().width())


class Window(QMainWindow):
    def __init__(self, job=None, *, document=None):
        super().__init__()
        self.build_id = source_id()[:8]
        self.resize(1180, 750)
        self.setStyleSheet("""
        QWidget {background:#101b27;color:#e0ebf6;font:10pt 'Segoe UI';}
        QToolButton,
    QTreeWidget,QPlainTextEdit,QTextBrowser,QTableWidget {background:#121f2e;border:0;padding:8px;}
        QTreeWidget::item {padding:7px 2px;}
        QTreeWidget::item:selected {background:#195268;}
        QScrollBar {background:#0e1824; width:10px;height:10px;}
        QScrollBar::handle {background:#304760;border-radius:4px;}
        QToolButton:checked {background:#20645f;}
        QToolBar {spacing:4px;border:0;padding:7px;}
        QToolButton,QPushButton,QLineEdit,QComboBox,QTabBar::tab {padding:6px 10px;background:#22364a;border:1px solid #344b61;border-radius:4px;}
        QToolBar QToolButton {padding:6px 5px;}
        QTabBar::tab:selected,QToolButton:hover,QPushButton:hover {background:#185764;}
        QToolButton:disabled,QPushButton:disabled {color:#70869b;}
        QRadioButton {spacing:7px;min-height:24px;}
        QRadioButton::indicator {width:14px;height:14px;border-radius:8px;border:1px solid #86a7bd;background:#12202b;}
        QRadioButton::indicator:checked {border:2px solid #62e4c3;border-radius:9px;background:#268776;}
        QRadioButton:checked {color:#78f1d4;}
        QLineEdit:disabled {background:#121f2e;color:#728698;border-color:#283a4b;}
        QCheckBox {spacing:7px;min-height:24px;}
        QCheckBox::indicator {width:18px;height:18px;background:#142638;border:1px solid #86a7bd;border-radius:4px;}
        QCheckBox::indicator:checked {background:#63dbc0;border-color:#63dbc0;}
        QCheckBox::indicator:hover {border-color:#ffffff;}
        QCheckBox::indicator:focus {border:2px solid #ffd37a;width:16px;height:16px;}
        QCheckBox::indicator:disabled {background:#192634;border-color:#455b6d;}
        QCheckBox::indicator:disabled:checked {background:#748b99;}
        QCheckBox:disabled {color:#879cae;}
        QPlainTextEdit {font:10pt Consolas;}
        QStatusBar {padding:5px;color:#7cdecb;}
        """)
        self.closing_after_cancel = False
        self.job = job if job is not None else journal()
        self.document = document or Document(self.job)
        self.snapshot = None
        self.machine = None
        self.machine_notice = ""
        self.worker = None
        self.prefix = None
        self.undo_stack = []
        self.redo_stack = []
        self.index = 0
        self.timer = QTimer(self)
        self.timer.setInterval(24)
        self.timer.timeout.connect(self.tick)
        self.profile_editor = None
        self.project_bar = toolbar = self.addToolBar("Project")
        toolbar.setMovable(False)

        def action(name, callback, key=None, toggle=False):
            a = QAction(name, self)
            a.setCheckable(toggle)
            if key:
                a.setShortcut(key)
            a.triggered.connect(callback)
            toolbar.addAction(a)
            return a

        self.unit_mask = QComboBox()
        self.unit_mask.setToolTip(
            "Drawing, input and output units. Physical dimensions are preserved."
        )
        for unit in Units:
            self.unit_mask.addItem("Inch" if unit == Units.IN else "mm", unit)
        toolbar.addWidget(self.unit_mask)
        self.unit_mask.currentIndexChanged.connect(self.change_units)
        action("Templates", self.templates)
        action("Open", lambda: self.file_action("open_file"), "Ctrl+O")
        self.save_action = action("Save", lambda: self.file_action("save"), "Ctrl+S")
        action("Save as", lambda: self.file_action("save_as"), "Ctrl+Shift+S").setToolTip(
            "Save as (Ctrl+Shift+S) · G-code in Edit, project elsewhere"
        )
        action("Undo", lambda: self.file_action("undo"), "Ctrl+Z")
        action("Redo", lambda: self.file_action("redo"), "Ctrl+Y")
        toolbar.addSeparator()
        self.run_action = action("Generate", self.plan, "F5")
        run_button = toolbar.widgetForAction(self.run_action)
        run_button.setMinimumWidth(86)
        run_button.setStyleSheet(
            "QToolButton {background:#17675e;border-color:#36958a;}"
            "QToolButton:hover {background:#237b71;}"
        )
        self.ngc_action = action("Save NGC", self.export_current)
        self.ngc_action.setToolTip(
            "Save project and generated NGC together. Use Edit for manual changes."
        )
        ngc_button = toolbar.widgetForAction(self.ngc_action)
        ngc_menu = QMenu(ngc_button)
        self.ngc_as_action = ngc_menu.addAction("Save NGC As…", self.save_ngc_as)
        ngc_button.setMenu(ngc_menu)
        ngc_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.export_action = action("Save setup", self.export)
        export_button = toolbar.widgetForAction(self.export_action)
        review_menu = QMenu(export_button)
        review_menu.addAction("Check saved setup or full review…", self.check_review)
        export_button.setMenu(review_menu)
        export_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.export_action.setToolTip(
            "Save a setup sheet with tools, toolpaths and checks. Optionally include the generated listing."
        )
        toolbar.addSeparator()
        self.ids = action("Vertex IDs", self.redraw, None, True)
        self.navigator_width = 265
        self.focus = action("Focus", self.manual_focus, "F11", True)
        self.focus.setToolTip("Shrink or restore the project column (F11)")
        self.fit_action = action("Fit", lambda: self.preview.fit(), "F")
        self.paths = QComboBox()
        self.paths.addItems(["Cutting edge", "Nose center", "Programmed X/Z", "Off"])
        self.paths.setCurrentText("Nose center")
        self.paths.setAccessibleName("Toolpath display")
        self.paths.setToolTip(
            "Blue feeds · pink rapids. Cutting edge shows surfaces left by each pass. "
            "Nose center follows the mount anchor. Programmed X/Z matches the readout."
        )
        self.paths.currentIndexChanged.connect(self.redraw)
        toolbar.addWidget(self.paths)
        toolbar.addSeparator()
        action("Append", self.append)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.setHandleWidth(9)
        self.setCentralWidget(split)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.ensurePolished()
        self.tree.setColumnWidth(0, 84)
        self.tree.setIndentation(20)
        self.tree.setItemDelegate(ProjectRow(self.tree))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context_menu)
        self.tree.setMinimumWidth(12)
        self.tree.itemActivated.connect(self.edit)
        self.tree.currentItemChanged.connect(self.select)
        self.tree.itemChanged.connect(self.path_checked)
        self.navigator = ProjectColumn()
        nav = QVBoxLayout(self.navigator)
        nav.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout(self.navigator.buttons)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(2)
        nav.addWidget(self.navigator.buttons)
        for label, callback, tip in [
            ("New", create.project, "New project (Ctrl+N)"),
            ("+ Tool", create.tool, "Add a program tool"),
            ("+ Profile", create.profile, "Draw a closed machining profile"),
            ("+ Toolpath", create.operation, "Add a toolpath"),
        ]:
            button = QPushButton(label)
            button.setToolTip(tip)
            if label == "New":
                button.setShortcut("Ctrl+N")
            button.clicked.connect(lambda checked=False, fn=callback: fn(self))
            actions.addWidget(button)
        split.addWidget(self.navigator)
        self.navigator.buttons.ensurePolished()
        self.navigator_width = max(
            self.navigator_width, self.navigator.buttons.minimumSizeHint().width()
        )
        nav.addWidget(self.tree)
        self.tabs = QTabWidget()
        split.addWidget(self.tabs)
        split.handle(1).setStyleSheet(
            "QSplitterHandle {background:#344b61;} QSplitterHandle:hover {background:#63dbc0;}"
        )
        split.splitterMoved.connect(self.navigator_moved)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([self.navigator_width, 915])
        page = QWidget()
        col = QVBoxLayout(page)
        self.preview = Preview()
        self.preview.picked.connect(self.identify)
        self.preview.crowded.connect(
            lambda: self.statusBar().showMessage(
                "Several vertices overlap. Zoom in or click a label.", 5000
            )
        )
        self.pointer = QLabel()
        self.pointer.setStyleSheet("color:#a8d8e6")
        self.statusBar().addPermanentWidget(self.pointer)
        self.preview.pointer.connect(self.pointer.setText)
        self.preview.grid = True
        self.review_split = QSplitter()
        self.review_split.setChildrenCollapsible(False)
        self.review_split.addWidget(self.preview)
        self.code = Code()
        self.code.setReadOnly(True)
        self.code.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.review_split.addWidget(self.code)
        self.review_split.setSizes([610, 330])
        self.code.hide()
        col.addWidget(self.review_split, 1)
        self.source = QLabel()
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.source.setStyleSheet("color:#82e9d5;font:10pt Consolas;")
        col.addWidget(self.source)
        row = QHBoxLayout()
        col.addLayout(row)
        self.play = QPushButton("Play")
        self.prev_line = QPushButton("‹ Prev line")
        self.next_line = QPushButton("Next line ›")
        self.prev_line.setToolTip("Pause and step back one motion line")
        self.next_line.setToolTip("Pause at the end of the next motion line")
        self.prev_line.clicked.connect(lambda: self.step_line(-1))
        self.next_line.clicked.connect(lambda: self.step_line(1))
        row.addWidget(self.prev_line)
        row.addWidget(self.play)
        row.addWidget(self.next_line)
        self.play.clicked.connect(self.toggle)
        self.speed = QComboBox()
        for rate in (0.25, 0.5, 1, 2, 5, 10):
            self.speed.addItem(f"{rate}×", rate)
        self.speed.setCurrentIndex(2)
        row.addWidget(self.speed)
        grid = QPushButton("Grid")
        grid.setCheckable(True)
        grid.setChecked(True)
        grid.toggled.connect(self.toggle_grid)
        row.addWidget(grid)
        self.show_code = QPushButton("G-code")
        self.show_code.setCheckable(True)
        self.show_code.toggled.connect(self.toggle_code)
        row.addWidget(self.show_code)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100000)
        self.slider.valueChanged.connect(self.seek)
        row.addWidget(self.slider)
        self.slider.sliderPressed.connect(self.pause)
        self.readout = QLabel("Z →    X Ø ↓")
        self.readout.setMinimumWidth(320)
        status = QHBoxLayout()
        col.addLayout(status)
        status.addWidget(self.readout, 1)
        self.clock = QLabel()
        self.clock.setStyleSheet("color:#82e9d5;font:10pt Consolas;")
        status.addWidget(self.clock)
        self.tabs.addTab(page, "Section")
        self.inspection = Inspection()
        self.sheet = QPlainTextEdit()
        self.sheet.setReadOnly(True)
        self.editor = EditTab(self)
        self.guide = Guide()
        self.tabs.addTab(self.editor, "Edit")
        self.tabs.addTab(self.sheet, "Setup")
        self.tabs.addTab(self.inspection, "Inspect")
        self.inspection.review_positions.clicked.connect(self.review_positions)
        self.inspection.edit_path.clicked.connect(lambda: self.recover_cut("operations"))
        self.inspection.edit_tool.clicked.connect(lambda: self.recover_cut("tools"))
        self.tabs.addTab(self.guide, "Info/Help")
        self.tabs.currentChanged.connect(self.follow_source)
        self.tabs.currentChanged.connect(self.editor_focus)
        self.help_action = QAction("Help for selection", self)
        self.help_action.setShortcut("F1")
        self.help_action.triggered.connect(self.open_help)
        self.addAction(self.help_action)
        self.refresh()

    @property
    def saved(self):
        return self.document.saved

    def update_title(self):
        self.setWindowTitle(
            f"Turning-CAM    /    {self.job.name}    ·    {self.job.units.value}    ·    Offline build {self.build_id}"
            + (f"    ·    {self.job.target}" if self.job.target != "offline" else "")
            + (f"    ·    {self.document.path.name}" if self.document.path else "")
            + (" *" if self.job != self.saved else "")
        )

    def editor_focus(self, *_):
        self.fit_action.setEnabled(self.tabs.currentIndex() == 0)
        if self.tabs.currentWidget() is self.editor:
            self.pause()
            self.editor.text.setFocus()

    def file_action(self, key):
        if self.tabs.currentWidget() is self.editor:
            target = self.editor.text if key in ("undo", "redo") else self.editor
            getattr(target, key)()
        else:
            getattr(self, {"save": "save_current", "save_as": "save_file"}.get(key, key))()

    def toggle_code(self, enabled):
        self.code.setVisible(enabled)
        self.source.setVisible(not enabled and self.source_line is not None)
        self.follow_source()

    def toggle_grid(self, enabled):
        self.preview.grid = enabled
        self.preview.viewport().update()

    def change_units(self):
        units = Units(self.unit_mask.currentData())
        if units != self.job.units:
            self.revise(replace(self.job, units=units))
            if any(
                o.block and not o.block.event and o.block.units != units
                for o in self.job.operations
            ):
                self.statusBar().showMessage(
                    "Review handwritten blocks and rewrite them in the new units."
                )

    def refresh(self):
        with QSignalBlocker(self.unit_mask):
            self.unit_mask.setCurrentIndex(self.unit_mask.findData(self.job.units))
        if self.worker:
            self.worker.cancel()
        self.update_title()
        self.clear_review()
        self.active_operation = None
        self.preview.highlight = None
        self.tree.clear()
        self.index = 0
        self.populate_tree()

    def clear_review(self):
        self.inspection.reset()
        self.ngc_action.setEnabled(False)
        self.export_action.setEnabled(False)
        self.timeline = Timeline((), ())
        self.times = self.timeline.ends
        self.cursor = 0.0
        self.move_starts = ()
        self.move_headings = ()
        self.result = None
        self.path_checks(False)
        self.review = None
        self.stop_clock()
        self.step_end = None
        self.clock.clear()
        basis = time_basis(self.job.limits)
        self.speed.setToolTip(basis)
        self.clock.setToolTip("Elapsed / total estimated motion time. " + basis)
        self.next_line.setEnabled(False)
        self.prev_line.setEnabled(False)
        self.play.setEnabled(False)
        self.slider.setEnabled(False)
        self.slider.setValue(0)
        self.mark_source(None)
        self.code.clear()
        self.editor.update_draft("")
        self.sheet.clear()
        self.tabs.setTabText(self.tabs.indexOf(self.inspection), "Inspect")
        self.tabs.setTabText(self.tabs.indexOf(self.sheet), "Setup")
        self.tabs.setTabToolTip(self.tabs.indexOf(self.sheet), "")
        self.readout.setText("Z →    X Ø ↓")
        self.readout.setToolTip("")
        self.slider.setToolTip("")

    def populate_tree(self):
        for key, title in [
            ("stock", "Stock"),
            ("tools", "Tools"),
            ("profiles", "Geometry"),
            ("operations", "Toolpaths"),
        ]:
            root = QTreeWidgetItem(self.tree, [title])
            root.setFirstColumnSpanned(True)
            if key == "stock" and self.job.chuck_z is not None:
                root.setText(
                    0, f"Stock   ·   Chuck Z{self.job.units.display(self.job.chuck_z):.8g}"
                )
            entries = [self.job.stock] if key == "stock" else getattr(self.job, key)
            for i, obj in enumerate(entries):
                if key == "tools":
                    child = QTreeWidgetItem(root, [f"T{obj.number:02}", obj.name])
                    font = self.tree.font()
                    font.setPointSizeF(font.pointSizeF() * 0.8)
                    child.setFont(1, font)
                else:
                    name = (
                        f"Ø {self.job.units.display(obj.diameter):g}"
                        if key == "stock"
                        else obj.name
                    )
                    if key == "operations" and obj.family == Family.PROFILE and obj.rough:
                        if obj.rough_zone_order:
                            name += " · Custom zone order"
                        elif not obj.internal and obj.strategy.value == "Z":
                            name += " · Front to back" if obj.front_to_back else " · By depth"
                    child = QTreeWidgetItem(root, [name])
                    child.setFirstColumnSpanned(True)
                child.setData(0, Qt.ItemDataRole.UserRole, (key, i))
        self.mark_drafts()
        defaults.update(self)
        self.update_catalog()
        self.tree.expandAll()
        if len(self.job.operations) > 4:
            self.tree.topLevelItem(2).setExpanded(False)
        self.ngc_action.setEnabled(False)
        self.export_action.setEnabled(False)
        self.tabs.setCurrentIndex(0)
        self.redraw()
        message = "Geometry only    ·    F5 to generate a review"
        if not self.job.operations:
            message = (
                "Use + Tool and + Profile to define the setup."
                if not self.job.profiles or not self.job.tools
                else "Use + Toolpath to add a toolpath."
            )
        self.statusBar().showMessage(message)

    def path_checks(self, generated):
        root = self.tree.topLevelItem(3)
        self.preview.hidden_paths = set()
        if root is None:
            return
        with QSignalBlocker(self.tree):
            for i in range(root.childCount()):
                row = root.child(i)
                row.setData(0, Qt.ItemDataRole.CheckStateRole,
                            Qt.CheckState.Checked if generated else None)
                row.setToolTip(0, "Show or hide this path. Playback and output include all operations."
                               if generated else "")

    def path_checked(self, item, column):
        if column or not self.result or item.parent() is not self.tree.topLevelItem(3):
            return
        root = item.parent()
        hidden = {i for i in range(root.childCount())
                  if root.child(i).checkState(0) == Qt.CheckState.Unchecked}
        if hidden != self.preview.hidden_paths:
            self.preview.hidden_paths = hidden
            self.redraw()

    def redraw(self):
        self.preview.path_mode = self.paths.currentText()
        # The thread permission envelope is not the turned part outline.
        # Selecting a path checkbox must not replace the design with that box.
        if self.result and self.active_operation and self.active_operation.family == Family.THREAD:
            ops = self.job.operations
            thread = self.active_operation
            turning = next((op for op in reversed(ops[:ops.index(thread)])
                            if op.family == Family.PROFILE and op.internal == thread.internal), None)
            if turning:
                self.index = next(i for i, p in enumerate(self.job.profiles) if p.id == turning.profile)
        self.preview.show_job(
            self.job, self.index, self.ids.isChecked(), self.result,
            None if self.result else self.active_operation
        )
        if self.result:
            self.seek(self.cursor, endpoint=self.step_end)

    def identify(self, key):
        self.preview.highlight = key
        keys = list(resolve(self.job.profiles[self.index]).zones)
        self.statusBar().showMessage(
            f"Zone {keys.index(key) + 1}" if key in keys else f"Vertex {key}"
        )
        # Queue the rebuild until the scene has finished handling the click.
        QTimer.singleShot(0, self.redraw)
        if key not in keys:
            dlg = Editor(self, self.job, "profiles", self.index)
            row = next(i for i, name in dlg.section.ids_by_row.items() if name == key)
            dlg.grid.setCurrentCell(row, 1)
            dlg.grid.selectRow(row)
            self.begin_profile(dlg, self.index)

    def select(self, item, *args):
        if item and (data := item.data(0, Qt.ItemDataRole.UserRole)):
            key, i = data
            if key == "profiles":
                self.active_operation = None
                self.index = i
            elif key == "operations":
                self.active_operation = self.job.operations[i]
                ref = self.active_operation.profile
                self.index = next(n for n, p in enumerate(self.job.profiles) if p.id == ref)
            else:
                return
            self.preview.highlight = None
            if self.active_operation and self.active_operation.id in self.inspection.records:
                self.inspection.choice.setCurrentIndex(
                    self.inspection.choice.findData(self.active_operation.id)
                )
            self.redraw()

    def revise(self, j, *, document=None):
        if j == self.job and document is None:
            return
        dumps(j)
        for p in j.profiles:
            resolve(p)
        self.undo_stack.append((self.job, self.document))
        if document is not None:
            self.document = document
            self.prefix = None
        self.redo_stack.clear()
        self.job = j
        self.refresh()

    def restore_document(self, job, document):
        if document is not self.document:
            self.prefix = None
        self.job, self.document = job, document

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append((self.job, self.document))
            self.restore_document(*self.undo_stack.pop())
            self.refresh()

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append((self.job, self.document))
            self.restore_document(*self.redo_stack.pop())
            self.refresh()

    def context_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        if item is self.tree.topLevelItem(0):
            defaults.menu(self, menu)
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if item is self.tree.topLevelItem(2) or item is self.tree.topLevelItem(3):
            if item is self.tree.topLevelItem(2):
                menu.addAction("Add closed profile…", lambda: create.profile(self))
            else:
                menu.addAction("Add toolpath…", lambda: create.operation(self))
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if item is self.tree.topLevelItem(1):
            menu.addAction("Add tool…", lambda: create.tool(self))
            self.catalog_menu(menu)
            menu.exec(self.tree.viewport().mapToGlobal(pos))
            return
        if not (data := item.data(0, Qt.ItemDataRole.UserRole)):
            return
        self.tree.setCurrentItem(item)
        key, i = data
        menu.addAction("Edit", self.edit)
        if key == "stock":
            defaults.menu(self, menu)
        if key != "stock":
            menu.addAction("Duplicate", lambda: self.modify(key, i, "duplicate"))
            menu.addAction("Remove", lambda: self.modify(key, i, "remove"))
        if key == "tools":
            menu.addSeparator()
            self.catalog_menu(menu)
        if key == "profiles":
            menu.addAction("New toolpath…", lambda: create.operation(self))
            menu.addAction("Split edge or break corner", self.break_corner)
        if key == "operations":
            menu.addAction("Insert event or block before…", lambda: self.insert_block(i))
            if self.job.operations[i].family != Family.PART:
                menu.addAction("Insert event or block after…", lambda: self.insert_block(i + 1))
            menu.addAction("Detach to Quick Moves…", lambda: self.detach_operation(i))
            if i:
                menu.addAction("Move earlier", lambda: self.modify(key, i, "earlier"))
            if i + 1 < len(self.job.operations):
                menu.addAction("Move later", lambda: self.modify(key, i, "later"))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def insert_block(self, index):
        from ..domain import Block, Event

        job = self.job
        ops = job.operations
        event = Operation(
            Event.PAUSE.title,
            ops[min(index, len(ops) - 1)].profile,
            None,
            None,
            family=Family.BLOCK,
            block=Block("M0", job.units, event=Event.PAUSE),
        )
        proposed = replace(job, operations=ops[:index] + (event,) + ops[index:])
        editor = Editor(self, proposed, "operations", index)
        editor.pages.setCurrentWidget(editor.block_page)
        editor.form.controls["family"].setEnabled(False)
        if editor.exec() and self.job == job:
            self.revise(editor.result_job)
            self.tree.setCurrentItem(self.tree.topLevelItem(3).child(index))

    def detach_operation(self, index):
        from ..manual import detach

        try:
            job = self.job
            converted = detach(job, self.result, index)
            count = len(converted.operations) - len(job.operations) + 1
            answer = QMessageBox.question(
                self,
                "Detach to Quick Moves",
                f"Replace {job.operations[index].name} with {count} fixed Quick Move group(s)?\n\n"
                "The selected zones still limit cutting. These coordinates will no longer follow "
                "profile or tool edits. Pass depth, finish leave and cycle rules will no longer apply. "
                "Generate again and review all moves. Undo restores the original toolpath.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes or self.job != job:
                return
            self.revise(converted)
            self.tree.setCurrentItem(self.tree.topLevelItem(3).child(index))
            self.statusBar().showMessage("Detached. Edit the Quick Moves and generate again.")
        except (ValueError, RuntimeError) as exc:
            self.statusBar().showMessage(str(exc))

    def catalog_menu(self, menu):
        menu.addAction("Load and compare snapshot…", self.load_snapshot)
        menu.addAction(
            "Save project tools as new snapshot…", lambda: self.publish_tools(self.job.tools)
        )
        if self.snapshot is not None:
            menu.addSeparator()
            menu.addAction("Compare or add to project…", lambda: self.exchange(False))
            menu.addAction("Export additions to new snapshot…", lambda: self.exchange(True))
            menu.addAction("Disconnect snapshot", self.disconnect_snapshot)

    def update_catalog(self):
        from ..catalog import advisories

        root = self.tree.topLevelItem(1)
        notes = {}
        if self.snapshot is None:
            root.setText(0, "Tools")
            root.setToolTip(0, "Right-click for tool snapshots")
        else:
            path, tools, _ = self.snapshot
            notes = advisories(self.job, tools)
            root.setText(
                0, f"Tools   ·   {len(notes)} to check" if notes else "Tools   ·   Compared"
            )
            root.setToolTip(0, str(path))
        for i, t in enumerate(self.job.tools):
            item = root.child(i)
            reason = notes.get(t.number)
            item.setText(0, ("! " if reason else "") + f"T{t.number:02}")
            item.setText(1, t.name)
            item.setToolTip(0, reason or "")
            item.setToolTip(1, reason or t.name)
        if self.result is not None:
            self.sheet.setPlainText(with_catalog(self.job, self.review.sheet, self.snapshot))

    def disconnect_snapshot(self):
        self.snapshot = None
        self.update_catalog()
        self.statusBar().showMessage("Tool snapshot disconnected")

    def publish_tools(self, tools):
        from ..catalog import write_snapshot

        name, _ = QFileDialog.getSaveFileName(
            self, "Save new geometry snapshot", "", "Tool catalog (*.json)"
        )
        if not name:
            return
        try:
            write_snapshot(Path(name), tools)
            self.statusBar().showMessage(
                "Saved a new geometry snapshot. The loaded comparison is unchanged."
            )
        except FileExistsError:
            QMessageBox.warning(
                self, "Occupied path", "Choose a fresh file name to preserve the prior snapshot."
            )
        except (ValueError, RuntimeError, OSError) as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))

    def load_snapshot(self):
        name, _ = QFileDialog.getOpenFileName(
            self, "Load comparison snapshot", "", "Tool catalog (*.json)"
        )
        if not name:
            return
        self.attach_snapshot(Path(name), compare=True)

    def attach_snapshot(self, path, *, compare=False):
        from ..catalog import decode

        try:
            data = regular_bytes(path)
            tools = decode(data.decode("utf-8-sig"))
        except (ValueError, RuntimeError, OSError) as exc:
            QMessageBox.warning(self, "Cannot load", str(exc))
            return
        self.snapshot = (path, tools, sha256(data).hexdigest()[:16])
        self.update_catalog()
        self.statusBar().showMessage(f"Comparing against {path.name} until disconnected")
        if tools and compare:
            self.exchange(False)

    def exchange(self, outgoing):
        from .exchange import Exchange

        if self.snapshot is None:
            return
        path, tools, _ = self.snapshot
        dlg = Exchange(self, self.job, tools, outgoing=outgoing)
        dlg.setWindowTitle(f"{dlg.windowTitle()}   ·   {path.name}")
        if dlg.exec() and dlg.result_data is not None:
            if outgoing:
                self.publish_tools(dlg.result_data)
            else:
                self.revise(replace(self.job, tools=dlg.result_data))

    def modify(self, key, i, action):
        j = self.job
        rows = list(getattr(j, key))
        v = rows[i]
        if action == "duplicate":
            if key == "tools":
                copy = replace(v, number=max(t.number for t in rows) + 1)
            elif key == "profiles":
                prefix = uid()[:6] + "."
                copy = replace(
                    v,
                    id=uid(),
                    vertices=tuple(replace(a, id=prefix + a.id) for a in v.vertices),
                    divisions=tuple(
                        replace(d, id=prefix + d.id, start=prefix + d.start, end=prefix + d.end)
                        for d in v.divisions
                    ),
                )
            else:
                copy = replace(v, id=uid(), block=v.block.unconfirmed() if v.block else None)
            rows.insert(i + 1, replace(copy, name=v.name + " copy"))
        elif action == "remove":
            rows.pop(i)
        else:
            rows.insert(i + (-1 if action == "earlier" else 1), rows.pop(i))
        try:
            self.revise(replace(j, **{key: tuple(rows)}))
        except ValueError as exc:
            self.statusBar().showMessage(str(exc))

    def break_corner(self):
        from .corners import authored

        p = self.job.profiles[self.index]
        draft, breaks = authored(p)
        key, ok = QInputDialog.getItem(
            self, "Geometry", "Vertex or incoming edge", [v.id for v in draft.vertices], 0, False
        )
        if not ok:
            return
        method, ok = QInputDialog.getItem(
            self, "Geometry", key, ["Radius", "Chamfer", "Split edge"], 0, False
        )
        if not ok:
            return
        if method != "Split edge":
            dlg = Editor(self, self.job, "profiles", self.index)
            dlg.section.pick(next(i for i, v in enumerate(draft.vertices) if v.id == key))
            button = dlg.section.radius if method == "Radius" else dlg.section.chamfer
            from PySide6.QtCore import QTimer

            QTimer.singleShot(0, button.click)
            self.begin_profile(dlg, self.index)
            return
        value, ok = QInputDialog.getDouble(
            self, method, "Fraction along edge", 0.5, 0.000001, 0.999999, 6
        )
        if not ok:
            return
        try:
            q = insert_vertex(p, key, value)
            if breaks and not authored(q)[1]:
                raise ValueError("This split changes a corner break. Clear that break first.")
            self.revise(change_profile(self, self.job, p, q))
        except (ValueError, RuntimeError) as exc:
            self.statusBar().showMessage(str(exc))

    def review_positions(self):
        job = self.job
        dlg = Editor(self, job, "stock", 0)
        if dlg.exec() and self.job == job and dlg.result_job != job:
            self.revise(dlg.result_job)
            self.tabs.setCurrentIndex(0)
            self.statusBar().showMessage("Positions updated. Generate to check the tool changes.")

    def recover_cut(self, group):
        panel = self.inspection
        failure = panel.failure
        if failure is None or panel.job is not self.job or panel.choice.currentData() is not None:
            return
        for i, obj in enumerate(getattr(self.job, group)):
            if group == "tools":
                if obj.number != failure.tool:
                    continue
            elif obj.id != failure.operation:
                continue
            dlg = Editor(self, self.job, group, i)
            if group == "operations" and panel.recovery_page:
                for page in range(dlg.pages.count()):
                    if dlg.pages.tabText(page) == panel.recovery_page and dlg.pages.isTabVisible(
                        page
                    ):
                        dlg.pages.setCurrentIndex(page)
                        break
            if dlg.exec() and panel.job is self.job and dlg.result_job != self.job:
                self.revise(dlg.result_job)
                root = self.tree.topLevelItem(1 if group == "tools" else 3)
                self.tree.setCurrentItem(root.child(i))
            return

    def draft_key(self, index):
        profile = self.job.profiles[index] if index < len(self.job.profiles) else None
        return self.job.units, profile

    def mark_drafts(self):
        root = self.tree.topLevelItem(2)
        new = self.draft_key(len(self.job.profiles)) in self.document.drafts
        root.setText(0, "Geometry · + Profile to resume draft" if new else "Geometry")
        for i, profile in enumerate(self.job.profiles):
            draft = self.draft_key(i) in self.document.drafts
            root.child(i).setText(0, profile.name + (" · draft" if draft else ""))

    def begin_profile(self, panel, index):
        if self.profile_editor is not None or self.worker:
            panel.deleteLater()
            self.statusBar().showMessage("Finish the current task before editing geometry.")
            return
        self.stop_clock()
        self.set_focus_mode(False)
        self.profile_editor = panel
        key = self.draft_key(index)
        drafts = self.document.drafts
        if key in drafts:
            panel.history.go([drafts[key]], [])
            panel.history.past.clear()
            panel.history.buttons()
            discard = QPushButton("Discard draft")
            panel.layout().insertWidget(0, discard, 0, Qt.AlignmentFlag.AlignLeft)

            def discard_draft():
                drafts.pop(key)
                self.mark_drafts()
                panel.reject()

            discard.clicked.connect(discard_draft)
        actions = [a for a in self.project_bar.actions() if a.isEnabled() and a.shortcut()]
        for action in actions:
            action.setEnabled(False)
        self.navigator.setEnabled(False)
        self.project_bar.setEnabled(False)
        self.tabs.hide()
        panel.setWindowFlags(Qt.WindowType.Widget)
        self.centralWidget().addWidget(panel)
        self.centralWidget().setStretchFactor(2, 1)
        panel.show()
        panel.grid.setFocus()
        self.statusBar().showMessage(
            "OK applies a closed profile. Fewer than 3 vertices stay in this session only."
        )

        def finish(accepted):
            self.profile_editor = None
            panel.setParent(None)
            panel.deleteLater()
            self.tabs.show()
            self.navigator.setEnabled(True)
            self.project_bar.setEnabled(True)
            for action in actions:
                action.setEnabled(True)
            self.statusBar().clearMessage()
            if not accepted:
                return
            if panel.result_job is None:
                drafts[key] = panel.history.snapshot()
                self.mark_drafts()
                self.statusBar().showMessage(
                    "Draft kept in memory only. Save and Generate use completed geometry."
                )
                return
            drafts.pop(key, None)
            self.revise(panel.result_job)
            self.mark_drafts()
            root = self.tree.topLevelItem(2)
            root.setExpanded(True)
            self.tree.setCurrentItem(root.child(index))

        panel.finished.connect(finish)

    def edit(self, *args):
        item = self.tree.currentItem()
        if not item or not (data := item.data(0, Qt.ItemDataRole.UserRole)):
            return
        dlg = Editor(self, self.job, *data)
        if data[0] == "profiles":
            self.begin_profile(dlg, data[1])
            return
        if dlg.exec():
            row = self.tree.indexOfTopLevelItem(item.parent())
            self.revise(dlg.result_job)
            self.tree.setCurrentItem(self.tree.topLevelItem(row).child(data[1]))

    @staticmethod
    def template_choices():
        from ..storage import loads
        choices = {name: fn for name, fn in template_choices().items() if name != "Blind tapped hole"}
        directory = Path.home() / "Turning-CAM-Bench/Templates/External threads"
        for filename in ['#4-40 UNC-3A.json', '#6-32 UNC-3A.json', '#8-32 UNC-3A.json', '#10-32 UNF-3A.json', '1_4-20 UNC-3A.json', '5_16-18 UNC-3A.json', '3_8-16 UNC-3A.json', '1_2-13 UNC-3A.json', 'M4 x 0.7 - 6g.json', 'M5 x 0.8 - 6g.json', 'M6 x 1 - 6g.json', 'M8 x 1.25 - 6g.json', 'M10 x 1.5 - 6g.json', 'M12 x 1.75 - 6g.json']:
            try:
                job = loads((directory / filename).read_text(encoding="utf-8"))
            except (OSError, ValueError, TypeError, RuntimeError, KeyError):
                continue
            choices["External thread · " + job.name] = lambda j=job: j
        return choices

    def templates(self):
        job = templates.choose(self, self.template_choices())
        if job is not None:
            self.new_document(defaults.choose(self, job))

    def project_status(self):
        doc = self.document
        if doc.path is None:
            return "Current project has no saved file."
        if self.job != doc.saved:
            return "Current project has unsaved changes."
        try:
            if sha256(regular_bytes(doc.path)).hexdigest() == doc.digest:
                return f"Project matches {doc.path.name} on disk."
        except OSError:
            return "Saved project is unavailable. Check the file location."
        return "Project file changed on disk. Reopen it or use Save as."

    def snapshot_status(self):
        if self.snapshot is None:
            return ""
        path, _, digest = self.snapshot
        try:
            if sha256(regular_bytes(path)).hexdigest()[:16] != digest:
                return "Tool snapshot changed on disk. Using the loaded copy. Reload to compare the new file."
        except OSError:
            return "Tool snapshot unavailable. Using the loaded copy."
        return "Tool snapshot matches the loaded copy."

    def review_status(self):
        return " ".join(
            filter(None, (self.project_status(), self.snapshot_status(), defaults.check_file(self)))
        )

    def companion_status(self):
        if not self.document.path:
            return "No saved project to locate a companion NGC."
        path = self.companion_path(self.document.path)
        try:
            self.review.check_ngc(regular_bytes(path))
        except FileNotFoundError:
            return f"No companion {path.name} was found."
        except (OSError, ValueError) as exc:
            return f"{path.name} · {exc}"
        return self.review.match_message(f"{path.name} matches the generated draft byte for byte.")

    def check_review(self):
        if self.review is None:
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Check saved setup or full review", "", "Review files (*.txt)"
        )
        if not name:
            return
        try:
            actual = regular_text(Path(name), "utf-8")
            kind = self.review.compare(actual, self.job, self.snapshot)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Check saved review", str(exc))
            return
        QMessageBox.information(
            self,
            "Check saved review",
            f"{kind} matches the current generated review.\n{self.review_status()}\n"
            f"{self.companion_status()}\n"
            "Offline comparison only. Unsaved editor changes and physical setup are outside this check.",
        )

    def export(self):

        if self.result is None or self.result.job != self.job:
            return
        setup_filter = "Setup sheet only (*.txt)"
        name, selected = QFileDialog.getSaveFileName(
            self, "Save setup sheet or full review", "", f"{setup_filter};;Full review (*.txt)"
        )
        if name:
            try:
                file = Path(name)
                if file.suffix.lower() != ".txt":
                    raise ValueError("Use a .txt review file")
                content = self.review.text(
                    self.job, self.snapshot, setup_only=selected == setup_filter
                )
                raw = content.encode("utf-8")
                # QSaveFile follows links and can replace the linked project itself.
                check_destination(file)
                out = QSaveFile(str(file))
                if not out.open(QIODevice.OpenModeFlag.WriteOnly) or out.write(raw) != len(raw):
                    raise OSError(out.errorString())
                check_destination(file)
                if not out.commit():
                    raise OSError(out.errorString())
                self.statusBar().showMessage(f"Saved {file.name} · {self.review_status()}", 10000)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "Cannot save", str(exc))

    def append(self):
        from ..manual import append_job

        name, _ = QFileDialog.getOpenFileName(self, "Append project", "", "Turning-CAM (*.json)")
        if not name:
            return
        try:
            from ..catalog import status
            from .exchange import Exchange

            incoming = loads(regular_text(Path(name), "utf-8-sig"))
            if (self.job.stock, self.job.units, self.job.target) != (
                incoming.stock,
                incoming.units,
                incoming.target,
            ):
                raise ValueError("Match setup, units and target before appending")
            if any(status(self.job.tools, t) == "occupied" for t in incoming.tools):
                dlg = Exchange(self, self.job, incoming=incoming)
                if not dlg.exec() or dlg.result_data is None:
                    return
                incoming = dlg.result_data
            self.revise(append_job(self.job, incoming))
        except (ValueError, OSError, RuntimeError) as exc:
            QMessageBox.warning(self, "Cannot append", str(exc))

    def check_file(self, content=None):
        from ..controller import inspect_import

        source = "Project tools"
        tools = self.job.tools
        if self.snapshot is not None:
            path, tools, digest = self.snapshot
            source = f"Snapshot {path.name} · {digest}"
        try:
            if content is None:
                name, _ = QFileDialog.getOpenFileName(
                    self, f"Check NGC · {source}", "", "G-code (*.ngc *.nc *.txt)"
                )
                if not name:
                    return
                content = regular_text(Path(name), "utf-8-sig")
            report = inspect_import(content, self.job.units, tools)
            details = "\n".join(filter(None, (self.snapshot_status(), report.summary())))
            if self.review:
                line = self.review.changed_line(content)
                if line is None:
                    comparison = self.review.match_message(
                        "Text matches the current generated draft."
                    )
                else:
                    comparison = f"Different from the generated draft at G-code line {line}. Manual edits are allowed."
                details += "\n\n" + comparison
            QMessageBox.information(
                self,
                "Advisory scan",
                f"{source}   ·   Project units {self.job.units.value}\n\n{details}",
            )
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot read", str(exc))

    def new_document(self, job):
        self.revise(job, document=Document())

    def open_file(self):
        name, _ = QFileDialog.getOpenFileName(self, "Open project", "", "Turning-CAM (*.json)")
        if not name:
            return
        try:
            document = Document.read(Path(name))
            self.revise(document.saved, document=document)
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            QMessageBox.warning(self, "Open failed", str(exc))

    def save_location(self, program=False):
        root = Path.home() / "Turning-CAM-Bench" / "Projects"
        folder = root / ("G Code" if program else "CAM Files")
        if program and not folder.is_dir() and (root / "G Code ").is_dir():
            folder = root / "G Code "
        if not root.is_dir():
            return ""
        if not folder.is_dir():
            folder = root
        if not self.document.path:
            return str(folder) + "/"
        suffix = ".ngc" if program else ".json"
        return str(folder / self.document.path.with_suffix(suffix).name)

    @staticmethod
    def companion_path(project):
        path = project.with_suffix(".ngc")
        if project.parent.name == "CAM Files":
            for name in ("G Code", "G Code "):
                folder = project.parent.parent / name
                if folder.is_dir():
                    return folder / path.name
        return path

    def save_ngc_as(self):
        review = self.review
        if (
            not review
            or review.listing.review_only
            or not self.result
            or self.result.job != self.job
        ):
            return
        name, _ = QFileDialog.getSaveFileName(
            self,
            "Save NGC As",
            self.save_location(True),
            "G-code (*.ngc)",
            "",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if not name or review is not self.review:
            return
        path = Path(name)
        if path.suffix.lower() != ".ngc":
            path = Path(name + ".ngc")
        self.write_ngc(path)

    def export_current(self):
        if self.review and self.review.evidence.sync_segments:
            self.save_ngc_as()
        else:
            self.save_current()

    def save_current(self):
        if not self.document.path:
            self.save_file()
        else:
            self.write_project(self.document.path)

    def save_file(self):
        name, _ = QFileDialog.getSaveFileName(
            self, "Save project", self.save_location(), "Turning-CAM (*.json)"
        )
        if name:
            path = Path(name)
            self.write_project(path if path.suffix.lower() == ".json" else Path(name + ".json"))

    def write_project(self, path):
        try:
            # Resolve directory aliases for the revision check. Keep a final
            # symlink visible so the writer can refuse it.
            path = path.parent.resolve(strict=True) / path.name
            if path.suffix.lower() != ".json":
                raise ValueError("Use Save as to choose a .json project file.")
            if self.machine and path.resolve() == self.machine[0].resolve():
                raise ValueError("Choose a project file separate from the loaded machine defaults.")
            if self.snapshot and path.resolve() == self.snapshot[0].resolve():
                raise ValueError("Choose a project file separate from the loaded tool snapshot.")
            expected = self.document.digest if path == self.document.path else None
            digest = save(path, self.job, expected=expected)
            if path != self.document.path:
                self.document.ngc_digest = None
            self.document.saved = self.job
            self.document.path = path
            self.document.digest = digest
            self.update_title()
            self.save_companion(path)
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            QMessageBox.warning(self, "Save failed", str(exc))

    def save_companion(self, project):
        if not self.review or not self.result or self.result.job != self.job:
            self.statusBar().showMessage(
                f"Saved {project.name} only · NGC unchanged · Generate then Save NGC", 10000
            )
            return
        if self.review.evidence.sync_segments and not self.review.listing.review_only:
            self.statusBar().showMessage(
                "Project saved · use Save NGC As for G33 threading · companion unchanged", 10000)
            return
        if self.review.listing.review_only:
            self.statusBar().showMessage(
                f"Saved {project.name} only · Unposted steps · Existing NGC unchanged", 10000
            )
            return
        self.write_ngc(self.companion_path(project), project)

    def write_ngc(self, path, project=None):
        if self.review.listing.review_only:
            return
        if self.review.evidence.sync_segments:
            if project:
                return
            review = self.review
            tools = ", ".join(f"T{t.number} {t.name}" for t in self.job.tools)
            if QMessageBox.question(self, "Export LinuxCNC G33",
                    f"Tools in project: {tools}\n\n"
                    "Offline replay only. Verify actual tool assignments, offsets, starting positions "
                    "at each tool change, spindle index and tracking, and pullout clearance before use. "
                    "ASSUME comments do not move the machine.\n\nExport this G33 program?",
                    QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
                return
            if self.review is not review or self.result is None or self.result.job != self.job:
                return
        prefix = f"Saved {project.name} · " if project else ""
        try:
            raw = self.review.listing.text.encode("utf8")
            if sha256(raw).hexdigest() != self.review.evidence.draft_sha256:
                raise ValueError("Draft changed since replay. Generate again.")
            if path.is_symlink():
                raise ValueError("The NGC path is a link. Choose another destination.")
            current = regular_bytes(path) if path.exists() else None
            if current != raw:
                if self.editor.file and self.editor.file.resolve() == path.resolve():
                    raise ValueError("This NGC is open in Edit. Close it there or use Save NGC As.")
                if current is not None and (
                    not project or sha256(current).hexdigest() != self.document.ngc_digest
                ):
                    buttons = QMessageBox.StandardButton
                    if (
                        QMessageBox.question(
                            self,
                            "Replace existing NGC?",
                            f"{path} may contain manual changes. Replace it with the generated program? Choose No to keep it.",
                            buttons.Yes | buttons.No,
                            buttons.No,
                        )
                        != buttons.Yes
                    ):
                        self.statusBar().showMessage(f"{prefix}Kept existing {path.name}", 10000)
                        return
                save_program(path, raw, current)
            if project:
                self.document.ngc_digest = self.review.evidence.draft_sha256
            self.statusBar().showMessage(
                f"{prefix}Saved {path} · Verify starting position and offsets", 10000
            )
        except (ValueError, OSError, RuntimeError) as exc:
            QMessageBox.warning(self, prefix + "NGC not saved", str(exc))

    def open_help(self):
        item = self.tree.currentItem()
        selection = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        self.tabs.setCurrentWidget(self.guide)
        self.guide.show_topic(self.job, selection)

    def plan(self):
        if self.worker:
            self.worker.cancel()
            self.statusBar().showMessage("Discarding pending result")
            return
        if not self.job.operations:
            self.statusBar().showMessage("Add a toolpath before generating.")
            return
        self.clear_review()
        self.redraw()
        defaults.check_file(self)
        self.worker = Worker(self.job, self.prefix)
        self.run_action.setText("Cancel")
        self.worker.progress.connect(self.show_progress)
        self.worker.finished.connect(self.ready)
        self.statusBar().showMessage("Checking stock and moves…")
        self.worker.start()

    def show_progress(self, message):
        if self.worker and self.sender() is self.worker and not self.worker.discard:
            self.statusBar().showMessage(message)

    def ready(self):
        w = self.worker
        self.worker = None
        self.run_action.setText("Generate")
        if self.closing_after_cancel:
            self.closing_after_cancel = False
            self.close()
            return
        if w.discard or w.job != self.job:
            self.statusBar().showMessage("Discarded pending plan")
            return
        if w.over_speed:
            ops = list(self.job.operations)
            lines = []
            for index, maximum, axis in w.over_speed:
                op = ops[index]
                field = "finish" if op.finish else "rough"
                setting = getattr(op, field)
                lines.append(f"{index + 1}. {op.name} · {setting.rpm} RPM exceeds pullout velocity. "
                             f"Maximum {maximum} RPM ({axis} limit).")
                if maximum < 1:
                    QMessageBox.warning(self, "Thread pullout", "No whole RPM fits this pullout. Review the runout and machine limits.")
                    return
                ops[index] = replace(op, **{field: replace(setting, rpm=maximum)})
            self.statusBar().showMessage("Generation stopped. Review thread pullout RPM.")
            answer = QMessageBox.question(
                self, "Thread pullout speed", "\n".join(lines) +
                "\n\nUse the maximum listed RPM for each affected toolpath and regenerate? "
                "This checks programmed velocity only. Verify spindle tracking separately.",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if answer == QMessageBox.Yes and self.job == w.job:
                self.revise(replace(self.job, operations=tuple(ops)))
                self.plan()
            return
        if w.proposal:
            proposed, original, alternative, reason = w.proposal
            answer = QMessageBox.question(
                self, "Review roughing order",
                f"{w.zone_failure} · {original}\n{reason}\n\n"
                f"Passed generation and offline replay · {alternative}\n"
                "Apply this order to the current project? The selected zones and cutter stay unchanged.",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
            if self.job != w.job:
                return
            if answer == QMessageBox.Yes:
                self.revise(proposed)
            else:
                w.error = reason
        if w.error:
            if w.zone_failure and not w.proposal:
                QMessageBox.warning(self, "Review roughing order",
                    f"{w.zone_failure}\n{w.error}\n\nNo tested alternative passed. "
                    "Review the order in Zones. Clear covering stock first and check "
                    "the insert and holder against the opening.")
            if w.diagnostic:
                self.inspection.rejected(self.job, w.diagnostic)
                self.tabs.setCurrentWidget(self.inspection)
            self.statusBar().showMessage(w.error)
            return
        self.prefix = w.prefix
        self.result = w.result
        self.path_checks(True)
        self.inspection.snapshots(w.result, self.active_operation, dict(w.review.stock_changes))
        self.ngc_action.setEnabled(not w.review.listing.review_only)
        self.export_action.setEnabled(True)
        self.review = w.review
        self.ngc_action.setToolTip(
            "Export a LinuxCNC G33 program after reviewing the setup."
            if w.review.evidence.sync_segments and not w.review.listing.review_only
            else "Save project and generated NGC together. Use Edit for manual changes."
        )
        self.code.setPlainText(self.review.listing.text)
        self.show_code.setChecked(True)
        self.editor.update_draft(self.review.listing.text)
        self.update_catalog()
        self.move_starts = tuple(s.first for s in w.result.strokes)
        self.move_headings = tuple(h[1:-1] for h in headings(w.result))
        self.timeline = Timeline.build(w.result)
        self.times = self.timeline.ends
        self.step_end = None
        self.cursor = 0.0
        self.slider.setValue(0)
        self.play.setEnabled(bool(self.times))
        self.slider.setEnabled(bool(self.times))
        self.redraw()
        self.tabs.setCurrentIndex(0)
        review = "Review remaining stock under Inspect"
        if grooves := unfinished_grooves(w.result):
            first = self.job.operations.index(grooves[0]) + 1
            more = f" and {len(grooves) - 1} more" if len(grooves) > 1 else ""
            review = f"Toolpath {first}{more} · Stock remains after groove finish · Check corners and access under Inspect"
        approaches = chuck_approaches(w.result)
        if approaches and approaches[0].near:
            self.tabs.setTabText(self.tabs.indexOf(self.sheet), "Setup · Check chuck")
            review = f"Check chuck · T{approaches[0].tool} move {approaches[0].move} · See Setup"
        reuse = f"   ·   Reused {w.reused}/{len(self.job.operations)} toolpaths" if w.reused else ""
        if any(step.engagement is None for step in w.result.strokes):
            review = "Check engagement · See Setup   ·   " + review
        elif any(step.engagement for step in w.result.strokes):
            review = "Possible increased engagement · See Setup   ·   " + review
        count = sum(1 for _ in corrective_strokes(w.result))
        extra = (
            f"   ·   {count} extra roughing stroke{'s' if count != 1 else ''} · See Setup"
            if count
            else ""
        )
        if any(view.counts for _, view in self.review.stock_changes):
            self.tabs.setTabText(self.tabs.indexOf(self.inspection), "Inspect · Wall check")
            review = "Stock section count changed · Check the remaining wall in Inspect · " + review
        if warnings := self.review.rate_warnings:
            tab = self.tabs.indexOf(self.sheet)
            sync = max(
                (d for d in warnings if d.mode == "Sync"),
                key=lambda d: d.rate / d.limit,
                default=None,
            )
            flag = "Check sync" if sync else "Check speeds"
            self.tabs.setTabText(tab, f"{self.tabs.tabText(tab)} · {flag}")
            self.tabs.setTabToolTip(tab, "\n".join(d.describe() for d in warnings))
            if sync:
                alert = f"Sync {sync.axis} exceeds configured speed at move {sync.move}. Reduce programmed RPM."
            else:
                alert = "Programmed speed exceeds a configured limit."
            review = f"{alert} See Setup · {review}"
        if self.machine_notice:
            review = f"{self.machine_notice} See Stock · {review}"
        status = (
            "Simulation only · Thread, tap or custom block not posted"
            if self.review.listing.review_only
            else "G33 · verify synchronization and setup · export with Save NGC As"
            if self.review.evidence.sync_segments else "Verify setup before running"
        )
        self.statusBar().showMessage(
            f"{len(self.times)} moves{extra}{reuse}    ·    {status}    ·    {review}"
        )

    def navigator_moved(self, position, index):
        width = self.centralWidget().sizes()[0]
        compact = width <= self.navigator.minimumWidth()
        self.focus.setChecked(compact)
        self.tree.setVisible(not compact)
        if not compact:
            self.navigator_width = width

    def set_focus_mode(self, on):
        split = self.centralWidget()
        minimum = self.navigator.minimumWidth()
        if on and split.sizes()[0] > minimum:
            self.navigator_width = split.sizes()[0]
        # Keep the pane in the splitter so its handle stays draggable.
        split.moveSplitter(minimum if on else self.navigator_width, 1)

    def manual_focus(self, on):
        self.set_focus_mode(on)

    def stop_clock(self):
        self.timer.stop()
        self.play.setText("Play")

    def step_line(self, direction):
        if not self.times:
            return
        self.stop_clock()
        lines = self.review.listing.motion_lines
        i, f = self.current_motion
        pause = False
        if direction < 0:
            end = i if self.in_dwell else bisect_left(lines, lines[i]) - 1
            pause = end >= 0 and end != i and bool(self.result.stock.history[end].command.dwell)
        else:
            end = bisect_right(lines, lines[i]) - 1
            if i == end and f == 1:
                if self.result.stock.history[i].command.dwell and not self.in_dwell:
                    pause = True
                elif end + 1 == len(lines):
                    return
                else:
                    end = bisect_right(lines, lines[end + 1]) - 1
        elapsed = self.times[end] if pause else self.timeline.arrival(end) if end >= 0 else 0
        position = 100000 * elapsed / self.times[-1]
        with QSignalBlocker(self.slider):
            self.slider.setValue(int(position))
        self.seek(position, endpoint=(end, pause) if end >= 0 else None)

    def pause(self):
        if self.timer.isActive():
            self.stop_clock()
            self.seek(self.cursor, endpoint=self.step_end)

    def toggle(self):
        if self.timer.isActive():
            self.pause()
            return
        if self.slider.value() == 100000:
            self.slider.setValue(0)
        if not self.times:
            return
        self.set_focus_mode(True)
        self.last = monotonic()
        self.timer.start()
        self.play.setText("Pause")

    def tick(self):
        now = monotonic()
        if not self.timer.isActive():
            return
        # Preserve fractional ticks on long jobs. Bound jumps after a stalled UI.
        delta = 100000 * min(0.06, now - self.last) * self.speed.currentData() / self.times[-1]
        self.last = now
        position = min(100000, self.cursor + delta)
        with QSignalBlocker(self.slider):
            self.slider.setValue(int(position))
        if position == 100000:
            self.stop_clock()
        self.seek(position)

    def follow_source(self, *_):
        if self.code.isHidden() or self.source_line is None:
            return
        cursor = QTextCursor(self.code.document().findBlockByNumber(self.source_line - 1))
        if self.timer.isActive() or not self.code.textCursor().hasSelection():
            self.code.setTextCursor(cursor)
            self.code.centerCursor()

    def mark_source(self, line):
        if line is None:
            self.source_line = None
            self.source.hide()
            self.source.clear()
            self.source.setToolTip("")
            self.code.setExtraSelections([])
        elif line != self.source_line:
            self.source_line = line
            block = self.code.document().findBlockByNumber(line - 1)
            mark = QTextEdit.ExtraSelection()
            mark.cursor = QTextCursor(block)
            mark.cursor.select(QTextCursor.SelectionType.LineUnderCursor)
            mark.cursor.movePosition(
                QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
            )
            mark.format.setBackground(QColor("#195268"))
            mark.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            self.code.setExtraSelections([mark])
            label = f"Draft L{line}   {block.text()}"
            self.source.setText(label)
            self.source.setToolTip(label)
            self.source.setVisible(not self.show_code.isChecked())
            self.follow_source()

    def seek(self, value, *, endpoint=None):
        if not self.result or not self.times:
            return
        self.cursor = value
        d = self.times[-1] * (value / 100000)
        # Preserve the completed block at a shared endpoint, even for
        # sub-slider-duration moves and multi-motion canned cycles.
        self.step_end = endpoint
        if endpoint is not None:
            i, self.in_dwell = endpoint
            d = self.times[i] if self.in_dwell else self.timeline.arrival(i)
            f = 1.0
        else:
            i, f = self.timeline.locate(d)
            self.in_dwell = bool(f == 1.0 and self.result.stock.history[i].command.dwell)
        self.current_motion = i, f
        self.prev_line.setEnabled(value > 0)
        self.next_line.setEnabled(value < 100000)
        self.clock.setText(f"Est. {clock_text(d)} / {clock_text(self.times[-1])}")
        rec = self.result.stock.history[i]
        try:
            self.preview.frame(self.result, i, f, playing=self.timer.isActive())
        except (ValueError, RuntimeError) as exc:
            self.stop_clock()
            self.mark_source(None)
            self.readout.setText("Frame unavailable")
            self.preview.hide_frame()
            self.statusBar().showMessage(f"Cannot display partial stock at move {i + 1}: {exc}")
            return
        if self.readout.text() == "Frame unavailable":
            self.statusBar().showMessage("Preview restored")
        self.mark_source(self.review.listing.motion_lines[i] + int(self.in_dwell))
        cmd = rec.command
        label = "Chip break" if self.in_dwell else motion_note(cmd) or cmd.label
        stage = bisect_right(self.move_starts, i) - 1
        settings = self.result.strokes[stage].settings
        units = self.job.units
        if self.in_dwell:
            detail = f"Stationary pause · {cmd.dwell:.3g} s"
        elif cmd.sync:
            detail = f"Spindle synchronized · {settings.rpm} RPM"
        elif cmd.feed_motion:
            detail = (
                f"Feed {units.display(settings.feed):.6g} {units.value}/rev · {settings.rpm} RPM"
            )
        else:
            detail = "Rapid"
        duration = self.times[i] - (self.times[i - 1] if i else 0)
        info = (
            f"{self.move_headings[stage]}\n{detail}\n"
            f"Move {i + 1} including pauses · {duration:.3g} s"
        )
        self.readout.setToolTip(info)
        self.slider.setToolTip(info + f"\nNominal motion {d:.2f} / {self.times[-1]:.2f} s")
        v = rec.command.path.point(f) + rec.command.tool.control
        u = self.job.units
        self.readout.setText(
            f"{i + 1}/{len(self.times)}    T{self.timeline.tools[i]}   {label}    X{u.display(v.imag * 2):.4f} Z{u.display(v.real):.4f}"
        )

    def closeEvent(self, event):
        if self.profile_editor is not None:
            self.statusBar().showMessage("Finish geometry with OK or Cancel before closing.")
            event.ignore()
            return
        if (
            self.document.drafts
            and QMessageBox.question(self, "Close", "Discard session geometry drafts?")
            != QMessageBox.StandardButton.Yes
        ):
            event.ignore()
            return
        if self.worker:
            self.closing_after_cancel = True
            self.worker.cancel()
            self.statusBar().showMessage("Stopping generation before closing…")
            event.ignore()
            return
        if (
            self.saved != self.job
            and QMessageBox.question(self, "Close", "Discard unsaved edits?")
            != QMessageBox.StandardButton.Yes
        ):
            event.ignore()
            return
        if not self.editor.can_replace():
            event.ignore()
            return
        super().closeEvent(event)


def startup(argv=None, *, with_document=False):
    parser = ArgumentParser(
        prog="turning-cam", description="Open a project for offline review. No machine connection."
    )
    parser.add_argument("project", type=Path, nargs="?", help="Turning-CAM project JSON")
    parser.add_argument("--catalog", type=Path, help="Read-only geometry snapshot for comparison")
    parser.add_argument(
        "--machine", type=Path, help="Read-only work position defaults for comparison"
    )
    options = parser.parse_args(argv)
    job = None
    if options.project:
        try:
            document = Document.read(options.project)
            job = document.saved
            for profile in job.profiles:
                resolve(profile)
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            parser.error(f"Cannot open {options.project} · {exc}")
    if with_document:
        return document if options.project else None, options.catalog, options.machine
    return job, options.catalog, options.machine


def main(argv=None):
    document, snapshot, machine_path = startup(argv, with_document=True)
    app = QApplication([])
    w = Window(document.saved if document else None, document=document)
    if snapshot:
        w.attach_snapshot(snapshot)
    if machine_path:
        defaults.attach(w, machine_path)
    fullscreen = QAction("Toggle full screen", w)
    fullscreen.setShortcut("Ctrl+F11")
    fullscreen.triggered.connect(lambda: w.showMaximized() if w.isFullScreen() else w.showFullScreen())
    w.addAction(fullscreen)
    w.showMaximized()
    return app.exec()


if __name__ == "__main__":
    main()
