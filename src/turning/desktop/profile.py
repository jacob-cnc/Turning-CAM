"""Interactive section for unpublished profile edits."""

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import kernel as k
from ..domain import Division, Point, Profile, Role, Vertex, uid
from ..geometry import incoming, resolve, stock_face
from .check import Check
from .corners import BreakError, owners
from .profile_check import Issue, explain
from .scene import Preview, path, vertex_label, xy


class Drawing(Preview):
    vertex = Signal(int)

    def __init__(self):
        super().__init__()
        self.origin = None
        self.hover = None
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.hover = self.mapToScene(event.position().toPoint())
        if self.origin is not None:
            self.viewport().update()

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        if self.origin is not None and self.hover is not None:
            painter.save()
            pen = QPen(QColor("#ffc36a"))
            pen.setStyle(Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.drawLine(xy(self.origin), self.hover)
            painter.restore()

    def pick_vertex(self, key):
        self.vertex.emit(key)


class ProfilePreview(QWidget):
    def __init__(self, editor, job, read_profile, read_vertex):
        super().__init__()
        self.editor = editor
        self.grid = editor.grid
        self.divisions = editor.divisions
        self.pages = editor.pages
        self.read_profile = read_profile
        self.read_vertex = read_vertex
        self.stock = stock_face(job.stock)
        self.units = job.units
        self.pending = None
        self.anchors = {}
        self.base = None
        self.region = None
        self.view = Drawing()
        self.view.units = job.units
        self.view.grid = True
        self.view.vertex.connect(self.pick)
        self.view.crowded.connect(
            lambda: self.message.setText("Several vertices overlap here. Zoom in to pick one.")
        )
        self.view.setMinimumSize(275, 240)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.ids = Check("Vertex IDs")
        self.ids.setChecked(True)
        self.blank = Check("Stock")
        self.blank.setChecked(True)
        row.addWidget(self.ids)
        row.addWidget(self.blank)
        grid = Check("Grid")
        grid.setChecked(True)

        def show_grid(on):
            self.view.grid = on
            self.view.viewport().update()

        grid.toggled.connect(show_grid)
        row.addWidget(grid)
        pointer = QLabel()
        self.view.pointer.connect(pointer.setText)
        row.addWidget(pointer, 1)
        fit = QPushButton("Fit")
        fit.setAutoDefault(False)
        fit.clicked.connect(self.view.fit)
        row.addWidget(fit)
        layout.addLayout(row)
        layout.addWidget(self.view, 1)
        self.divide = QPushButton("Pick division")
        self.divide.setCheckable(True)
        self.divide.setAutoDefault(False)
        actions = QHBoxLayout()
        self.selected = QLabel()
        self.selected.setTextFormat(Qt.TextFormat.PlainText)
        self.radius = QPushButton("Radius blend…")
        self.chamfer = QPushButton("Chamfer…")
        self.clear_break = QPushButton("Clear break")
        self.from_here = QPushButton("Divide from here")
        self.from_here.clicked.connect(self.start_here)
        actions.addWidget(self.selected, 1)
        for button in (self.radius, self.chamfer, self.clear_break, self.from_here, self.divide):
            button.setAutoDefault(False)
            actions.addWidget(button)
        layout.addLayout(actions)
        self.merge = QPushButton("Merge duplicate closing row · use its incoming edge on row 1")
        self.merge.setAutoDefault(False)
        self.merge.clicked.connect(lambda: self.editor.history.run(self.merge_closure))
        layout.addWidget(self.merge)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setMinimumHeight(46)
        helper = QHBoxLayout()
        helper.addWidget(self.message, 1)
        self.locate = QPushButton("Show problem")
        self.locate.setAutoDefault(False)
        self.locate.clicked.connect(self.show_issue)
        helper.addWidget(self.locate)
        layout.addLayout(helper)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        for table in (self.grid, self.divisions):
            table.itemChanged.connect(self.changed)
            table.model().rowsRemoved.connect(self.changed)
            table.model().rowsInserted.connect(self.changed)
            table.currentCellChanged.connect(self.highlight)
        self.pages.currentChanged.connect(self.highlight)
        self.ids.toggled.connect(self.highlight)
        self.blank.toggled.connect(self.refresh)
        self.divide.toggled.connect(self.toggle)
        self.refresh()

    def show_issue(self):
        if self.timer.isActive():
            self.refresh()
        problem = self.issue
        table = self.divisions if problem.divisions else self.grid
        rows = problem.divisions or problem.vertices or problem.edges
        if rows and 0 <= rows[0] < table.rowCount():
            self.divide.setChecked(False)
            self.pages.setCurrentIndex(int(table is self.divisions))
            table.setCurrentCell(rows[0], 1)
            table.selectRow(rows[0])
            table.scrollToItem(table.item(rows[0], 1))
            self.view.fit()

    def merge_closure(self):
        t = self.grid
        last = t.vertex_count() - 1
        if (
            0 not in self.rows
            or last not in self.rows
            or self.rows[0].point != self.rows[last].point
            or self.timer.isActive()
        ):
            return
        start, end = self.rows[0].id, self.rows[last].id
        for col in (3, 4, 5, 6):
            t.setItem(0, col, t.item(last, col).clone())
        for row in range(self.divisions.rowCount()):
            for col in (1, 2):
                cell = self.divisions.item(row, col)
                if cell.text().strip() == end:
                    cell.setText(start)
        t.removeRow(last)
        t.setCurrentCell(0, 1)
        self.refresh()

    def start_here(self):
        i = self.grid.currentRow()
        if i in self.rows and self.divide.isEnabled():
            self.divide.setChecked(True)
            self.pick(i)

    def changed(self, *args):
        self.timer.start(120)
        self.pending = None
        self.base = self.region = None
        self.view.points = {}
        self.view.names = {}
        self.view.labels = {}
        self.view.scene().clear()
        self.divide.setEnabled(False)
        self.divide.setChecked(False)
        self.locate.hide()
        self.merge.hide()
        self.view.origin = None
        self.message.setText("Checking section…")

    def highlight(self, *args):
        if not self.timer.isActive():
            self.paint_section()

    def toggle(self, on):
        self.pending = None
        self.divide.setText("Cancel division" if on else "Pick division")
        self.anchors = self.division_anchors() if on else {}
        self.view.origin = None
        if not self.timer.isActive() and self.rows:
            self.paint_section()

    def populated_divisions(self):
        t = self.divisions
        return [i for i in range(t.rowCount())
                if any(t.item(i, j) and t.item(i, j).text().strip() for j in range(3))]

    def refresh(self):
        self.timer.stop()
        self.division_rows = self.populated_divisions()
        self.base = self.region = None
        self.error = ""
        self.issue = Issue("")
        self.owner = list(range(self.grid.vertex_count()))
        self.rows = {}
        self.curves = {}
        try:
            self.base = self.read_profile()
            self.owner = owners(self.base)
            if not self.grid.open_wire:
                if len(self.base.vertices) < 3:
                    raise ValueError("Enter at least three distinct vertices.")
                if not any(v.role == Role.CONTOUR for v in self.base.vertices):
                    raise ValueError("Choose at least one contour edge.")
                self.region = resolve(self.base)
        except (ValueError, RuntimeError, OverflowError) as exc:
            if self.base:
                self.issue = explain(self.base, exc)
                if self.issue.divisions:
                    self.issue = replace(self.issue, divisions=tuple(
                        self.division_rows[i] for i in self.issue.divisions
                    ))
            elif isinstance(exc, BreakError):
                self.issue = Issue(str(exc), (exc.row,))
            else:
                self.issue = Issue(str(exc))
        for i in range(self.grid.vertex_count()):
            try:
                v = self.read_vertex(i)
                if v.point.r >= 0:
                    self.rows[i] = v
                elif not self.issue.vertices:
                    self.issue = Issue(
                        f"Row {i + 1} ({v.id}) needs a nonnegative X diameter.", (i,)
                    )
            except (ValueError, RuntimeError, OverflowError) as exc:
                if not self.issue.vertices:
                    key = self.grid.item(i, 0).text()
                    self.issue = Issue(f"Row {i + 1} ({key}) · {exc}", (i,))
        self.error = self.issue.message
        self.locate.setVisible(
            bool(self.issue.vertices or self.issue.edges or self.issue.divisions)
        )
        if self.base:
            for i in range(int(self.grid.open_wire), len(self.base.vertices)):
                try:
                    self.curves[i] = incoming(self.base, i)
                except (ValueError, RuntimeError, OverflowError):
                    pass
        else:
            # Draw only consecutive completed rows. Never bridge a gap.
            for i, v in self.rows.items():
                if i - 1 in self.rows:
                    try:
                        self.curves[i] = incoming(Profile("", (self.rows[i - 1], v)), 1)
                    except (ValueError, RuntimeError, OverflowError):
                        pass
        last = self.grid.vertex_count() - 1
        repeated = (
            last >= 2
            and 0 in self.rows
            and last in self.rows
            and self.rows[0].point == self.rows[last].point
        )
        self.merge.setVisible(repeated)
        self.ids_by_row = {i: self.grid.item(i, 0).text().strip() for i in self.rows}
        ids = set(self.ids_by_row.values())
        self.divide.setEnabled(len(ids) >= 2 and "" not in ids and len(ids) == len(self.rows))
        self.divide.setToolTip(
            "Pick two vertices. Incomplete sections keep draft divisions in red."
            if self.divide.isEnabled()
            else "Enter two points with unique vertex IDs."
        )
        self.anchors = self.division_anchors() if self.divide.isChecked() else {}
        self.paint_section()

    def division_anchors(self):
        """Virtual projections. Split a real edge only when the division validates."""
        if not self.region:
            return {}
        anchors = {}
        existing = {v.point.zx for v in self.base.vertices}
        for i, edge in self.curves.items():
            end = self.base.vertices[i]
            if edge.center is not None or end.corner or end.id not in self.ids_by_row.values():
                continue
            a, b = edge.a, edge.b
            stock_line = end.role == Role.BOUNDARY and abs(a.imag - b.imag) <= k.EPS
            wall = abs(a.real - b.real) <= k.EPS
            if not (stock_line or wall):
                continue
            for source in self.rows.values():
                v = source.point.zx
                pos = complex(v.real, a.imag) if stock_line else complex(a.real, v.imag)
                if not 0 < ((pos-a)/(b-a)).real < 1 or abs(v-pos) < k.EPS:
                    continue
                if any(abs(pos-other) < k.EPS for other in existing):
                    continue
                if k.location(self.region.section, (v+pos)/2) != "inside":
                    continue
                existing.add(pos)
                anchors[-1-len(anchors)] = (end.id, Vertex(Point(pos.real, pos.imag), end.role))
        return anchors

    def insert_anchor(self, end, vertex):
        from .edit import remember_point
        g = self.grid
        i = next(i for i, key in self.ids_by_row.items() if key == end)
        if not i:
            i = g.vertex_count()
        u = self.units
        cells = (vertex.id, f"{u.display(2*vertex.point.r):.15g}",
                 f"{u.display(vertex.point.z):.15g}", vertex.role.value, "", "", "", "")
        with QSignalBlocker(g):
            g.insertRow(i)
            for col, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if col == 7:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                g.setItem(i, col, item)
            remember_point(g, i, 1, vertex.point)

    def paint_section(self):
        view = self.view
        view.scene().clear()
        view.points = {i: v.point.zx for i, v in self.rows.items()}
        if self.divide.isChecked():
            for key, (_, v) in self.anchors.items():
                view.points[key] = v.point.zx
                color = QColor("#ffc36a" if key == self.pending else "#67d7ff")
                marker = view.scene().addRect(-4, -4, 8, 8, QPen(color, 2), QBrush(QColor("#122936")))
                marker.setPos(xy(v.point.zx))
                marker.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
                marker.setZValue(5)
                marker.setToolTip(f"Division anchor · X{self.units.display(2*v.point.r):.7g} Z{self.units.display(v.point.z):.7g}")
        view.highlight = self.pending if self.divide.isChecked() else self.grid.currentRow()
        view.labels = {}
        view.names = {}
        if self.blank.isChecked():
            view.solid(self.stock, "#67859f", "#243749", -2)
        if self.region:
            for i, zone in enumerate(self.region.zones.values()):
                view.solid(zone, "#528383", ("#23485a", "#1e625d")[i % 2])
        for i, c in self.curves.items():
            row = self.owner[i]
            active = self.pages.currentIndex() == 0 and row == self.grid.currentRow()
            role = self.base.vertices[i].role if self.base else self.rows[i].role
            bad = row in self.issue.edges
            color = "#61dfc6" if role == Role.CONTOUR else "#92a9c4"
            view.draw(
                path([c]),
                "#ff6979" if bad else "#ffd383" if active else color,
                3.5 if bad else 3 if active else 1.7,
                z=1,
                boundary=role == Role.BOUNDARY,
            )
        if self.rows:
            pts = {self.ids_by_row[i]: v.point.zx for i, v in self.rows.items()}
            if self.base:
                pts = {v.id: v.point.zx for v in self.base.vertices}
            for index, i in enumerate(self.division_rows):
                cells = [self.divisions.item(i, col) for col in (1, 2)]
                if None in cells:
                    continue
                d = Division(*(cell.text().strip() for cell in cells), id="draft")
                if self.base:
                    d = self.base.divisions[index]
                if d.start in pts and d.end in pts and abs(pts[d.start] - pts[d.end]) > k.EPS:
                    selected = self.pages.currentIndex() == 1 and i == self.divisions.currentRow()
                    view.draw(
                        path([k.Curve(pts[d.start], pts[d.end])]),
                        "#ffd383" if self.region else "#ff8585",
                        4 if selected or i in self.issue.divisions else 2,
                        z=2,
                    )
        bounds = view.scene().itemsBoundingRect()
        for i, v in self.rows.items():
            color = QColor(
                "#ffbd64" if i == self.pending or i == self.grid.currentRow() else "#baf3eb"
            )
            bad = i in self.issue.vertices
            if bad:
                color = QColor("#ff6979")
            r = 11 if bad else 3
            dot = view.scene().addEllipse(-r, -r, 2 * r, 2 * r, QPen(color, 2), QBrush(color))
            dot.setPos(xy(v.point.zx))
            dot.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            dot.setZValue(4)
            dot.setToolTip(v.id)
            p = xy(v.point.zx)
            bounds = bounds.united(QRectF(p, p).adjusted(-0.01, -0.01, 0.01, 0.01))
            if self.ids.isChecked():
                view.names[i] = vertex_label(i, v)
            elif not bad and not self.divide.isChecked() and i != self.grid.currentRow():
                dot.hide()
        pad = 0.1 * max(bounds.width(), bounds.height(), 0.1)
        view.bounds = bounds.adjusted(-pad, -pad, pad, pad)
        view.scene().setSceneRect(view.bounds.adjusted(-pad * 5, -pad * 5, pad * 5, pad * 5))
        if view.auto:
            view.fit()
        i = self.grid.currentRow()
        active = i in self.rows and not self.divide.isChecked()
        key = self.ids_by_row.get(i, "")
        self.selected.setText(
            (key if len(key) <= 10 else f"Row {i + 1}") if active else "Pick vertex"
        )
        self.clear_break.setVisible(active and bool(self.grid.item(i, 7).text()))
        adjacent = not self.grid.open_wire or 0 < i < self.grid.vertex_count() - 1
        self.radius.setEnabled(active and adjacent)
        self.chamfer.setEnabled(active and adjacent)
        self.from_here.setEnabled(active and self.divide.isEnabled())
        self.view.origin = view.points.get(self.pending)
        if self.divide.isChecked():
            text = (
                "Pick a vertex or a blue square on the boundary."
                if self.pending is None
                else "Pick the other endpoint. Blue squares are projected anchors."
            )
        elif self.grid.open_wire and not self.error:
            text = f"Open wire   ·   {len(self.rows)} vertices. Enter the next point or choose Close Wire."
            if self.division_rows:
                text += " Red divisions are provisional."
        elif self.region:
            text = f"{len(self.rows)} vertices   ·   Zones {len(self.region.zones)}"
            i = self.grid.currentRow()
            if i in self.rows and self.pages.currentIndex() == 0:
                v = self.rows[i]
                u = self.units
                text += f"   ·   Row {i + 1}   XØ {u.display(2 * v.point.r):.8g}   Z {u.display(v.point.z):.8g} {u.value}"
            text += "\nClick a point to select its row. X diameter ↓    Z →"
        else:
            text = "Section unresolved. " + self.error
            if self.division_rows:
                text += "  Red divisions are provisional."
        self.message.setText(text)

    def pick(self, row):
        self.editor.history.run(self.select_point, row)

    def select_point(self, row):
        if self.timer.isActive() or (row not in self.rows and row not in self.anchors):
            return
        if not self.divide.isChecked():
            self.pages.setCurrentIndex(0)
            self.grid.setCurrentCell(row, 1)
            self.grid.selectRow(row)
            return
        if self.pending is None:
            self.view.hover = None
            self.pending = row
            self.paint_section()
            return
        if row == self.pending:
            self.pending = None
            self.paint_section()
            return
        if self.pending < 0 and row < 0:
            self.message.setText("Choose a profile vertex for one endpoint.")
            return
        endpoints = dict(self.rows)
        anchor = self.anchors.get(min(self.pending, row))
        if anchor:
            endpoints[min(self.pending, row)] = anchor[1]
        d = Division(endpoints[self.pending].id, endpoints[row].id, uid())
        if endpoints[self.pending].point == endpoints[row].point:
            self.message.setText("Both points coincide. Choose another vertex.")
            return
        changes = {}
        if self.region:
            for r in (self.pending, row):
                if r < 0:
                    continue
                entry = self.editor.get_break(r)
                key = self.ids_by_row[r]
                if (
                    not entry
                    or any(key in (line.start, line.end) for line in self.base.divisions)
                    or any(entry[0] in (line.start, line.end) for line in self.base.divisions)
                ):
                    continue
                opts = ["Start of break", "End of break"]
                choice, ok = QInputDialog.getItem(
                    self,
                    "Division endpoint",
                    f"Attach at {key}",
                    opts,
                    int(entry[1].attach_end),
                    False,
                )
                if not ok:
                    return
                changes[r] = (entry[0], replace(entry[1], attach_end=choice == opts[1]))
            try:
                from .corners import remap

                vs = self.base.vertices
                keys = {
                    vs[j - 1].id: v.id for j, v in enumerate(vs) if v.corner and v.corner.attach_end
                }
                for r, (end, spec) in changes.items():
                    key = self.ids_by_row[r]
                    if spec.attach_end:
                        keys[key] = end
                    else:
                        keys.pop(key, None)
                proposed = replace(self.base, divisions=self.base.divisions + remap((d,), keys))
                if anchor:
                    end, added = anchor
                    i = next(i for i, v in enumerate(vs) if v.id == end)
                    proposed = replace(proposed, vertices=vs[:i] + (added,) + vs[i:])
                resolve(proposed)
            except (ValueError, RuntimeError) as exc:
                self.message.setText(
                    explain(proposed, exc).message + " Pick another endpoint or cancel."
                )
                return
        self.divide.setChecked(False)
        for r, entry in changes.items():
            self.editor.set_break(r, entry)
        if anchor:
            self.insert_anchor(*anchor)
        t = self.divisions
        i = next((row for row in range(t.rowCount()) if row not in self.division_rows), t.rowCount())
        if i == t.rowCount():
            t.insertRow(i)
        for col, value in enumerate((d.id, d.start, d.end)):
            t.setItem(i, col, QTableWidgetItem(value))
        self.pages.setCurrentIndex(1)
        t.setCurrentCell(i, 1)
        self.refresh()
