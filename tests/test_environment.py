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
