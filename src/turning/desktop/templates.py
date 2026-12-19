"""Browse authored examples without planning motion or editing the current project."""

from PySide6.QtCore import QEvent, QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..domain import Family
from ..threading import contour
from .scene import Preview, path


def keywords(name, job):
    words = [name, job.name, job.units.value]
    for op in job.operations:
        words.extend((op.name, op.family.value))
    for tool in job.tools:
        words.extend((f"T{tool.number}", tool.name))
    return " ".join(words).casefold()


class Browser(QDialog):
    def __init__(self, parent, choices):
        super().__init__(parent)
        self.setWindowTitle("Templates")
        self.resize(840, 520)
        self.jobs = {name: build() for name, build in choices.items()}
        self.searchable = {name: keywords(name, j) for name, j in self.jobs.items()}
        self.job = None
        root = QVBoxLayout(self)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find template, operation or tool")
        self.search.installEventFilter(self)
        left.addWidget(self.search)
        self.matches = QListWidget()
        self.matches.setMinimumWidth(232)
        self.matches.setMaximumWidth(290)
        left.addWidget(self.matches, 1)
        self.count = QLabel()
        left.addWidget(self.count)
        self.panel = QWidget()
        body.addWidget(self.panel, 1)
        right = QVBoxLayout(self.panel)
        right.setContentsMargins(5, 0, 0, 0)
        self.title = QLabel()
        right.addWidget(self.title)
        self.spec = QLabel()
        self.spec.setWordWrap(True)
        right.addWidget(self.spec)
        header = QHBoxLayout()
        right.addLayout(header)
        self.operation = QComboBox()
        self.operation.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        header.addWidget(self.operation, 1)
        fit = QPushButton("Fit")
        fit.setAutoDefault(False)
        header.addWidget(fit)
        self.preview = Preview()
        self.preview.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.preview.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right.addWidget(self.preview, 1)
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        right.addWidget(self.caption)
        self.empty = QLabel("No matching templates. Try a shorter search.")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        body.addWidget(self.empty, 1)
        footer = QHBoxLayout()
        root.addLayout(footer)
        hint = QLabel("Replaces the working copy. Undo restores it.")
        hint.setWordWrap(True)
        footer.addWidget(hint, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.apply_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.apply_button.setText("Use template")
        self.apply_button.setDefault(True)
        footer.addWidget(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        fit.clicked.connect(self.preview.fit)
        self.search.textChanged.connect(self.filter_jobs)
        self.matches.currentTextChanged.connect(self.select)
        self.operation.currentIndexChanged.connect(self.draw)
        self.filter_jobs("")
        self.search.setFocus()

    def eventFilter(self, obj, event):
        if (
            obj is self.search
            and event.type() == QEvent.Type.KeyPress
            and event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up)
        ):
            delta = 1 if event.key() == Qt.Key.Key_Down else -1
            row = self.matches.currentRow() + delta
            if 0 <= row < self.matches.count():
                self.matches.setCurrentRow(row)
            return True
        return super().eventFilter(obj, event)

    def filter_jobs(self, text):
        tokens = text.casefold().split()
        names = [name for name, words in self.searchable.items() if all(t in words for t in tokens)]
        names.sort(key=lambda name: -sum(t in name.casefold() for t in tokens))
        with QSignalBlocker(self.matches):
            self.matches.clear()
            self.matches.addItems(names)
            if names:
                self.matches.setCurrentRow(0)
        self.count.setText(f"{len(names)} of {len(self.jobs)} templates")
        self.select(self.matches.currentItem().text() if names else "")

    def select(self, name):
        job = self.jobs.get(name)
        if job is self.job and job is not None:
            self.operation.setCurrentIndex(self.match_operation(job))
            return
        self.job = job
        self.apply_button.setEnabled(job is not None)
        self.panel.setVisible(job is not None)
        self.empty.setVisible(job is None)
        with QSignalBlocker(self.operation):
            self.operation.clear()
            if job is None:
                self.preview.scene().clear()
                return
            self.title.setText(f"<b>{name}</b>   ·   {job.units.value}")
            d = job.units.display
            s = job.stock
            pilot = f"   ·   Pilot Ø{d(s.pilot_diameter):.7g}" if s.pilot_diameter else ""
            self.spec.setText(
                f"Stock Ø{d(s.diameter):.7g}   ·   Z {d(s.rear):.7g} to {d(s.front):.7g}{pilot}   ·   Tools {len(job.tools)}"
            )
            self.operation.addItems(
                [
                    f"{i} / {len(job.operations)}    {o.name}   ·   {o.family.value}"
                    for i, o in enumerate(job.operations, 1)
                ]
            )
            self.operation.setCurrentIndex(self.match_operation(job))
        self.draw(self.operation.currentIndex())

    def match_operation(self, job):
        tokens = self.search.text().casefold().split()
        tools = {t.number: f"T{t.number} {t.name}" for t in job.tools}

        def score(i):
            op = job.operations[i]
            stages = [tools[c.tool] for c in (op.rough, op.finish) if c]
            words = " ".join([op.name, op.family.value, *stages]).casefold()
            return sum(t in words for t in tokens)

        return max(range(len(job.operations)), key=score)

    def draw(self, index):
        if index < 0 or self.job is None:
            return
        j = self.job
        op = j.operations[index]
        i = next(i for i, p in enumerate(j.profiles) if p.id == op.profile)
        self.preview.auto = True
        self.preview.show_job(j, i, operation=op)
        message = "Target on original stock"
        if op.thread:
            self.preview.draw(path(contour(op.thread, op.internal)), "#ffd37a", 1.5, z=3)
            message = "Gold shows the ideal thread section"
        tools = {t.number: t.name for t in j.tools}
        label_stages = op.family in (Family.PROFILE, Family.GROOVE, Family.RELIEF)
        stages = [
            (name + " " if label_stages else "") + f"T{s.tool} {tools[s.tool]}"
            for name, s in (("Rough", op.rough), ("Finish", op.finish))
            if s
        ]
        self.caption.setText(message + "\n" + "    ·    ".join(stages))


def choose(parent, choices):
    dialog = Browser(parent, choices)
    try:
        return dialog.job if dialog.exec() == QDialog.DialogCode.Accepted else None
    finally:
        dialog.deleteLater()
