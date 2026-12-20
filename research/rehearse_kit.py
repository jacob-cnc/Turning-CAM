"""Rehearse a trusted, locally built Debian 13 kit in a disposable user home."""

import argparse
import json
import os
import subprocess
import tempfile
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile


def rehearse(archive, root):
    with archive.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    if digest != archive.with_suffix(".zip.sha256").read_text().split()[0]:
        raise ValueError("Kit checksum mismatch")
    with ZipFile(archive) as kit:
        kit.extractall(root)
    directory = root / "Turning-CAM-Debian13"
    home = root / "Test user"
    home.mkdir()
    current = home / ".local/share/turning-cam/current"
    env = {
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "DISPLAY": os.environ["DISPLAY"],
        "XAUTHORITY": os.environ.get("XAUTHORITY", str(Path.home() / ".Xauthority")),
        "PATH": "/usr/bin:/bin",
        "QT_API": "pyqt6",
        "QT_PLUGIN_PATH": "/foreign",
        "QT_QPA_PLATFORM_PLUGIN_PATH": "/foreign",
        "QT_QPA_PLATFORM": "invalid",
        "PYTHONPATH": "/foreign",
        "LD_LIBRARY_PATH": "/foreign",
    }

    def install(*, corrupt=False):
        result = subprocess.run(
            ["sh", "install.sh"],
            cwd=directory,
            check=False,
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if corrupt:
            if result.returncode == 0 or "HASHES" not in result.stderr.upper():
                raise RuntimeError("Expected pip hash rejection", result.stderr)
        elif result.returncode:
            raise RuntimeError("Install failed", result.stderr)

    def check():
        release = current.resolve(strict=True)
        if not release.is_relative_to(home):
            raise RuntimeError("Unexpected release location")
        data = json.loads(
            subprocess.check_output(
                [str(current / "launch"), "--check-display"], cwd=root, env=env, timeout=120
            )
        )
        if (
            data["platform"] != "xcb"
            or data["desktop"]["replay"]["difference_mm2"] != 0
            or not Path(data["qt_plugins"]).resolve().is_relative_to(release)
            or Path(data["python_environment"]) != release
        ):
            raise RuntimeError("Unexpected runtime or stock difference")
        return data["source_sha256"]

    install()
    old = current.resolve(strict=True)
    source = check()
    (wheel,) = directory.glob("turning_cam-*.whl")
    raw = wheel.read_bytes()
    wheel.write_bytes(raw + b"corrupt")
    prior = set(current.parent.iterdir())
    install(corrupt=True)
    if set(current.parent.iterdir()) != prior:
        raise RuntimeError("Failed installation left a partial release or removed prior files")
    if current.resolve() != old or check() != source:
        raise RuntimeError("Failed installation changed the selected release")
    wheel.write_bytes(raw)
    install()
    if current.resolve() == old or check() != source:
        raise RuntimeError("Reinstall failed")
    pending = home / "rollback"
    pending.symlink_to(old)
    pending.replace(current)
    if current.resolve() != old or check() != source:
        raise RuntimeError("Rollback failed")
    return {"kit_sha256": digest, "source_sha256": source, "display_checks": 4}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="Turning CAM ") as temp:
        print(json.dumps(rehearse(args.archive, Path(temp))))
