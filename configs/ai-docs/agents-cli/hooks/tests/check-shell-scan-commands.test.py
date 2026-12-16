import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GUARD = HOOKS_DIR / "check-shell-scan-commands.py"
SHIM = HOOKS_DIR / "check-shell-scan-commands.sh"
LEGACY_ALIAS = HOOKS_DIR / "claude-scan-hang-guard.sh"
ALLOWED = 0
BLOCKED = 2

INCIDENT_COMMANDS_FROM_STRANDED_SHELL_TREES = [
    pytest.param(
        r"""strings -a "$b" 2>/dev/null | grep -o 'UxT *= *[0-9.]*\|jxT *= *[0-9.]*\|HJm *= *[0-9.]*\|HOl *= *[0-9.]*\|NJm *= *[0-9.]*' | sort -u | head""",
        id="strings into grep for assignment names",
    ),
    pytest.param(
        r"""strings -a "$b" 2>/dev/null | grep -o 'var [A-Za-z$]*JmT\?[^;]\{0,40\}UxT[^;]\{0,120\}' | head -2""",
        id="strings into grep with a three-quantifier pattern",
    ),
    pytest.param(
        r"""strings -a "$b" 2>/dev/null | grep -o '.\{160\}UxT=[^;]\{0,60\}' | head -2""",
        id="strings into grep with a fixed-width leading context",
    ),
    pytest.param(
        r"""grep -o '.\{0,30\}UxT=[0-9]*,\?[^;]\{0,40\}' "$f" | head -2""",
        id="grep over a saved file multiplying three quantifiers",
    ),
    pytest.param(
        r"""grep -o '.\{0,40\}jxT=[0-9]*[^;]\{0,30\}' "$f" | head -2""",
        id="second grep over a saved file multiplying three quantifiers",
    ),
]


def private_env(home):
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})


def bash_payload(command, *, codex=False):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}}
    if codex:
        payload["turn_id"] = "019a3f2e-turn-7"
    return json.dumps(payload)


def run_raw(stdin, cwd, home, argv=None):
    return subprocess.run(
        argv or [sys.executable, str(GUARD)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(cwd),
        env=private_env(home),
    )


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.fixture
def guard(tmp_path, home):
    def run(command, **kwargs):
        return run_raw(bash_payload(command, **kwargs), tmp_path, home)

    return run


class TestIncidentCommands:
    @pytest.mark.parametrize("command", INCIDENT_COMMANDS_FROM_STRANDED_SHELL_TREES)
    def test_blocks_each_command_that_hung_a_shell_for_35_minutes(self, guard, command):
        assert guard(command).returncode == BLOCKED


class TestUnboundedProducerPipedIntoAFilter:
    @pytest.mark.parametrize("consumer", ["grep x", "egrep x", "fgrep x", "rg x", "ugrep x", "sed -n 1p", "awk '{print}'"])
    def test_blocks_strings_piped_straight_into_any_filter(self, guard, consumer):
        assert guard(f"strings -a app.bin | {consumer}").returncode == BLOCKED

    @pytest.mark.parametrize("command", [
        "sudo strings -a app.bin | grep x",
        "LC_ALL=C strings -a app.bin | grep x",
        "/usr/bin/strings -a app.bin | /usr/bin/grep x",
    ])
    def test_blocks_strings_behind_a_wrapper_an_env_assignment_or_a_full_path(self, guard, command):
        assert guard(command).returncode == BLOCKED

    def test_blocks_strings_into_grep_in_a_later_statement_of_a_chain(self, guard):
        assert guard("cd /srv/app && strings -a app.bin | grep x").returncode == BLOCKED

    def test_names_the_producer_and_filter_pair_and_the_redirect_alternative(self, guard):
        result = guard("strings -a bin | grep -c foo")

        assert "strings -> grep" in result.stderr
        assert "redirect" in result.stderr

    @pytest.mark.parametrize("command", [
        "strings -a bin > /tmp/dump.txt",
        "strings -a bin | sort -u",
        "git log -n 10 | grep foo",
        "grep foo app.log | strings",
    ])
    def test_allows_strings_not_feeding_a_filter_and_other_producers_feeding_grep(self, guard, command):
        assert guard(command).returncode == ALLOWED


class TestMultiplyingPatterns:
    @pytest.mark.parametrize("command", [
        r"grep -o '[a-z]\{2\}[0-9]\{3\}' app.log",
        r"grep -E '[a-z]+[0-9]+' app.log",
        r"egrep '.{0,30}x.{0,40}' app.log",
        r"rg '.{2,}x[^;]{1,9}' app.log",
        r"ugrep '[[:alpha:]]{2}[[:digit:]]{3}' app.log",
        r"grep -E '[]a]{2}[^]b]{3}' app.log",
        r"grep -E '[x.{2}.{3}' app.log",
    ])
    def test_blocks_a_regex_filter_whose_pattern_has_two_multiplying_quantifiers(self, guard, command):
        assert guard(command).returncode == BLOCKED

    @pytest.mark.parametrize("command", [
        r"grep -o '.\{0,30\}foo' file.txt",
        "grep -c 'pattern' file.txt",
        "grep '.*foo.*bar.*' app.log",
        "grep -E '[a-z]?[0-9]?' app.log",
        "grep -E 'a{2}b{3}c+' app.log",
        "grep -E '.{a}[x]{b}' app.log",
        r"grep -E '\.{2}\[x]{3}' app.log",
        r"grep -E '[[:alpha:{2}.{3}' app.log",
    ])
    def test_allows_a_pattern_with_at_most_one_multiplying_quantifier(self, guard, command):
        assert guard(command).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        r"grep -F '.\{0,30\}x[^;]\{0,40\}' app.log",
        r"grep --fixed-strings '.\{0,30\}x[^;]\{0,40\}' app.log",
        r"fgrep '.\{0,30\}x[^;]\{0,40\}' app.log",
        r"sed -n '/.\{0,30\}x[^;]\{0,40\}/p' app.log",
    ])
    def test_allows_a_multiplying_pattern_given_to_a_fixed_string_search_or_a_non_grep_filter(self, guard, command):
        assert guard(command).returncode == ALLOWED

    def test_names_the_construct_count_and_the_python_alternative(self, guard):
        result = guard(r"grep -o '.\{0,40\}jxT=[0-9]*[^;]\{0,30\}' saved.txt")

        assert r"3 constructs in: .\{0,40\}jxT=[0-9]*[^;]\{0,30\}" in result.stderr
        assert "re.finditer" in result.stderr

    def test_blocks_a_grep_spelled_with_empty_quotes_inside_its_name(self, guard):
        assert guard(r"g''rep -E '.{0,30}x.{0,40}' app.log").returncode == BLOCKED


