"""Read-only advisory entry point for a controller front end or offline PC."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .controller import inspect_import, sync_diagnostic
from .domain import Units


def tracking_message(scan, line, axis=None):
    """Correlate operator-supplied evidence with the same source block."""
    matches = [word for n, word in scan.sync_lines if n == line]
    if len(matches) != 1 or line in scan.uncertain:
        return f"Line {line} has no unambiguous literal synchronized move. Check the controller trace before diagnosing a tracking fault."
    return sync_diagnostic(axis, f"{matches[0]} on line {line}", axis in ("X", "Z"))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("program", type=Path)
    p.add_argument(
        "--mode",
        required=True,
        choices=[u.value for u in Units],
        help="Controller mode supplied by the caller",
    )
    p.add_argument("--catalog", type=Path, help="Optional Turning-CAM geometry snapshot")
    p.add_argument("--json", action="store_true")
    p.add_argument(
        "--sync-line", type=int, help="One-based source line reported for a synchronization problem"
    )
    p.add_argument(
        "--tracking-axis",
        choices=["X", "Z"],
        help="Only when a tracking fault was confirmed at that synchronized move",
    )
    a = p.parse_args(argv)
    if a.tracking_axis and a.sync_line is None:
        p.error("--tracking-axis requires --sync-line")
    try:
        text = a.program.read_text(encoding="utf-8-sig")
        tools = None
        if a.catalog is not None:
            from .catalog import decode

            tools = decode(a.catalog.read_text(encoding="utf-8-sig"))
        report = inspect_import(text, a.mode, tools)
    except (ValueError, OSError) as error:
        p.error(str(error))
    diagnostic = None
    if a.sync_line is not None:
        if not 1 <= a.sync_line <= len(text.splitlines()):
            p.error("--sync-line outside source")
        diagnostic = tracking_message(report.scan, a.sync_line, a.tracking_axis)
    if a.json:
        print(
            json.dumps(
                dict(
                    schema="turning-advisory-1",
                    **asdict(report),
                    warnings=report.warnings(),
                    summary=report.summary(),
                    diagnostic=diagnostic,
                )
            )
        )
    else:
        print(f"Controller mode supplied: {report.mode.value}")
        print(report.summary())
        if diagnostic:
            print(diagnostic)


if __name__ == "__main__":
    main()
