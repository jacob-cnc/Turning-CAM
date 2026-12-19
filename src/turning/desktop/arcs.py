"""All candidate arcs share one screen scale. Qt is display only."""

from math import degrees

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QDialog, QGraphicsScene, QGraphicsView, QGridLayout, QPushButton

from .. import kernel as k
from .scene import path, xy


class Thumbnail(QGraphicsView):
    picked = Signal()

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
            view.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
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
            label = f"{'CW' if c.sweep < 0 else 'CCW'}  {abs(degrees(c.sweep)):.2f}°   •   center Ø{u.display(2 * c.center.imag):.5g}  Z{u.display(c.center.real):.5g}"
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
