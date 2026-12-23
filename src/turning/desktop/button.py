"""Button insert productivity in physical Z and X, independent of Q."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget

from ..tooling import ARC_NAMES
from .check import Check


class Dial(QWidget):
    def __init__(self, checks):
        super().__init__()
        self.checks = checks
        self.setFixedSize(120, 120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Toggle a quadrant. +X points down and +Z points right.")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            x, y = event.position().x() - 60, event.position().y() - 60
            if 6 < abs(complex(x, y)) <= 60 and x and y:
                i = (0 if x > 0 else 1) if y > 0 else (3 if x > 0 else 2)
                self.checks[i].toggle()
            event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#577183"), 1))
        p.drawLine(0, 60, 120, 60)
        p.drawLine(60, 0, 60, 120)
        for i, box in enumerate(self.checks):
            active = box.isChecked()
            color = QColor("#ffc775" if active else "#637484")
            p.setPen(QPen(color, 9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawArc(QRectF(9, 9, 102, 102), -16 * (90 * i + 2), -16 * 86)
        p.end()


class ButtonArcs(QWidget):
    def __init__(self, mask):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.boxes = [Check(label) for label in ARC_NAMES]
        self.dial = Dial(self.boxes)
        grid.addWidget(self.dial, 0, 1, 2, 1)
        for i, box in enumerate(self.boxes):
            box.setChecked(bool(mask & (1 << i)))
            box.toggled.connect(self.dial.update)
            grid.addWidget(box, int(i < 2), 2 if i in (0, 3) else 0)
        note = QLabel("Gold arcs may cut. Gray arcs must clear stock. Q changes the datum only.")
        note.setWordWrap(True)
        grid.addWidget(note, 2, 0, 1, 3)

    def value(self):
        return sum(1 << i for i, box in enumerate(self.boxes) if box.isChecked())
