#!/usr/bin/env python3
# get-agent-vendor - Print which agent CLI runs this shell.
#
# Usage:
#   get-agent-vendor.py
#
# stdin: unused
# stdout: "codex" or "claude"
# exit: 0 on success

import os
import sys

CODEX_MARKERS = ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_VERSION")


def main():
    if any(marker in os.environ for marker in CODEX_MARKERS):
        print("codex")
    elif "CLAUDE_CODE_ENTRYPOINT" in os.environ:
        print("claude")
    return 0


if __name__ == "__main__":
    sys.exit(main())
