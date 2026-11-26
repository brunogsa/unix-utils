"""Blackbox tests for the check-codex-session-policy.py hook.

Each test runs the real hook as a subprocess with a Codex
SessionStart JSON payload on stdin. The marker folder, the Codex
home and the requirements file are pointed at temp dirs through
env vars, so no test leaves a marker behind or reads the real
~/.codex.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "check-codex-session-policy.py"
HOOKS_JSON = Path(__file__).resolve().parents[2] / "codex" / "hooks.json"
HOOK_COMMAND = "python3 ~/.claude/hooks/check-codex-session-policy.py"
DEFAULT_MARKER_DIR = Path("/tmp/agent-cli/session-start")
ASTRA = "gpt-6.2-astra"


def run_hook(tmp_path, payload, marker_dir=None, requirements=None, models=None):
    """Run the hook, every outside input redirected to tmp_path.

    requirements: requirements.toml text, or None for no file.
    models: {"slug", "visibility"} dicts for models_cache.json,
        or None for no cache file.
    """
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir(exist_ok=True)
    if models is not None:
        (codex_home / "models_cache.json").write_text(json.dumps({"models": models}))
    requirements_path = tmp_path / "requirements.toml"
    if requirements is not None:
        requirements_path.write_text(requirements)
    env = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("CODEX_", "AGENT_CLI_"))
    }
    env["CODEX_HOME"] = str(codex_home)
    env["CODEX_REQUIREMENTS_TOML"] = str(requirements_path)
    env["AGENT_CLI_SESSION_START_DIR"] = str(marker_dir or tmp_path / "markers")
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload if isinstance(payload, str) else json.dumps(payload),
        env=env,
        capture_output=True,
        text=True,
    )


def start_payload(session_id="sess-1", source="startup"):
    return {
        "session_id": session_id,
        "transcript_path": "/tmp/rollout.jsonl",
        "cwd": "/tmp",
        "hook_event_name": "SessionStart",
        "model": "gpt-6.2-sol",
        "source": source,
    }


def listed(slug, visibility="list"):
    return {"slug": slug, "visibility": visibility}


def message_of(result):
    return json.loads(result.stdout)["systemMessage"]


def test_should_write_the_marker_named_by_the_session_id_creating_the_folder(tmp_path):
    marker_dir = tmp_path / "not" / "yet" / "there"

    result = run_hook(tmp_path, start_payload("abc-123"), marker_dir=marker_dir)

    assert result.returncode == 0
    assert (marker_dir / "abc-123.ok").is_file()


def test_should_write_the_marker_under_the_agent_cli_session_start_folder_by_default():
    session_id = f"test-16b-{uuid.uuid4()}"
    marker = DEFAULT_MARKER_DIR / f"{session_id}.ok"
    env = {k: v for k, v in os.environ.items() if not k.startswith("AGENT_CLI_")}
    try:
        result = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(start_payload(session_id)),
            env=env,
            capture_output=True,
            text=True,
        )

        assert result.returncode == 0
        assert marker.is_file()
    finally:
        marker.unlink(missing_ok=True)


def test_should_register_the_check_on_every_session_start_source_with_no_matcher():
    groups = json.loads(HOOKS_JSON.read_text())["hooks"]["SessionStart"]

    registered = [
        group
        for group in groups
        if any(hook["command"] == HOOK_COMMAND for hook in group["hooks"])
    ]

    assert len(registered) == 1
    assert "matcher" not in registered[0]


def test_should_bring_the_marker_back_when_a_resumed_session_lost_it_to_a_tmp_cleanup(
    tmp_path,
):
    marker = tmp_path / "markers" / "resumed-1.ok"
    run_hook(tmp_path, start_payload("resumed-1", "startup"))
    marker.unlink()

    result = run_hook(tmp_path, start_payload("resumed-1", "resume"))

    assert result.returncode == 0
    assert marker.is_file()


def test_should_rewrite_the_marker_on_a_clear_and_a_compact_start_too(tmp_path):
    marker = tmp_path / "markers" / "s-2.ok"
    for source in ("clear", "compact", "fork"):
        marker.unlink(missing_ok=True)

        run_hook(tmp_path, start_payload("s-2", source))

        assert marker.is_file(), source


def test_should_warn_that_full_access_is_blocked_when_the_policy_forbids_danger_full_access(
    tmp_path,
):
    requirements = 'allowed_sandbox_modes = ["read-only", "workspace-write"]\n'

    result = run_hook(
        tmp_path, start_payload(), requirements=requirements, models=[listed(ASTRA)]
    )

    assert result.returncode == 0
    assert "full access" in message_of(result)
    assert ASTRA not in message_of(result)


def test_should_warn_that_full_access_is_blocked_when_the_policy_forbids_the_never_approval(
    tmp_path,
):
    requirements = 'allowed_approval_policies = ["on-request", "untrusted"]\n'

    result = run_hook(
        tmp_path, start_payload(), requirements=requirements, models=[listed(ASTRA)]
    )

    assert "full access" in message_of(result)


def test_should_name_the_astra_model_when_the_models_cache_does_not_list_it(tmp_path):
    result = run_hook(
        tmp_path,
        start_payload(),
        models=[listed("gpt-6.2-sol"), listed(ASTRA, visibility="hide")],
    )

    assert result.returncode == 0
    assert ASTRA in message_of(result)
    assert "full access" not in message_of(result)


def test_should_name_both_blocked_features_in_one_system_message(tmp_path):
    requirements = 'allowed_sandbox_modes = ["read-only"]\n'

    result = run_hook(
        tmp_path, start_payload(), requirements=requirements, models=[listed("gpt-6.2-sol")]
    )

    assert len(result.stdout.strip().splitlines()) == 1
    assert "full access" in message_of(result)
    assert ASTRA in message_of(result)


def test_should_stay_silent_when_full_access_is_allowed_and_astra_is_listed(tmp_path):
    requirements = (
        'allowed_sandbox_modes = ["workspace-write", "danger-full-access"]\n'
        'allowed_approval_policies = ["never", "on-request"]\n'
    )

    result = run_hook(
        tmp_path, start_payload(), requirements=requirements, models=[listed(ASTRA)]
    )

    assert result.returncode == 0
    assert result.stdout == ""


def test_should_not_guess_a_block_when_no_requirements_file_and_no_models_cache_exist(
    tmp_path,
):
    result = run_hook(tmp_path, start_payload())

    assert result.returncode == 0
    assert result.stdout == ""


def test_should_exit_zero_and_skip_the_full_access_warning_on_an_unreadable_requirements_file(
    tmp_path,
):
    result = run_hook(
        tmp_path, start_payload(), requirements="allowed_sandbox_modes = [", models=[listed(ASTRA)]
    )

    assert result.returncode == 0
    assert result.stdout == ""


def test_should_exit_zero_and_write_no_marker_on_malformed_stdin(tmp_path):
    result = run_hook(tmp_path, "not json {")

    assert result.returncode == 0
    assert not (tmp_path / "markers").exists()


def test_should_exit_zero_and_write_no_marker_when_the_payload_has_no_session_id(tmp_path):
    result = run_hook(tmp_path, {"source": "startup"})

    assert result.returncode == 0
    assert not (tmp_path / "markers").exists()


def test_should_exit_zero_and_still_warn_when_the_marker_cannot_be_written(tmp_path):
    blocker = tmp_path / "a-file"
    blocker.write_text("")
    requirements = 'allowed_sandbox_modes = ["read-only"]\n'

    result = run_hook(
        tmp_path,
        start_payload(),
        marker_dir=blocker / "markers",
        requirements=requirements,
        models=[listed(ASTRA)],
    )

    assert result.returncode == 0
    assert "full access" in message_of(result)
