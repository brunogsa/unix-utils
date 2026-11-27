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
# - A name built at run time by eval, a variable or a command
#   substitution: eval "cat ~/.$(echo ssh)/id_rsa".
#
# - A cd through a glob, then a bare filename:
#   cd ~/.ss* && cat id_rsa reaches ~/.ssh.
#
# The hard boundary is the Read(...) deny list in
# settings.json, which Claude Code enforces itself.

import json
import os
import re
import shlex
import sys
from pathlib import Path

# A Codex profile with deny-read cannot extend
# danger-full-access, so a hook stands in:
# https://developers.openai.com/codex/permissions
#
# Deny shape: https://developers.openai.com/codex/hooks
SETTINGS_PATH = Path(__file__).resolve().parent.parent / "settings.json"
READ_RULE = re.compile(r"^Read\((~/[^*)]+?)(?:/\*\*?)?\)$")
HOME_FORMS = (r"${HOME}", "$HOME")
SHELL_QUOTING = ("'", '"', "\\")
ANY_ACCOUNT_HOME = re.compile(r"^/(?:Users|home)/[^/]+/")


def protected_paths():
    """Each `~/...` path of a Read(...) deny rule, glob cut."""
    settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    rules = settings.get("permissions", {}).get("deny", [])
    matches = (READ_RULE.match(rule) for rule in rules)
    return [match.group(1) for match in matches if match]


def without_quoting(command):
    # The shell joins quoted and escaped pieces into one word,
    # so ~/'.ssh'/id_rsa, "$HOME"/.ssh and ~/.s\sh name ~/.ssh.
    for mark in SHELL_QUOTING:
        command = command.replace(mark, "")
    return command


def home_dir():
    return (os.environ.get("HOME") or str(Path.home())).rstrip("/")


def with_home_as_tilde(command):
    for form in HOME_FORMS:
        command = command.replace(form, "~")
    return command.replace(home_dir() + "/", "~/")


def shell_words(command):
    """The command's words as the shell splits them, or [] for
    a command shlex cannot parse, such as an unbalanced quote;
    the text match over the raw command still runs then."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return []


def normalized_word(word):
    # ~/./.ssh and ~/projects/../.ssh both name ~/.ssh.
    word = with_home_as_tilde(word)
    if word == "~" or word.startswith("~/"):
        word = home_dir() + word[1:]
    return os.path.normpath(word)


def home_relative_part(word):
    """The word's part below a home folder: below $HOME or any
    /Users/<name> or /home/<name> for an absolute word, the
    whole word for a relative one, None for other paths."""
    if word.startswith(home_dir() + "/"):
        return word[len(home_dir()) + 1:]
    if not os.path.isabs(word):
        return word
    account_home = ANY_ACCOUNT_HOME.match(word)
    return word[account_home.end():] if account_home else None


def word_names_path(word, home_relative):
    below_home = home_relative_part(word)
    if below_home is None:
        return False
    return below_home == home_relative or below_home.startswith(home_relative + "/")


def names_path(command, path):
    # A path ends at a non-name character, so ~/.ssh-notes and
    # ~/.config/ghostty stay allowed; a leading name character,
    # dot, slash or tilde makes it part of a longer path.
    # Both bounds are lookarounds, so the match eats no text.
    pattern = rf"(?<![\w~/.-]){re.escape(path)}(?![\w.-])"
    return re.search(pattern, command) is not None


def first_protected_path_in(command):
    normalized = with_home_as_tilde(without_quoting(command))
    words = [normalized_word(word) for word in shell_words(command)]
    for path in protected_paths():
        # The tail alone (.ssh for ~/.ssh) catches a relative
        # read after cd ~; the left bound still skips a tail
        # inside a longer path such as ~/projects/.ssh.
        home_relative = path.removeprefix("~/")
        is_in_text = names_path(normalized, path) or names_path(normalized, home_relative)
        if is_in_text or any(word_names_path(word, home_relative) for word in words):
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
