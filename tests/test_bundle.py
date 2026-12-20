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


@pytest.mark.skipif(os.name != "posix", reason="Debian kit uses POSIX symlinks")
def test_failed_release_is_removed_but_existing_files_survive(tmp_path):
    from types import SimpleNamespace

    script = Path(__file__).resolve().parents[1] / "deploy/debian13/install.py"
    install = run_path(str(script))["install"]
    base = tmp_path / "CAM home"
    old = base / "release-existing"
    old.mkdir(parents=True)
    (old / "keep").write_bytes(b"prior release")
    current = base / "current"
    current.symlink_to(old)
    menu = tmp_path / "applications/turning-cam-offline.desktop"

    def fail(command, *, check):
        assert check and command[-2] == "venv"
        directory = command[-1]
        assert directory.parent == base and directory != old
        (directory / "partial").write_bytes(b"incomplete")
        raise OSError("Simulated venv failure")

    install.__globals__.update(
        base=base,
        current=current,
        menu=menu,
        os=SimpleNamespace(getuid=lambda: 1000, environ={"DISPLAY": ":test"}),
        sys=SimpleNamespace(version_info=(3, 13), executable="python"),
        platform=SimpleNamespace(
            freedesktop_os_release=lambda: {"ID": "debian", "VERSION_ID": "13"},
            machine=lambda: "x86_64",
        ),
        subprocess=SimpleNamespace(run=fail),
    )
    with pytest.raises(OSError, match="Simulated"):
        install()
    assert current.resolve() == old and (current / "keep").read_bytes() == b"prior release"
    assert not menu.exists()
    assert set(base.iterdir()) == {current, old}


def test_offline_inventory_reads_metadata_and_detects_changed_payload(tmp_path):
    from io import BytesIO

    root = Path(__file__).resolve().parents[1]
    inventory = run_path(str(root / "research/kit_inventory.py"))["inventory"]
    wheel = BytesIO()
    with ZipFile(wheel, "w") as w:
        w.writestr("cam-1.dist-info/METADATA", "Name: cam\nVersion: 1\nLicense: Example\n")
        w.writestr("cam-1.dist-info/licenses/NOTICE", "example")
        w.writestr("cam/helper", b"\x7fELFtest")
        w.writestr("cam/__init__.py", "raise AssertionError")
    payload = wheel.getvalue()
    name = "cam-1-py3-none-any.whl"
    prefix = "Turning-CAM-Debian13/"
    row = f"./{name} --hash=sha256:{sha256(payload).hexdigest()}\n"

    def package(data, extra=False):
        archive = tmp_path / "kit.zip"
        with ZipFile(archive, "w") as kit:
            kit.writestr(prefix + name, data)
            kit.writestr(prefix + "wheels.txt", row)
            if extra:
                kit.writestr(prefix + "extra.whl", data)
        archive.with_suffix(".zip.sha256").write_text(sha256(archive.read_bytes()).hexdigest())
        return archive

    entry = inventory(package(payload))["wheels"][name]
    assert entry["elf"] == ["cam/helper"]
    assert entry["license_field"] == "Example"
    assert entry["license_paths"] == ["cam-1.dist-info/licenses/NOTICE"]
    with pytest.raises(ValueError, match="hash mismatch"):
        inventory(package(payload + b"changed"))
    with pytest.raises(ValueError, match="wheel sets differ"):
        inventory(package(payload, extra=True))
