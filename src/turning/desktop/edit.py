"""Draft edits become one immutable project revision on Apply."""

from dataclasses import fields, replace

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..domain import (
    Block,
    Cutting,
    Division,
    Event,
    Family,
    FormType,
    GrooveFinish,
    Kind,
    Motion,
    Point,
    Quantity,
    Role,
    Strategy,
    Thread,
    Vertex,
    uid,
)
from ..geometry import rebind, rebind_edges, resolve
from ..kernel import GeometryError
from ..storage import dumps
from ..tooling import mount
from .check import Check, CheckLabel
from .coverage import Coverage, ZoneOrder
from .scene import edge_captions


def splice(items, i, v):
    return items[:i] + (v,) + items[i + 1 :]


class Form(QFormLayout):
    def __init__(self, u):
        super().__init__()
        self.u = u
        self.readers = {}
        self.controls = {}

    def add(self, key, label, value, mode="length"):
        if type(mode) in (tuple, list):
            w = QComboBox()
            for text, data in mode:
                w.addItem(text, data)
            w.setCurrentIndex(next((i for i, (_, x) in enumerate(mode) if x == value), 0))

            def read():
                return mode[w.currentIndex()][1]
        elif type(value) == bool:
            w = Check()
            w.setChecked(value)
            read = w.isChecked
        else:
            numeric = mode == "length"
            initial = (
                "" if value is None else f"{self.u.display(value):.9g}" if numeric else str(value)
            )
            w = QLineEdit(initial)

            def read():
                raw = w.text().strip()
                if raw == initial:
                    return value
                if not raw and (
                    value is None
                    or key
                    in ("shoulder_z", "part_stop", "pilot_bottom", "chuck_z", "first_cut_min", "first_cut_max")
                ):
                    return None
                return self.u.mm(float(raw)) if numeric else mode(raw)

        self.controls[key] = w
        self.readers[key] = read
        self.addRow(CheckLabel(label, w) if isinstance(w, Check) else label, w)

    def values(self):
        return {key: reader() for key, reader in self.readers.items()}


def remember_point(grid, row, column, point):
    """Keep exact model dimensions with the cells, even when other rows move."""
    if point is not None:
        for j, value in enumerate((point.r, point.z), column):
            item = grid.item(row, j)
            item.setData(Qt.ItemDataRole.UserRole, (item.text(), value))


def grid_point(grid, row, column, units):
    def coordinate(j):
        item = grid.item(row, j)
        raw = item.text().strip()
        source = item.data(Qt.ItemDataRole.UserRole)
        if source is not None and raw == source[0]:
            return source[1]
        axis = Quantity.X_DIAMETER if j == column else Quantity.AXIAL
        return axis.physical(float(raw), units)

    return Point(coordinate(column + 1), coordinate(column))


class EdgeChoice(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if index.column() == 3:
            turn = index.siblingAtColumn(6).data()
            if turn:
                option.text += "  G2" if turn == "CW" else "  G3"

    def createEditor(self, parent, option, index):
        box = QComboBox(parent)
        box.addItems(["contour", "boundary"] if index.column() == 3 else ["", "CW", "CCW"])
        return box

    def setEditorData(self, editor, index):
        editor.setCurrentText(index.data())

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText())


class VertexTable(QTableWidget):
    """A construction row belongs to the editor, never to the profile."""

    open_wire = False
    delete_break = Signal(int)

    @staticmethod
    def has_break(item):
        return item is not None and item.column() == 7 and bool(item.data(Qt.ItemDataRole.UserRole))

    def keyPressEvent(self, event):
        if (
            event.key() == Qt.Key.Key_Delete
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
            and self.has_break(self.currentItem())
        ):
            self.delete_break.emit(self.currentRow())
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        item = self.itemAt(event.pos())
        if not self.has_break(item):
            return super().contextMenuEvent(event)
        self.setCurrentItem(item)
        menu = QMenu(self)
        delete = menu.addAction("Delete")
        if menu.exec(event.globalPos()) == delete:
            self.delete_break.emit(item.row())
        menu.deleteLater()

    def vertex_count(self):
        return self.rowCount() - 1

    def append_input(self):
        with QSignalBlocker(self):
            self.append_vertex()

    def extend_wire(self, item):
        if item.row() == self.vertex_count():
            self.append_input()

    def open_for_entry(self):
        self.open_wire = True
        self.setCurrentCell(self.vertex_count(), 1)
        self.setFocus()


def table(headers, rows, make_row=None):
    tab = (VertexTable if make_row else QTableWidget)(0, len(headers))
    tab.setHorizontalHeaderLabels(headers)

    def append(row):
        i = tab.rowCount()
        tab.insertRow(i)
        for j, v in enumerate(row):
            item = QTableWidgetItem(str(v))
            if headers[j] == "Break":
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            tab.setItem(i, j, item)

    for row in rows:
        append(row)
    if make_row:
        tab.append_vertex = lambda: append(make_row(tab))
        tab.open_wire = not rows
        tab.append_input()
        tab.itemChanged.connect(tab.extend_wire)
    tab.resizeColumnsToContents()
    box = QVBoxLayout()
    box.addWidget(tab)
    buttons = QHBoxLayout()
    box.addLayout(buttons)

    def add():
        old = tab.currentRow()
        if make_row and (old < 0 or old >= tab.vertex_count() - 1):
            tab.open_for_entry()
            tab.history.editor.close_wire.setText("Close Wire")
            tab.history.editor.section.refresh()
            return
        if make_row:
            with QSignalBlocker(tab):
                tab.append_vertex()
            tab.setCurrentCell(tab.rowCount() - 1, 1)
            move(old + 1 - tab.currentRow(), inserting=True)
            return
        append([""] * len(headers))
        tab.setCurrentCell(tab.rowCount() - 1, 0)

    def move(delta, *, inserting=False):
        start = tab.currentRow()
        target = start + delta
        if not inserting and (start >= tab.vertex_count() or target >= tab.vertex_count()):
            return
        if not delta or start < 0 or not 0 <= target < tab.rowCount():
            return
        with QSignalBlocker(tab):
            items = [tab.takeItem(start, j) for j in range(tab.columnCount())]
            tab.removeRow(start)
            tab.insertRow(target)
            for j, item in enumerate(items):
                tab.setItem(target, j, item)
        tab.setCurrentCell(target, 1)
        tab.itemChanged.emit(tab.item(target, 0))

    def remove():
        if not make_row or tab.currentRow() < tab.vertex_count():
            tab.removeRow(tab.currentRow())

    actions = [("Add row", add), ("Remove row", remove)]
    if make_row:
        actions += [("Move up", lambda: move(-1)), ("Move down", lambda: move(1))]
    for title, fn in actions:
        b = QPushButton(title)
        buttons.addWidget(b)
        b.clicked.connect(
            lambda checked=False, action=fn: (
                tab.history.run(action) if hasattr(tab, "history") else action()
            )
        )

    def read():
        return [
            [tab.item(i, j).text().strip() for j in range(tab.columnCount())]
            for i in range(tab.rowCount())
        ]

    return box, read


def scope_forms(region, u, o):
    p = region.profile
    z = Form(u)
    z.add("all", "Whole profile", o.zones is None)
    for i, key in enumerate(region.zones):
        z.add(key, f"Zone {i + 1}", o.zones is None or key in o.zones)
    extent = Form(u)
    _, captions = edge_captions(p, u)
    extent.add("all", "Follow entire selected region", o.finish_edges is None)
    for v in p.vertices:
        if v.role == Role.CONTOUR:
            extent.add(
                "edge:" + v.id,
                captions[v.id][0],
                o.finish_edges is None or v.id in o.finish_edges,
            )
            control = extent.controls["edge:" + v.id]
            extent.labelForField(control).setToolTip(captions[v.id][1])

    return z, extent


