"""List declared metadata and bundled native files without importing wheel code."""

import argparse
import json
import re
from email.parser import BytesParser
from hashlib import file_digest
from pathlib import Path, PurePosixPath
from shutil import copyfileobj
from tempfile import TemporaryFile
from zipfile import ZipFile


def describe(stream):
    with ZipFile(stream) as wheel:
        files = [name for name in wheel.namelist() if not name.endswith("/")]
        (metadata,) = [name for name in files if name.endswith(".dist-info/METADATA")]
        meta = BytesParser().parsebytes(wheel.read(metadata), headersonly=True)
        native = []
        for name in files:
            # Linux plugins and helpers need not have a .so suffix.
            with wheel.open(name) as member:
                if member.read(4) == b"\x7fELF":
                    native.append(name)
        return {
            "name": meta["Name"],
            "version": meta["Version"],
            "license_field": meta["License-Expression"] or meta["License"],
            "requires_dist": meta.get_all("Requires-Dist", []),
            "license_paths": sorted(
                name
                for name in files
                if re.search(
                    r"licen[cs]e|copying|copyright|notice|third[-_ ]?party", name, re.IGNORECASE
                )
            ),
            "elf": sorted(native),
        }


def inventory(path):
    with path.open("rb") as f:
        digest = file_digest(f, "sha256").hexdigest()
    if digest != path.with_suffix(".zip.sha256").read_text().split()[0]:
        raise ValueError("Kit checksum mismatch")
    entries = {}
    root = "Turning-CAM-Debian13/"
    with ZipFile(path) as kit:
        names = kit.namelist()
        if len(set(names)) != len(names):
            raise ValueError("Duplicate kit entry")
        rows = kit.read(root + "wheels.txt").decode("utf8").splitlines()
        for row in rows:
            match = re.fullmatch(r"\./([\w.-]+\.whl) --hash=sha256:([a-f0-9]{64})", row)
            if not match or match[1] in entries:
                raise ValueError("Invalid wheel manifest")
            name, expected = match.groups()
            with kit.open(root + name) as member, TemporaryFile() as stream:
                copyfileobj(member, stream)
                stream.seek(0)
                if file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Wheel hash mismatch for {name}")
                stream.seek(0)
                entries[name] = {"sha256": expected, **describe(stream)}
        actual = {n for n in names if PurePosixPath(n).suffix == ".whl"}
        if not entries or actual != {root + n for n in entries}:
            raise ValueError("Kit and manifest wheel sets differ")
    return {"kit_sha256": digest, "wheels": entries}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    print(json.dumps(inventory(parser.parse_args().kit), indent=2, sort_keys=True))
