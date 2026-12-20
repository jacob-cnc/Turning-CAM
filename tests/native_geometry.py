"""Geometry-only LinuxCNC Python callback probe for fixed test fixtures.

Run in a fresh temporary directory. Synthetic zero offsets. The standalone
rs274 test covers tool changes separately. No machine interface is used.
"""

import json
from pathlib import Path

import gcode


class Trace:
    parameter_file = "probe.var"

    def __init__(self):
        self.moves = []

    def get_external_length_units(self):
        return 1.0

    def get_external_angular_units(self):
        return 1.0

    def get_axis_mask(self):
        return 7

    def get_tool(self, index):
        return (index if index <= 10 else -1, *([0.0] * 12), 0)

    def next_line(self, state):
        self.line = state.sequence_number

    def straight_traverse(self, *args):
        self.moves.append(["rapid", *args])

    def rigid_tap(self, *args):
        self.moves.append(["tap", *args])

    def straight_feed(self, *args):
        self.moves.append(["line", *args])

    def arc_feed(self, *args):
        self.moves.append(["arc", *args])

    def unused(self, *args):
        return 0

    dwell = unused  # The standalone canonical trace checks stationary pauses.
    comment = set_plane = set_feed_rate = set_g5x_offset = set_g92_offset = set_xy_rotation = (
        check_abort
    ) = unused


def run():
    source = Path("probe.ngc")
    dest = Path("geometry.ngc")
    dest.write_text(
        "".join(
            x for x in source.read_text().splitlines(True) if " M6" not in x and " G43" not in x
        )
    )
    cb = Trace()
    code, line = gcode.parse(str(dest), cb, "", "")
    if code >= gcode.MIN_ERROR:
        raise ValueError((code, line, gcode.strerror(code)))
    print("TRACE " + json.dumps(cb.moves, separators=(",", ":")))


if __name__ == "__main__":
    run()