class TestCommandsTheGuardCannotJudge:
    def test_allows_a_heredoc_that_only_quotes_a_hung_command(self, guard):
        command = "git commit -F - <<'EOF'\nThe incident command was: strings -a bin | grep -o 'x'\nEOF"

        assert guard(command).returncode == ALLOWED

    def test_allows_a_grep_with_an_unterminated_quote_since_a_hang_is_recoverable(self, guard):
        assert guard(r"grep -E '.{0,30}x.{0,40} app.log").returncode == ALLOWED

    def test_allows_a_command_naming_no_scan_tool(self, guard):
        assert guard("ls -la /srv/app").returncode == ALLOWED


class TestPayloadShapes:
    def test_blocks_a_piped_producer_sent_in_the_codex_payload_shape(self, guard):
        assert guard("strings -a app.bin | grep x", codex=True).returncode == BLOCKED

    @pytest.mark.parametrize("stdin", [
        json.dumps({"tool_name": "Bash"}),
        json.dumps({"tool_name": "Bash", "tool_input": {}}),
        json.dumps({"tool_name": "Bash", "tool_input": "strings -a app.bin | grep x"}),
        json.dumps({"tool_name": "Bash", "tool_input": {"command": "   "}}),
        json.dumps({"tool_name": "Bash", "tool_input": {"command": ["strings", "app.bin"]}}),
    ])
    def test_allows_a_payload_without_a_command_string(self, tmp_path, home, stdin):
        assert run_raw(stdin, tmp_path, home).returncode == ALLOWED

    @pytest.mark.parametrize("stdin", ["", "not json at all", "[1, 2]"])
    def test_fails_open_on_stdin_that_is_no_json_object(self, tmp_path, home, stdin):
        assert run_raw(stdin, tmp_path, home).returncode == ALLOWED


def test_prints_its_usage_without_reading_stdin_when_asked_for_help(tmp_path, home):
    result = run_raw("", tmp_path, home, argv=[sys.executable, str(GUARD), "--help"])

    assert result.returncode == ALLOWED
    assert "exit: 0 to allow, 2 to block" in result.stdout


class TestLegacyShellRegistrations:
    """Sessions started before the port still run the .sh names
    from their loaded settings, so both must reach the guard."""

    @pytest.mark.parametrize("entry", [SHIM, LEGACY_ALIAS])
    def test_blocks_a_piped_producer_through_a_legacy_name(self, tmp_path, home, entry):
        result = run_raw(bash_payload("strings -a app.bin | grep x"), tmp_path, home, argv=["bash", str(entry)])

        assert result.returncode == BLOCKED
        assert "strings -> grep" in result.stderr

    def test_allows_an_ordinary_grep_through_the_shim(self, tmp_path, home):
        result = run_raw(bash_payload("grep -c foo app.log"), tmp_path, home, argv=["bash", str(SHIM)])

        assert result.returncode == ALLOWED

    # Claude Code blocks only on exit 2, so a guard crash
    # (python exits 1) must still block the call.
    def test_blocks_keeping_the_error_when_the_python_guard_crashes(self, tmp_path, home):
        shim = tmp_path / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / GUARD.name).write_text("raise RuntimeError('shlex choked on a heredoc')\n", encoding="utf-8")

        result = run_raw(bash_payload("grep -c foo app.log"), tmp_path, home, argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "shlex choked on a heredoc" in result.stderr
