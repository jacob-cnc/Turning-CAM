"""Controller geometry is read only. Project additions are ordinary undoable edits."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
from uuid import uuid4

from PySide6.QtWidgets import QInputDialog, QMessageBox
from .. import catalog
from .edit import Editor
from .tool_picker import SAVED, ToolPicker

READER = Path.home() / "src/Industry-CAM-Runtime/controller_catalog.py"


def library(job):
    entries, reserved = [], set()
    def append(tool, origin):
        state = catalog.status(job.tools, tool)
        label = {"available":"Available", "same":"In project", "occupied":"Number in use"}[state]
        entries.append((tool, origin, label))
        reserved.add(tool.number)
    try:
        result = subprocess.run(["/usr/bin/python3", "-IB", str(READER)], check=True,
                                capture_output=True, timeout=3)
        data = json.loads(result.stdout)
        cutters = catalog.decode(data["geometry"])
        reserved.update(data["reserved"])
        for t in cutters:
            append(t, "Controller")
        note = f"{len(cutters)} controller tools · revision {data['revision']} · geometry only"
        if data["pending"]:
            note += " · pending change excluded"
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
        note = "Controller library unavailable · check machine assignments before use"
    for path in sorted(SAVED.glob("*.json")):
        try:
            for t in catalog.decode(path.read_text(encoding="utf-8")):
                if not any(t == row[0] for row in entries):
                    append(t, "Saved")
        except (ValueError, RuntimeError, OSError, TypeError):
            note += f" · cannot read {path.name}"
    return entries, reserved, note


def save(tool):
    SAVED.mkdir(parents=True, exist_ok=True, mode=0o700)
    content = catalog.encode([tool])
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=SAVED) as f:
        temp = Path(f.name)
        try:
            f.write(content)
            f.close()
            os.replace(temp, SAVED / f"T{tool.number:02}-{uuid4().hex}.json")
        finally:
            temp.unlink(missing_ok=True)


def focus_tool(w, number):
    root = w.tree.topLevelItem(1)
    root.setExpanded(True)
    index = next(i for i,t in enumerate(w.job.tools) if t.number == number)
    w.tree.setCurrentItem(root.child(index))


def add(w, samples):
    original = w.job
    entries, reserved, note = library(original)
    dlg = ToolPicker(w, entries, note, project=True)
    try:
        if not dlg.exec() or w.job != original:
            return
        used = {t.number for t in original.tools}
        free = next((i for i in range(1,100) if i not in used | reserved), None)
        if dlg.create:
            if free is None:
                raise ValueError("No free T number in T01–T99")
            choices = samples()
            name, ok = QInputDialog.getItem(w, "Create library tool", "Starting geometry",
                                           list(choices), 0, False)
            if not ok:
                return
            base = replace(choices[name], number=free)
            candidate = replace(original, tools=(*original.tools, base))
            editor = Editor(w, candidate, "tools", len(original.tools))
            editor.setWindowTitle(f"Save to library and add to project · {original.units.value}")
            try:
                if not editor.exec() or w.job != original:
                    return
                job = editor.result_job
                tool = job.tools[-1]
                if tool.number in reserved or not 1 <= tool.number <= 99:
                    raise ValueError("Use an unassigned library number from T01 to T99")
                save(tool)
            finally:
                editor.deleteLater()
        else:
            tool, origin, status = dlg.selected
            if status == "In project":
                return focus_tool(w, tool.number)
            if status == "Number in use":
                if free is None:
                    raise ValueError("No free T number in T01–T99")
                number, ok = QInputDialog.getInt(w, "Choose project number",
                    f"T{tool.number:02} is occupied. Verify the new number on the machine before use.",
                    free, 1, 99)
                if not ok:
                    return
                if number in reserved:
                    raise ValueError("That number is already assigned in the library")
                tool = replace(tool, number=number)
            job = catalog.import_one(original, tool, tool.number)
        if w.job != original:
            return
        w.revise(job)
        focus_tool(w, tool.number)
        w.statusBar().showMessage(f"Added T{tool.number:02} · {tool.name} · machine assignments unchanged")
    except (ValueError, RuntimeError, OSError, TypeError) as exc:
        QMessageBox.warning(w, "Cannot add tool", str(exc))
    finally:
        dlg.deleteLater()
