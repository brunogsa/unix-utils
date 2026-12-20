import importlib.util
import io
import json
import sys
from collections import deque
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[2]
GUARD = HARNESS / "hooks" / "check-production-terraform-apply.py"


@pytest.fixture
def guard(monkeypatch):
    monkeypatch.syspath_prepend(str(GUARD.parent))
    spec = importlib.util.spec_from_file_location("hooks.check-production-terraform-apply", GUARD)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_guard(guard, monkeypatch, capsys):
    def decision_for(command, profile):
        payload = {
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": command},
            "turn_id": "turn-1",
        }
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        monkeypatch.delenv("AWS_PROFILE", raising=False)
        monkeypatch.delenv("BASH_ENV", raising=False)
        if profile is not None:
            monkeypatch.setenv("AWS_PROFILE", profile)
        exit_code = guard.main()
        output = capsys.readouterr()
        assert exit_code == 0, output.err
        if output.out:
            return json.loads(output.out)["hookSpecificOutput"]["permissionDecision"]
        return None

    return decision_for


@pytest.mark.parametrize("options", [("-i",), ("-u", "AWS_PROFILE")])
def test_removing_the_profile_sets_its_state_to_false(guard, options):
    args = deque((word, word) for word in (*options, "terraform"))

    assert guard.env_options_profile(args, True) is False
    assert list(args) == [("terraform", "terraform")]


@pytest.mark.parametrize(
    ("command", "profile"),
    [
        ("terraform apply", "arco-prod"),
        ("terraform apply && printf done", "arco-prod"),
        ("printf ready | terraform apply", "arco-prod"),
        ('echo "précheck" && ./terraform -chdir="$dir" "apply" saved.plan', "PRODUCTION"),
        ('terraform "-chdir=deploy" apply', "arco-prod"),
        ("AWS_PROFILE='arco-'prod terraform apply", None),
        ('env -- AWS_PROFILE="arco-prod" exec terraform apply', None),
        ("env -i AWS_PROFILE=arco-prod terraform apply", None),
        ("env -uAWS_REGION terraform apply", "arco-prod"),
        ("export AWS_PROFILE=arco-prod && command -- terraform apply", None),
        ("command -p terraform apply", "arco-prod"),
        ("false || export AWS_PROFILE=arco-prod; terraform apply", None),
        ("AWS_PROFILE=arco-prod\nterraform plan; terraform apply", "arco-stage"),
        ("(export AWS_PROFILE=arco-prod; terraform apply)", None),
        ("AWS_PROFILE=arco-stage terraform plan; terraform apply", "arco-prod"),
        ("terraform apply", "non-prod"),
    ],
)
def test_denies_apply_when_the_profile_contains_prod(run_guard, command, profile):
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
        ('env -u "AWS_PROFILE" terraform apply', "arco-prod"),
        ("env -uAWS_PROFILE terraform apply", "arco-prod"),
        ("env --unset=AWS_PROFILE terraform apply", "arco-prod"),
        ("env --unset=AWS_REGION terraform apply", "arco-qa"),
        ("(export AWS_PROFILE=arco-prod); terraform apply", "arco-qa"),
        ("terraform plan -out=apply", "arco-prod"),
        ("command -v terraform apply", "arco-prod"),
        ("exec", "arco-prod"),
        ("printf '%s\\n' 'AWS_PROFILE=arco-prod terraform apply'", "arco-prod"),
    ],
)
def test_allows_calls_outside_the_profile_rule(run_guard, command, profile):
    assert run_guard(command, profile) is None
