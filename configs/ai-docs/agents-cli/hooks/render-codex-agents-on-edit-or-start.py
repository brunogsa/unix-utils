#!/usr/bin/env python3
# render-codex-agents-on-edit-or-start.py - Re-render Codex agents.
#
# Usage:
#   render-codex-agents-on-edit-or-start.py [--agents-dir D]
#       [--codex-agents-dir D] [--out-dir D]
#
# stdin: the Codex hook event JSON (SessionStart, or a
# PostToolUse apply_patch call)
# stdout: nothing
# exit: 0 always; a failure prints one warning line on stderr

import argparse
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent
HARNESS = HOOKS_DIR.parent
LIB_DIR = HOOKS_DIR / "lib"
RENDERER = HARNESS / "scripts" / "render-codex-agents.py"
SESSION_START_EVENT = "SessionStart"
WARNING_PREFIX = "render-codex-agents-on-edit-or-start: "
AGENT_SOURCE_SUFFIX = ".md"
CODEX_ONLY_AGENT_SOURCE_SUFFIX = ".toml"


def load_lib_module(name):
    path = LIB_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def source_suffix_by_folder(args):
    # The renderer reads each folder's files of one suffix
    # only, so a patch elsewhere cannot change a render.
    return {
        args.agents_dir.resolve(): AGENT_SOURCE_SUFFIX,
        args.codex_agents_dir.resolve(): CODEX_ONLY_AGENT_SOURCE_SUFFIX,
    }


def touches_agent_source(payload, suffix_by_folder):
    # A patch path may be relative to the session folder, and
    # ~/.claude links into the repo, so both sides resolve.
    #
    # A patch line the parser cannot read may still touch an
    # agent, and an unneeded render writes nothing, so it
    # counts as a touch.
    adapter = load_lib_module("hook_vendor_adapter")
    try:
        edit_calls = adapter.hook_call_of(payload).edit_calls()
    except adapter.UnknownPatchMarker:
        return True
    paths = [Path(tool_input["file_path"]) for _, tool_input in edit_calls]
    cwd = Path(payload.get("cwd") or ".")
    return any(
        suffix_by_folder.get((cwd / path).resolve().parent) == path.suffix
        for path in paths
    )


def should_render(payload, suffix_by_folder):
    if payload.get("hook_event_name") == SESSION_START_EVENT:
        return True
    return touches_agent_source(payload, suffix_by_folder)


def render(renderer_args):
    result = subprocess.run(
        [sys.executable, str(RENDERER), *renderer_args],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        detail = " | ".join(result.stderr.strip().splitlines())
        raise RuntimeError(f"render failed (exit {result.returncode}): {detail}")


def parse_args():
    parser = argparse.ArgumentParser(description="Re-render Codex agents.")
    parser.add_argument("--agents-dir", type=Path, default=HARNESS / "agents")
    parser.add_argument(
        "--codex-agents-dir", type=Path, default=HARNESS / "codex" / "agents"
    )
    parser.add_argument("--out-dir", type=Path)
    return parser.parse_args()


def renderer_args_of(args):
    renderer_args = [
        "--agents-dir", str(args.agents_dir),
        "--codex-agents-dir", str(args.codex_agents_dir),
    ]
    if args.out_dir is not None:
        renderer_args += ["--out-dir", str(args.out_dir)]
    return renderer_args


def main():
    # A failed render must never block Codex, so every error
    # becomes one stderr line and exit 0.
    try:
        args = parse_args()
        payload = json.loads(sys.stdin.read())
        if not isinstance(payload, dict):
            raise ValueError(f"stdin is not a JSON object: {payload!r:.200}")
        if should_render(payload, source_suffix_by_folder(args)):
            render(renderer_args_of(args))
    except Exception as error:
        print(f"{WARNING_PREFIX}{error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
