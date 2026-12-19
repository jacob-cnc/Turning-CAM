"""Offline build identification. No controller, network, Git or Qt dependency."""

from hashlib import file_digest, sha256
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZipFile

from . import __version__

PACKAGE = Path(__file__).resolve().parent


def sources(root):
    return {
        p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.py") if p.is_file()
    }


def fingerprint(files):
    """A checkout and an install may use different line endings on Windows."""
    digest = sha256()
    for name, data in sorted(files.items()):
        digest.update(name.encode("utf8") + b"\0")
        digest.update(sha256(data.replace(b"\r\n", b"\n")).digest())
    return digest.hexdigest()


def source_id():
    return fingerprint(sources(PACKAGE))


def check_wheel(path):
    """Compare the imported package and installed metadata to a specific wheel."""
    dist = distribution("turning-cam")
    if dist.version != __version__ or dist.locate_file("turning").resolve() != PACKAGE:
        raise ValueError("Use the installed Turning CAM wheel in an isolated environment")
    installed = sources(PACKAGE)
    info = f"turning_cam-{__version__}.dist-info/"
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with ZipFile(stream) as wheel:
            names = wheel.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Duplicate wheel members")
            modules = {
                name.removeprefix("turning/")
                for name in names
                if name.startswith("turning/") and name.endswith(".py")
            }
            if modules != installed.keys():
                differences = ", ".join(sorted(modules ^ installed.keys()))
                raise ValueError(f"Wheel module list differs from installation · {differences}")
            for name, data in installed.items():
                if wheel.read("turning/" + name) != data:
                    raise ValueError(f"Installed module differs from wheel · {name}")
            for key in ("METADATA", "entry_points.txt", "WHEEL"):
                name = info + key
                if name not in names or wheel.read(name) != dist.locate_file(name).read_bytes():
                    raise ValueError(f"Wheel metadata differs from installation · {key}")
    return digest
