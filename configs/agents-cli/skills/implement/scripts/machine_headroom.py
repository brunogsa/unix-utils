import subprocess
from pathlib import Path


PROBE = Path(__file__).resolve().parents[3] / "scripts/check-machine-headroom.py"


def headroom_hold(timeout):
    try:
        probe = subprocess.run(
            [str(PROBE)], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"Headroom timed out after {timeout}s"
    except (OSError, UnicodeError) as error:
        return f"Headroom unavailable. {error}"
    verdict = probe.stdout.strip()
    if probe.returncode == 0 and verdict.split()[:1] == ["HEADROOM=GO"] and len(verdict.splitlines()) == 1:
        return ""
    return f"Headroom held. {verdict or probe.stderr.strip() or 'Missing result'}"
