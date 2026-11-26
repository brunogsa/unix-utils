#!/usr/bin/env python3
# check-codex-session-policy - Write the session-start marker
# and warn about features the workspace policy blocks.
#
# Usage:
#   check-codex-session-policy.py   (Codex SessionStart hook)
#
# stdin: the SessionStart hook JSON, with session_id, source
#   and cwd.
#
# stdout: one {"systemMessage": ...} JSON line naming each
#   blocked feature and any approval or sandbox override in
#   every repo .codex/config.toml from cwd up to the git root;
#   nothing when none is detected.
#
# stderr: why the payload or the marker write was unusable.
#
# exit: 0 always, so no outcome stops the rest of the session.
#
# Env overrides, used by tests:
#   AGENT_CLI_SESSION_START_DIR  marker folder
#   CODEX_HOME                   holds models_cache.json
#   CODEX_REQUIREMENTS_TOML      admin requirements file

import io
import json
import os
import sys
import tomllib
from pathlib import Path

DEFAULT_MARKER_DIR = "/tmp/agent-cli/session-start"
DEFAULT_REQUIREMENTS = "/etc/codex/requirements.toml"
FULL_ACCESS_SANDBOX = "danger-full-access"
NO_PROMPT_APPROVAL = "never"
ASTRA_MODEL = "gpt-6.2-astra"
LISTED_VISIBILITY = "list"
REPO_CONFIG = Path(".codex") / "config.toml"
OVERRIDE_KEYS = ("approval_policy", "sandbox_mode")
SANDBOX_TABLE_PREFIX = "sandbox_"


def codex_home():
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))


def marker_dir():
    return Path(os.environ.get("AGENT_CLI_SESSION_START_DIR", DEFAULT_MARKER_DIR))


def read_session_id(stdin):
    """Return the stdin session_id, or None after saying why."""
    raw = stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    session_id = payload.get("session_id") if isinstance(payload, dict) else None
    if not isinstance(session_id, str) or not session_id:
        print(f"SessionStart stdin has no session_id: {raw!r}", file=sys.stderr)
        return None
    return session_id


def write_marker(session_id):
    """Write the marker on every start, resume included.

    A /tmp cleanup deletes markers of live sessions, so a resume
    must bring its marker back.
    """
    try:
        folder = marker_dir()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{session_id}.ok").touch()
    except OSError as error:
        print(f"cannot write the session marker: {error}", file=sys.stderr)


def read_toml(path):
    """Return the parsed TOML, or None if absent or invalid."""
    try:
        return tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None


def is_full_access_blocked():
    """Detect an admin policy that forbids full access.

    Observable: the admin requirements file pins
    allowed_sandbox_modes or allowed_approval_policies
    without the full-access value.

    Not observable from a hook, so never guessed: a policy that
    lives only in a cloud-managed workspace plan (it is not on
    disk), and the sandbox the session finally runs with (the
    stdin payload carries no sandbox or approval field).
    """
    path = os.environ.get("CODEX_REQUIREMENTS_TOML", DEFAULT_REQUIREMENTS)
    requirements = read_toml(path)
    if requirements is None:
        return False
    sandboxes = requirements.get("allowed_sandbox_modes")
    approvals = requirements.get("allowed_approval_policies")
    forbids_sandbox = sandboxes is not None and FULL_ACCESS_SANDBOX not in sandboxes
    forbids_approval = approvals is not None and NO_PROMPT_APPROVAL not in approvals
    return forbids_sandbox or forbids_approval


def is_astra_unavailable():
    """Detect a gpt-6.2-astra the account cannot pick.

    Observable: ~/.codex/models_cache.json, which Codex fills
    with the models the login may use, lists it with
    visibility "list".

    Not observable, so never guessed: a missing or unreadable
    cache (a fresh install has none before the first model
    fetch), and the stdin model field, which names only the
    running model.
    """
    cache = read_json_object(codex_home() / "models_cache.json")
    if cache is None:
        return False
    return not any(
        model.get("slug") == ASTRA_MODEL
        and model.get("visibility") == LISTED_VISIBILITY
        for model in cache.get("models", [])
        if isinstance(model, dict)
    )


def read_json_object(path):
    """Return the parsed JSON object, or None if unusable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def blocked_features():
    blocked = []
    if is_full_access_blocked():
        blocked.append(
            "full access (the workspace policy forbids "
            f"{FULL_ACCESS_SANDBOX} or the {NO_PROMPT_APPROVAL} approval)"
        )
    if is_astra_unavailable():
        blocked.append(f"the {ASTRA_MODEL} model (not listed for this login)")
    return blocked


def find_repo_configs(cwd):
    """Return every repo .codex/config.toml, cwd first.

    Codex loads each one from the git root down to cwd, so a
    config in a folder between them can hold an override too.

    The walk starts at cwd and stops after the git root, so a
    config above the repo never counts.

    It skips the CODEX_HOME config, which is the user's default
    and no repo override.
    """
    if not isinstance(cwd, str) or not cwd:
        return []
    start = Path(cwd)
    if not start.is_dir():
        return []
    user_config = codex_home() / "config.toml"
    found = []
    for folder in (start, *start.parents):
        candidate = folder / REPO_CONFIG
        if candidate.is_file() and candidate.resolve() != user_config.resolve():
            found.append(candidate)
        if (folder / ".git").exists():
            break
    return found


def override_sentence(path):
    """Name what one repo config overrides, else None."""
    config = read_toml(path)
    if config is None:
        return f"{path} is unreadable, so its overrides are unknown."
    overridden = [key for key in OVERRIDE_KEYS if key in config]
    overridden += [
        key
        for key, value in config.items()
        if key.startswith(SANDBOX_TABLE_PREFIX) and isinstance(value, dict)
    ]
    if not overridden:
        return None
    return (
        f"{path} overrides the approval or sandbox default: "
        + ", ".join(overridden)
        + "."
    )


def repo_config_override_warning(cwd):
    """Name each repo config that overrides approval or sandbox.

    An unparseable config is named too. Returns None when no
    repo config does either.
    """
    sentences = [override_sentence(path) for path in find_repo_configs(cwd)]
    named = [sentence for sentence in sentences if sentence]
    return " ".join(named) if named else None


def read_cwd(stdin_text):
    try:
        payload = json.loads(stdin_text)
    except json.JSONDecodeError:
        return None
    return payload.get("cwd") if isinstance(payload, dict) else None


def main():
    raw = sys.stdin.read()
    session_id = read_session_id(io.StringIO(raw))
    if session_id is not None:
        write_marker(session_id)
    sentences = []
    blocked = blocked_features()
    if blocked:
        sentences.append("Workspace policy blocks: " + "; ".join(blocked) + ".")
    override = repo_config_override_warning(read_cwd(raw))
    if override:
        sentences.append(override)
    if sentences:
        print(json.dumps({"systemMessage": " ".join(sentences)}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        # A bug here must never stop the session.
        print(f"check-codex-session-policy failed: {error!r}", file=sys.stderr)
        sys.exit(0)
