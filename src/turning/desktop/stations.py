"""Work-coordinate change and park assignments in project display units."""

from PySide6.QtWidgets import QGridLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from ..domain import Change, Point
from ..transfers import sites


class Positions(QVBoxLayout):
    def __init__(self, job, result):
        super().__init__()
        self.u = job.units
        self.entries = {}
        self.original = {}
        self.info = QLabel(
            "Manual changes use work coordinates for the active tool. Confirm the first tool and re-establish the stated position after each swap. Physical offsets and swap travel remain unverified."
        )
        self.info.setWordWrap(True)
        self.addWidget(self.info)
        self.grid = QGridLayout()
        self.grid.setColumnMinimumWidth(0, 220)
        self.addLayout(self.grid)
        for col, text in enumerate(("Position", f"X Ø ({self.u.value})", f"Z ({self.u.value})")):
            self.grid.addWidget(QLabel(text), 0, col)
        self.add("default", "Change default", job.change_position, "Unspecified")
        self.add("park", "Final park", job.park, "Off")
        self.saved = job.changes
        names = {o.id: f"{i}. {o.name}" for i, o in enumerate(job.operations, 1)}
        points = {}
        if result is not None and result.job == job:
            points = {s.key: None for _, s in sites(result)}
        points.update((c.key, c.position) for c in job.changes)
        for key, point in points.items():
            op, n, old, new = key
            self.add(
                key,
                f"{names.get(op, 'Removed operation')} · {n} · T{old} → T{new}",
                point,
                "Default",
            )
        note = QLabel(
            "Generate to list actual tool changes. Blank pairs inherit the default. Clear both fields to remove an override. A changed sequence may require new assignments."
        )
        note.setWordWrap(True)
        self.addWidget(note)
        if points:
            clear = QPushButton("Clear all overrides")
            clear.clicked.connect(self.clear_overrides)
            self.addWidget(clear)
        self.addStretch()

    def add(self, key, title, point, hint):
        row = self.grid.rowCount()
        label = QLabel(title)
        label.setWordWrap(True)
        self.grid.addWidget(label, row, 0)
        self.original[key] = point
        self.entries[key] = QLineEdit(), QLineEdit()
        for i, w in enumerate(self.entries[key]):
            if point is not None:
                w.setText(f"{self.u.display((2 * point.r, point.z)[i]):.14g}")
            w.setPlaceholderText(hint)
            w.setAccessibleName(title + (" X diameter" if i == 0 else " Z"))
            self.grid.addWidget(w, row, i + 1)

    def clear_overrides(self):
        for key, widgets in self.entries.items():
            if isinstance(key, tuple):
                for w in widgets:
                    w.clear()

    def point(self, key):
        x, z = (w.text().strip() for w in self.entries[key])
        if not x and not z:
            return None
        if not x or not z:
            raise ValueError("Provide both X diameter and Z, or clear both fields")
        old = self.original[key]

        def length(raw, source):
            if source is not None and raw == f"{self.u.display(source):.14g}":
                return source
            return self.u.mm(float(raw))

        return Point(length(z, old.z if old else None), length(x, 2 * old.r if old else None) / 2)

    def values(self):
        changes = tuple(
            Change(*key, p)
            for key in self.entries
            if isinstance(key, tuple) and (p := self.point(key)) is not None
        )
        return {
            "change_position": self.point("default"),
            "park": self.point("park"),
            "changes": self.saved if set(changes) == set(self.saved) else changes,
        }
