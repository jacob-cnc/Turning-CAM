"""Create candidates without publishing partial tools, profiles or operations."""

from dataclasses import replace

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLabel,
)

from .. import examples
from ..domain import Cutting, Family, Job, Kind, Operation, Profile, Stock
from . import machine
from .edit import Editor


def commit_editor(w, candidate, group, index, title):
    original = w.job
    editor = Editor(w, candidate, group, index)
    editor.setWindowTitle(f"{title}   ·   {candidate.units.value}")
    if group == "profiles":
        w.begin_profile(editor, index)
        return
    if not editor.exec() or w.job != original:
        return
    result = editor.result_job
    if group == "stock":
        w.new_document(machine.choose(w, result))
    else:
        w.revise(result)
    root = w.tree.topLevelItem(("stock", "tools", "profiles", "operations").index(group))
    root.setExpanded(True)
    w.tree.setCurrentItem(root.child(index))


def project(w):
    u = w.job.units
    job = Job(Stock(25.4, -50.8, 0), (), (), (), u)
    commit_editor(w, job, "stock", 0, "New project · Undo restores the previous job")


def samples():
    b = examples.bushing()
    center = examples.center_work()
    return {
        "OD turning": examples.journal().tools[0],
        "Boring bar": b.tools[1],
        "OD button": b.tools[0],
        "ID button": examples.recesses(True).tools[0],
        "OD groove / part": b.tools[2],
        "ID groove": examples.stepped().tools[4],
        "Face groove": examples.face_groove().tools[0],
        "Spot drill": center.tools[0],
        "Drill": center.tools[1],
        "Flat reamer": center.tools[2],
        "OD thread": examples.twin_start().tools[0],
        "ID thread": examples.bore_thread().tools[0],
    }


def tool(w):
    choices = samples()
    label, ok = QInputDialog.getItem(
        w, "Add tool", "Choose a starting example. Verify every dimension.", list(choices), 0, False
    )
    if not ok:
        return
    used = {t.number for t in w.job.tools}
    number = next(i for i in range(1, len(used) + 2) if i not in used)
    t = replace(choices[label], number=number)
    job = replace(w.job, tools=(*w.job.tools, t))
    commit_editor(w, job, "tools", len(job.tools) - 1, "Add tool · Review example values")


def profile(w):
    i = len(w.job.profiles)
    p = Profile(f"Profile {i + 1}", ())
    job = replace(w.job, profiles=(*w.job.profiles, p))
    commit_editor(w, job, "profiles", i, "Add closed profile")


class Start(QDialog):
    def __init__(self, w, index):
        super().__init__(w)
        self.setWindowTitle("Add toolpath")
        self.job = w.job
        layout = QFormLayout(self)
        self.profile = QComboBox()
        for i, p in enumerate(w.job.profiles, 1):
            self.profile.addItem(f"{i}. {p.name}", p)
        self.profile.setCurrentIndex(index)
        layout.addRow("Machining profile", self.profile)
        self.family = QComboBox()
        for family in Family:
            if family not in (Family.BLOCK, Family.TAP):
                self.family.addItem(family.value.title(), family)
        layout.addRow("Toolpath", self.family)
        self.tool = QComboBox()
        layout.addRow("Starting tool", self.tool)
        self.face = QComboBox()

        layout.addRow("Region", self.face)
        self.tool.currentIndexChanged.connect(self.side)
        self.family.currentIndexChanged.connect(self.choose)
        self.hint = QLabel()
        layout.addRow(self.hint)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.choose()

    def side(self):
        self.face.clear()
        if not self.tool.currentData():
            return
        kind = self.tool.currentData().kind
        side = "ID" if kind in (Kind.BORE, Kind.ID_BUTTON, Kind.ID_BLADE) else "OD"
        self.face.addItem("Face groove" if kind == Kind.FACE_BLADE else side)
        if self.family.currentData() == Family.PROFILE:
            self.face.addItem(side + " + face")
            if side == "ID":
                self.hint.setText(
                    "ID includes entrance chamfers and blends.\nID + face also cuts radially from the stock OD."
                )
            else:
                self.hint.setText("Review stages, tools and cutting data in the next window.")

    def choose(self):
        family = Family(self.family.currentData())
        kinds = {
            Family.PROFILE: (Kind.TURN, Kind.BORE, Kind.BUTTON, Kind.ID_BUTTON),
            Family.THREAD: (Kind.TURN, Kind.BORE),
            Family.PART: (Kind.BLADE,),
            Family.GROOVE: (Kind.BLADE, Kind.ID_BLADE, Kind.FACE_BLADE),
            Family.RELIEF: (Kind.BLADE, Kind.ID_BLADE, Kind.FACE_BLADE),
            Family.QUICK: tuple(t for t in Kind if t != Kind.TAP),
        }.get(family, (Kind.DRILL,))
        self.tool.clear()
        for t in self.job.tools:
            if t.kind in kinds:
                self.tool.addItem(f"T{t.number}   {t.name}   /   {t.kind.value}", t)
        self.ok.setEnabled(bool(self.tool.count()))
        self.hint.setText(
            "Review stages, tools and cutting data in the next window."
            if self.tool.count()
            else "Add a matching tool first or choose another toolpath."
        )
        self.side()
        self.layout().setRowVisible(
            self.face, family in (Family.PROFILE, Family.GROOVE, Family.RELIEF, Family.THREAD)
        )

    def candidate(self):
        p = self.profile.currentData()
        t = self.tool.currentData()
        f = Family(self.family.currentData())
        c = Cutting(t.number, 0.1, 500)
        rough = f in (Family.PROFILE, Family.GROOVE, Family.RELIEF, Family.DRILL, Family.SPOT)
        finish = f not in (Family.DRILL, Family.SPOT)
        internal = t.kind in (Kind.BORE, Kind.ID_BUTTON, Kind.ID_BLADE)
        return Operation(
            f"{f.value.title()} · {p.name}",
            p.id,
            c if rough else None,
            c if finish else None,
            family=f,
            internal=internal
            and f in (Family.PROFILE, Family.GROOVE, Family.RELIEF, Family.THREAD),
            face=(f == Family.PROFILE and self.face.currentIndex() == 1)
            or (f in (Family.GROOVE, Family.RELIEF) and t.kind == Kind.FACE_BLADE),
        )


def operation(w):
    j = w.job
    if not j.tools or not j.profiles:
        w.statusBar().showMessage("Add a tool and closed profile first.")
        return
    start = Start(w, w.index)
    if not start.exec():
        return
    op = start.candidate()
    i = len(j.operations)
    if i and j.operations[-1].family == Family.PART:
        if op.family == Family.PART:
            w.statusBar().showMessage("A parting toolpath already ends this job.")
            return
        i -= 1
    job = replace(j, operations=j.operations[:i] + (op,) + j.operations[i:])
    commit_editor(w, job, "operations", i, "Add toolpath · Review cutting data")
