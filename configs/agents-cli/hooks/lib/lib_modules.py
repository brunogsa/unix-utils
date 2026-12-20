import importlib.util
from pathlib import Path

LIB_DIR = Path(__file__).resolve().parent


def load_lib_module(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), LIB_DIR / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {LIB_DIR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
