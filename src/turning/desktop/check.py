"""High contrast indicators for the dark editor, with native checkbox input."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QCheckBox, QLabel, QStyle, QStyleOptionButton


class Check(QCheckBox):
    """Keep Qt label layout, keyboard handling and accessibility on every platform."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / 20, rect.height() / 20)
        painter.setPen(
            QPen(
                QColor("#081522"),
                2.6,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawPolyline(QPolygonF([QPointF(5, 10), QPointF(8.5, 13.5), QPointF(15, 6.5)]))
        painter.end()


class CheckLabel(QLabel):
    """Use the form caption as an additional click target for its indicator."""

    def __init__(self, text, box):
        super().__init__()
        self.setBuddy(box)
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pressed = False

    def setText(self, text):
        super().setText(text)
        self.buddy().setAccessibleName(text)

    def mousePressEvent(self, event):
        self.pressed = event.button() == Qt.MouseButton.LeftButton
        if not self.pressed:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        clicked = self.pressed and event.button() == Qt.MouseButton.LeftButton
        self.pressed = False
        if not clicked:
            return super().mouseReleaseEvent(event)
        box = self.buddy()
        if self.rect().contains(event.position().toPoint()) and box.isEnabled():
            box.setFocus(Qt.FocusReason.MouseFocusReason)
            box.click()
