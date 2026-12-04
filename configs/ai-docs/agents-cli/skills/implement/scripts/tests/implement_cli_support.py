import os
import subprocess
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def isolated_env(tmp_path):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return {
        "PATH": os.environ["PATH"],
        "LC_ALL": "C",
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def run_cli(tmp_path, script_name, *args):
    return subprocess.run(
        [str(SCRIPTS_DIR / script_name), *map(str, args)],
        capture_output=True, text=True, env=isolated_env(tmp_path), stdin=subprocess.DEVNULL,
    )
