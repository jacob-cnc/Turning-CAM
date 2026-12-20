"""Offline kit structure and repeatability using tiny synthetic wheel payloads."""

import os
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from zipfile import ZipFile

import pytest


def test_bundle_ignores_file_times_and_modes(tmp_path, monkeypatch):
    pack = run_path(str(Path(__file__).resolve().parents[1] / "deploy" / "bundle.py"))
    wheel = tmp_path / "turning_cam-1-py3-none-any.whl"
    wheel.write_bytes(b"test payload")
    dep = tmp_path / "test.whl"
    dep.write_bytes(b"pinned")
    monkeypatch.setitem(pack["bundle"].__globals__, "EXPECTED", {dep.name: pack["digest"](dep)})
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"
    pack["bundle"](tmp_path, first)
    os.utime(dep, (1000000000, 1000000000))
    dep.chmod(0o600)
    pack["bundle"](tmp_path, second)
    assert first.read_bytes() == second.read_bytes()
    assert (
        first.with_suffix(".zip.sha256").read_text().split()[0]
        == sha256(first.read_bytes()).hexdigest()
    )
    with ZipFile(first) as kit:
        root = "Turning-CAM-Debian13/"
        for src in (wheel, dep):
            assert kit.read(root + src.name) == src.read_bytes()
            assert pack["digest"](src) in kit.read(root + "wheels.txt").decode()
        assert kit.getinfo(root + "launch").external_attr >> 16 == 0o100755
    with pytest.raises(FileExistsError):
        pack["bundle"](tmp_path, first)
    dep.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="hash mismatch"):
        pack["bundle"](tmp_path, tmp_path / "bad.zip")
    assert not (tmp_path / "bad.zip").exists()
