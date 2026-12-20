import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HARNESS / "scripts" / "tests"))
write_shell_stub = importlib.import_module("shell_stub").write_shell_stub
GUARD = HARNESS / "hooks" / "check-production-terraform-apply.py"


def hook_input(command, client):
    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    if client == "codex":
        payload["turn_id"] = "turn-1"
    return json.dumps(payload)


def shell_env(profile, home):
    env = {**os.environ, "AWS_PROFILE": profile, "HOME": str(home)}
    env.pop("BASH_ENV", None)
    return env


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_registered_hook_blocks_production_before_terraform_runs(tmp_path, client):
    if client == "claude":
        config_path = HARNESS / "settings.json"
        claude_config = tmp_path / ".claude"
        claude_config.mkdir()
        (claude_config / "hooks").symlink_to(HARNESS / "hooks")
    else:
        config_path = HARNESS / "codex" / "hooks.json"
        (tmp_path / "unix-utils").symlink_to(config_path.resolve().parents[3])

    terraform = tmp_path / "terraform"
    write_shell_stub(terraform, "#!/bin/sh\nprintf '%s\\n' \"$AWS_PROFILE\"\n")

    config = json.loads(config_path.read_text(encoding="utf-8"))
    commands = [
        hook["command"]
        for entry in config["hooks"]["PreToolUse"]
        if entry.get("matcher") == "Bash"
        for hook in entry["hooks"]
        if GUARD.name in hook["command"]
    ]
    for profile, expected_output in [("arco-prod", ""), ("arco-qa", "arco-qa\n")]:
        env = shell_env(profile, tmp_path)
        command = './terraform apply'
        blocked = False
        for hook_command in commands:
            result = subprocess.run(
                ["/bin/bash", "-c", hook_command],
                check=False,
                input=hook_input(command, client),
                capture_output=True,
                text=True,
                env=env,
                timeout=10,
            )
            assert result.returncode == 0, result.stderr
            if result.stdout:
                decision = json.loads(result.stdout)["hookSpecificOutput"]
                assert decision["hookEventName"] == "PreToolUse"
                assert decision["permissionDecision"] == "deny"
                assert "AWS_PROFILE" in decision["permissionDecisionReason"]
                blocked = True
        output = "" if blocked else subprocess.check_output(
            [str(terraform), "apply"], env=env, text=True, timeout=10,
        )
        assert output == expected_output
