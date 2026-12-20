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
        "os_release": platform.release(),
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
            text.splitlines().count("M2") != 1
            or not text.rstrip().endswith("M5\nM2")
            or not arcs
            or worker.review.sheet.strip() not in window.sheet.toPlainText()
            or worker.review.evidence.difference_mm2 != 0
        ):
            raise RuntimeError("Journal program, setup sheet or stock replay failed")
        frames = []
        for position in (0, 43000, 100000):
            window.slider.setValue(position)
            app.processEvents()
            if window.preview.grab().isNull():
                raise RuntimeError("Could not render journal")
            frames.append(window.readout.text().split()[0])
        n = worker.review.evidence.movement_count
        if len(set(frames)) != 3 or frames[-1] != f"{n}/{n}":
            raise RuntimeError("Journal playback failed to advance")
        if {"linuxcnc", "hal", "convlathe", "PyQt5"} & sys.modules.keys():
            raise RuntimeError("Unexpected controller or legacy dependency")
        return {
            "draft_sha256": sha256(text.encode()).hexdigest(),
            "arcs": arcs,
            "frames": frames,
            "replay": asdict(worker.review.evidence),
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
        "--display", action="store_true", help="use the current desktop display for --desktop"
    )
    parser.add_argument(
        "--wheel", type=Path, help="Compare installed Python files and metadata with this wheel"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--templates",
        action="store_true",
        help="Generate all bundled examples in both units without Qt",
    )
    group.add_argument(
        "--compare-templates",
        type=Path,
        metavar="REFERENCE",
        help="Run template checks against a prior record or template-boundaries.json",
    )
    parser.add_argument(
        "--ini", type=Path, help="Read rates and digest from a self-contained LinuxCNC INI copy"
    )
    parser.add_argument("--linuxcnc-version", help="Operator-reported version, used with --ini")
    parser.add_argument(
        "--record", type=Path, help="Write a new JSON file without replacing an existing file"
    )
    args = parser.parse_args()
    if args.display and not args.desktop:
        parser.error("--display requires --desktop")
    if args.linuxcnc_version is not None and not args.ini:
        parser.error("--linuxcnc-version requires --ini")
    if args.record and (args.record.suffix.lower() != ".json" or args.record.exists()):
        parser.error("Choose a new .json file for --record")
    record = probe()
    if platform.system() == "Linux":
        try:
            record["distribution"] = platform.freedesktop_os_release().get("PRETTY_NAME", "unknown")
        except OSError:
            record["distribution"] = "unknown"
    try:
        if args.ini:
            from dataclasses import asdict

            from .linuxcnc import read_ini

            record["ini_copy"] = asdict(read_ini(args.ini, args.linuxcnc_version or "unknown"))
        if args.compare_templates:
            from hashlib import sha256

            from .audit import reference

            raw = args.compare_templates.read_bytes()
            expected = reference(raw)
            record["template_reference_sha256"] = sha256(raw).hexdigest()
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    if args.wheel is not None:
        try:
            record["wheel_sha256"] = check_wheel(args.wheel)
        except (OSError, BadZipFile, ValueError) as exc:
            parser.error(str(exc))
    if args.qt or args.desktop:
        from PySide6.QtCore import qVersion
        from PySide6.QtWidgets import QApplication, QLabel

        app = QApplication(
            [sys.argv[0]] if args.display else [sys.argv[0], "-platform", "offscreen"]
        )
        if args.display and app.platformName() in ("offscreen", "minimal"):
            raise RuntimeError("Expected a desktop display")
        label = QLabel("Turning CAM")
        if label.grab().isNull():
            raise RuntimeError("Qt rendering failed")
        record.update(qt=qVersion(), platform=app.platformName())
        if args.desktop:
            from PySide6.QtCore import QLibraryInfo

            record.update(
                python_environment=sys.prefix,
                qt_plugins=QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath),
                pyside=version("PySide6-Essentials"),
                shiboken=version("shiboken6"),
                desktop=desktop_check(app),
            )
    if args.templates or args.compare_templates:
        from .audit import audit, differences, totals

        try:
            observed = audit(
                None, True, lambda name: print(f"Checking {name}", file=sys.stderr, flush=True)
            )
            record["templates"] = observed
            record["template_totals"] = totals(observed)
            if args.compare_templates:
                record["template_differences"] = differences(expected, observed)
        except (ValueError, RuntimeError, OverflowError) as exc:
            parser.error(str(exc))
    payload = json.dumps(record, sort_keys=True, allow_nan=False)
    if args.record:
        try:
            with args.record.open("x", encoding="utf8", newline="\n") as f:
                f.write(payload + "\n")
        except OSError as exc:
            parser.error(str(exc))
        print(json.dumps({k: v for k, v in record.items() if k != "templates"}, sort_keys=True))
    else:
        print(payload)
    if record.get("template_differences"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
