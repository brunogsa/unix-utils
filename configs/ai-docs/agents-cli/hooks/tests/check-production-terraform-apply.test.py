import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


HARNESS = Path(__file__).resolve().parents[2]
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


def shell_env(profile):
    env = os.environ.copy()
    env.pop("AWS_PROFILE", None)
    env.pop("BASH_ENV", None)
    if profile is not None:
        env["AWS_PROFILE"] = profile
    return env


def run_guard(command, profile):
    result = subprocess.run(
        [sys.executable, str(GUARD)],
        input=hook_input(command, "codex"),
        env=shell_env(profile),
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    if result.stdout:
        return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]
    return None


@pytest.mark.parametrize(
    ("command", "profile"),
    [
        ("terraform apply", "arco-prod"),
        ("terraform apply && printf done", "arco-prod"),
        ("printf ready | terraform apply", "arco-prod"),
        ('echo "précheck" && ./terraform -chdir="$dir" "apply" saved.plan', "PRODUCTION"),
        ("AWS_PROFILE='arco-'prod terraform apply", None),
        ('env -- AWS_PROFILE="arco-prod" exec terraform apply', None),
        ("env -i AWS_PROFILE=arco-prod terraform apply", None),
        ("env -uAWS_REGION terraform apply", "arco-prod"),
        ("export AWS_PROFILE=arco-prod && command -- terraform apply", None),
        ("AWS_PROFILE=arco-prod\nterraform plan; terraform apply", "arco-stage"),
        ("(export AWS_PROFILE=arco-prod; terraform apply)", None),
        ("AWS_PROFILE=arco-stage terraform plan; terraform apply", "arco-prod"),
        ("terraform apply", "non-prod"),
    ],
)
def test_denies_apply_when_the_profile_contains_prod(command, profile):
    assert run_guard(command, profile) == "deny"


@pytest.mark.parametrize(
    ("command", "profile"),
    [
        ("terraform apply", "arco-stage"),
        ("terraform apply", "arco-qa"),
        ("terraform apply", "CLOUD_ADMIN"),
        ("terraform apply", None),
        ("terraform apply", ""),
        ("AWS_PROFILE=arco-qa terraform apply", "arco-prod"),
        ("env AWS_PROFILE=arco-prod AWS_PROFILE=arco-qa terraform apply", "arco-prod"),
        ("export AWS_PROFILE=arco-stage && terraform apply", "arco-prod"),
        ("unset AWS_PROFILE; terraform apply", "arco-prod"),
        ("env -u AWS_PROFILE terraform apply", "arco-prod"),
        ("(export AWS_PROFILE=arco-prod); terraform apply", "arco-qa"),
        ("terraform plan -out=apply", "arco-prod"),
        ("command -v terraform apply", "arco-prod"),
        ("exec", "arco-prod"),
        ("printf '%s\\n' 'AWS_PROFILE=arco-prod terraform apply'", "arco-prod"),
    ],
)
def test_allows_calls_outside_the_profile_rule(command, profile):
    assert run_guard(command, profile) is None


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_registered_hook_blocks_production_before_terraform_runs(tmp_path, client):
    if client == "claude":
        config_path = HARNESS / "settings.json"
        claude_config = tmp_path / ".claude"
        claude_config.mkdir()
        (claude_config / "hooks").symlink_to(HARNESS / "hooks")
    else:
        config_path = HARNESS / "codex" / "hooks.json"
        (tmp_path / "unix-utils").symlink_to(HARNESS.parents[2])

    terraform = tmp_path / "terraform"
    terraform.write_text("#!/bin/sh\nprintf '%s\\n' \"$AWS_PROFILE\"\n", encoding="utf-8")
    terraform.chmod(0o755)

    config = json.loads(config_path.read_text(encoding="utf-8"))
    commands = [
        hook["command"]
        for entry in config["hooks"]["PreToolUse"]
        if entry.get("matcher") == "Bash"
        for hook in entry["hooks"]
        if GUARD.name in hook["command"]
    ]
    for profile, expected_output in [("arco-prod", ""), ("arco-qa", "arco-qa\n")]:
        env = {**shell_env(profile), "HOME": str(tmp_path)}
        command = './terraform apply'
        blocked = False
        for hook_command in commands:
            result = subprocess.run(
                ["/bin/bash", "-c", hook_command],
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
