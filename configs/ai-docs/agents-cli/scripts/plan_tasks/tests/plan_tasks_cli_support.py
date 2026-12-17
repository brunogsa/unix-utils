import os
import subprocess
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
CHECKOUT_SCRIPTS = SCRIPTS_DIR.parent if SCRIPTS_DIR.name == "mutants" else SCRIPTS_DIR


def write_plan(tmp_path, name, section, body):
    path = tmp_path / f"{name}.md"
    path.write_text(f"## {section}\n\n{body}\n", encoding="utf-8")
    return path


def run_cli(tmp_path, script_name, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    return subprocess.run(
        [str(CHECKOUT_SCRIPTS / script_name), *map(str, args)],
        capture_output=True,
        text=True,
        env=env,
    )
