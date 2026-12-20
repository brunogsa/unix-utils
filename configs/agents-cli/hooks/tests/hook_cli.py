import importlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli


def run_hook_in_process(hook, payload):
    return run_python_cli(hook, stdin=json.dumps(payload))


def launch_hook_with_raw_stdin(hook, raw):
    return subprocess.run(
        [sys.executable, str(hook)], input=raw, capture_output=True, text=True, timeout=30,
    )
