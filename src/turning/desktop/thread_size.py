"""Explicit, reversible calculator for ideal axial thread sections."""

from dataclasses import replace
from itertools import pairwise

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..domain import FormType
from ..thread_form import Flats, basic_flats, from_flats, label, section_note, widths
from ..threading import check


class Section(QWidget):
    def __init__(self, internal):
        super().__init__()
        self.internal = internal
        self.spec = None
        self.setMinimumHeight(134)
        self.setAccessibleName("One pitch at the usable start, with taper removed")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#121e27"))
        if not self.spec:
            p.end()
            return
        t = self.spec
        flats = widths(t, self.internal)
        scale = min((self.width() - 125) / t.pitch, (self.height() - 44) / t.depth)
        x = self.width() * 0.5
        y = self.height() * 0.5
        d = scale * t.depth * (-1 if self.internal else 1)
        top, bottom = y - d / 2, y + d / 2
        pitch = top + scale * (t.diameter - t.pitch_diameter) / 2
        a, b, c = (v * scale / 2 for v in (t.pitch, flats.crest, flats.root))
        points = [
            QPointF(x + dx, h)
            for dx, h in [
                (-a, top),
                (-a + b, top),
                (-c, bottom),
                (c, bottom),
                (a - b, top),
                (a, top),
            ]
        ]
        p.setPen(QPen(QColor("#76d9d2"), 1.3, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(10, pitch), QPointF(self.width() - 10, pitch))
        p.setPen(QPen(QColor("#f7c96c"), 2.5))
        for left, right in pairwise(points):
            p.drawLine(left, right)
        p.drawText(QPointF(x - a - 48, top + 4), "Crest")
        p.drawText(QPointF(x - 16, bottom + (17 if d > 0 else -7)), "Root")
        p.setPen(QColor("#76d9d2"))
        p.drawText(QPointF(self.width() - 55, pitch - 5), "Pitch Ø")
        p.end()


class ThreadSize(QDialog):
    def __init__(self, parent, t, internal, u, tool=None):
        super().__init__(parent)
        self.setWindowTitle("Calculate thread dimensions")
        self.setMinimumWidth(465)
        self.spec = t
        self.tool = tool
        self.internal = internal
        self.units = u
        self.candidate = None
        layout = QVBoxLayout(self)
        side = "ID" if internal else "OD"
        layout.addWidget(
            QLabel(
                f"{side}   {t.form.value}   {t.angle:g}°   Pitch {u.display(t.pitch):.9g} {u.value}   Start Z{u.display(t.z_start):.9g}"
            )
        )
        self.view = Section(internal)
        layout.addWidget(self.view)
        fields = QFormLayout()
        layout.addLayout(fields)
        self.fields = fields
        self.mode = QComboBox()
        self.mode.addItems(["Crest Ø at start", "Major Ø at start", "Pitch Ø at reference Z"])
        if t.form == FormType.NPT:
            self.mode.setCurrentIndex(2)
        fields.addRow("Known dimension", self.mode)
        self.entries = {}
        self.originals = {}

        def add(key, title, value):
            w = QLineEdit()
            self.entries[key] = w
            self.set_dimension(key, value)
            fields.addRow(f"{title} ({u.value})", w)
            w.textChanged.connect(self.refresh)

        add("crest", "Crest Ø", t.diameter)
        add("major", "Major Ø", t.diameter + 2 * t.depth if internal else t.diameter)
        add("pitch", "Reference pitch Ø", t.pitch_diameter)
        add("z", "Reference Z", t.z_start)
        try:
            current = widths(t, internal)
        except ValueError:
            current = None
        add("top", "Axial crest flat", current.crest if current else None)
        add("bottom", "Axial root flat", current.root if current else None)
        self.basic = QPushButton("Fill basic flats")
        self.basic.setVisible(t.form != FormType.CUSTOM)
        self.basic.clicked.connect(self.fill_basic)
        fields.addRow(self.basic)
        self.result_text = QLabel()
        self.result_text.setWordWrap(True)
        self.result_text.setMinimumHeight(60)
        layout.addWidget(self.result_text)
        self.section_note = QLabel()
        self.section_note.setWordWrap(True)
        self.section_note.setVisible(tool is not None)
        layout.addWidget(self.section_note)
        note = QLabel(
            "Ideal axial section with taper removed. Verify fit, tolerances, tool profile and gauge data independently."
            + (
                " Use a physical diameter, never nominal pipe size."
                if t.form == FormType.NPT
                else ""
            )
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.apply = box.button(QDialogButtonBox.StandardButton.Ok)
        self.apply.setText("Use dimensions")
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        layout.addWidget(box)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def set_dimension(self, key, value):
        text = "" if value is None else f"{self.units.display(value):.10g}"
        self.originals[key] = (text, value)
        self.entries[key].setText(text)

    def fill_basic(self):
        try:
            flats = basic_flats(self.spec.form, self.spec.pitch, self.internal)
        except ValueError as e:
            self.result_text.setText(str(e))
            return
        for key, value in (("top", flats.crest), ("bottom", flats.root)):
            self.set_dimension(key, value)
        self.refresh()

    def refresh(self):
        for i, key in enumerate(("crest", "major", "pitch", "z")):
            self.fields.setRowVisible(self.entries[key], self.mode.currentIndex() == min(i, 2))
        u = self.units

        def read(key):
            raw = self.entries[key].text().strip()
            original, value = self.originals[key]
            if value is not None and raw == original:
                return value
            try:
                return u.mm(float(raw))
            except ValueError as exc:
                raise ValueError("Enter a finite number for each visible dimension.") from exc

        self.candidate = None
        try:
            t = self.spec
            mode = self.mode.currentIndex()
            if mode == 0:
                t = replace(t, diameter=read("crest"))
            t = from_flats(
                t,
                self.internal,
                Flats(read("top"), read("bottom")),
                major=read("major") if mode == 1 else None,
                pitch_at=(read("z"), read("pitch")) if mode == 2 else None,
            )
            check(t, self.internal)
            self.candidate = t
            root = t.diameter + (2 if self.internal else -2) * t.depth
            self.result_text.setText(
                f"{label(t, self.internal)} at usable start ({u.value})\nCrest Ø{u.display(t.diameter):.9g}    Pitch Ø{u.display(t.pitch_diameter):.9g}\nRoot Ø{u.display(root):.9g}    Radial depth {u.display(t.depth):.9g}"
            )
        except (ValueError, ArithmeticError) as e:
            self.result_text.setText(str(e))
        self.apply.setEnabled(self.candidate is not None)
        self.section_note.setText(
            section_note(self.candidate, self.internal, self.tool, u)
            if self.candidate and self.tool
            else ""
        )
        self.view.spec = self.candidate
        self.view.update()
