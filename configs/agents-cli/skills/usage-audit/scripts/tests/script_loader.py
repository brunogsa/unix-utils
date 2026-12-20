"""Load a usage-audit script by file path, for the tests.

A dash-named script is no importable module name, so a test
imports it by its path under scripts/.
"""

import importlib.util
from pathlib import Path

SCRIPTS = Path(__file__).parent.parent


def load_script(module_name, file_name):
    spec = importlib.util.spec_from_file_location(
        module_name, SCRIPTS / file_name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
