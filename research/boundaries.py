"""Reproduce stock comparison evidence from an installed build, without a controller."""

import json
from argparse import ArgumentParser
from pathlib import Path

from turning.audit import audit

if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument(
        "--templates",
        action="store_true",
        help="Regenerate each built-in desktop job separately in both units",
    )
    print(
        json.dumps(
            audit(Path(__file__).resolve().parents[1], parser.parse_args().templates),
            indent=2,
            sort_keys=True,
        )
    )
