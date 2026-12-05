import importlib.util
import json
import os
import subprocess
from bisect import bisect_left
from pathlib import Path

from .lexing import CommentRange


ADAPTER = Path(__file__).with_name("read-typescript-comments.js")
NODE_MODULES = Path(__file__).resolve().parent.parent / "node_modules"
INSTALLED_TOOL_PATHS = Path(__file__).resolve().parents[3] / "hooks" / "lib" / "installed_tool_paths.py"


def _load_installed_tool_paths():
    spec = importlib.util.spec_from_file_location("installed_tool_paths", INSTALLED_TOOL_PATHS)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {INSTALLED_TOOL_PATHS}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def installed_node_modules():
    return _load_installed_tool_paths().installed_path(NODE_MODULES)


def _scanner_env():
    env = dict(os.environ)
    node_modules = installed_node_modules()
    if node_modules.is_dir():
        env["NODE_PATH"] = os.pathsep.join(filter(None, [str(node_modules), env.get("NODE_PATH")]))
    return env


class TypeScriptScannerError(Exception):
    pass


def _surrogate_gaps(text: str) -> list[int]:
    gaps = []
    if not text.isascii():
        for index, char in enumerate(text):
            if ord(char) > 0xFFFF:
                gaps.append(index + len(gaps) + 1)
    return gaps


def _code_point_offset(offset: int, gaps: list[int], length: int) -> int:
    if type(offset) is not int or not 0 <= offset <= length + len(gaps):
        raise ValueError("offset outside the source")
    additional_units = bisect_left(gaps, offset)
    if additional_units < len(gaps) and gaps[additional_units] == offset:
        raise ValueError("offset between UTF-16 surrogate units")
    return offset - additional_units


def _decode_ranges(text: str, response: str, file: str | Path) -> list[CommentRange]:
    gaps = _surrogate_gaps(text)
    try:
        ranges = json.loads(response)
        if not isinstance(ranges, list):
            raise ValueError("ranges must form an array")
        return [
            (
                _code_point_offset(span["start"], gaps, len(text)),
                _code_point_offset(span["end"], gaps, len(text)),
            )
            for span in ranges
        ]
    except (ValueError, TypeError, KeyError) as error:
        raise TypeScriptScannerError(f"invalid TypeScript scanner response for {file}") from error


def scan_typescript_comments(text: str, file: str | Path) -> list[CommentRange]:
    try:
        result = subprocess.run(
            ["node", str(ADAPTER)],
            input=json.dumps({"file": str(file), "text": text}),
            encoding="utf-8",
            capture_output=True,
            check=False,
            env=_scanner_env(),
        )
    except OSError as error:
        raise TypeScriptScannerError(f"cannot start the TypeScript scanner for {file}: {error}") from error
    if result.returncode:
        detail = result.stderr.rstrip() or f"TypeScript scanner exited {result.returncode} for {file}"
        raise TypeScriptScannerError(detail)
    return _decode_ranges(text, result.stdout, file)
