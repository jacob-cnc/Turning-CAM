"""Bundle a freshly built Turning-CAM wheel and four pinned Linux wheels."""

from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from sys import argv
from zipfile import ZipFile, ZipInfo

# The three upstream version pins come from pyproject.toml. Shiboken tracks Qt.
EXPECTED = {
    "cadquery_ocp_novtk-8.0.1.1.0-cp313-cp313-manylinux_2_28_x86_64.whl": "65c56795870b1249a0ad9ef0814a38844be64bcdc2b86beaab01f9416edcc14b",
    "cadquery_ocp_proxy-8.0.1.1.0-py3-none-any.whl": "98c71bb60cfb651afe179b134ab88580fd75384fce0cc6d633f727002cd18abd",
    "pyside6_essentials-6.12.1-cp310-abi3-manylinux_2_34_x86_64.whl": "a00502f8690532b30eb5a40fc2b9268cb43448c668030812f29b542c09f5cec2",
    "shiboken6-6.12.1-cp310-abi3-manylinux_2_34_x86_64.whl": "d03e14ac31e1c14929ac3962120000165a14d87ffef518c6b06457786c1b6f03",
}


def digest(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def member(name):
    """Use the ZIP epoch and deterministic Unix modes independently of local metadata."""
    info = ZipInfo("Turning-CAM-Debian13/" + name)
    info.create_system = 3
    info.external_attr = (0o100755 if name in ("install.sh", "launch") else 0o100644) << 16
    return info


def bundle(wheels, archive):
    (wheel,) = wheels.glob("turning_cam-*-py3-none-any.whl")
    pins = {**EXPECTED, wheel.name: digest(wheel)}
    for name, expected in pins.items():
        if digest(wheels / name) != expected:
            raise ValueError(f"Wheel hash mismatch for {name}")
    source = Path(__file__).parent / "debian13"
    checksum = archive.with_suffix(".zip.sha256")
    if checksum.exists():
        raise FileExistsError(checksum)
    with ZipFile(archive, "x") as out:
        for name in ("README.md", "install.sh", "install.py", "launch"):
            out.writestr(member(name), (source / name).read_text(encoding="utf8").encode())
        for name in pins:
            with (wheels / name).open("rb") as src, out.open(member(name), "w") as dest:
                copyfileobj(src, dest)
        out.writestr(
            member("wheels.txt"),
            "".join(f"./{name} --hash=sha256:{value}\n" for name, value in pins.items()),
        )
    with checksum.open("x", encoding="utf8", newline="\n") as f:
        f.write(f"{digest(archive)}  {archive.name}\n")


if __name__ == "__main__":
    if len(argv) != 3 or Path(argv[2]).suffix != ".zip":
        raise SystemExit("Usage: python deploy/bundle.py WHEEL_DIRECTORY NEW_ARCHIVE.zip")
    bundle(Path(argv[1]), Path(argv[2]))
