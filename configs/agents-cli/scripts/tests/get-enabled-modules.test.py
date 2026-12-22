import importlib
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT_UNDER_TEST = Path(__file__).resolve().parent.parent / "get-enabled-modules.py"

MIXED_PLUGINS = (
    '{"enabledPlugins":{"core@arco-ai-plugins":true,'
    '"audit@arco-ai-plugins":false,'
    '"linear@claude-plugins-official":true}}'
)
MALFORMED = '{"enabledPlugins": {"core@arco-ai-plugins": tru'


def run_modules_cli(env_overrides, *args):
    env = {**os.environ, **env_overrides}
    return subprocess.run(
        [sys.executable, str(SCRIPT_UNDER_TEST), *args],
        env=env,
        capture_output=True,
        text=True,
    )


def test_help_explains_linear_output_without_reading_settings(tmp_path):
    result = run_modules_cli({"CLAUDE_SETTINGS": str(tmp_path)}, "--help")
    assert result.returncode == 0
    assert "linear=true or linear=false" in result.stdout
    assert result.stderr == ""


def test_unexpected_arguments_fail_without_reporting_plugin_status():
    result = run_modules_cli({}, "--unknown")
    assert result.returncode == 1
    assert not result.stdout
    assert "--help" in result.stderr


def run_against(settings_path):
    return run_python_cli(
        SCRIPT_UNDER_TEST, env={**os.environ, "CLAUDE_SETTINGS": str(settings_path)}
    )


def write_fixture(tmp_path, name, body):
    fixture = tmp_path / name
    fixture.write_text(body + "\n")
    return fixture


def test_reports_linear_enabled_among_other_plugins(tmp_path):
    fixture = write_fixture(tmp_path, "both-present.json", MIXED_PLUGINS)
    result = run_modules_cli({"CLAUDE_SETTINGS": str(fixture)})
    assert result.stdout == "linear=true\n"
    assert result.returncode == 0


def test_reports_linear_absent_when_only_unrelated_plugins_are_enabled(tmp_path):
    fixture = write_fixture(
        tmp_path,
        "arco-only.json",
        '{"enabledPlugins":{"audit@arco-ai-plugins":false,"sdk@arco-ai-plugins":true}}',
    )
    assert run_against(fixture).stdout == "linear=false\n"


def test_reports_linear_present_when_only_the_linear_plugin_is_enabled(tmp_path):
    fixture = write_fixture(
        tmp_path,
        "linear-only.json",
        '{"enabledPlugins":{"linear@claude-plugins-official":true}}',
    )
    assert run_against(fixture).stdout == "linear=true\n"


def test_reads_the_settings_file_under_home_when_claude_settings_is_unset(tmp_path):
    claude_dir = tmp_path / "home" / ".claude"
    claude_dir.mkdir(parents=True)
    (claude_dir / "settings.json").write_text(
        '{"enabledPlugins":{"linear@claude-plugins-official":true}}\n'
    )
    result = run_modules_cli({"HOME": str(tmp_path / "home"), "CLAUDE_SETTINGS": ""})
    assert result.stdout == "linear=true\n"


def test_reports_linear_absent_when_the_plugin_key_is_missing(tmp_path):
    fixture = write_fixture(
        tmp_path,
        "neither-key.json",
        '{"enabledPlugins":{"frontend-design@claude-plugins-official":true}}',
    )
    result = run_against(fixture)
    assert result.stdout == "linear=false\n"
    assert result.returncode == 0


def test_reports_linear_absent_when_every_module_key_is_disabled(tmp_path):
    fixture = write_fixture(
        tmp_path,
        "all-false.json",
        '{"enabledPlugins":{"core@arco-ai-plugins":false,'
        '"sdd@arco-ai-plugins":false,'
        '"linear@claude-plugins-official":false}}',
    )
    assert run_against(fixture).stdout == "linear=false\n"


def test_reports_linear_absent_when_enabled_plugins_is_missing(tmp_path):
    fixture = write_fixture(tmp_path, "no-enabled-plugins.json", '{"model":"sonnet"}')
    result = run_against(fixture)
    assert result.stdout == "linear=false\n"
    assert result.returncode == 0


def test_reports_linear_absent_when_the_settings_file_is_missing(tmp_path):
    result = run_against(tmp_path / "does-not-exist.json")
    assert result.stdout == "linear=false\n"
    assert result.returncode == 0


def test_reports_linear_absent_when_the_settings_file_is_malformed_json(tmp_path):
    fixture = write_fixture(tmp_path, "malformed.json", MALFORMED)
    result = run_against(fixture)
    assert result.stdout == "linear=false\n"
    assert result.returncode == 0


def test_reports_linear_absent_when_the_settings_file_is_unreadable(tmp_path):
    fixture = write_fixture(
        tmp_path,
        "unreadable.json",
        '{"enabledPlugins":{"core@arco-ai-plugins":true}}',
    )
    fixture.chmod(0o000)
    try:
        result = run_modules_cli({"CLAUDE_SETTINGS": str(fixture)})
    finally:
        fixture.chmod(0o600)
    assert result.stdout == "linear=false\n"
    assert result.returncode == 0


def test_warns_on_stderr_when_the_settings_file_is_malformed_json(tmp_path):
    fixture = write_fixture(tmp_path, "malformed.json", MALFORMED)
    assert run_against(fixture).stderr.rstrip("\n") == (
        f"get-enabled-modules.py: cannot read {fixture}"
        " - reporting Linear absent"
    )


def test_warns_on_stderr_when_the_settings_path_is_a_directory(tmp_path):
    settings_dir = tmp_path / "settings-dir.json"
    settings_dir.mkdir()
    assert run_against(settings_dir).stderr.rstrip("\n") == (
        f"get-enabled-modules.py: cannot read {settings_dir}"
        " - reporting Linear absent"
    )


def test_stays_silent_on_stderr_when_the_settings_file_is_readable(tmp_path):
    fixture = write_fixture(tmp_path, "both-present.json", MIXED_PLUGINS)
    assert run_against(fixture).stderr == ""


def test_stays_silent_on_stderr_when_the_settings_file_does_not_exist(tmp_path):
    assert run_against(tmp_path / "does-not-exist.json").stderr == ""
