"""Explicit additive transfers between project definitions and offline snapshots."""

from dataclasses import fields

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..catalog import changed_fields, reconcile_append, status, tool_fields, transfer
from ..domain import Tool


def field_value(tool, key, u, precision=7):
    if tool is None:
        return "—"
    if key not in tool_fields(tool.kind):
        return "—"
    value = getattr(tool, key)
    if value is None:
        return "unset"
    if key == "cutting_arcs":
        from ..tooling import arc_names

        return arc_names(value)
    if key in {"included", "tip_angle", "mount"}:
        return f"{value:.{precision}g}°"
    if key in {"kind", "q", "name"}:
        return str(value)
    if key in ("lateral", "tap_left"):
        return "Yes" if value else "No"
    return f"{u.display(value):.{precision}g} {u.value}"


def table(headers):
    w = QTableWidget(0, len(headers))
    w.setHorizontalHeaderLabels(headers)
    w.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    w.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    w.verticalHeader().hide()
    w.verticalHeader().setDefaultSectionSize(36)
    w.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return w


class Destination(QLineEdit):
    def __init__(self, table, row):
        super().__init__()
        self.table = table
        self.row = row

    def focusInEvent(self, event):
        self.table.setCurrentCell(self.row, 0)
        super().focusInEvent(event)


class Exchange(QDialog):
    def __init__(self, parent, job, snapshot=(), *, outgoing=False, incoming=None):
        super().__init__(parent)
        self.job = job
        self.incoming = incoming
        self.outgoing = outgoing
        self.destination = snapshot if outgoing else job.tools
        self.sources = job.tools if outgoing else snapshot
        if incoming:
            self.sources = tuple(t for t in incoming.tools if status(job.tools, t) == "occupied")
        self.sources = sorted(self.sources, key=lambda t: t.number)
        start, end = (
            ("Project", "Snapshot")
            if outgoing
            else ("Incoming" if incoming else "Snapshot", "Project")
        )
        self.setWindowTitle(
            "Resolve append conflicts" if incoming else f"{start} → {end}   ·   geometry only"
        )
        self.resize(880, 550)
        layout = QVBoxLayout(self)
        explanation = (
            "Enter a free T number for every incoming conflict. Roughing and finishing references follow the new numbers."
            if incoming
            else "Enter a free destination number to add a tool. Leave blank to skip. Existing definitions stay in place."
        )
        if incoming and any(op.block for op in incoming.operations):
            explanation += (
                " Review handwritten blocks separately. Their T words will remain unchanged."
            )
        message = QLabel(explanation)
        message.setWordWrap(True)
        layout.addWidget(message)
        split = QSplitter()
        layout.addWidget(split, 1)
        self.rows = table([start, "At same T", f"{end} T"])
        self.rows.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in (1, 2):
            self.rows.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)
            self.rows.setColumnWidth(i, 104)
        self.details = table(["Field", start, end])
        split.addWidget(self.rows)
        split.addWidget(self.details)
        split.setSizes([410, 450])
        self.rows.setRowCount(len(self.sources))
        self.numbers = {}
        self.rows.currentCellChanged.connect(self.show_tool)
        for i, t in enumerate(self.sources):
            state = status(self.destination, t)
            title = QTableWidgetItem(f"T{t.number}   {t.name}")
            title.setToolTip(title.text())
            self.rows.setItem(i, 0, title)
            item = QTableWidgetItem(
                {"available": "Free", "occupied": "Differs", "same": "Matches"}[state]
            )
            if state == "occupied":
                item.setForeground(QColor("#ffc775"))
            self.rows.setItem(i, 1, item)
            entry = Destination(self.rows, i)
            entry.setPlaceholderText("Required" if incoming else "Skip")
            entry.setAccessibleName(f"Destination number for T{t.number}")
            entry.textChanged.connect(self.check)
            self.rows.setCellWidget(i, 2, entry)
            self.numbers[t.number] = entry
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        if not incoming:
            fill = QPushButton("Fill free numbers")
            fill.clicked.connect(self.fill)
            buttons.addWidget(fill)
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.confirm = QPushButton(
            "Append project"
            if incoming
            else ("Save new snapshot…" if outgoing else "Add to project")
        )
        self.confirm.clicked.connect(self.accept)
        buttons.addWidget(self.confirm)
        self.rows.setCurrentCell(0, 0)
        self.check()

    def show_tool(self, i, *_args):
        if i < 0:
            return
        source = self.sources[i]
        local = next((t for t in self.destination if t.number == source.number), None)
        changed = changed_fields(source, local) if local else ()
        visible = tool_fields(source.kind) | set(changed)
        if local:
            visible.update(tool_fields(local.kind))
        keys = [f.name for f in fields(Tool) if f.name != "number" and f.name in visible]
        labels = {
            "nose": "Nose radius",
            "shoulder_to_tip": "Z shoulder to tip",
            "mount": "Mount angle",
            "included": "Included angle",
            "primary": "Primary length",
            "secondary": "Secondary length",
            "q": "Q orientation",
            "ic": "Inscribed circle Ø",
            "bar_diameter": "Bar Ø",
            "projection": "Bar setback",
            "width": "Width / drill Ø",
        }
        self.details.setRowCount(len(keys))
        for row, key in enumerate(sorted(keys, key=lambda k: k not in changed)):
            values = [field_value(t, key, self.job.units) for t in (source, local)]
            if key in changed and values[0] == values[1]:
                values = [field_value(t, key, self.job.units, 17) for t in (source, local)]
            for col, value in enumerate(
                [labels.get(key, key.replace("_", " ").capitalize()), *values]
            ):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if key in changed:
                    item.setForeground(QColor("#ffc775"))
                self.details.setItem(row, col, item)
        self.details.scrollToTop()

    def fill(self):
        for t in self.sources:
            field = self.numbers[t.number]
            if not field.text().strip() and status(self.destination, t) == "available":
                field.setText(str(t.number))

    def check(self, *_args):
        try:
            mapping = {}
            for n, field in self.numbers.items():
                value = field.text().strip()
                if value:
                    if not value.isascii() or not value.isdecimal():
                        raise ValueError(f"T{n} needs a positive number without a T prefix")
                    mapping[n] = int(value)
            if not mapping:
                raise ValueError("Enter destination numbers to continue.")
            if self.incoming:
                self.result_data = reconcile_append(self.job, self.incoming, mapping)
            else:
                self.result_data = transfer(self.destination, self.sources, mapping)
        except (ValueError, RuntimeError) as exc:
            self.result_data = None
            self.confirm.setEnabled(False)
            self.note.setText(str(exc))
        else:
            self.confirm.setEnabled(True)
            self.note.setText("   ·   ".join(f"T{k} → T{v}" for k, v in mapping.items()))
