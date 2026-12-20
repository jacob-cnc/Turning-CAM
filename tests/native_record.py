"""Opt-in fixture freshness check. No interpreter, machine connection or operator inputs."""

import hashlib
import json
import re
from pathlib import Path

from test_native import expectations, fixtures


def test_record_matches_current_inputs():
    path = Path(__file__).resolve().parents[1] / "evidence" / "debian13-rs274-2.9.10.json"
    recorded = json.loads(path.read_bytes())
    checked = set()
    stale = {}
    for name, body, rows in fixtures():
        assert name not in checked, name
        checked.add(name)
        if name not in recorded:
            stale[name] = ["missing record"]
            continue
        lines, _, motions = expectations(body, rows)
        pauses = [float(line.split()[1][1:]) for line in lines.values() if line.startswith("G4 ")]
        expected = {
            "fixture_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "moves": len(rows),
            "canonical_moves": len(motions),
            "arcs": sum(curve.center is not None for *_, curve in rows),
            "chip_pauses": len(pauses),
            "pause_seconds": sum(pauses),
        }
        data = recorded[name]
        issues = [key for key, value in expected.items() if data.get(key, 0) != value]
        if not re.fullmatch("[0-9a-f]{64}", data.get("trace_sha256", "")):
            issues.append("trace_sha256")
        if not 0 <= data.get("max_path_bound_mm", -1) <= 0.0001:
            issues.append("max_path_bound_mm")
        if issues:
            stale[name] = issues
        if len(checked) % 10 == 0:
            print(f"Compared {len(checked)} fixtures, {len(stale)} stale", flush=True)
    for name in recorded.keys() - checked:
        stale[name] = ["fixture no longer generated"]
    assert checked
    assert not stale, json.dumps(stale, indent=2, sort_keys=True)
    print(f"Matched {len(checked)} synthetic inputs. No interpreter was run.", flush=True)
