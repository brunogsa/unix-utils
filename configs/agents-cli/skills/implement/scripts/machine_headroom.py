import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from machine.headroom import probe_headroom


def headroom_hold(timeout):
    try:
        probe_headroom(timeout)
    except ValueError as error:
        return str(error)
    return ""
