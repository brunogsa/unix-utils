import json
import shutil
from pathlib import Path


def copy_stop_libraries(hooks):
    lib = hooks / "lib"
    lib.mkdir(exist_ok=True)
    for name in ("hook_vendor_adapter.py", "stop_hook_contract.py"):
        shutil.copy2(Path(__file__).resolve().parents[1] / "lib" / name, lib / name)


def reason_of(result):
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    return decision["reason"]


def assert_silent(result):
    assert (result.returncode, result.stdout) == (0, ""), result.stderr
