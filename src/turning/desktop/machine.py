"""Stock menu and explicit copy of machine defaults to a project."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from ..machine import capture, describe, read


def check_file(w):
    """Compare values only at explicit review points. Never replace the loaded copy."""
    if not w.machine:
        return ""
    path, loaded = w.machine
    try:
        notice = "" if read(path) == loaded else "Machine defaults changed on disk."
    except (OSError, ValueError, OverflowError, RecursionError):
        notice = "Machine defaults file unavailable or invalid."
    w.machine_notice = notice
    update(w)
    return notice


def update(w):
    root = w.tree.topLevelItem(0)
    root.setText(0, root.text(0).removesuffix("   ·   Check defaults"))
    hint = "Right-click for machine defaults"
    if w.machine:
        path, machine = w.machine
        same = machine.apply(w.job) == w.job
        hint += f"\nLoaded copy of {path}\n" + (
            "Matches project" if same else "Different from project"
        )
        if w.machine_notice:
            hint += f"\n{w.machine_notice} Right-click Stock to reload."
        if not same or w.machine_notice:
            root.setText(0, root.text(0) + "   ·   Check defaults")
    root.setToolTip(0, describe(w.job) + "\n" + hint)


def attach(w, path):
    try:
        machine = read(path)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        check_file(w)
        QMessageBox.warning(w, "Cannot load machine", str(exc))
        return
    w.machine = (path, machine)
    w.machine_notice = ""
    update(w)
    w.statusBar().showMessage(f"{machine.name} defaults loaded. Right-click Stock to apply.")


def choose(w, job):
    if w.machine is None:
        return job
    notice = check_file(w)
    proposed = w.machine[1].apply(job)
    if proposed == job:
        return job
    buttons = QMessageBox.StandardButton
    message = (
        (
            f"{notice} Using the loaded copy. To review the file instead, choose No, then right-click Stock and reload.\n\n"
            if notice
            else ""
        )
        + "Current work positions\n"
        + describe(job)
        + f"\n\nProposed work positions from {w.machine[0].name}\n"
        + describe(proposed)
        + f"\n\nKeep {len(job.changes)} individual overrides. Confirm the work origin and incoming tool positions. Apply these defaults?"
    )
    answer = QMessageBox.question(
        w, "Machine defaults", message, buttons.Yes | buttons.No, buttons.No
    )
    return proposed if answer == buttons.Yes else job


def load(w):
    path, _ = QFileDialog.getOpenFileName(
        w, "Load machine defaults", "", "Machine defaults (*.json)"
    )
    if path:
        attach(w, Path(path))


def save(w):
    name, ok = QInputDialog.getText(
        w,
        "Save machine defaults",
        "Machine name",
        text="" if w.job.target == "offline" else w.job.target,
    )
    if not ok:
        return
    try:
        defaults = capture(w.job, name.strip())
        path, _ = QFileDialog.getSaveFileName(
            w, "Save new machine defaults", "", "Machine defaults (*.json)"
        )
        if path:
            defaults.save(Path(path))
            attach(w, Path(path))
    except (OSError, ValueError) as exc:
        QMessageBox.warning(w, "Cannot save machine", str(exc))


def disconnect(w):
    w.machine = None
    w.machine_notice = ""
    update(w)
    w.statusBar().showMessage("Machine defaults disconnected. Project retained.")


def attach_ini(w):
    from ..linuxcnc import read_ini

    path, _ = QFileDialog.getOpenFileName(
        w, "Read configured velocities", "", "LinuxCNC INI (*.ini)"
    )
    if not path:
        return
    try:
        limits = read_ini(Path(path))
        name = w.job.target
        if name == "offline":
            name, ok = QInputDialog.getText(w, "Identify this machine", "Machine name")
            if not ok:
                return
            name = name.strip()
            capture(w.job, name)
        proposed = replace(w.job, target=name, limits=limits)
        buttons = QMessageBox.StandardButton
        msg = (
            describe(proposed)
            + "\n\nUse these limits for offline comparison and rapid time estimates? Work positions stay unchanged. "
            "No offsets, controller commands or machine qualification are included."
        )
        if (
            QMessageBox.question(
                w, "Review LinuxCNC limits", msg, buttons.Yes | buttons.No, buttons.No
            )
            == buttons.Yes
        ):
            w.revise(proposed)
    except (OSError, ValueError, OverflowError) as exc:
        QMessageBox.warning(w, "Cannot read LinuxCNC limits", str(exc))


def menu(w, m):
    m.addAction("Read velocity limits from LinuxCNC INI…", lambda: attach_ini(w))
    if w.job.limits:
        m.addAction(
            "Remove configured velocity limits", lambda: w.revise(replace(w.job, limits=None))
        )
    m.addAction("Load machine defaults…", lambda: load(w))
    m.addAction("Save project positions and limits as new machine defaults…", lambda: save(w))
    if w.machine:
        if notice := check_file(w):
            m.addAction(notice).setEnabled(False)
        m.addAction("Reload machine defaults", lambda: attach(w, w.machine[0]))
        m.addAction("Review and apply defaults…", lambda: w.revise(choose(w, w.job)))
        m.addAction("Disconnect machine defaults", lambda: disconnect(w))
    if w.job.target != "offline":
        m.addAction(
            "Clear machine name and limits, keep positions",
            lambda: w.revise(replace(w.job, target="offline", limits=None)),
        )
