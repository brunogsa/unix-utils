"""Run a guard hook whose vendor adapter raises on demand.

Shared by the guard suites that prove a hook fails closed or
open when reading the call crashes, with no real bug needed.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

CRASH_MESSAGE = "simulated crash reading the call"


def run_hook_with_crashing_adapter(*, hook, payload, workdir):
    """Run a copy of hook whose adapter raises a
    RuntimeError when asked for the call's edits."""
    hooks = Path(workdir) / "hooks"
    (hooks / "lib").mkdir(parents=True)
    shutil.copy(hook, hooks / hook.name)
    shutil.copy(hook.parent / "lib" / "codex_apply_patch.py", hooks / "lib")
    shutil.copy(hook.parent / "lib" / "lib_modules.py", hooks / "lib")
    adapter = hook.parent / "lib" / "hook_vendor_adapter.py"
    crashing = adapter.read_text(encoding="utf-8") + (
        "\n\ndef _crash(self):\n"
        f"    raise RuntimeError({CRASH_MESSAGE!r})\n"
        "\n\nHookCall.edit_calls = _crash\n"
    )
    (hooks / "lib" / adapter.name).write_text(crashing, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(hooks / hook.name)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
    )
