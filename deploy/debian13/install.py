"""Install the local offline release as the desktop user. Run through install.sh."""

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

kit = Path(__file__).resolve().parent
base = Path.home() / ".local/share/turning-cam"
current = base / "current"
menu = Path.home() / ".local/share/applications/turning-cam-offline.desktop"


def install():
    os_info = platform.freedesktop_os_release()
    if (os_info.get("ID"), os_info.get("VERSION_ID"), platform.machine(), sys.version_info[:2]) != (
        "debian",
        "13",
        "x86_64",
        (3, 13),
    ):
        raise SystemExit("Requires Debian 13 amd64 and /usr/bin/python3.13.")
    if os.getuid() == 0 or not os.environ.get("DISPLAY"):
        raise SystemExit("Run as your normal user in a graphical session with DISPLAY. No sudo.")
    if any(x in str(base) for x in ('"', "\\", "%", "$", "`", "\n", "\r")):
        raise SystemExit("Unsupported desktop launcher path.")
    entry = (
        "[Desktop Entry]\nType=Application\nName=Turning-CAM (offline)\n"
        f'Exec="{current}/launch"\nTerminal=false\nCategories=Graphics;Engineering;\n'
    )
    if menu.is_symlink() or (menu.exists() and menu.read_text() != entry):
        raise SystemExit(f"Existing custom desktop file left unchanged: {menu}")
    if current.exists() and not current.is_symlink():
        raise SystemExit(f"Existing directory left unchanged: {current}")
    base.mkdir(parents=True, exist_ok=True)
    menu.parent.mkdir(parents=True, exist_ok=True)
    release = Path(tempfile.mkdtemp(prefix="release-", dir=base))
    try:
        pending = prepare(release, entry)
        pending.replace(current)
    except (Exception, SystemExit):
        # Only the new staging tree belongs to this attempt. A failed check
        # must leave both the active release and any rollback copies intact.
        shutil.rmtree(release)
        raise
    print("Ready. Open Turning-CAM (offline) from Applications or run", current / "launch")


def prepare(release, entry):
    print("Installing in", release, flush=True)
    python = release / "bin/python"
    pip = [python, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    subprocess.run([sys.executable, "-I", "-m", "venv", release], check=True)
    subprocess.run(
        [
            *pip,
            "install",
            "--no-index",
            "--no-cache-dir",
            "--no-compile",
            "--progress-bar",
            "off",
            "--require-hashes",
            "--only-binary=:all:",
            "-r",
            "wheels.txt",
        ],
        cwd=kit,
        check=True,
    )
    subprocess.run([*pip, "check"], check=True)
    shutil.copyfile(kit / "launch", release / "launch")
    (release / "launch").chmod(0o755)
    (wheel,) = kit.glob("turning_cam-*.whl")
    print("Checking the actual desktop and replaying the journal...", flush=True)
    subprocess.run(
        [
            python,
            "-I",
            "-m",
            "turning.environment",
            "--desktop",
            "--display",
            "--wheel",
            wheel,
            "--record",
            release / "check.json",
        ],
        check=True,
    )
    check = json.loads((release / "check.json").read_text())
    if (
        check["platform"] != "xcb"
        or Path(check["python_environment"]) != release
        or not Path(check["qt_plugins"]).resolve().is_relative_to(release)
    ):
        raise SystemExit("Unexpected display plugin or external Qt runtime. Previous release kept.")
    if not menu.exists():
        with menu.open("x") as f:
            f.write(entry)
    if current.is_symlink():
        print("Previous release:", current.resolve())
    pending = release / "activate"
    pending.symlink_to(release)
    return pending


if __name__ == "__main__":
    try:
        install()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Installation failed. No release switch. {exc}") from exc
