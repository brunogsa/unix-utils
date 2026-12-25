import sys
from pathlib import Path

import pytest


def detach_scripts_package():
    return {
        name: sys.modules.pop(name)
        for name in tuple(sys.modules)
        if name == "scripts" or name.startswith("scripts.")
    }


@pytest.fixture(autouse=True)
def isolate_skill_scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    harness_modules = detach_scripts_package()
    try:
        yield
    finally:
        detach_scripts_package()
        sys.modules.update(harness_modules)
