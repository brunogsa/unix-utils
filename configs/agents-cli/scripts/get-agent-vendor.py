#!/usr/bin/env python3
# get-agent-vendor - Print which agent CLI runs this shell.
#
# Usage:
#   get-agent-vendor.py [--session-id <id>]
#
# stdin: unused
# stdout: "codex" or "claude"
# exit: 0 on success, 1 on unresolved vendor, 2 on invalid
# arguments

import argparse
import json
import os
import sys
from pathlib import Path

# With a Codex marker and CLAUDE_CODE_ENTRYPOINT both set, one
# tool is nested in the other, so the tool is read from
# $AGENT_CLI_NESTED_DIR/<session-id>/vendor.json, shaped
# {"vendor": "codex"|"claude"}.
#
# AGENT_CLI_NESTED_DIR defaults to /tmp/agent-cli/nested.

CODEX_MARKERS = ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_VERSION")
CLAUDE_MARKER = "CLAUDE_CODE_ENTRYPOINT"
NESTED_DIR_VARIABLE = "AGENT_CLI_NESTED_DIR"
DEFAULT_NESTED_DIR = "/tmp/agent-cli/nested"
SESSION_ID_VARIABLE = "CODEX_SESSION_ID"


VENDORS = ("codex", "claude")


class NestedVendorError(Exception):
    pass


def has_codex_marker(environ=os.environ):
    return any(marker in environ for marker in CODEX_MARKERS)


def is_nested_session(environ=os.environ):
    """True when a Codex marker and Claude's are both set."""
    return has_codex_marker(environ) and CLAUDE_MARKER in environ


def nested_vendor_file(session_id):
    nested_dir = Path(os.environ.get(NESTED_DIR_VARIABLE, DEFAULT_NESTED_DIR))
    return nested_dir / session_id / "vendor.json"


def read_nested_vendor(session_id):
    vendor_file = nested_vendor_file(session_id)
    try:
        vendor = json.loads(vendor_file.read_text())["vendor"]
    except FileNotFoundError:
        raise NestedVendorError(f"{vendor_file} does not exist") from None
    except (ValueError, KeyError, TypeError):
        vendor = None
    if vendor not in VENDORS:
        raise NestedVendorError(
            f'{vendor_file} must hold {{"vendor": "codex"}} or {{"vendor": "claude"}}'
        )
    return vendor


def main():
    parser = argparse.ArgumentParser(description="Print which agent CLI runs this shell.")
    parser.add_argument("--session-id")
    args = parser.parse_args()

    if is_nested_session():
        session_id = args.session_id or os.environ.get(SESSION_ID_VARIABLE)
        if not session_id:
            print(
                f"both agent markers are set; pass --session-id or set "
                f"{SESSION_ID_VARIABLE} so the nested vendor.json can be found",
                file=sys.stderr,
            )
            return 1
        try:
            print(read_nested_vendor(session_id))
        except NestedVendorError as error:
            print(error, file=sys.stderr)
            return 1
    elif has_codex_marker():
        print("codex")
    else:
        print("claude")
    return 0


if __name__ == "__main__":
    sys.exit(main())
