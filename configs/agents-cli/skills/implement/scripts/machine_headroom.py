import subprocess
from pathlib import Path


PROBE = Path(__file__).resolve().parents[3] / "scripts/check-machine-headroom.py"


class NoCpuCapacity(ValueError):
    pass


def probe_headroom(timeout):
    try:
        probe = subprocess.run(
            [str(PROBE)], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(f"Headroom timed out after {timeout}s") from None
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Headroom unavailable. {error}") from error
    verdict = probe.stdout.strip()
    fields = verdict.split()
    if "machine_offer=0" in fields:
        raise NoCpuCapacity(f"Headroom held. {verdict}")
    if probe.returncode == 0 and fields[:1] == ["HEADROOM=GO"] and len(verdict.splitlines()) == 1:
        return verdict
    raise ValueError(f"Headroom held. {verdict or probe.stderr.strip() or 'Missing result'}")


def headroom_hold(timeout):
    try:
        probe_headroom(timeout)
    except ValueError as error:
        return str(error)
    return ""
