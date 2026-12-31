import importlib.util

from quality_metrics.python_test_selection import checkout_scripts_dir


SCRIPTS_DIR = checkout_scripts_dir()
INSTALLED_TOOL_PATHS = SCRIPTS_DIR.parent / "hooks" / "lib" / "installed_tool_paths.py"


def _load_installed_tool_paths():
    spec = importlib.util.spec_from_file_location("installed_tool_paths", INSTALLED_TOOL_PATHS)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {INSTALLED_TOOL_PATHS}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOCAL_NODE_MODULES = SCRIPTS_DIR / "quality_metrics" / "node_tools" / "node_modules"
tool_paths = _load_installed_tool_paths()
NODE_TOOLS = tool_paths.installed_path(LOCAL_NODE_MODULES).parent
NODE_TOOLS_BIN = NODE_TOOLS / "node_modules" / ".bin"
