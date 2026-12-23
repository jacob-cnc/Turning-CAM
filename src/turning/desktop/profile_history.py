"""Local undo for draft wires, including incomplete coordinates and exact geometry."""

from dataclasses import dataclass, field

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import QPushButton, QTableWidgetItem


@dataclass(frozen=True)
class Draft:
    name: str
    opened: bool
    tables: tuple
    page: int = field(compare=False)
    selection: tuple = field(compare=False)


def cells(table):
    def cell(i, j):
        item = table.item(i, j)
        return item.text(), item.data(Qt.ItemDataRole.UserRole), item.toolTip(), item.flags()

    return tuple(
        tuple(cell(i, j) for j in range(table.columnCount())) for i in range(table.rowCount())
    )


class ProfileHistory:
    def __init__(self, editor, name, bar, show_arc):
        self.editor = editor
        self.name = name
        self.show_arc = show_arc
        self.tables = editor.grid, editor.divisions
        self.busy = False
        self.past = []
        self.future = []
        self.current = self.snapshot()
        self.undo = QPushButton("Undo")
        self.redo = QPushButton("Redo")
        for button, source, target, keys in (
            (self.undo, self.past, self.future, ("Ctrl+Z",)),
            (self.redo, self.future, self.past, ("Ctrl+Y", "Ctrl+Shift+Z")),
        ):
            button.setAutoDefault(False)
            button.setToolTip(" / ".join(keys))
            button.setEnabled(False)
            bar.addWidget(button)

            def invoke(checked=False, src=source, dst=target):
                self.go(src, dst)

            button.clicked.connect(invoke)
            for key in keys:
                shortcut = QShortcut(key, editor)
                shortcut.activated.connect(invoke)
        for table in self.tables:
            table.history = self
            table.itemChanged.connect(self.record)
        name.editingFinished.connect(self.record)

    def snapshot(self):
        return Draft(
            self.name.text(),
            self.editor.grid.open_wire,
            tuple(cells(t) for t in self.tables),
            self.editor.pages.currentIndex(),
            tuple((t.currentRow(), t.currentColumn()) for t in self.tables),
        )

    def buttons(self):
        self.undo.setEnabled(bool(self.past))
        self.redo.setEnabled(bool(self.future))

    def record(self, *args):
        if self.busy:
            return
        now = self.snapshot()
        if now != self.current:
            self.past.append(self.current)
            del self.past[:-100]
            self.future.clear()
            self.buttons()
        self.current = now

    def run(self, action, *args):
        """A composite edit such as an arc or division is one undo step."""
        if self.busy:
            return action(*args)
        self.record()
        self.busy = True
        try:
            return action(*args)
        finally:
            self.busy = False
            self.record()

    def go(self, source, target):
        if self.busy or not source:
            return
        self.busy = True
        try:
            target.append(self.current)
            state = self.current = source.pop()
            e = self.editor
            e.section.divide.setChecked(False)
            e.section.changed()
            self.name.setText(state.name)
            e.grid.open_wire = state.opened
            for t, rows, sel in zip(self.tables, state.tables, state.selection, strict=True):
                with QSignalBlocker(t):
                    t.setRowCount(0)
                    t.setRowCount(len(rows))
                    for i, row in enumerate(rows):
                        for j, (text, data, tip, flags) in enumerate(row):
                            cell = QTableWidgetItem(text)
                            cell.setData(Qt.ItemDataRole.UserRole, data)
                            cell.setToolTip(tip)
                            cell.setFlags(flags)
                            t.setItem(i, j, cell)
                    t.setCurrentCell(*sel)
            e.pages.setCurrentIndex(state.page)
            e.close_wire.setText("Close Wire" if state.opened else "Open Wire")
            self.show_arc()
            e.section.refresh()
            self.buttons()
        finally:
            self.busy = False
