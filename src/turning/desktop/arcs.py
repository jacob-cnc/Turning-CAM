"""All candidate arcs share one screen scale. Qt is display only."""

from math import degrees, isfinite

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
)

from .. import kernel as k
from .scene import path, xy


class Thumbnail(QGraphicsView):
    picked = Signal()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.sceneRect().isEmpty():
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.picked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class Selector(QDialog):
    def __init__(self, parent, curves, u, *, titles=(), neighbors=()):
        super().__init__(parent)
        self.setWindowTitle("Select an incoming arc")
        self.choice = None
        self.views = []
        layout = QGridLayout(self)
        bounds = QRectF()
        for c in (*curves, *neighbors):
            bounds = bounds.united(path([c]).boundingRect())
        pad = 0.1 * max(bounds.width(), bounds.height())
        bounds = bounds.adjusted(-pad, -pad, pad, pad)
        for i, c in enumerate(curves):
            scene = QGraphicsScene(self)
            view = Thumbnail(scene)
            view.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            view.picked.connect(lambda curve=c: self.pick(curve))
            view.setMinimumSize(310, 210)
            view.setRenderHint(QPainter.RenderHint.Antialiasing)
            context = [(edge, "#a2bacd", 1.6) for edge in neighbors]
            for line, color, width in (
                *context,
                (k.Curve(c.a, c.b), "#6e8499", 1),
                (c, "#61e6c9", 2.5),
            ):
                pen = QPen(QColor(color))
                pen.setWidthF(pad * width / 17)
                scene.addPath(path([line]), pen)
            for v, color in ((c.a, "#ffca6e"), (c.b, "#f4f8ff")):
                p = xy(v)
                r = pad * 0.20
                scene.addEllipse(
                    p.x() - r, p.y() - r, 2 * r, 2 * r, QPen(Qt.PenStyle.NoPen), QColor(color)
                )
            view.setSceneRect(bounds)
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.views.append((view, bounds))
            row, col = divmod(i, 2)
            layout.addWidget(view, row * 2, col)
            label = f"{'G2' if c.sweep < 0 else 'G3'}  {abs(degrees(c.sweep)):.2f}°   •   center Ø{u.display(2 * c.center.imag):.5g}  Z{u.display(c.center.real):.5g}"
            if titles:
                self.setWindowTitle("Select tangency · gold start to white end")
                label = f"{titles[i]}   R{u.display(abs(c.a - c.center)):.7g} {u.value}\n{label}"
            btn = QPushButton(label)
            view.setAccessibleName(label)
            view.setToolTip(label)
            btn.clicked.connect(lambda checked=False, curve=c: self.pick(curve))
            layout.addWidget(btn, row * 2 + 1, col)

    def pick(self, c):
        self.choice = c
        self.accept()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.fit)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.fit)

    def fit(self):
        for view, rect in self.views:
            view.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)


class QuadrantButton(QPushButton):
    def __init__(self, z, x):
        super().__init__()
        self.z, self.x = z, x
        self.along_x = False
        self.setMinimumSize(96, 78)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setToolTip("Gold start · white endpoint")

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        r = min(self.width(), self.height()) / 2 - 11
        painter.setPen(QPen(QColor("#627990"), 1))
        painter.drawEllipse(QRectF(-r, -r, 2 * r, 2 * r))
        painter.drawLine(-int(r), 0, int(r), 0)
        painter.drawLine(0, -int(r), 0, int(r))
        start = 0 if self.z > 0 else 180
        painter.setPen(QPen(QColor("#66f8d5" if self.isChecked() else "#a7cbdf"), 3))
        painter.drawArc(QRectF(-r, -r, 2 * r, 2 * r), 16 * start, -16 * 90 * self.x * self.z)
        for horizontal in (True, False):
            color = "#ffca6e" if horizontal == self.along_x else "#ffffff"
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawEllipse(
                QRectF(
                    (self.z * r if horizontal else 0) - 4,
                    (0 if horizontal else self.x * r) - 4,
                    8,
                    8,
                )
            )
        painter.end()


