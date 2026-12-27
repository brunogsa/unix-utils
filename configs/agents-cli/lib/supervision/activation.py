from pathlib import Path
import subprocess
STATE_ROOT = Path.home() / ".local/state/agent-cli/supervision"


def is_active() -> bool:
    return False
