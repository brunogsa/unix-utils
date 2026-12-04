import os
import subprocess
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def run_cli(tmp_path, script_name, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {
        "PATH": os.environ["PATH"],
        "LC_ALL": "C",
        "HOME": str(home),
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(
        [str(SCRIPTS_DIR / script_name), *map(str, args)],
        capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
    )