class Quarter(QDialog):
    """A quadrant and incoming tangent determine the center and missing endpoint."""

    def __init__(self, parent, start, units, previous_end=None):
        super().__init__(parent)
        self.setWindowTitle("Quarter arc · X+ down")
        self.start, self.units = start, units
        self.choice = None
        self.previous_end = previous_end
        self.signs = None
        layout = QGridLayout(self)
        layout.addWidget(QLabel("Start  " + self.coords(start)), 0, 0, 1, 2)
        self.radius = QLineEdit()
        self.radius.setPlaceholderText(f"Physical radius ({units.value})")
        layout.addWidget(self.radius, 1, 0)
        self.tangent = QComboBox()
        self.tangent.addItems(["Start along Z", "Start along X"])
        layout.addWidget(self.tangent, 1, 1)
        layout.addWidget(QLabel("Gold start to white end   ·   Z →   X ↓"), 2, 0, 1, 2)
        self.buttons = {}
        for col, z in enumerate((-1, 1)):
            for row, x in enumerate((-1, 1)):
                button = QuadrantButton(z, x)
                button.setAccessibleName(f"Z{z:+} X{x:+} quadrant")
                button.setCheckable(True)
                button.setAutoDefault(False)
                button.clicked.connect(lambda checked=False, s=(z, x): self.select(s))
                layout.addWidget(button, row + 3, col)
                self.buttons[z, x] = button
        self.note = QLabel()
        self.note.setMinimumHeight(64)
        layout.addWidget(self.note, 5, 0, 1, 2)
        self.apply = QPushButton("Apply arc")
        self.apply.clicked.connect(self.accept)
        layout.addWidget(self.apply, 6, 0, 1, 2)
        self.tangent.currentIndexChanged.connect(self.refresh)
        self.radius.textChanged.connect(self.refresh)
        self.refresh()

    def coords(self, p):
        return f"X Ø{self.units.display(2 * p.imag):.10g}   Z{self.units.display(p.real):.10g}"

    def select(self, signs):
        self.signs = signs
        for key, b in self.buttons.items():
            b.setChecked(key == signs)
        self.refresh()

    def refresh(self, *_):
        self.choice = None
        for b in self.buttons.values():
            b.along_x = bool(self.tangent.currentIndex())
            b.update()
        self.apply.setEnabled(False)
        self.apply.setText("Apply arc")
        try:
            r = self.units.mm(float(self.radius.text()))
            if not isfinite(r) or r <= k.EPS:
                raise ValueError
        except (ValueError, OverflowError):
            self.note.setText("Enter a positive radius.")
            return
        if not self.signs:
            self.note.setText("Choose a quadrant.")
            return
        z, x = self.signs
        a, b = 1j * x * r, z * r
        if self.tangent.currentIndex():
            a, b = b, a
        center = self.start - a
        end = center + b
        if end.imag < 0:
            self.note.setText("Endpoint crosses the centerline. Choose another quadrant or radius.")
            return
        try:
            self.choice = k.Curve.arc(self.start, end, center, (a.conjugate() * b).imag < 0)
        except (ValueError, RuntimeError, OverflowError) as exc:
            self.note.setText(str(exc))
            return
        self.note.setText(
            f"End  {self.coords(end)}\nCenter  {self.coords(center)}   ·   {'G2' if self.choice.sweep < 0 else 'G3'}"
        )
        if self.previous_end is not None and abs(end - self.previous_end) > k.EPS:
            self.apply.setText("Replace endpoint and apply arc")
        self.apply.setEnabled(True)


