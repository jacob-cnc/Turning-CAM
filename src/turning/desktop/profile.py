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
from .scene import Preview, path, xy


class Drawing(Preview):
    vertex = Signal(int)
    crowded = Signal()

    def __init__(self):
        super().__init__()
        self.points = {}
        self.names = {}
        self.labels = {}
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def drawForeground(self, painter, rect):
        # Place readable IDs in viewport pixels after every zoom, pan or resize.
        painter.save()
        painter.resetTransform()
        self.labels = {}
        painter.setPen(QColor("#ffe2a8"))
        font = painter.fontMetrics()
        points = {i: self.mapFromScene(xy(p)) for i, p in self.points.items()}
        occupied = [QRectF(p.x() - 5, p.y() - 5, 10, 10) for p in points.values()]
        for i, text in self.names.items():
            p = points[i]
            if not self.viewport().rect().contains(p):
                continue
            w, h = font.horizontalAdvance(text) + 4, font.height() + 2
            for x, y in ((6, 5), (-w - 6, 5), (6, -h - 5), (-w - 6, -h - 5)):
                r = QRectF(p.x() + x, p.y() + y, w, h)
                if not self.viewport().rect().contains(r.toAlignedRect()) or any(
                    r.intersects(a) for a in occupied
                ):
                    continue
                painter.drawLine(
                    p.x(),
                    p.y(),
                    int(r.left() if x > 0 else r.right()),
                    int(r.top() if y > 0 else r.bottom()),
                )
                painter.fillRect(r, QColor("#dc0b151f"))
                painter.drawText(r, Qt.AlignmentFlag.AlignCenter, text)
                self.labels[i] = r
                occupied.append(r)
                break
        painter.restore()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            at = event.position().toPoint()
            hits = [
                row
                for row, p in self.points.items()
                if (self.mapFromScene(xy(p)) - at).manhattanLength() <= 10
            ]
            labels = [
                i
                for i, r in self.labels.items()
                if r.contains(event.position()) and i in self.points
            ]
            if labels:
                hits = labels
            if hits:
                if len(hits) > 1:
                    self.crowded.emit()
                else:
                    self.vertex.emit(hits[0])
                event.accept()
                return
        super().mousePressEvent(event)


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
            view.draw(path([c]), "#ffd383" if active else color, 3 if active else 1.7, z=1)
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
                view.names[i] = v.id if len(v.id) <= 9 else f"#{i + 1}"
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
            text += "\nClick a point to select its row. X diameter ↑    Z →"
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
