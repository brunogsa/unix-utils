import json
import os
from pathlib import Path
import subprocess

import pytest


HOOK = Path(__file__).resolve().parents[1] / "check-spec-and-plan-coverage.sh"


@pytest.mark.parametrize(("spec_text", "expected_args"), [
    ("# Spec\n", ["coverage", "plan_sample.md"]),
    ("### AC-1: proof\n", ["coverage", "plan_sample.md", "spec_sample.md"]),
])
def test_stop_reports_drift_from_the_public_coverage_command(tmp_path, spec_text, expected_args):
    (tmp_path / "plan_sample.md").write_text("## Test Design\n")
    (tmp_path / "spec_sample.md").write_text(spec_text)
    scripts = tmp_path / ".claude/scripts"
    scripts.mkdir(parents=True)
    command = scripts / "check-spec-and-plan"
    command.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > arguments\necho 'Missing planned test' >&2\nexit 1\n")
    command.chmod(0o755)
    result = subprocess.run(
        ["bash", HOOK], cwd=tmp_path, env={**os.environ, "HOME": str(tmp_path)},
        input="{}", capture_output=True, text=True, check=True,
    )
    decision = json.loads(result.stdout)
    assert decision["decision"] == "block"
    assert "Missing planned test" in decision["reason"]
    assert (tmp_path / "arguments").read_text().splitlines() == expected_args


def test_stop_allows_completion_when_coverage_cannot_run(tmp_path):
    (tmp_path / "plan_sample.md").write_text("## Test Design\n")
    scripts = tmp_path / ".claude/scripts"
    scripts.mkdir(parents=True)
    command = scripts / "check-spec-and-plan"
    command.write_text("#!/bin/sh\necho 'coverage checker unavailable' >&2\nexit 2\n")
    command.chmod(0o755)
    result = subprocess.run(
        ["bash", HOOK], cwd=tmp_path, env={**os.environ, "HOME": str(tmp_path)},
        input="{}", capture_output=True, text=True, check=True,
    )
    assert result.stdout == ""
