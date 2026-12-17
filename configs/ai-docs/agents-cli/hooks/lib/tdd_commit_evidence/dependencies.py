import importlib.util
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

HOOKS_DIR = Path(__file__).resolve().parents[2]


def load_module(name: str, path: Path) -> ModuleType:
    # Hyphenated filenames cannot be named by a bare import.
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report_files = load_module("check_tdd_green_coder_report_files", HOOKS_DIR / "check-tdd-green-coder-report-files.py")
parse_shell_command = load_module("parse_shell_command", HOOKS_DIR / "lib" / "parse-shell-command.py")
suppression_patterns = load_module("suppression_patterns", HOOKS_DIR / "lib" / "suppression_patterns.py")
vendor_adapter = load_module("hook_vendor_adapter", HOOKS_DIR / "lib" / "hook_vendor_adapter.py")
plain_search = load_module("plain_search", HOOKS_DIR / "lib" / "plain_search.py")
stamp_lib = load_module("tdd_evidence_stamp", HOOKS_DIR / "lib" / "tdd_evidence_stamp.py")
staged_file_checks = load_module("staged_file_checks", HOOKS_DIR / "lib" / "staged_file_checks.py")
raw_log_checks = load_module("raw_log_checks", HOOKS_DIR / "lib" / "raw_log_checks.py")
if TYPE_CHECKING:
    from .. import per_layer_red_proof as red_proof
else:
    red_proof = load_module("per_layer_red_proof", HOOKS_DIR / "lib" / "per_layer_red_proof.py")
quoted_message_text = load_module("quoted_message_text", HOOKS_DIR / "lib" / "quoted_message_text.py")
