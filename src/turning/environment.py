"""Capabilities for this process. Does not probe or connect to any hardware."""

import argparse
import json
import platform
import sys
from importlib.metadata import version
from math import isclose, pi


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
        "system": platform.system(),
        "python": platform.python_version(),
        "arch": platform.machine(),
        "binding": version("cadquery-ocp-novtk"),
        "area_mm2": props.Mass(),
        "machine_qualification": "unverified",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qt", action="store_true", help="also smoke test Qt offscreen")
    args = parser.parse_args()
    record = probe()
    if args.qt:
        from PySide6.QtCore import qVersion
        from PySide6.QtWidgets import QApplication, QLabel

        app = QApplication([sys.argv[0], "-platform", "offscreen"])
        label = QLabel("Turning CAM")
        if label.grab().isNull():
            raise RuntimeError("Qt offscreen rendering failed")
        record.update(qt=qVersion(), platform=app.platformName())
    print(json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    main()
