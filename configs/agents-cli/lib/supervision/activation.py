import os
from pathlib import Path
import subprocess

from .checkpoint import CheckpointError, _private_file, _private_root


STATE_ROOT = Path.home() / ".local/state/agent-cli/supervision"
INSTALLATION = Path(__file__).resolve().parents[4]
APPROVAL = "approved-revision"


def installed_revision() -> bytes:
    result = subprocess.run(
        ["/usr/bin/git", "--git-dir=.git", "rev-parse", "--verify", "HEAD^{commit}"],
        cwd=INSTALLATION, env={}, capture_output=True, check=True, timeout=1,
    )
    return result.stdout


def is_active() -> bool:
    try:
        with _private_root(STATE_ROOT) as directory:
            with _private_file(directory=directory, name=APPROVAL) as descriptor:
                approved = os.read(descriptor, 66)
        return INSTALLATION == Path.home() / "unix-utils" and approved == installed_revision()
    except (CheckpointError, OSError, subprocess.SubprocessError):
        return False
