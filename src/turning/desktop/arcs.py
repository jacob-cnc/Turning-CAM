"""All candidate arcs share one screen scale. Qt is display only."""

from math import degrees

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QDialog, QGraphicsScene, QGraphicsView, QGridLayout, QPushButton

from .. import kernel as k
from .scene import path, xy


class Selector(QDialog):
    def __init__(self, parent, curves, u):
        super().__init__(parent)
        self.setWindowTitle("Select an incoming arc")
        self.choice = None
        self.views = []
        layout = QGridLayout(self)
        bounds = QRectF()
        for c in curves:
            bounds = bounds.united(path([c]).boundingRect())
        pad = 0.1 * max(bounds.width(), bounds.height())
        bounds = bounds.adjusted(-pad, -pad, pad, pad)
        for i, c in enumerate(curves):
            scene = QGraphicsScene(self)
            view = QGraphicsView(scene)
            view.setMinimumSize(310, 210)
            view.setRenderHint(QPainter.RenderHint.Antialiasing)
            for line, color, width in ((k.Curve(c.a, c.b), "#6e8499", 1), (c, "#61e6c9", 2.5)):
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
            btn = QPushButton(label)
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
