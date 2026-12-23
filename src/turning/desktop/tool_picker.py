"""Geometry-only picker shared by the project editor and controller display."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

SAVED = Path.home() / ".local/share/turning-cam/library"


class ToolPicker(QDialog):
    def __init__(self, parent, entries, message, *, project=False):
        super().__init__(parent)
        self.setWindowTitle("Add tool")
        self.resize(880, 620)
        self.entries = entries
        self.create = False
        self.selected = None
        layout = QVBoxLayout(self)
        heading = QLabel("Tool library")
        heading.setStyleSheet("font-size:22px;font-weight:600")
        layout.addWidget(heading)
        note = QLabel(message)
        note.setTextFormat(Qt.PlainText)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Find a tool by number, name or type")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        grid = self.grid = QTableWidget(len(entries), 5)
        grid.setHorizontalHeaderLabels(["Tool", "Name", "Type", "Library", "Status"])
        grid.setSelectionBehavior(QAbstractItemView.SelectRows)
        grid.setSelectionMode(QAbstractItemView.SingleSelection)
        grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        grid.verticalHeader().hide()
        grid.verticalHeader().setDefaultSectionSize(34)
        grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        grid.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for row, (tool, origin, status) in enumerate(entries):
            kind = getattr(tool.kind, "value", tool.kind).replace("_", " ")
            for col, value in enumerate((f"T{tool.number:02}", tool.name, kind, origin, status)):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                grid.setItem(row, col, item)
        layout.addWidget(grid, 1)
        self.info = QLabel()
        self.info.setTextFormat(Qt.PlainText)
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.new = QPushButton("Create new tool…")
        self.new.clicked.connect(self.start_new)
        actions.addWidget(self.new)
        actions.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.use = QPushButton()
        self.use.setDefault(True)
        self.use.clicked.connect(self.choose)
        actions.addWidget(self.use)
        self.project = project
        grid.currentCellChanged.connect(self.details)
        grid.cellDoubleClicked.connect(self.choose)
        self.search.textChanged.connect(self.filter)
        self.filter("")
        self.search.setFocus()

    def filter(self, text):
        first = None
        for i in range(len(self.entries)):
            name = " ".join(self.grid.item(i, j).text() for j in range(4))
            match = text.strip().casefold() in name.casefold()
            self.grid.setRowHidden(i, not match)
            if match and first is None:
                first = i
        self.grid.setCurrentCell(-1 if first is None else first, 0)
        self.details()

    def details(self, *_):
        i = self.grid.currentRow()
        valid = i >= 0 and not self.grid.isRowHidden(i)
        self.use.setEnabled(valid)
        self.use.setText("Add to project" if self.project else "Select tool")
        if not valid:
            self.info.setText("No matching tools")
            return
        t, origin, status = self.entries[i]
        if self.project and status == "In project":
            self.use.setText("Show in project")
        elif self.project and status == "Number in use":
            self.use.setText("Choose number…")
        elif not self.project and origin == "Saved":
            self.use.setText("Review assignment…")
        dimension = f"Ø {t.width:g} mm" if not t.nose else f"Nose R{t.nose:g} mm"
        if getattr(t, "shoulder_to_tip", 0):
            dimension += f" · Z shoulder to tip {t.shoulder_to_tip:g} mm"
        self.info.setText(f"T{t.number:02}   {t.name}     ·     {dimension}     ·     Q{t.q}")

    def choose(self, *_):
        if self.use.isEnabled():
            self.selected = self.entries[self.grid.currentRow()]
            self.accept()

    def start_new(self):
        self.create = True
        self.accept()
