import importlib.util
from pathlib import Path

from quality_metrics.python_test_selection import MUTANTS_FOLDER


def _scripts_dir():
    directory = Path(__file__).resolve().parents[1]
    if directory.name == MUTANTS_FOLDER:
        return directory.parent
    return directory


SCRIPTS_DIR = _scripts_dir()
INSTALLED_TOOL_PATHS = SCRIPTS_DIR.parent / "hooks" / "lib" / "installed_tool_paths.py"


def _load_installed_tool_paths():
    spec = importlib.util.spec_from_file_location("installed_tool_paths", INSTALLED_TOOL_PATHS)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {INSTALLED_TOOL_PATHS}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOCAL_NODE_MODULES = SCRIPTS_DIR / "quality_metrics" / "node_tools" / "node_modules"
NODE_TOOLS = _load_installed_tool_paths().installed_path(LOCAL_NODE_MODULES).parent
NODE_TOOLS_BIN = NODE_TOOLS / "node_modules" / ".bin"
