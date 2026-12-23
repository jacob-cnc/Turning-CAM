"""Small checks from recorded interpreter callbacks for hosts without LinuxCNC."""

from native_stock import check_case, read_callbacks
from test_native import fixture_rows, manual_fixtures

from turning.examples import journal


def test_recorded_native_arcs_and_axial_cycle():
    archive = read_callbacks()
    for case in fixture_rows({"journal": journal()}):
        assert archive[0][case[0]]["arcs"] > 0
        check_case(*case, *archive)
    cycles = 0
    for case in manual_fixtures():
        name, body, rows, _ = case
        if name.startswith("center_cycle_"):
            assert "G83 " in body and len(rows) > len({n for n, *_ in rows})
            check_case(*case, *archive)
            cycles += 1
            if cycles == 2:
                break
    assert cycles == 2
