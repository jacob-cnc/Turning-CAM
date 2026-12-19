"""Interactive section for unpublished profile edits."""

from dataclasses import replace

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import kernel as k
from ..domain import Division, Profile, Role, uid
from ..geometry import incoming, resolve, stock_face
from .check import Check
from .scene import Preview, path, vertex_label, xy


class Drawing(Preview):
    vertex = Signal(int)

    def __init__(self):
        super().__init__()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def pick_vertex(self, key):
        self.vertex.emit(key)


class ProfilePreview(QWidget):
    def __init__(self, editor, job, read_profile, read_vertex):
        super().__init__()
        self.grid = editor.grid
        self.divisions = editor.divisions
        self.pages = editor.pages
        self.read_profile = read_profile
        self.read_vertex = read_vertex
        self.stock = stock_face(job.stock)
        self.units = job.units
        self.pending = None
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
        layout.addWidget(self.divide)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setMinimumHeight(46)
        layout.addWidget(self.message)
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

    def changed(self, *args):
        self.pending = None
        self.base = self.region = None
        self.view.points = {}
        self.view.names = {}
        self.view.labels = {}
        self.view.scene().clear()
        self.divide.setEnabled(False)
        self.divide.setChecked(False)
        self.message.setText("Checking section…")
        self.timer.start(120)

    def highlight(self, *args):
        if not self.timer.isActive():
            self.paint_section()

    def toggle(self, on):
        self.pending = None
        self.divide.setText("Cancel division" if on else "Pick division")
        if self.base:
            self.paint_section()

    def refresh(self):
        self.timer.stop()
        self.base = self.region = None
        self.error = ""
        self.rows = {}
        self.curves = {}
        try:
            self.base = self.read_profile()
            if len(self.base.vertices) < 3:
                raise ValueError("Enter at least three distinct vertices.")
            if not any(v.role == Role.CONTOUR for v in self.base.vertices):
                raise ValueError("Choose at least one contour edge.")
            self.region = resolve(self.base)
        except (ValueError, RuntimeError, OverflowError) as exc:
            self.error = str(exc)
        for i in range(self.grid.rowCount()):
            try:
                v = self.read_vertex(i)
                if v.point.r >= 0:
                    self.rows[i] = v
            except (ValueError, RuntimeError, OverflowError):
                continue
        if self.base:
            for i in self.rows:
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
        self.divide.setEnabled(
            self.region is not None and all(self.grid.item(i, 0).text().strip() for i in self.rows)
        )
        self.paint_section()

    def paint_section(self):
        view = self.view
        view.scene().clear()
        view.points = {i: v.point.zx for i, v in self.rows.items()}
        view.labels = {}
        view.names = {}
        if self.blank.isChecked():
            view.solid(self.stock, "#67859f", "#243749", -2)
        if self.region:
            for i, zone in enumerate(self.region.zones.values()):
                view.solid(zone, "#528383", ("#23485a", "#1e625d")[i % 2])
        for i, c in self.curves.items():
            active = self.pages.currentIndex() == 0 and i == self.grid.currentRow()
            color = "#61dfc6" if self.rows[i].role == Role.CONTOUR else "#92a9c4"
            view.draw(
                path([c]),
                "#ffd383" if active else color,
                3 if active else 1.7,
                z=1,
                boundary=self.rows[i].role == Role.BOUNDARY,
            )
        if self.base:
            pts = {v.id: v.point.zx for v in self.base.vertices}
            for i, d in enumerate(self.base.divisions):
                if d.start in pts and d.end in pts and abs(pts[d.start] - pts[d.end]) > k.EPS:
                    selected = self.pages.currentIndex() == 1 and i == self.divisions.currentRow()
                    view.draw(
                        path([k.Curve(pts[d.start], pts[d.end])]),
                        "#ffd383" if self.region else "#ff8585",
                        4 if selected else 2,
                        z=2,
                    )
        bounds = view.scene().itemsBoundingRect()
        for i, v in self.rows.items():
            color = QColor(
                "#ffbd64" if i == self.pending or i == self.grid.currentRow() else "#baf3eb"
            )
            dot = view.scene().addEllipse(-3, -3, 6, 6, QPen(color), QBrush(color))
            dot.setPos(xy(v.point.zx))
            dot.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            dot.setZValue(4)
            dot.setToolTip(v.id)
            p = xy(v.point.zx)
            bounds = bounds.united(QRectF(p, p).adjusted(-0.01, -0.01, 0.01, 0.01))
            if self.ids.isChecked():
                view.names[i] = vertex_label(i, v)
            elif not self.divide.isChecked() and i != self.grid.currentRow():
                dot.hide()
        pad = 0.1 * max(bounds.width(), bounds.height(), 0.1)
        view.bounds = bounds.adjusted(-pad, -pad, pad, pad)
        view.scene().setSceneRect(view.bounds.adjusted(-pad * 5, -pad * 5, pad * 5, pad * 5))
        if view.auto:
            view.fit()
        if self.divide.isChecked():
            text = (
                "Pick the first vertex."
                if self.pending is None
                else f"From {self.rows[self.pending].id}. Pick the other vertex."
            )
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
        self.message.setText(text)

    def pick(self, row):
        if row not in self.rows or self.timer.isActive():
            return
        if not self.divide.isChecked():
            self.pages.setCurrentIndex(0)
            self.grid.setCurrentCell(row, 1)
            self.grid.selectRow(row)
            return
        if self.pending is None:
            self.pending = row
            self.paint_section()
            return
        d = Division(self.rows[self.pending].id, self.rows[row].id, uid())
        try:
            resolve(replace(self.base, divisions=(*self.base.divisions, d)))
        except (ValueError, RuntimeError) as exc:
            self.message.setText(f"{exc}. Pick another endpoint or cancel.")
            return
        self.divide.setChecked(False)
        t = self.divisions
        i = t.rowCount()
        t.insertRow(i)
        for col, value in enumerate((d.id, d.start, d.end)):
            t.setItem(i, col, QTableWidgetItem(value))
        self.pages.setCurrentIndex(1)
        t.setCurrentCell(i, 1)
        self.refresh()