class Reselect(QDialog):
    """Only the proposed region is selectable. Cancel abandons the entire edit."""

    def __init__(self, parent, old, region, units, op, reason, ordinal, matched=()):
        super().__init__(parent)
        self.setWindowTitle("Review machining scope")
        self.resize(900, 620)
        layout = QVBoxLayout(self)
        note = QLabel(
            f"Toolpath {ordinal} · {op.name}   /   {region.profile.name}\n{reason}\nCompare the original on the left. Select on the right. Cancel keeps the original project."
        )
        note.setTextFormat(Qt.TextFormat.PlainText)
        note.setWordWrap(True)
        layout.addWidget(note)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        proposed = replace(
            op,
            zones=matched,
            finish_edges=() if op.finish_edges is not None else None,
        )
        zones, edges = scope_forms(region, units, proposed)
        self.coverage = Coverage(region, zones, edges, previous=(old, op))
        self.coverage.finish = op.family == Family.PROFILE and op.finish is not None
        self.coverage.update()
        for title, form in [("Zones", zones), ("Finish extent", edges)]:
            content = QWidget()
            content.setLayout(form)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(content)
            tabs.addTab(scroll, title)
        tabs.setTabVisible(1, self.coverage.finish)
        if matched != () and self.coverage.finish:
            tabs.setCurrentIndex(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selection(self):
        zones, edges = (form.values() for form in self.coverage.forms)
        chosen = None if zones.pop("all") else tuple(k for k, v in zones.items() if v)
        finish = (
            None
            if edges.pop("all") or not self.coverage.finish
            else tuple(k[5:] for k, v in edges.items() if v)
        )
        if chosen == () or finish == () or self.coverage.conflicts:
            raise ValueError("Select zones and keep requested finish edges inside them.")
        return chosen, finish

    def accept(self):
        try:
            self.selection()
        except ValueError as exc:
            QMessageBox.warning(self, "Review selection", str(exc))
            return
        super().accept()


class CancelledEdit(ValueError):
    pass


def change_profile(parent, job, p, q):
    old, new = resolve(p), resolve(q)
    _, captions = edge_captions(p, job.units)

    def edge_name(key):
        return captions[key][0] if key in captions else key

    updated = []
    for ordinal, op in enumerate(job.operations, 1):
        if op.profile == p.id:
            # Empty requires explicit reselection. None means the whole profile.
            zones = ()
            try:
                zones = rebind(old, new, op.zones)
                edges = rebind_edges(old, new, op.finish_edges, zones, edge_name=edge_name)
            except GeometryError as exc:
                dialog = Reselect(parent, old, new, job.units, op, str(exc), ordinal, zones)
                if not dialog.exec():
                    raise CancelledEdit("Profile change cancelled")
                zones, edges = dialog.selection()
            op = replace(op, zones=zones, finish_edges=edges)
        updated.append(op)
    return replace(
        job,
        profiles=tuple(q if x.id == p.id else x for x in job.profiles),
        operations=tuple(updated),
    )


class Editor(QDialog):
    def __init__(self, parent, job, group, index):
        super().__init__(parent)
        self.result_job = None
        label = "toolpath" if group == "operations" else group
        self.setWindowTitle(f"Edit {label}  ·  {job.units.value}")
        self.resize(680, 620)
        layout = QVBoxLayout(self)
        self.pages = tabs = QTabWidget()
        layout.addWidget(tabs)

        def page(title, form):
            w = QWidget()
            w.setLayout(form)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(w)
            tabs.addTab(sc, title)

        u = job.units
        f = Form(u)
        self.form = f
        if group == "stock":
            from .stations import Positions

            inspection = getattr(parent, "inspection", None)
            failure = (
                inspection.failure
                if inspection and getattr(inspection, "job", None) == job
                else None
            )
            keys = getattr(failure, "change_keys", None)
            self.positions = Positions(job, getattr(parent, "result", None), keys)
            v = job.stock
            f.add("name", "Job", job.name, str)
            f.addRow("Input and output", QLabel(f"{u.value}   ·   Change on the project toolbar"))
            for key, title in [
                ("diameter", "Blank Ø"),
                ("rear", "Rear Z"),
                ("front", "Front Z"),
                ("pilot_diameter", "Pilot Ø"),
                ("pilot_bottom", "Blind pilot bottom Z · blank through"),
            ]:
                f.add(key, title, getattr(v, key))

            f.add("chuck_z", "Chuck face Z · optional", job.chuck_z)
            f.controls["chuck_z"].setToolTip(
                "Work Z. Leave blank to disable. Warn within 0.125 in (3.175 mm). "
                "No jaw model or automatic change to travel."
            )
            options = Form(u)
            for key, title in [
                ("radial", "Radial positioning"),
                ("axial", "Axial positioning"),
                ("approach", "Feed approach"),
                ("cushion", "Minimum cushion beyond contact"),
            ]:
                options.add(key, title, getattr(job.clearance, key))

            def build():
                d = f.values()
                return replace(
                    job,
                    clearance=replace(job.clearance, **options.values()),
                    **self.positions.values(),
                    name=d.pop("name"),
                    chuck_z=d.pop("chuck_z"),
                    stock=replace(v, **d),
                )

            page("Stock", f)
            page("Advanced clearance", options)
            page("Tool changes and park", self.positions)
            if self.positions.stale:
                tabs.setCurrentIndex(tabs.count() - 1)
        elif group == "tools":
            from ..catalog import tool_fields
            from .insert import MountView, Suggestion

            tool = job.tools[index]
            for field in fields(tool):
                key = field.name
                if key == "cutting_arcs":
                    from .button import ButtonArcs

                    arcs = ButtonArcs(tool.cutting_arcs)
                    f.controls[key] = arcs
                    f.readers[key] = arcs.value
                    f.addRow("Cutting arcs", arcs)
                    continue
                mode = {
                    "number": int,
                    "name": str,
                    "kind": [(x.value, x) for x in Kind if x != Kind.TAP or tool.kind == Kind.TAP],
                    "q": int,
                    "mount": float,
                    "tip_angle": float,
                    "included": float,
                }.get(key, "length")
                f.add(
                    key,
                    {
                        "number": "T number",
                        "q": "Q orientation",
                        "shoulder_to_tip": "Z shoulder to tip · OD thread",
                        "primary": "Primary usable length",
                        "secondary": "Secondary usable length",
                        "ic": "Inscribed circle Ø",
                        "tap_pitch": "Tap pitch / revolution",
                        "tap_pilot": "Required pilot Ø",
                        "tap_lead": "Tip to first full thread",
                        "tap_left": "Left hand",
                        "mount": "Mount angle (°)",
                        "included": "Included angle (°)",
                        "projection": "Bar radial setback",
                        "first_cut_min": "First cut · min center Ø",
                        "first_cut_max": "First cut · max center Ø",
                    }.get(key, key.replace("_", " ").capitalize()),
                    getattr(tool, key),
                    mode,
                )

            f.controls["shoulder_to_tip"].setToolTip(
                "Q6 OD thread tool only. Positive distance from left shoulder to X tip. "
                "Zero keeps the original Q reference. Use the displayed project units."
            )
            for key in ("first_cut_min", "first_cut_max"):
                f.controls[key].setPlaceholderText("Optional")
                f.controls[key].setToolTip(
                    "Use blade center diameter, independent of Q. Convert edge-based limits first. "
                    "Leave both blank for no range check. Verify shank curvature separately."
                )
            self.suggestion = picker = Suggestion(f)
            f.insertRow(0, "Designation", picker)
            self.mount_view = MountView(tool, f)
            picker.use.clicked.connect(self.mount_view.refresh)

            def visible():
                kind = f.readers["kind"]()
                keys = tool_fields(kind)
                f.labelForField(f.controls["width"]).setText(
                    (
                        "Tap major Ø"
                        if kind == Kind.TAP
                        else "Diameter"
                        if kind == Kind.DRILL
                        else "Width"
                    )
                    + f" ({u.value})"
                )
                f.setRowVisible(picker, "ic" in keys)
                for field in fields(tool):
                    f.setRowVisible(f.controls[field.name], field.name in keys)

            f.controls["kind"].currentIndexChanged.connect(visible)
            visible()

            def build():
                t = replace(tool, **f.values())
                if t.kind != Kind.TURN:
                    t = replace(t, shoulder_to_tip=0)
                if t.kind != Kind.FACE_BLADE:
                    t = replace(t, first_cut_min=None, first_cut_max=None)
                if t.kind not in (Kind.BUTTON, Kind.ID_BUTTON):
                    t = replace(t, cutting_arcs=15)
                if t.kind not in (Kind.DRILL, Kind.TAP):
                    mount(t)

                def renumber(c, op):
                    if not c or c.tool != tool.number:
                        return c
                    if op.family == Family.TAP and t.kind == Kind.TAP:
                        return replace(c, tool=t.number, feed=t.tap_pitch)
                    return replace(c, tool=t.number)

                ops = tuple(
                    replace(o, rough=renumber(o.rough, o), finish=renumber(o.finish, o))
                    for o in job.operations
                )
                from ..transfers import renumber_changes

                return replace(
                    job,
                    tools=splice(job.tools, index, t),
                    operations=ops,
                    changes=renumber_changes(job, {tool.number: t.number}),
                )

            self.resize(950, 655)
            pair = QHBoxLayout()
            pair.addLayout(f, 3)
            pair.addWidget(self.mount_view, 2)
            page("Program tool", pair)
        elif group == "profiles":
            from ..domain import CornerBreak
            from .corners import authored, expand

            original = job.profiles[index]
            p, initial_breaks = authored(original)

            def xy(pt):
                return (
                    [f"{u.display(2 * pt.r):.15g}", f"{u.display(pt.z):.15g}"] if pt else ["", ""]
                )

            rows = [
                [
                    v.id,
                    *xy(v.point),
                    v.role.value,
                    *xy(v.center),
                    "CW" if v.clockwise else "CCW" if v.center else "",
                    "",
                ]
                for v in p.vertices
            ]
            used = {v.id for profile in job.profiles for v in profile.vertices}
            used.update(d.id for profile in job.profiles for d in profile.divisions)
            used.update(x.id for x in (*job.profiles, *job.operations))

            def vertex_row(tab):
                current = used | {tab.item(i, 0).text() for i in range(tab.rowCount())}
                number = next(n for n in range(1, len(current) + 2) if f"V{n}" not in current)
                return [f"V{number}", "", "", "contour", "", "", "", ""]

            vertices, _ = table(
                ["ID", "X Ø", "Z", "Incoming", "Center X Ø", "Center Z", "Turn", "Break"],
                rows,
                vertex_row,
            )

            from ..geometry import (
                bounded_arcs,
                corner_vertices,
                incoming,
                inside_endpoint_box,
                tangent_solutions,
            )
            from .arcs import Quarter, RadiusSelector, Selector

            grid = vertices.itemAt(0).widget()
            self.grid = grid
            for col, width in enumerate((53, 80, 80, 91, 92, 92, 63, 76)):
                grid.setColumnWidth(col, width)
            for col in (3, 6):
                grid.setItemDelegateForColumn(col, EdgeChoice(grid))
            grid.setCurrentCell(0, 1)
            for row, v in enumerate(p.vertices):
                remember_point(grid, row, 1, v.point)
                remember_point(grid, row, 4, v.center)

            for column in (4, 5, 6):
                grid.hideColumn(column)
            grid.horizontalHeader().setStretchLastSection(False)

            def get_break(i):
                cell = grid.item(i, 7)
                return cell.data(Qt.ItemDataRole.UserRole) if cell else None

            def set_break(i, entry):
                if i < 0:
                    return
                cell = grid.item(i, 7)
                cell.setData(Qt.ItemDataRole.UserRole, entry)
                cell.setText(
                    ("R " if entry[1].rounded else "C ") + f"{u.display(entry[1].size):.8g}"
                    if entry
                    else ""
                )
                cell.setToolTip(
                    ("Radius" if entry[1].rounded else "Chamfer distance along each edge")
                    + (" · divisions at end" if entry[1].attach_end else " · divisions at start")
                    + " · Press Del or right-click to delete."
                    if entry
                    else "Select a vertex and choose Radius blend or Chamfer."
                )

            for i, entry in initial_breaks.items():
                set_break(i, entry)

            self.set_break = set_break
            self.get_break = get_break

            def entries():
                return {i: b for i in range(grid.vertex_count()) if (b := get_break(i))}

            def compiled():
                return expand(draft_profile(), entries())

            def preview_profile():
                if not grid.open_wire:
                    return compiled()
                return expand(
                    draft_profile(),
                    {i: b for i, b in entries().items() if 0 < i < grid.vertex_count() - 1},
                )

            def command(fn):
                return lambda checked=False: self.history.run(fn)

            details = QWidget()
            fields_layout = QHBoxLayout(details)
            fields_layout.setContentsMargins(0, 0, 0, 0)
            centers = [QLineEdit(), QLineEdit()]

            def update_cell(j, text):
                i = grid.currentRow()
                if i >= 0 and grid.item(i, j):
                    grid.item(i, j).setText(text)

            for j, title in enumerate(("Center X Ø", "Z")):
                fields_layout.addWidget(QLabel(title))
                fields_layout.addWidget(centers[j])
                centers[j].textEdited.connect(lambda text, col=j + 4: update_cell(col, text))
            direction = QComboBox()
            direction.addItems(["G2", "G3"])

            def change_side(index):
                i = grid.currentRow()
                try:
                    a, b = arc_points(i)
                    center = grid_point(grid, i, 4, u).zx
                    set_arc(i, bounded_arcs(a, b, abs(a - center))[index])
                except (ValueError, RuntimeError, OverflowError) as exc:
                    show_arc()
                    QMessageBox.warning(
                        self, "Arc", f"{exc} Choose Arc by radius to set a new radius."
                    )

            direction.activated.connect(lambda index: self.history.run(change_side, index))
            self.arc_direction = direction
            fields_layout.addWidget(direction)

            def straighten():
                for col in (6, 4, 5):
                    update_cell(col, "")

            straight = QPushButton("To line")
            straight.clicked.connect(command(straighten))
            fields_layout.addWidget(straight)
            vertices.insertWidget(0, details)

            def show_arc(*_):
                i = grid.currentRow()
                turn = grid.item(i, 6) if i >= 0 else None
                details.setVisible(bool(turn and turn.text()))
                grid.viewport().update()
                if turn and turn.text():
                    for j, field in enumerate(centers, 4):
                        cell = grid.item(i, j)
                        if cell and field.text() != cell.text():
                            field.setText(cell.text())
                    direction.setCurrentIndex(int(turn.text() == "CCW"))

            grid.currentCellChanged.connect(show_arc)
            grid.itemChanged.connect(show_arc)
            grid.model().rowsRemoved.connect(show_arc)
            show_arc()

            def quarter():
                i = grid.currentRow()
                if i < 0 or grid.rowCount() < 2:
                    return
                try:
                    start = grid_point(grid, (i - 1) % grid.vertex_count(), 1, u).zx
                except ValueError:
                    QMessageBox.warning(
                        self, "Quarter arc", "Fill in the previous row’s X and Z first."
                    )
                    return
                try:
                    end = grid_point(grid, i, 1, u).zx
                except ValueError:
                    end = None
                dlg = Quarter(self, start, u, end)
                if dlg.exec() and dlg.choice:
                    pt = Point(dlg.choice.b.real, dlg.choice.b.imag)
                    for col, val in enumerate(xy(pt), 1):
                        update_cell(col, val)
                    remember_point(grid, i, 1, pt)
                    set_arc(i, dlg.choice)

            def choose_arc(i, curves, *, titles=(), neighbors=()):
                dlg = Selector(self, curves, u, titles=titles, neighbors=neighbors)
                if not dlg.exec():
                    return
                set_arc(i, dlg.choice)

            def set_arc(i, c):
                center = Point(c.center.real, c.center.imag)
                for j, val in enumerate([*xy(center), "CW" if c.sweep < 0 else "CCW"], 4):
                    grid.item(i, j).setText(val)
                remember_point(grid, i, 4, center)

            def tangent():
                i = grid.currentRow()
                if not 0 <= i < grid.vertex_count():
                    return
                try:
                    profile = draft_profile()
                    if len(profile.vertices) < 3:
                        raise ValueError("Enter three or more vertices first.")
                    choices = tuple(
                        pair
                        for pair in tangent_solutions(profile, i, open_wire=grid.open_wire)
                        if inside_endpoint_box(pair[1])
                    )
                    if not choices:
                        raise ValueError(
                            "Neither tangent stays within the endpoint limits. Choose Arc by radius or add a vertex at the extreme."
                        )
                    span = 0.45 * abs(choices[0][1].b - choices[0][1].a)
                    neighbors = []
                    if not grid.open_wire or i > 1:
                        prev = incoming(profile, (i - 1) % len(profile.vertices))
                        neighbors.append(prev.portion(max(0, 1 - span / prev.length), 1))
                    if not grid.open_wire or i + 1 < len(profile.vertices):
                        following = incoming(profile, (i + 1) % len(profile.vertices))
                        neighbors.append(following.portion(0, min(1, span / following.length)))
                    titles, arcs = zip(*choices, strict=True)
                    choose_arc(i, arcs, titles=titles, neighbors=neighbors)
                except (ValueError, RuntimeError) as exc:
                    QMessageBox.warning(self, "Tangent arc", str(exc))

            def arc_points(i):
                if i < 0 or grid.rowCount() < 2:
                    raise ValueError("Enter two endpoints first.")
                return tuple(
                    grid_point(grid, row, 1, u).zx for row in ((i - 1) % grid.vertex_count(), i)
                )

            def edit_arc():
                i = grid.currentRow()
                if i < 0:
                    return
                try:
                    a, b = arc_points(i)
                    current = None
                    if grid.item(i, 6).text():
                        try:
                            current = abs(a - grid_point(grid, i, 4, u).zx)
                        except ValueError:
                            pass
                    dlg = RadiusSelector(self, a, b, u, current)
                    if dlg.exec() and dlg.choice:
                        set_arc(i, dlg.choice)
                except (ValueError, RuntimeError, OverflowError) as exc:
                    QMessageBox.warning(self, "Arc", str(exc))

            def trim(rounded):
                i = grid.currentRow()
                if i < 0:
                    return
                old = get_break(i)
                if not rounded:
                    from .chamfer import Chamfer

                    try:
                        draft = draft_profile()
                        breaks = entries()
                        if grid.open_wire:
                            breaks = {
                                j: b for j, b in breaks.items() if 0 < j < grid.vertex_count() - 1
                            }
                        taken = (
                            used
                            | {v.id for v in draft.vertices}
                            | {b[0] for b in breaks.values()}
                            | {d.id for d in draft.divisions}
                        )
                        stem = draft.vertices[i].id + ".break"
                        key = (
                            old[0]
                            if old
                            else next(
                                k
                                for n in range(1, len(taken) + 2)
                                if (k := stem + (str(n) if n > 1 else "")) not in taken
                            )
                        )
                        dialog = Chamfer(self, draft, i, breaks, key, u, grid.open_wire)
                        if dialog.exec() and dialog.result_entry:
                            set_break(i, dialog.result_entry)
                            grid.selectRow(i)
                            self.section.refresh()
                    except (ValueError, RuntimeError, OverflowError) as exc:
                        self.section.message.setText(f"Cannot construct chamfer. {exc}")
                    return
                size, ok = QInputDialog.getDouble(
                    self,
                    "Radius",
                    f"Physical radius ({u.value})",
                    u.display(old[1].size if old else 0.25),
                    0,
                    1e6,
                    8,
                )
                if not ok:
                    return
                try:
                    if grid.vertex_count() < 3:
                        raise ValueError("Enter this vertex and both adjacent points first.")
                    prev, tip, nxt = (
                        draft_vertex(row % grid.vertex_count()) for row in (i - 1, i, i + 1)
                    )
                    names = used | {
                        grid.item(row, 0).text().strip() for row in range(grid.rowCount())
                    }
                    names.update(b[0] for r in range(grid.rowCount()) if (b := get_break(r)))
                    pair = corner_vertices(prev, tip, nxt, u.mm(size), rounded=rounded, used=names)
                    links = [
                        (row, j)
                        for row, values in enumerate(getdiv())
                        for j in (1, 2)
                        if values[j] == tip.id
                    ]
                    if links:
                        options = [
                            f"{label}   ·   XØ {xy(v.point)[0]}   Z {xy(v.point)[1]}"
                            for v, label in zip(
                                pair, ("Start of break", "End of break"), strict=True
                            )
                        ]
                        selection, accepted = QInputDialog.getItem(
                            self,
                            "Division endpoint",
                            f"Move divisions attached to {tip.id} to",
                            options,
                            int(bool(old and old[1].attach_end)),
                            False,
                        )
                        if not accepted:
                            return
                        attach = bool(options.index(selection))
                    else:
                        attach = False
                    spec = CornerBreak(tip.point, u.mm(size), rounded, attach)
                    set_break(i, (old[0] if old else pair[1].id, spec))
                    grid.selectRow(i)
                    self.section.refresh()
                except (ValueError, RuntimeError) as exc:
                    QMessageBox.warning(self, "Corner", str(exc))

            bar = QHBoxLayout()
            for title, fn in [
                ("90° quadrant…", quarter),
                ("Arc by radius…", edit_arc),
                ("Tangent arc…", tangent),
            ]:
                button = QPushButton(title)
                button.clicked.connect(command(fn))
                bar.addWidget(button)
            vertices.insertLayout(0, bar)
            name = QLineEdit(p.name)
            prompt = QLabel(
                "Enter each vertex once. Row 1 defines the closing edge. Dashed edges are boundaries. Pick a point to edit its break."
            )
            prompt.setWordWrap(True)
            self.close_wire = QPushButton()
            self.close_wire.setAutoDefault(False)
            wire_bar = QHBoxLayout()
            wire_bar.addWidget(self.close_wire, 1)
            vertices.addLayout(wire_bar)
            vertices.insertWidget(0, prompt)
            vertices.insertWidget(0, name)
            divs, getdiv = table(
                ["ID", "From vertex", "To vertex"], [(d.id, d.start, d.end) for d in p.divisions]
            )
            page("Closed profile", vertices)
            self.divisions = divs.itemAt(0).widget()
            for col in range(3):
                self.divisions.setColumnWidth(col, 150)
            divs.insertWidget(
                0, QLabel("Connect two vertex IDs. A blank division ID is assigned on save.")
            )
            page("Divisions", divs)

            def draft_vertex(row):
                key, x, z, role, cx, cz, turn = (grid.item(row, j).text().strip() for j in range(7))
                if not x or not z:
                    raise ValueError(f"Row {row + 1} needs X and Z.")
                if (
                    turn not in ("CW", "CCW", "")
                    or bool(turn) != bool(cx or cz)
                    or bool(cx) != bool(cz)
                ):
                    raise ValueError(
                        f"Row {row + 1} needs both center values and CW or CCW for an arc."
                    )
                return Vertex(
                    grid_point(grid, row, 1, u),
                    Role(role),
                    grid_point(grid, row, 4, u) if turn else None,
                    turn == "CW",
                    key or uid(),
                )

            def draft_profile():
                return replace(
                    p,
                    name=name.text(),
                    vertices=tuple(draft_vertex(row) for row in range(grid.vertex_count())),
                    divisions=tuple(Division(a, b, d or uid()) for d, a, b in getdiv() if d or a or b),
                )

            from PySide6.QtWidgets import QSplitter

            from .profile import ProfilePreview

            self.resize(1120, 660)
            layout.removeWidget(tabs)
            split = QSplitter()
            split.addWidget(tabs)
            self.section = ProfilePreview(self, job, preview_profile, draft_vertex)
            from .profile_history import ProfileHistory

            self.history = ProfileHistory(self, name, wire_bar, show_arc)

            def toggle_wire():
                if grid.open_wire:
                    self.section.refresh()
                    if self.section.error:
                        self.section.show_issue()
                        return
                    if grid.vertex_count() < 3:
                        self.section.message.setText(
                            "Enter at least three distinct vertices before closing the wire."
                        )
                        grid.open_for_entry()
                        return
                    grid.open_wire = False
                    if grid.currentRow() < 0 or grid.currentRow() == grid.vertex_count():
                        grid.setCurrentCell(grid.vertex_count() - 1, 1)
                else:
                    grid.open_for_entry()
                self.close_wire.setText("Close Wire" if grid.open_wire else "Open Wire")
                self.section.refresh()

            self.close_wire.setText("Close Wire" if grid.open_wire else "Open Wire")
            self.close_wire.clicked.connect(command(toggle_wire))

            def clear_break(row):
                set_break(row, None)
                self.section.refresh()

            grid.delete_break.connect(lambda row: self.history.run(clear_break, row))
            self.section.clear_break.clicked.connect(
                lambda: grid.delete_break.emit(grid.currentRow())
            )
            grid.cellDoubleClicked.connect(
                lambda i, j: (
                    self.history.run(trim, get_break(i)[1].rounded)
                    if j == 7 and get_break(i)
                    else None
                )
            )
            self.section.radius.clicked.connect(command(lambda: trim(True)))
            self.section.chamfer.clicked.connect(command(lambda: trim(False)))
            split.setChildrenCollapsible(False)
            split.addWidget(self.section)
            split.setSizes([430, 660])
            layout.addWidget(split)

            def build():
                q = compiled()
                if not p.vertices:
                    if len(q.vertices) < 3:
                        raise ValueError("Enter at least three distinct vertices")
                    resolve(q)
                    return replace(job, profiles=splice(job.profiles, index, q))
                return change_profile(self, job, original, q)
        else:
            o = job.operations[index]
            p = next(p for p in job.profiles if p.id == o.profile)
            f.add("name", "Toolpath", o.name, str)
            f.add(
                "family",
                "Toolpath type",
                o.family,
                [(x.value, x) for x in Family if x != Family.TAP or o.family == Family.TAP],
            )
            f.add("internal", "Internal", o.internal)
            f.add("tap_reserve", "Reserve per reversal", o.tap_reserve)
            self.tap_note = QLabel()
            self.tap_note.setWordWrap(True)
            f.addRow(self.tap_note)
            f.add("cycle83", "G83 draft · peck from R plane", o.cycle83)
            f.add("peck", "Peck · 0 continuous", o.peck)
            f.add(
                "grooving", "Groove pattern", o.grooving, [(x.value, x) for x in type(o.grooving)]
            )
            f.add(
                "groove_finish",
                "Finish path",
                o.groove_finish,
                [(x.value.capitalize(), x) for x in GrooveFinish],
            )
            self.finish_note = QLabel()
            self.finish_note.setWordWrap(True)
            spacing = [
                ("Automatic", None),
                ("Maximum step", "step"),
                ("Blade width %", "step_percent"),
                ("Minimum overlap", "overlap"),
                ("Plunge count", "plunges"),
            ]
            f.add(
                "spacing",
                "Spacing",
                next((k for _, k in spacing if k and getattr(o, k)), None),
                spacing,
            )
            f.add("step", "Maximum step", o.step)
            f.add("step_percent", "Blade width %", o.step_percent or 50.0, float)
            f.add("overlap", "Minimum overlap", o.overlap)
            f.add("plunges", "Plunge count", o.plunges or 2, int)
            f.add("part_stop", "Stop Ø · blank follows kerf", o.part_stop)
            self.kerf = QLabel()
            self.kerf.setWordWrap(True)
            f.addRow(self.kerf)
            f.add("chip_break", "Chip withdrawal · 0 full return", o.chip_break)
            f.add("face", "Include face", o.face)
            self.face_hint = QLabel(
                "A bore entrance chamfer or radius is part of the ID profile. Enable Include face only for a radial facing cut from stock OD."
            )
            self.face_hint.setWordWrap(True)
            f.addRow(self.face_hint)
            f.add("early_face", "Finish face before profile roughing", o.early_face)
            f.add("strategy", "Roughing direction", o.strategy, [(x.value, x) for x in Strategy])
            self.radial_note = QLabel(
                "X cuts radially. In a recess the opening plunge can engage the full insert width. DOC sets the following Z steps. Equal count includes both end stations."
            )
            self.radial_note.setWordWrap(True)
            f.add("leave_dia", "Finish allowance", o.leave_dia)
            f.controls["leave_dia"].setToolTip(
                "Diameter value. Half this amount remains normal to each surface."
            )
            self.by_depth = QRadioButton("DOC")
            self.by_count = QRadioButton("# of roughing passes")
            self.by_depth.setChecked(o.count is None)
            self.by_count.setChecked(o.count is not None)
            f.controls["counted"] = self.by_count
            f.readers["counted"] = self.by_count.isChecked
            # Operation.doc stores physical spacing in mm. Convert only at
            # the editor boundary so saved jobs and pass counts stay intact.
            def doc_factor():
                return 1 if f.readers["strategy"]() == Strategy.X else 2

            f.add("doc", self.by_depth, (o.doc * doc_factor()) if o.doc else 1.27)
            doc_field = f.controls["doc"]
            original_text = doc_field.text()
            original_factor = doc_factor()

            def read_doc():
                if o.doc and doc_field.text().strip() == original_text and doc_factor() == original_factor:
                    return o.doc
                return u.mm(float(doc_field.text())) / doc_factor()

            f.readers["doc"] = read_doc
            last_factor = original_factor

            def convert_doc():
                nonlocal last_factor
                factor = doc_factor()
                if factor != last_factor:
                    try:
                        value = float(doc_field.text()) * factor / last_factor
                    except ValueError:
                        pass
                    else:
                        doc_field.setText(f"{value:.15g}")
                    last_factor = factor

            f.controls["strategy"].currentIndexChanged.connect(convert_doc)
            f.add("count", self.by_count, o.count or 1, int)
            f.add("front_to_back", "Roughing order", o.front_to_back,
                  [("Front to back", True), ("By depth across profile", False)])
            self.peck_enabled = Check("Peck length")
            self.peck_enabled.setChecked(bool(o.rough_peck))
            f.add("rough_peck", self.peck_enabled, o.rough_peck or 6.35)
            for widget in (self.peck_enabled, f.controls["rough_peck"]):
                widget.setToolTip(
                    "Pause in place for 2½ revolutions at programmed RPM between rough feed intervals. Includes rough cleanup and arcs. No retract."
                )
            f.add("cleanup", "Rough cleanup", o.cleanup)
            f.add("trim_cleanup", "Shorten empty cleanup exit", o.trim_cleanup)
            f.controls["trim_cleanup"].setToolTip(
                "If the last straight Z feed removes no stock, keep a short feed past the cut "
                "and check an earlier diagonal retract. Keep the original exit if clearance is uncertain."
            )
            f.add("finish_passes", "Finish passes", o.finish_passes, int)
            f.add("spring", "Spring passes", o.spring, int)
            page("Toolpath", f)
            stages = []
            for label, c in [("Rough", o.rough), ("Finish", o.finish)]:
                h = Form(u)
                h.add("active", "Enabled", bool(c))
                c = (
                    c
                    or o.rough
                    or o.finish
                    or Cutting(job.tools[0].number if job.tools else 0, 0.1, 500)
                )
                h.add(
                    "tool",
                    "Tool",
                    c.tool,
                    [(f"T{t.number}   {t.name}", t.number) for t in job.tools],
                )
                h.add("feed", "Feed / rev", c.feed)
                h.add("rpm", "RPM", c.rpm, int)
                page(label, h)
                stages.append(h)
            self.stages = stages
            owners = {}

            def move_setting(key, owner):
                source = owners.get(key, f)
                if source is owner:
                    return
                control = f.controls[key]
                row = source.takeRow(control)
                owner.addRow(row.labelItem.widget(), control)
                owners[key] = owner

            for setting in (
                "strategy",
                "doc",
                "count",
                "leave_dia",
                "rough_peck",
                "front_to_back",
                "cleanup",
                "trim_cleanup",
            ):
                move_setting(setting, stages[0])
            for setting in ("finish_passes", "spring", "groove_finish"):
                move_setting(setting, stages[1])
            self.peck_note = QLabel()
            self.peck_note.setWordWrap(True)
            stages[0].addRow(self.peck_note)

            def describe_pause():
                try:
                    rpm = stages[0].readers["rpm"]()
                    self.peck_note.setText(
                        f"Pause {150 / rpm:.6g} s in place every peck length · 2½ turns at {rpm} RPM. "
                        "Includes rough cleanup. Length follows physical travel through lines and arcs."
                        if rpm > 0
                        else "Enter positive roughing RPM."
                    )
                except (ValueError, ArithmeticError):
                    self.peck_note.setText("Enter positive roughing RPM.")

            stages[0].controls["rpm"].textChanged.connect(describe_pause)
            describe_pause()
            stages[0].addRow(self.radial_note)
            stages[1].addRow(self.finish_note)
            region = resolve(p)
            z, extent = scope_forms(region, u, o)
            page("Zones", z)
            self.coverage = Coverage(region, z, extent)
            self.zone_order = ZoneOrder(region, z, o)
            z.addRow(self.zone_order)

            def highlight_zone(*_):
                order = self.zone_order
                row = order.list.currentRow()
                view = self.coverage.maps[0]
                view.current_zone = (order.active[row] if order.enabled.isChecked()
                                     and 0 <= row < len(order.active) else None)
                view.viewport().update()

            self.zone_order.list.currentRowChanged.connect(highlight_zone)
            self.zone_order.enabled.toggled.connect(highlight_zone)
            highlight_zone()
            page("Finish extent", extent)
            spec = o.thread or Thread(FormType.METRIC, 20, 19, 1.5, 0.9, 0, -20, 6, 3)
            from ..thread_form import included
            from ..threading import shoulder_path, summary
            from .thread_size import ThreadSize

            th = self.thread_form = Form(u)
            self.thread_note = QLabel()
            self.thread_note.setWordWrap(True)
            th.addRow(self.thread_note)
            for field in fields(spec):
                key = field.name
                mode = {
                    "starts": int,
                    "passes": int,
                    "angle": float,
                    "taper": float,
                    "form": [(x.value, x) for x in FormType],
                }.get(key, "length")
                th.add(
                    key,
                    {
                        "diameter": "Crest Ø at usable start",
                        "pitch_diameter": "Pitch Ø at usable start",
                        "z_start": "Usable Z start",
                        "z_end": "Usable Z end",
                        "entry": "Entry distance ahead",
                        "angle": "Included angle (°)",
                        "equal_depth": "Equal depth instead of square-root passes",
                        "left": "Left-hand thread",
                        "taper": "Diameter change per length toward −Z",
                        "depth": "Radial depth",
                        "runout": "Pullout length",
                        "shoulder_z": "Shoulder Z · optional check",
                        "shoulder_clearance": "Shoulder clearance",
                    }.get(key, key.replace("_", " ").capitalize()),
                    getattr(spec, key),
                    mode,
                )
                if key == "pitch":
                    self.tpi = QPushButton("Enter TPI…")
                    self.thread_size = QPushButton("Calculate dimensions…")
                    calculate = QHBoxLayout()
                    calculate.addWidget(self.tpi)
                    calculate.addWidget(self.thread_size)
                    th.addRow(calculate)

            def set_tpi():
                try:
                    guess = 25.4 / th.readers["pitch"]()
                except (ValueError, ArithmeticError):
                    guess = 16
                value, ok = QInputDialog.getDouble(
                    self, "Thread spacing", "Threads per inch", guess, 0.000001, 1e6, 6
                )
                if ok:
                    th.controls["pitch"].setText(f"{u.display(25.4 / value):.15g}")

            self.tpi.clicked.connect(set_tpi)

            def calculate_size():
                try:
                    values = {}
                    for key, reader in th.readers.items():
                        if (
                            key in ("diameter", "pitch_diameter", "depth")
                            and not th.controls[key].text().strip()
                        ):
                            values[key] = 0
                        else:
                            values[key] = reader()
                    number = stages[single_stage()].readers["tool"]() if job.tools else None
                    tool = next((t for t in job.tools if t.number == number), None)
                    dialog = ThreadSize(self, Thread(**values), f.readers["internal"](), u, tool)
                except (ArithmeticError, ValueError) as exc:
                    self.thread_note.setText(f"Review thread inputs. {exc}")
                    return
                if dialog.exec() != QDialog.DialogCode.Accepted or dialog.candidate is None:
                    return
                for key in ("diameter", "pitch_diameter", "depth"):
                    th.controls[key].setText(f"{u.display(getattr(dialog.candidate, key)):.15g}")

            self.thread_size.clicked.connect(calculate_size)

            def defaults():
                form = th.readers["form"]()
                if form != FormType.CUSTOM:
                    th.controls["angle"].setText(str(included(form)))
                    taper = (
                        (-1 if f.readers["internal"]() else 1) / 16 if form == FormType.NPT else 0
                    )
                    th.controls["taper"].setText(str(taper))

            th.controls["shoulder_z"].setPlaceholderText("Auto from OD relief")
            th.controls["shoulder_z"].setToolTip("Optional cross-check against the first square relief shoulder")
            th.controls["shoulder_clearance"].setToolTip("Distance toward Z+ from the part shoulder to the tool shoulder")
            def update_summary():
                try:
                    number = stages[single_stage()].readers["tool"]() if job.tools else None
                    tool = next((t for t in job.tools if t.number == number), None)
                    use_shoulder = bool(tool and tool.shoulder_to_tip)
                    th.controls["runout"].setEnabled(not use_shoulder)
                    th.setRowVisible(th.controls["runout"], not use_shoulder)
                    th.setRowVisible(th.controls["shoulder_z"], use_shoulder or bool(th.controls["shoulder_z"].text()))
                    th.setRowVisible(th.controls["shoulder_clearance"], use_shoulder)
                    th.controls["shoulder_clearance"].setEnabled(use_shoulder)
                    thread, notes = Thread(**th.values()), ()
                    internal = f.readers["internal"]()
                    if tool:
                        thread, notes = shoulder_path(job, replace(o, thread=thread, internal=internal), tool)
                    if use_shoulder:
                        notes += (f"Calculated pullout {u.display(thread.runout):.8g} {u.value}",)
                    elif not internal:
                        notes = ("For left shoulder touch-off, set Z shoulder to tip on the Q6 tool.",)
                    lines = summary(thread, internal, f.readers["spring"](), u)
                    self.thread_note.setText("\n".join((*notes, *lines)))
                except (ValueError, ArithmeticError) as exc:
                    self.thread_note.setText(str(exc))

            th.controls["form"].currentIndexChanged.connect(defaults)
            for w in (*th.controls.values(), f.controls["internal"], f.controls["spring"]):
                if isinstance(w, QCheckBox):
                    w.toggled.connect(update_summary)
                elif isinstance(w, QComboBox):
                    w.currentIndexChanged.connect(update_summary)
                else:
                    w.textChanged.connect(update_summary)
            page("Thread", th)
            from PySide6.QtWidgets import QPlainTextEdit

            manual = QVBoxLayout()
            original = o.block
            self.event_picker = picker = QComboBox()
            picker.addItem("Handwritten block", None)
            for event in Event:
                picker.addItem(f"{event.title} · {event.value}", event.value)
            if original and original.event:
                picker.setCurrentIndex(picker.findData(original.event.value))
            manual.addWidget(picker)
            self.block_text = code = QPlainTextEdit(
                original.text if original and not original.event else ""
            )
            info = QLabel()
            info.setWordWrap(True)
            manual.addWidget(info)
            manual.addWidget(code)
            restore = Form(u)
            unit = original.units if original and not original.event else u
            restore.add("current", f"Verified block values in {u.value}", unit == u)
            restore.add(
                "confirm",
                "Confirm modes, pose and material envelope",
                bool(original and original.modes_confirmed),
            )
            restore.add(
                "retain",
                "Removal only · reuse incoming stock",
                bool(original and original.keep_incoming),
            )
            pose = original.restored_pose if original else None
            restore.add("x", "Restored X Ø", 2 * pose.r if pose else None)
            restore.add("z", "Restored Z", pose.z if pose else None)
            self.restore = restore

            def update_block():
                raw = picker.currentData() is None
                code.setVisible(raw)
                for key, w in restore.controls.items():
                    visible = (
                        unit != u
                        if key == "current"
                        else key == "confirm" or restore.readers["confirm"]()
                    )
                    restore.setRowVisible(w, raw and visible)
                if raw:
                    note = (
                        f"Inactive {unit.value} block. Verify or rewrite all values in {u.value}."
                        if unit != u and not restore.readers["current"]()
                        else f"Block units · {u.value}."
                    )
                    info.setText(
                        note
                        + " To plan later motion, confirm the full blank and restored pose. Choose Removal only to keep the incoming envelope instead, provided the setup is unchanged and no material can be added."
                    )
                else:
                    info.setText(
                        "Standard event. No motion or stock change. Verify machine mappings, including coolant outputs. Recorded for review only."
                    )

            def changed_block():
                if unit != u:
                    restore.controls["current"].setChecked(False)
                restore.controls["confirm"].setChecked(False)
                restore.controls["retain"].setChecked(False)
                update_block()

            def select_event():
                name = f.controls["name"]
                if name.text() in {"Custom block", *(e.title for e in Event)}:
                    name.setText(
                        Event(picker.currentData()).title
                        if picker.currentData()
                        else "Custom block"
                    )
                changed_block()

            picker.currentIndexChanged.connect(select_event)
            code.textChanged.connect(changed_block)
            restore.controls["current"].toggled.connect(update_block)
            restore.controls["confirm"].toggled.connect(update_block)
            manual.addLayout(restore)
            page("Custom block", manual)
            self.block_page = tabs.widget(tabs.count() - 1)
            update_block()

            def coords(pt):
                return (u.display(2 * pt.r), u.display(pt.z)) if pt else ("", "")

            def mode_name(i, move):
                if i == 0:
                    return "Start"
                if move.rapid:
                    return "G0"
                mode = ("G2" if move.clockwise else "G3") if move.center else "G1"
                return (
                    mode + (" air" if move.air_only else "") + (" peck" if move.chip_pause else "")
                )

            moves, get_moves = table(
                ["Mode", "X Ø", "Z", "Center X Ø", "Center Z"],
                [
                    [
                        mode_name(i, move),
                        *coords(move.end),
                        *coords(move.center),
                    ]
                    for i, move in enumerate(o.moves)
                ],
            )
            self.move_grid = moves.itemAt(0).widget()
            for row, move in enumerate(o.moves):
                remember_point(self.move_grid, row, 1, move.end)
                remember_point(self.move_grid, row, 3, move.center)
            moves.insertWidget(
                0,
                QLabel(
                    "Tool control points. Start, G0, G1, G2 or G3. Absolute centers.\nAppend air for clear feed travel (G1 air) or peck for a 2½-turn pause (G1 peck)."
                ),
            )
            page("Quick Moves", moves)

            def selection():
                if z.readers["all"]():
                    return region.section
                return region.select(
                    tuple(key for key, read in z.readers.items() if key != "all" and read())
                )

            def show_kerf():
                from ..cycles import groove_limits, part_center, part_floor

                part = f.readers["family"]() == Family.PART
                f.setRowVisible(self.kerf, part)
                if not part:
                    return
                try:
                    rear, face, low, high = groove_limits(selection())
                    stop = 2 * part_floor(low, high, f.readers["part_stop"]())
                    lines = [
                        f"Retained face Z{u.display(face):.6g} · stop Ø{u.display(stop):.6g} {u.value}"
                    ]
                    for idx, stage in enumerate(stages):
                        if not stage.readers["active"]():
                            continue
                        t = next(
                            (t for t in job.tools if t.number == stage.readers["tool"]()), None
                        )
                        if not t or t.kind != Kind.BLADE:
                            raise ValueError("Choose an external blade")
                        leave = 0 if idx else f.readers["leave_dia"]() / 2
                        center = part_center(rear, face, t, leave)
                        control = center + mount(t).control.real
                        label = "Final finish" if idx else "Rough"
                        lines.append(
                            f"{label} T{t.number} · center Z{u.display(center):.6g} · Q{t.q} program Z{u.display(control):.6g}"
                        )
                    self.kerf.setText("\n".join(lines))
                except (ValueError, ArithmeticError) as exc:
                    self.kerf.setText(str(exc))
                    return str(exc)
                return None

            def single_stage():
                return (
                    0 if stages[0].readers["active"]() and not stages[1].readers["active"]() else 1
                )

            def groove_style():
                if (
                    f.readers["family"]() in (Family.GROOVE, Family.RELIEF)
                    and stages[1].readers["active"]()
                ):
                    return f.readers["groove_finish"]()
                return GrooveFinish.PATTERN

            def selected_tap():
                number = stages[1].readers["tool"]() if job.tools else None
                tool = next(
                    (t for t in job.tools if t.number == number and t.kind == Kind.TAP), None
                )
                if not tool:
                    raise ValueError("Select an axial tap under Tap tool")
                return tool

            def show_tap():
                from ..tapping import description

                if f.readers["family"]() != Family.TAP:
                    return
                try:
                    self.tap_note.setText(
                        "\n".join(
                            description(selection(), selected_tap(), f.readers["tap_reserve"](), u)
                        )
                    )
                except (ValueError, RuntimeError) as exc:
                    self.tap_note.setText(str(exc))

            def toggle():
                show_kerf()
                active = f.readers["family"]()
                surface = active == Family.PROFILE
                tap = active == Family.TAP
                f.setRowVisible(self.tap_note, tap)
                show_tap()
                groove = active in (Family.GROOVE, Family.RELIEF, Family.PART)
                part = active == Family.PART
                style = groove_style()
                patterned = groove and (
                    stages[0].readers["active"]() or style == GrooveFinish.PATTERN
                )
                plunge = patterned and not part and f.readers["grooving"]().value != "traverse"
                self.finish_note.setText(
                    {
                        GrooveFinish.PATTERN: "Repeat the pattern and peck settings with the finish tool.",
                        GrooveFinish.WALLS: "Finish both walls. Keep the shared leave on the floor.",
                        GrooveFinish.FLOOR: "Traverse the flat floor. Keep the shared leave at its ends.",
                        GrooveFinish.CONTINUOUS: "Follow the first wall, cross the floor and feed out along the other wall.",
                        GrooveFinish.SPLIT: "Follow each wall and feed toward the center from both sides.",
                        GrooveFinish.SEPARATE: "Finish both walls separately, then traverse the flat floor.",
                    }[style]
                )
                stages[1].setRowVisible(
                    self.finish_note, groove and not part and stages[1].readers["active"]()
                )
                from ..cycles import profiled
                from ..kernel import faces

                try:
                    show_cleanup = (
                        plunge
                        and stages[0].readers["active"]()
                        and any(profiled(s) for s in faces(selection()))
                    )
                except (ValueError, RuntimeError):
                    show_cleanup = False
                replaces_last = (
                    surface and f.readers["counted"]() and f.readers["strategy"]() == Strategy.Z
                )
                stages[0].labelForField(f.controls["cleanup"]).setText(
                    "Follow rough profile"
                    if groove
                    else "Cleanup on last pass"
                    if replaces_last
                    else "Rough cleanup"
                )
                f.controls["cleanup"].setToolTip(
                    "Trace the compensated shape after plunging. Requires lateral cutting. Positive peck bounds cleanup stock."
                    if groove
                    else "Use the rough profile for the last requested Z pass. A count of one runs only the cleanup trace."
                    if replaces_last
                    else "Trace the rough profile after the straight passes."
                )
                thread = active == Family.THREAD
                quick = active == Family.QUICK
                counted = f.readers["counted"]()
                radial = surface and f.readers["strategy"]() == Strategy.X
                stages[0].setRowVisible(self.radial_note, radial and stages[0].readers["active"]())
                self.by_depth.setText("Axial DOC" if radial else "Diametric DOC")
                doc_field.setToolTip(
                    "Z spacing between X plunges." if radial else
                    "Enter diameter change per pass. The physical radial or contour step is half this value."
                )
                move_setting("spring", stages[single_stage()] if thread else stages[1])
                rough_on = stages[0].readers["active"]()
                self.zone_order.setVisible(surface and rough_on)
                finish_on = stages[1].readers["active"]()
                f.controls["doc"].setEnabled(rough_on and not counted)
                f.controls["count"].setEnabled(rough_on and counted)
                stages[0].setRowVisible(
                    self.peck_note, surface and rough_on and self.peck_enabled.isChecked()
                )
                self.peck_enabled.setEnabled(rough_on)
                f.controls["rough_peck"].setEnabled(rough_on and self.peck_enabled.isChecked())
                self.by_depth.setEnabled(rough_on)
                self.by_count.setEnabled(rough_on)
                for key, visible in {
                    "internal": surface or thread or active in (Family.GROOVE, Family.RELIEF),
                    "face": surface or active in (Family.GROOVE, Family.RELIEF),
                    "early_face": surface and f.readers["face"](),
                    "strategy": surface,
                    "rough_peck": surface,
                    "front_to_back": surface and rough_on and not f.readers["internal"]()
                    and f.readers["strategy"]() == Strategy.Z,
                    "trim_cleanup": surface
                    and rough_on
                    and f.readers["cleanup"]()
                    and f.readers["strategy"]() == Strategy.Z,
                    "cleanup": (
                        surface and not (counted and f.readers["strategy"]() == Strategy.CONTOUR)
                    )
                    or show_cleanup,
                    "doc": surface,
                    "count": surface,
                    "spacing": plunge,
                    "chip_break": plunge or part,
                    "part_stop": part,
                    **{k: plunge and f.readers["spacing"]() == k for _, k in spacing if k},
                    "grooving": patterned and not part,
                    "groove_finish": groove and not part and stages[1].readers["active"](),
                    "leave_dia": surface or groove,
                    "finish_passes": (surface or groove) and finish_on,
                    "spring": ((surface or groove) and finish_on) or thread,
                    "cycle83": active == Family.DRILL,
                    "tap_reserve": tap,
                    "peck": patterned or active in (Family.DRILL, Family.SPOT),
                }.items():
                    owners.get(key, f).setRowVisible(f.controls[key], visible)
                f.setRowVisible(self.face_hint, surface and f.readers["internal"]())
                f.labelForField(f.controls["face"]).setText(
                    "Face groove" if groove else "Include face"
                )
                for index_stage, h in enumerate(stages):
                    h.setRowVisible(h.controls["feed"], not (thread or tap))
                    h.setRowVisible(h.controls["active"], not (thread or quick or tap))
                    tabs.setTabText(
                        index_stage + 1,
                        "Tap tool"
                        if tap
                        else "Thread tool"
                        if thread
                        else "Move tool"
                        if quick
                        else ("Rough", "Finish")[index_stage],
                    )
                    tabs.setTabVisible(
                        index_stage + 1,
                        active != Family.BLOCK
                        and (
                            index_stage == 1
                            if tap
                            else (not (thread or quick) or index_stage == single_stage())
                        ),
                    )
                tabs.setTabVisible(3, active != Family.BLOCK)
                self.coverage.finish = surface and stages[1].readers["active"]()
                self.coverage.update()
                tabs.setTabVisible(4, self.coverage.finish)
                for i, family in enumerate((Family.QUICK, Family.BLOCK, Family.THREAD), 1):
                    tabs.setTabVisible(tabs.count() - i, f.readers["family"]() == family)

            update_summary()
            for stage in stages:
                stage.controls["tool"].currentIndexChanged.connect(update_summary)
                stage.controls["active"].toggled.connect(update_summary)
            stages[1].controls["tool"].currentIndexChanged.connect(show_tap)
            f.controls["tap_reserve"].textChanged.connect(show_tap)
            for stage in stages:
                stage.controls["tool"].currentIndexChanged.connect(show_kerf)
                stage.controls["active"].toggled.connect(show_kerf)
            for field in ("part_stop", "leave_dia"):
                f.controls[field].textChanged.connect(show_kerf)
            for check in z.controls.values():
                check.toggled.connect(toggle)
            stages[0].controls["active"].toggled.connect(toggle)
            stages[1].controls["active"].toggled.connect(toggle)
            f.controls["strategy"].currentIndexChanged.connect(toggle)
            f.controls["family"].currentIndexChanged.connect(toggle)
            f.controls["grooving"].currentIndexChanged.connect(toggle)
            f.controls["groove_finish"].currentIndexChanged.connect(toggle)
            f.controls["spacing"].currentIndexChanged.connect(toggle)
            self.peck_enabled.toggled.connect(toggle)
            f.controls["counted"].toggled.connect(toggle)
            f.controls["cleanup"].toggled.connect(toggle)
            f.controls["face"].toggled.connect(toggle)
            f.controls["internal"].toggled.connect(toggle)
            toggle()

            def build():
                finish_only = (
                    groove_style() != GrooveFinish.PATTERN and not stages[0].readers["active"]()
                )
                plunge = (
                    not finish_only
                    and f.readers["family"]() in (Family.GROOVE, Family.RELIEF, Family.PART)
                    and f.readers["grooving"]().value != "traverse"
                )
                part = f.readers["family"]() == Family.PART
                choice = f.readers["spacing"]() if plunge and not part else None
                inactive = {key for _, key in spacing if key and key != choice}
                if not (
                    f.readers["family"]() == Family.PROFILE
                    and stages[0].readers["active"]()
                    and self.peck_enabled.isChecked()
                ):
                    inactive.add("rough_peck")
                elif not f.readers["rough_peck"]() > 1e-7:
                    raise ValueError("Enter a positive rough peck length")
                inactive.add("doc" if self.by_count.isChecked() else "count")
                if not plunge and not part:
                    inactive.add("chip_break")
                if finish_only:
                    inactive.add("peck")
                if not part:
                    inactive.add("part_stop")
                if f.readers["family"]() != Family.TAP:
                    inactive.add("tap_reserve")
                d = {
                    key: 0 if key in inactive else read()
                    for key, read in f.readers.items()
                    if key != "spacing"
                }
                d["groove_finish"] = groove_style()
                d["trim_cleanup"] = bool(
                    d["trim_cleanup"]
                    and d["family"] == Family.PROFILE
                    and stages[0].readers["active"]()
                    and d["cleanup"]
                    and d["strategy"] == Strategy.Z
                )
                if part:
                    error = show_kerf()
                    if error:
                        raise ValueError(error)
                    d["internal"] = d["face"] = False
                    d["grooving"] = type(o.grooving).PLUNGE
                else:
                    d["part_stop"] = None
                if plunge and choice and d[choice] <= 0:
                    raise ValueError("Enter a positive spacing value or choose Automatic")
                d["doc" if d.pop("counted") else "count"] = None
                for key, h in zip(("rough", "finish"), stages, strict=True):
                    if d["family"] == Family.TAP:
                        tool = selected_tap()
                        d.update(spring=0, finish_passes=1, peck=0, face=False, internal=True)
                        d[key] = (
                            Cutting(tool.number, tool.tap_pitch, h.readers["rpm"]())
                            if key == "finish"
                            else None
                        )
                        continue
                    if d["family"] == Family.THREAD:
                        if h is not stages[single_stage()]:
                            d[key] = None
                        elif not job.tools:
                            raise ValueError("Add a thread tool first")
                        else:
                            d[key] = Cutting(
                                h.readers["tool"](),
                                th.readers["pitch"]() * th.readers["starts"](),
                                h.readers["rpm"](),
                            )
                        continue
                    enabled = (
                        h is stages[single_stage()]
                        if d["family"] == Family.QUICK
                        else h.readers["active"]()
                    )
                    if d["family"] == Family.BLOCK or not enabled:
                        d[key] = None
                        continue
                    if not job.tools:
                        raise ValueError("Add a program tool first")
                    params = h.values()
                    params.pop("active")
                    d[key] = Cutting(**params)
                # Legacy documents may carry the old corrective layer permission.
                d["allow_corrections"] = False
                if d["family"] != Family.DRILL:
                    d["cycle83"] = False
                d["thread"] = Thread(**th.values()) if d["family"] == Family.THREAD else None
                if d["thread"]:
                    from ..threading import contour

                    setting = d["finish"] or d["rough"]
                    if setting:
                        tool = next(t for t in job.tools if t.number == setting.tool)
                        d["thread"], _ = shoulder_path(job, replace(o, thread=d["thread"], internal=d["internal"]), tool)
                    contour(d["thread"], d["internal"])
                d["block"] = None
                d["moves"] = ()
                if d["family"] == Family.BLOCK and picker.currentData():
                    event = Event(picker.currentData())
                    d["block"] = (
                        original
                        if original and original.event == event
                        else Block(event.value, u, event=event)
                    )
                elif d["family"] == Family.BLOCK:
                    a = {key: restore.readers[key]() for key in ("current", "confirm", "retain")}
                    pose = None
                    if a["confirm"]:
                        x, axial = restore.readers["x"](), restore.readers["z"]()
                        if x is None or axial is None:
                            raise ValueError(
                                "Enter restored X diameter and Z or clear recovery confirmation"
                            )
                        pose = Point(axial, x / 2)
                    stock = (
                        (
                            original.restored_stock
                            if original and original.restored_stock
                            else job.stock
                        )
                        if pose and not a["retain"]
                        else None
                    )
                    d["block"] = Block(
                        code.toPlainText(),
                        u if a["current"] or not original else original.units,
                        pose,
                        stock,
                        a["confirm"],
                        keep_incoming=a["confirm"] and a["retain"],
                    )
                if d["family"] == Family.QUICK:
                    path = []
                    for i, (mode, _x, _zz, _cx, _cz) in enumerate(get_moves()):
                        pause = mode.endswith(" peck")
                        mode = mode.removesuffix(" peck")
                        air = mode.endswith(" air")
                        mode = mode.removesuffix(" air")
                        if ((air or pause) and mode not in ("G1", "G2", "G3")) or mode not in (
                            ("G0", "G1", "G2", "G3") if i else ("Start",)
                        ):
                            raise ValueError("Invalid Quick Move")
                        center = (
                            grid_point(self.move_grid, i, 3, u) if mode in ("G2", "G3") else None
                        )
                        path.append(
                            Motion(
                                grid_point(self.move_grid, i, 1, u),
                                mode == "G0",
                                center,
                                mode == "G2",
                                air,
                                pause,
                            )
                        )
                    d["moves"] = tuple(path)
                use = extent.values()
                d["finish_edges"] = (
                    None
                    if use.pop("all") or not d["finish"] or d["family"] != Family.PROFILE
                    else tuple(k[5:] for k, v in use.items() if v)
                )
                if self.coverage.conflicts:
                    raise ValueError("Selected finish edges require permission in Zones")
                sel = z.values()
                d["zones"] = None if sel.pop("all") else tuple(k for k, v in sel.items() if v)
                d["rough_zone_order"] = (
                    self.zone_order.value() if d["family"] == Family.PROFILE and d["rough"]
                    else ()
                )
                return replace(job, operations=splice(job.operations, index, replace(o, **d)))

        self.build = build
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        layout.addWidget(buttons)
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)

    def apply(self):
        if hasattr(self, "section") and not self.isWindow() and self.grid.vertex_count() < 3:
            self.accept()
            return
        if hasattr(self, "close_wire") and self.grid.open_wire:
            self.close_wire.click()
            if self.grid.open_wire:
                return
        try:
            candidate = self.build()
            dumps(candidate)
        except CancelledEdit:
            return
        except (ValueError, RuntimeError, OSError, TypeError) as exc:
            if hasattr(self, "section"):
                self.section.refresh()
                if self.section.error:
                    self.section.show_issue()
                    return
            QMessageBox.warning(self, "Review inputs", str(exc))
            return
        self.result_job = candidate
        self.accept()
