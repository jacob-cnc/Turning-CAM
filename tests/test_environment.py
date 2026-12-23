import json
import subprocess
import sys


def test_offline_in_clean_process():
    code = """from turning.environment import probe
import sys
assert probe()['machine_qualification']=='unverified'
assert not {'PySide6','PyQt5','hal','linuxcnc','convlathe'} & sys.modules.keys()
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)


def test_desktop_is_optional():
    import importlib.util

    import pytest

    if not importlib.util.find_spec("PySide6"):
        pytest.skip("desktop extra not installed")
    out = subprocess.check_output([sys.executable, "-I", "-m", "turning.environment", "--qt"])
    assert json.loads(out)["platform"] == "offscreen"
    out = subprocess.check_output(
        [sys.executable, "-I", "-m", "turning.environment", "--desktop"], timeout=240
    )
    data = json.loads(out)
    assert data["machine_qualification"] == "unverified"
    review = data["desktop"]
    assert review["arcs"] == 2
    assert review["replay"]["difference_mm2"] == 0
    assert review["frames"][-1] == "33/33"


def test_installed_modules_match_checkout():
    from pathlib import Path

    from turning.build_info import fingerprint, source_id, sources

    checkout = Path(__file__).resolve().parents[1] / "src" / "turning"
    assert fingerprint(sources(checkout)) == source_id()


def test_source_identity_is_portable_and_tracks_module_paths():
    from turning.build_info import fingerprint

    files = {"x.py": b"x\n", "desktop/y.py": b"y\n"}
    expected = fingerprint(files)
    assert expected == fingerprint({"desktop/y.py": b"y\r\n", "x.py": b"x\r\n"})
    assert expected != fingerprint({**files, "x.py": b"X\n"})
    assert expected != fingerprint({"x.py": b"x\n", "y.py": b"y\n"})
    assert expected != fingerprint({**files, "old.py": b""})


def test_wheel_checks_installed_files_and_entry_points(tmp_path, monkeypatch):
    from hashlib import sha256
    from types import SimpleNamespace
    from zipfile import ZipFile

    import pytest

    from turning import build_info as bi

    root = tmp_path / "turning"
    root.mkdir()
    meta = tmp_path / f"turning_cam-{bi.__version__}.dist-info"
    meta.mkdir()
    paths = [root / "app.py", *(meta / key for key in ("METADATA", "WHEEL", "entry_points.txt"))]
    path = tmp_path / "build.whl"
    with ZipFile(path, "w") as archive:
        for file in paths:
            file.write_bytes(file.name.encode())
            archive.write(file, file.relative_to(tmp_path))
    dist = SimpleNamespace(version=bi.__version__, locate_file=tmp_path.joinpath)
    monkeypatch.setattr(bi, "distribution", lambda _: dist)
    monkeypatch.setattr(bi, "PACKAGE", root)
    assert bi.check_wheel(path) == sha256(path.read_bytes()).hexdigest()
    paths[0].write_bytes(b"changed")
    with pytest.raises(ValueError, match="app.py"):
        bi.check_wheel(path)
    paths[0].write_bytes(b"app.py")
    paths[-1].write_bytes(b"stale")
    with pytest.raises(ValueError, match="entry_points.txt"):
        bi.check_wheel(path)
    (root / "legacy.py").write_bytes(b"")
    with pytest.raises(ValueError, match="legacy.py"):
        bi.check_wheel(path)
    dist.version = "0"
    with pytest.raises(ValueError, match="isolated"):
        bi.check_wheel(path)
