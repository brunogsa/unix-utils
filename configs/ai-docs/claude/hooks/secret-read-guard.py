#!/usr/bin/env python3
# secret-read-guard - Deny a shell command naming a secret path.
#
# Usage (Codex PreToolUse hook, matcher Bash):
#   secret-read-guard.py < tool-call.json
#
# stdin: the PreToolUse JSON payload.
#
# stdout: a deny decision as JSON when the command names a
#   path from permissions.deny in the settings.json beside
#   hooks/; nothing otherwise.
#
# exit: 0 always; the deny lives in the JSON, and malformed
#   input or an internal error fails open.
#
# Best effort only: the shell can still build a protected
# path this text match never sees. These forms pass:
#
# - A glob: cat ~/.ss?/id_rsa reaches ~/.ssh.
# - A backslash escape: cat ~/.s\sh/id_rsa reaches ~/.ssh.
# - A cd through a glob, then a bare filename:
#   cd ~/.ss* && cat id_rsa reaches ~/.ssh.
#
# The hard boundary is the Read(...) deny list in
# settings.json, which Claude Code enforces itself.

import json
import os
import re
import sys
from pathlib import Path

# A Codex profile with deny-read cannot extend
# danger-full-access, so a hook stands in:
# https://learn.chatgpt.com/docs/config-file/config-reference
#
# Deny shape: https://learn.chatgpt.com/docs/hooks
SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.json"
READ_RULE = re.compile(r"^Read\((~/[^*)]+?)(?:/\*\*?)?\)$")
HOME_FORMS = (r"${HOME}", "$HOME")
SHELL_QUOTES = ("'", '"')


def protected_paths():
    """Each `~/...` path of a Read(...) deny rule, glob cut."""
    settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    rules = settings.get("permissions", {}).get("deny", [])
    matches = (READ_RULE.match(rule) for rule in rules)
    return [match.group(1) for match in matches if match]


def without_quotes(command):
    # The shell joins quoted pieces into one word, so
    # ~/'.ssh'/id_rsa and "$HOME"/.ssh name ~/.ssh too.
    for quote in SHELL_QUOTES:
        command = command.replace(quote, "")
    return command


def with_home_as_tilde(command):
    for form in HOME_FORMS:
        command = command.replace(form, "~")
    home = os.environ.get("HOME") or str(Path.home())
    return command.replace(home.rstrip("/") + "/", "~/")


def names_path(command, path):
    # A path ends at a non-name character, so ~/.ssh-notes and
    # ~/.config/ghostty stay allowed; a leading name character,
    # dot, slash or tilde makes it part of a longer path.
    # Both bounds are lookarounds, so the match eats no text.
    pattern = rf"(?<![\w~/.-]){re.escape(path)}(?![\w.-])"
    return re.search(pattern, command) is not None


def first_protected_path_in(command):
    normalized = with_home_as_tilde(without_quotes(command))
    for path in protected_paths():
        # The tail alone (.ssh for ~/.ssh) catches a relative
        # read after cd ~; the left bound still skips a tail
        # inside a longer path such as ~/projects/.ssh.
        home_relative = path.removeprefix("~/")
        if names_path(normalized, path) or names_path(normalized, home_relative):
            return path
    return None


def main():
    try:
        payload = json.loads(sys.stdin.read())
        if payload.get("tool_name") != "Bash":
            return
        command = payload["tool_input"]["command"]
        path = first_protected_path_in(command)
    except Exception:
        # fail open: a bug here must not block every command
        return
    if path:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    f"The command names {path}, a secret "
                    "path the harness never reads."
                ),
            }
        }))


if __name__ == "__main__":
    main()
