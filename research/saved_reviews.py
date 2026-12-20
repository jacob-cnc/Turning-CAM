"""Run the saved-project evidence workflow with synthetic settings in temporary files."""

import argparse
import contextlib
import io
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from turning.build_info import check_wheel
from turning.domain import Units
from turning.examples import template_choices
from turning.linuxcnc import read_ini
from turning.machine import capture
from turning.planner import generate
from turning.report import _review
from turning.report import main as review_main
from turning.storage import loads, save


def run(wheel, unit, names):
    digest = check_wheel(wheel)
    counts = Counter()
    families = Counter()
    for i, (name, build) in enumerate(template_choices().items()):
        if names and name not in names:
            continue
        with TemporaryDirectory() as t:
            p = Path(t)
            ini = p / "lathe.ini"
            ini.write_text(
                "[TRAJ]\nLINEAR_UNITS=inch\nCOORDINATES=XZ\nMAX_LINEAR_VELOCITY=2\n[AXIS_X]\nMAX_VELOCITY=1\n[AXIS_Z]\nMAX_VELOCITY=2\n[SPINDLE_0]\nMAX_FORWARD_VELOCITY=500\n",
                encoding="ascii",
            )
            job = replace(build(), target="Synthetic", units=unit, limits=read_ini(ini, "2.9.10"))
            m = capture(job, job.target)
            m.save(p / "m.json")
            save(p / "part.json", job)
            r = _review(generate(loads((p / "part.json").read_text(encoding="utf8"))))
            # For unposted work this is a synthetic comments-only comparison
            # file. The normal desktop save intentionally creates no NGC.
            if r.listing.review_only:
                assert all(line.startswith((";", "(")) for line in r.listing.text.splitlines())
            (p / "part.ngc").write_bytes(r.listing.text.encode())
            setup = i % 2 == 0
            (p / "review.txt").write_bytes(r.text(job, setup_only=setup).encode())
            args = [
                p / "part.json",
                p / "review.txt",
                "--check",
                "--check-ngc",
                "--ini",
                ini,
                "--machine",
                p / "m.json",
                "--record",
                p / "e.json",
                "--wheel",
                wheel,
            ] + (["--setup-only"] if setup else [])
            with contextlib.redirect_stdout(io.StringIO()):
                review_main(list(map(str, args)))
            data = json.loads((p / "e.json").read_bytes())
            assert data["environment"]["wheel_sha256"] == digest
            assert data["review_only"] is r.listing.review_only
            counts["review_only"] += int(data["review_only"])
            assert data["replay"]["draft_sha256"] == data["file_sha256"]["ngc"]
            assert (
                data["program_units"] == unit.value and data["ini_copy"]["linear_units"] == "inch"
            )
            assert data["individual_change_positions"] == len(job.changes)
            assert len(data["toolpaths"]) == len(job.operations)
            for row in data["toolpaths"]:
                families[row["family"]] += 1
                counts["empty"] += int(not row["strokes_excluding_transfers"])
            counts["cases"] += 1
            counts["warnings"] += len(data["rate_warnings"])
            counts["moves"] += data["replay"]["movement_count"]
            counts["limited"] += int(bool(data["replay"]["limitation"]))
            print(unit.value, name, flush=True)

    return {"counts": counts, "families": families, "wheel_sha256": digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--template", action="append", choices=tuple(template_choices()))
    parser.add_argument("--unit", choices=[u.name for u in Units])
    args = parser.parse_args()
    if not __debug__:
        parser.error("Checks require Python assertions")
    for unit in Units:
        if not args.unit or args.unit == unit.name:
            print(json.dumps({unit.name: run(args.wheel, unit, args.template)}, sort_keys=True))
