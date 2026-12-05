import importlib.util
from pathlib import Path

INSTALLED_TOOL_PATHS = Path(__file__).resolve().parents[2] / "hooks" / "lib" / "installed_tool_paths.py"


def _load_installed_tool_paths():
    spec = importlib.util.spec_from_file_location("installed_tool_paths", INSTALLED_TOOL_PATHS)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {INSTALLED_TOOL_PATHS}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOCAL_NODE_MODULES = Path(__file__).resolve().parent / "node_tools" / "node_modules"
NODE_TOOLS = _load_installed_tool_paths().installed_path(LOCAL_NODE_MODULES).parent
NODE_TOOLS_BIN = NODE_TOOLS / "node_modules" / ".bin"