class RadiusSelector(QDialog):
    """Choose a bulge and radius without moving either authored vertex."""

    def __init__(self, parent, start, end, units, current=None):
        super().__init__(parent)
        from ..geometry import bounded_radius_min

        self.start, self.end, self.units = start, end, units
        self.minimum = bounded_radius_min(start, end)
        self.choice = None
        self.setWindowTitle(f"Arc by radius · {units.value}")
        layout = QGridLayout(self)
        self.radius = QLineEdit()
        layout.addWidget(QLabel("Radius"), 0, 0)
        layout.addWidget(self.radius, 0, 1)
        self.reset = QPushButton(f"Use minimum   {units.display(self.minimum):.12g}")
        self.reset.setAutoDefault(False)
        self.reset.clicked.connect(lambda: self.load(self.minimum))
        layout.addWidget(self.reset, 0, 2, 1, 2)

        def label(point):
            return f"XØ {units.display(2 * point.imag):.10g}   Z {units.display(point.real):.10g}"

        layout.addWidget(
            QLabel(f"Start   {label(start)}       →       End   {label(end)}"), 1, 0, 1, 4
        )
        self.note = QLabel()
        layout.addWidget(self.note, 2, 0, 1, 4)
        self.views = []
        self.buttons = []
        self.rect = QRectF(xy(start), xy(end)).normalized()
        self.pad = max(self.rect.width(), self.rect.height()) * 0.11
        for i in range(2):
            view = Thumbnail(QGraphicsScene(self))
            view.setMinimumSize(290, 220)
            view.setRenderHint(QPainter.RenderHint.Antialiasing)
            view.setBackgroundBrush(QColor("#0b151f"))
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            view.picked.connect(lambda i=i: self.pick(i))
            self.views.append(view)
            layout.addWidget(view, 3, i * 2, 1, 2)
            button = QPushButton()
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False, i=i: self.pick(i))
            self.buttons.append(button)
            layout.addWidget(button, 4, i * 2, 1, 2)
        self.radius.textChanged.connect(self.refresh)
        self.load(max(current or 0, self.minimum))
        self.radius.selectAll()
        self.resize(740, 400)

    def load(self, radius):
        self.original = radius
        self.initial = f"{self.units.display(radius):.12g}"
        self.radius.setText(self.initial)
        self.refresh()

    def refresh(self, *_):
        from ..geometry import bounded_arcs

        self.curves = ()
        raw = self.radius.text().strip()
        try:
            radius = self.original if raw == self.initial else self.units.mm(float(raw))
            self.curves = bounded_arcs(self.start, self.end, radius)
            self.note.setText(
                "Choose a side. Dashed lines show X and Z limits. Larger radii give shallower arcs."
            )
        except (ValueError, RuntimeError, OverflowError):
            self.note.setText(
                f"Enter R ≥ {self.units.display(self.minimum):.12g} {self.units.value} to stay inside the endpoints."
            )
        for i, (view, btn) in enumerate(zip(self.views, self.buttons, strict=True)):
            scene = view.scene()
            scene.clear()
            p = self.pad
            rect = self.rect.adjusted(-p, -p, p, p)
            scene.setSceneRect(rect)
            pen = QPen(QColor("#d58977"))
            pen.setStyle(Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            scene.addRect(self.rect, pen)
            btn.setEnabled(bool(self.curves))
            btn.setText(("G2", "G3")[i])
            if self.curves:
                c = self.curves[i]
                pen = QPen(QColor("#61e6c9"))
                pen.setWidthF(2.6)
                pen.setCosmetic(True)
                scene.addPath(path([c]), pen)
                btn.setText(f"G{i + 2}    ·    {abs(degrees(c.sweep)):.4g}°")
            for point, color in ((self.start, "#ffca6e"), (self.end, "#ffffff")):
                scene.addEllipse(
                    QRectF(xy(point), xy(point)).adjusted(-p * 0.17, -p * 0.17, p * 0.17, p * 0.17),
                    QPen(Qt.PenStyle.NoPen),
                    QColor(color),
                )
            view.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def pick(self, i):
        if self.curves:
            self.choice = self.curves[i]
            self.accept()
