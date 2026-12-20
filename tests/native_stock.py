"""Opt-in stock replay from numeric LinuxCNC callbacks. No controller or G-code execution."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest
from test_native import compare_stock, interpreted_paths, planned_fixtures

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def read_callbacks():
    raw = (EVIDENCE / "debian13-motion-2.9.10.json.gz").read_bytes()
    record = json.loads((EVIDENCE / "debian13-stock-2.9.10.json").read_bytes())
    assert hashlib.sha256(raw).hexdigest() == record["archive_sha256"]
    callbacks = json.loads(gzip.decompress(raw))
    inputs = json.loads((EVIDENCE / "debian13-rs274-2.9.10.json").read_bytes())
    cases = record["cases"]
    assert inputs and inputs.keys() == callbacks.keys() == cases.keys()
    for name, data in cases.items():
        fixture = inputs[name]
        assert data["fixture_sha256"] == fixture["fixture_sha256"], name
        assert hashlib.sha256(callbacks[name].encode()).hexdigest() == data["geometry_sha256"], name
        assert len(json.loads(callbacks[name])) == fixture["canonical_moves"], name
        assert 0 <= data["diameter_bound_mm"] <= 0.001, name
        assert 0 <= data["removing_moves"] <= data["checkpoints"] <= fixture["moves"], name
    return inputs, callbacks, cases


def check_case(name, body, rows, result, inputs, callbacks, cases):
    reference = inputs[name]
    saved = cases[name]
    assert (
        hashlib.sha256(body.encode()).hexdigest()
        == reference["fixture_sha256"]
        == saved["fixture_sha256"]
    ), name
    payload = callbacks[name]
    assert len(rows) == reference["moves"]
    error, curves = interpreted_paths(body, rows, "TRACE " + payload)
    assert error == pytest.approx(reference["max_path_bound_mm"], abs=1e-10), name
    measured = compare_stock(result, rows, curves)
    for key in ("checkpoints", "removing_moves"):
        assert measured[key] == saved[key], (name, key)
    assert measured["diameter_bound_mm"] == pytest.approx(saved["diameter_bound_mm"], abs=1e-7), (
        name
    )


def test_all_native_stock():
    inputs, callbacks, cases = read_callbacks()
    verified = set()
    for name, body, rows, result in planned_fixtures():
        assert name not in verified, name
        check_case(name, body, rows, result, inputs, callbacks, cases)
        verified.add(name)
        if len(verified) % 10 == 0:
            print(f"Compared {len(verified)} native stock fixtures", flush=True)
    assert verified and verified == inputs.keys()
