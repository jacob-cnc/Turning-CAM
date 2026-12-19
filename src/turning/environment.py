"""Capabilities for this process. Does not probe or connect to any hardware."""

import argparse
import json
import platform
import sys
from importlib.metadata import version
from math import isclose, pi
from pathlib import Path
from zipfile import BadZipFile

from .build_info import check_wheel, source_id


def probe() -> dict:
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import (
        BRepBuilderAPI_MakeEdge,
        BRepBuilderAPI_MakeFace,
        BRepBuilderAPI_MakeWire,
    )
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Pnt
    from OCP.GProp import GProp_GProps

    a, b = gp_Pnt(1, 0, 0), gp_Pnt(-1, 0, 0)
    arc = GC_MakeArcOfCircle(a, gp_Pnt(0, 1, 0), b).Value()
    wire = BRepBuilderAPI_MakeWire(
        BRepBuilderAPI_MakeEdge(arc).Edge(), BRepBuilderAPI_MakeEdge(b, a).Edge()
    ).Wire()
    face = BRepBuilderAPI_MakeFace(wire, True).Face()
    result = BRepAlgoAPI_Common(face, face).Shape()
    props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(result, props)
    if not BRepCheck_Analyzer(result).IsValid() or not isclose(props.Mass(), pi / 2, abs_tol=1e-10):
        raise RuntimeError("OCCT semicircle check failed")
    return {
        "application": version("turning-cam"),
        "source_sha256": source_id(),
        "system": platform.system(),
        "python": platform.python_version(),
        "arch": platform.machine(),
        "binding": version("cadquery-ocp-novtk"),
        "proxy": version("cadquery-ocp-proxy"),
        "area_mm2": props.Mass(),
        "machine_qualification": "unverified",
    }


def desktop_check(app):
    """Exercise the installed journal workflow without opening files or exporting."""
    from dataclasses import asdict
    from hashlib import sha256

    from .desktop.app import Window

    window = Window()
    try:
        window.show()
        app.processEvents()
        window.plan()
        worker = window.worker
        worker.wait()
        app.processEvents()
        if worker.error or window.worker or not window.export_action.isEnabled():
            raise RuntimeError(worker.error or "Desktop did not receive the generated plan")
        text = window.code.toPlainText()
        arcs = sum(line.split(" ", 1)[0] in {"G2", "G3"} for line in text.splitlines())
        if (
            text.splitlines()[1:2] != ["M2"]
            or not arcs
            or worker.setup_text.strip() not in window.sheet.toPlainText()
            or worker.evidence.difference_mm2 != 0
        ):
            raise RuntimeError("Journal draft, setup sheet or stock replay failed")
        frames = []
        for position in (0, 43000, 100000):
            window.slider.setValue(position)
            app.processEvents()
            if window.preview.grab().isNull():
                raise RuntimeError("Could not render journal")
            frames.append(window.readout.text().split()[0])
        n = worker.evidence.movement_count
        if len(set(frames)) != 3 or frames[-1] != f"{n}/{n}":
            raise RuntimeError("Journal playback failed to advance")
        if {"linuxcnc", "hal", "convlathe", "PyQt5"} & sys.modules.keys():
            raise RuntimeError("Unexpected controller or legacy dependency")
        return {
            "draft_sha256": sha256(text.encode()).hexdigest(),
            "arcs": arcs,
            "frames": frames,
            "replay": asdict(worker.evidence),
        }
    finally:
        window.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qt", action="store_true", help="also smoke test Qt offscreen")
    parser.add_argument(
        "--desktop", action="store_true", help="generate, replay and render a journal offscreen"
    )
    parser.add_argument(
        "--wheel", type=Path, help="Compare installed Python files and metadata with this wheel"
    )
    args = parser.parse_args()
    record = probe()
    if args.wheel is not None:
        try:
            record["wheel_sha256"] = check_wheel(args.wheel)
        except (OSError, BadZipFile, ValueError) as exc:
            parser.error(str(exc))
    if args.qt or args.desktop:
        from PySide6.QtCore import qVersion
        from PySide6.QtWidgets import QApplication, QLabel

        app = QApplication([sys.argv[0], "-platform", "offscreen"])
        label = QLabel("Turning CAM")
        if label.grab().isNull():
            raise RuntimeError("Qt offscreen rendering failed")
        record.update(qt=qVersion(), platform=app.platformName())
        if args.desktop:
            record.update(
                pyside=version("PySide6-Essentials"),
                shiboken=version("shiboken6"),
                desktop=desktop_check(app),
            )
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    main()
