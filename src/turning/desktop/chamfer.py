"""Equal-distance chamfers. The Max action keeps both original edges present."""

from math import floor

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
)

from ..domain import CornerBreak, Units
from ..geometry import incoming, resolve
from .corners import expand


class Chamfer(QDialog):
    def __init__(self, parent, profile, row, entries, key, units, opened):
        super().__init__(parent)
        self.setWindowTitle("Chamfer")
        self.setMinimumWidth(425)
        self.profile, self.row, self.key, self.units, self.opened = profile, row, key, units, opened
        self.entries = dict(entries)
        old = self.entries.pop(row, None)
        self.tip = profile.vertices[row]
        self.result_entry = None
        self.anchor = QComboBox()
        self.anchor.addItems(["Start of chamfer", "End of chamfer"])
        self.anchor.setCurrentIndex(int(bool(old and old[1].attach_end)))
        linked = any(self.tip.id in (d.start, d.end) for d in profile.divisions)
        layout = QFormLayout(self)
        self.value = QLineEdit(f"{units.display(old[1].size if old else 0.25):.12g}")
        self.value.selectAll()
        self.maximum = QPushButton("Max")
        self.maximum.setAutoDefault(False)
        self.maximum.clicked.connect(self.fill_max)
        controls = QHBoxLayout()
        controls.addWidget(self.value)
        controls.addWidget(self.maximum)
        layout.addRow(f"Along each edge ({units.value})", controls)
        if linked:
            layout.addRow("Attach divisions at", self.anchor)
        else:
            self.anchor.hide()
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        bare = expand(profile, self.entries)
        i = next(i for i, v in enumerate(bare.vertices) if v.id == self.tip.id)
        a, b = incoming(bare, i), incoming(bare, (i + 1) % len(bare.vertices))
        self.limit = min(a.length, b.length)
        side = (
            "Incoming edge"
            if a.length < b.length
            else "Outgoing edge"
            if a.length > b.length
            else "Both edges"
        )
        self.step = 0.00001 if units == Units.IN else 0.0001
        self.description = (
            f"{side} at {self.tip.id} · {units.display(self.limit):.9g} {units.value} available. "
            f"Max keeps at least {self.step:.6f}".rstrip("0")
            + f" {units.value} on both edges."
        )
        if opened:
            self.description += " Close Wire to check the full profile and divisions."
        self.note.setText(self.description)
        layout.addRow(self.note)
        self.value.textEdited.connect(lambda: self.note.setText(self.description))
        self.anchor.currentIndexChanged.connect(lambda: self.note.setText(self.description))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def candidate(self, size):
        entry = (
            self.key,
            CornerBreak(
                self.tip.point, self.units.mm(size), False, bool(self.anchor.currentIndex())
            ),
        )
        q = expand(self.profile, {**self.entries, self.row: entry})
        if not self.opened:
            resolve(q)
        return entry

    def fill_max(self):
        # Try the adjacent-edge limit first. If other geometry interferes,
        # bracket a feasible size and always recheck the actual entered value.
        high = floor(self.units.display(self.limit) / self.step + 1e-9) - 1
        low = 0
        trial = high
        while low < trial:
            try:
                self.candidate(round(trial * self.step, 8))
            except (ValueError, RuntimeError, OverflowError):
                high = trial - 1
            else:
                low = trial
            trial = (low + high + 1) // 2
        if not low:
            self.note.setText("No valid size found. Check the two edges and division endpoints.")
            return
        self.value.setText(f"{low * self.step:.8f}".rstrip("0").rstrip("."))
        self.note.setText(self.description)
        self.value.selectAll()

    def accept(self):
        try:
            self.result_entry = self.candidate(float(self.value.text()))
        except (ValueError, RuntimeError, OverflowError) as exc:
            self.note.setText(
                f"Cannot apply chamfer at {self.tip.id}. {exc}. Check the size and division endpoints."
            )
            return
        super().accept()
