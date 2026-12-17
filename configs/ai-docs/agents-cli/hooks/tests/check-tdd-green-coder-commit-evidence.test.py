"""pytest suite for check-tdd-green-coder-commit-evidence.py.

The hook runs as tdd-green-coder's PreToolUse Bash hook. It denies a
`git commit` unless the run's evidence file already holds a
confirmed RED entry followed by a confirmed GREEN entry.
The run label comes from the run files the agent's own Write
and Edit calls named, read from its JSONL transcript.

Every case writes a real agent transcript under tmp_path in the
layout Claude Code uses (<session>/subagents/agent-<id>.jsonl
beside <session>.jsonl), writes any evidence file under /tmp
with a label unique to this test run,
feeds a realistic payload, and removes the files afterwards.
Nothing inside the hook is stubbed.

The last class reads tdd-green-coder.md itself, so a rename of the
hook file or a rewording of the entry header fails a test here
instead of silently disabling the gate.
"""

import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "check-tdd-green-coder-commit-evidence.py"
AGENT_FILE = HOOKS_DIR.parent / "agents" / "tdd-green-coder.md"
RED_VERIFIER_FILE = HOOKS_DIR.parent / "agents" / "tdd-red-verifier.md"
RED_VERIFIER = "tdd-red-verifier"

SESSION_ID = "23c8cc27-309f-45ef-8092-971beda32766"
AGENT_ID = "a7f3c9e1b2d4e6f80"
RUN_LABEL = f"pytest-commit-evidence-{os.getpid()}"
OTHER_LABEL = f"pytest-commit-evidence-other-{os.getpid()}"
CHECKLIST = f"/tmp/tdd-green-coder_substeps_{RUN_LABEL}.md"
EVIDENCE = Path(f"/tmp/tdd-green-coder_evidences_{RUN_LABEL}.txt")
OTHER_EVIDENCE = Path(f"/tmp/tdd-green-coder_evidences_{OTHER_LABEL}.txt")

COMMIT = (
    "git commit -m 'feat(hooks): block a tdd-green-coder commit lacking evidence' "
    "-m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' "
    "-- configs/ai-docs/agents-cli/hooks/check-tdd-green-coder-commit-evidence.py"
)

# RED_ENTRY, below, adds the sha256 of its raw log to this.
RED_ENTRY_WITHOUT_LOG_DIGEST = (
    "=== RED Mon Nov 16 11:18:55 -03 2026 ===\n"
    "pytest configs/ai-docs/agents-cli/hooks/tests/check-tdd-green-coder-commit-evidence.test.py\n"
    "exit: 1\n"
    "=================== 3 failed, 12 passed in 0.91s ===================\n"
)
GREEN_ENTRY = (
    "=== GREEN Mon Nov 16 11:20:49 -03 2026 ===\n"
    "pytest configs/ai-docs/agents-cli/hooks/tests/check-tdd-green-coder-commit-evidence.test.py\n"
    "exit: 0\n"
    "======================== 15 passed in 0.88s ========================\n"
)

RAW_LOG_DIR = Path(f"/tmp/tdd-green-coder-raw-logs-{RUN_LABEL}")

# The hook's store of the RED pins it let tdd-red-verifier
# commit, moved per test run so no test reads the machine's real
# store.
RED_PIN_DIR = Path(f"/tmp/tdd-red-pins-{RUN_LABEL}")
RED_PIN_STORE = RED_PIN_DIR / "red-pins.txt"
ASSERTION_FAILURE_OUTPUT = (
    "_____________________ test_should_parse_a_negative_amount _____________________\n"
    "\n"
    "    def test_should_parse_a_negative_amount():\n"
    ">       assert parse_amount('-12.50') == Decimal('-12.50')\n"
    "E       AssertionError: assert None == Decimal('-12.50')\n"
    "\n"
    "tests/test_parser.py:14: AssertionError\n"
    "=========================== short test summary info ============================\n"
    "FAILED tests/test_parser.py::test_should_parse_a_negative_amount - AssertionError: assert None == Decimal('-12.50')\n"
    "============================== 1 failed in 0.05s ===============================\n"
)


def raw_log_path(entry):
    return RAW_LOG_DIR / f"red-{hashlib.sha256(entry.encode()).hexdigest()[:16]}.txt"


def write_dated_file(path, text, written_at=0.0):
    """Write a file, dated `written_at` (epoch seconds), and
    return its path."""
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (written_at, written_at))
    return path


def raw_log_option(entry):
    """The --log option a capture call for a typed RED entry
    carries: its raw log shows an assertion failure, ends with
    the entry's own output lines, and predates the entry."""
    if not entry.startswith("=== RED"):
        return ""
    return f" --log {write_dated_file(raw_log_path(entry), raw_log_text(entry))}"


LOG_DIGEST_PREFIX = "log-sha256: "


def raw_log_text(entry, output=ASSERTION_FAILURE_OUTPUT):
    """A raw log that shows `output`, then ends with the entry's
    own lines, its log digest line left out."""
    kept_lines = [line for line in entry.splitlines(keepends=True) if not line.startswith(LOG_DIGEST_PREFIX)]
    return output + "".join(kept_lines)


def with_log_digest(entry, output=ASSERTION_FAILURE_OUTPUT):
    """`entry` with the sha256 of its raw_log_text under its
    header, as the capture script records it."""
    header, rest = entry.split("\n", 1)
    digest = hashlib.sha256(raw_log_text(entry, output).encode()).hexdigest()
    return f"{header}\n{LOG_DIGEST_PREFIX}{digest}\n{rest}"


RED_ENTRY = with_log_digest(RED_ENTRY_WITHOUT_LOG_DIGEST)


@pytest.fixture(autouse=True)
def remove_evidence_files():
    """Leave no evidence file or raw log behind, whatever a test
    wrote."""
    yield
    EVIDENCE.unlink(missing_ok=True)
    OTHER_EVIDENCE.unlink(missing_ok=True)
    shutil.rmtree(RAW_LOG_DIR, ignore_errors=True)
    if RED_PIN_STORE.exists() and not RED_PIN_STORE.is_symlink():
        RED_PIN_STORE.chmod(0o600)
    shutil.rmtree(RED_PIN_DIR, ignore_errors=True)


def tool_use_record(name, tool_input):
    """An assistant record calling one tool."""
    return {
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "toolu_01Abc", "name": name, "input": tool_input}],
        },
    }


def prompt_record(text):
    """The user record carrying the dispatch prompt."""
    return {"type": "user", "message": {"role": "user", "content": text}}


def checklist_write_record(checklist_path=CHECKLIST):
    """The agent's step-2 Write of its checklist file."""
    return tool_use_record("Write", {"file_path": checklist_path, "content": "- [ ] Unit 1\n"})


# The run starts before any evidence file a test writes.
RUN_START = datetime.now(timezone.utc) - timedelta(minutes=5)


def stamped(record):
    return {"timestamp": RUN_START.isoformat().replace("+00:00", "Z"), **record}


def write_agent_transcript(tmp_path, records, is_stamped=True):
    """Write the agent transcript where Claude Code keeps it;
    return the parent session transcript path a PreToolUse
    payload carries."""
    session_transcript = tmp_path / f"{SESSION_ID}.jsonl"
    session_transcript.write_text("", encoding="utf-8")
    agent_transcript = tmp_path / SESSION_ID / "subagents" / f"agent-{AGENT_ID}.jsonl"
    agent_transcript.parent.mkdir(parents=True, exist_ok=True)
    agent_transcript.write_text("".join(json.dumps(stamped(record) if is_stamped else record) + "\n" for record in records))
    return session_transcript


OMITTED = object()


def payload(command, transcript_path, agent_type="tdd-green-coder", agent_id=AGENT_ID, **extra):
    """A PreToolUse Bash payload; an agent field passed as
    OMITTED is left out, the way a main-session call carries
    none."""
    fields = {
        "session_id": SESSION_ID,
        "transcript_path": str(transcript_path),
        "cwd": "/Users/brunoagostini/unix-utils",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command, "description": "Commit unit 1"},
        "agent_id": agent_id,
        "agent_type": agent_type,
        **extra,
    }
    return {key: value for key, value in fields.items() if value is not OMITTED}


# The machine's own git config must not decide a test, and
# rg's config file can add --pre, so a test sets that variable
# only on purpose.
GIT_ENV = {key: value for key, value in os.environ.items() if key != "RIPGREP_CONFIG_PATH"}
GIT_ENV.update(
    {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "AGENT_CLI_TDD_RED_PIN_DIR": str(RED_PIN_DIR)}
)


def run_hook(stdin_text):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
        env=GIT_ENV,
    )


def git(repo, *arguments):
    subprocess.run(["git", "-C", str(repo), *arguments], check=True, capture_output=True, env=GIT_ENV)


def git_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    return repo


def deny_reason(result):
    """The deny reason the hook printed, or None when it let the
    call through."""
    assert result.returncode == 0
    if result.stdout == "":
        return None
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "deny"
    return output["permissionDecisionReason"]


CAPTURE_SCRIPT_CALL = "~/.claude/scripts/capture-tdd-evidence.py"
STAMP_LIB_PATH = HOOKS_DIR / "lib" / "tdd_evidence_stamp.py"
FILE_ENTRY_HEADER = re.compile(r"^=== (NEVER-RED|RED|GREEN)\b", re.MULTILINE)


def bash_run_records(tool_use_id, command, output, is_error=False):
    """The assistant record of one Bash call and the user record
    Claude Code writes with its output once it returns."""
    tool_use = {"type": "tool_use", "id": tool_use_id, "name": "Bash", "input": {"command": command}}
    tool_result = {"type": "tool_result", "tool_use_id": tool_use_id, "content": output, "is_error": is_error}
    return [
        {"type": "assistant", "message": {"role": "assistant", "content": [tool_use]}},
        {"type": "user", "message": {"role": "user", "content": [tool_result]}},
    ]


def get_stamp_line(entry):
    spec = importlib.util.spec_from_file_location("tdd_evidence_stamp", STAMP_LIB_PATH)
    assert spec is not None and spec.loader is not None
    stamp_lib = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stamp_lib)
    header = FILE_ENTRY_HEADER.match(entry)
    assert header is not None, f"entry opens with no evidence header: {entry!r}"
    kind = header.group(1)
    return stamp_lib.format_stamp_line(kind, stamp_lib.get_entry_digest(entry))


def capture_records_for_typed_entries():
    """Records of capture-script runs that printed a stamp for
    each entry a test typed into an evidence file, so a test
    about anything else reads as if the script wrote them."""
    records = []
    for evidence in (EVIDENCE, OTHER_EVIDENCE):
        text = evidence.read_text(encoding="utf-8") if evidence.exists() else ""
        starts = [header.start() for header in FILE_ENTRY_HEADER.finditer(text)]
        for start, end in zip(starts, [*starts[1:], len(text)]):
            entry = text[start:end]
            header = FILE_ENTRY_HEADER.match(entry)
            assert header is not None, f"entry opens with no evidence header: {entry!r}"
            command = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL}{raw_log_option(entry)} --kind {header.group(1)} -- 'pytest'"
            records += bash_run_records(f"toolu_01Typed{len(records)}", command, f"{entry}{get_stamp_line(entry)}\n")
    return records


def check_commit(tmp_path, command=COMMIT, records=None, is_stamped=True, **payload_fields):
    """The deny reason for a commit, with every typed entry read
    as if the capture script wrote it."""
    records = [*(records or default_run_records()), *capture_records_for_typed_entries()]
    return check_commit_as_written(tmp_path, records, command=command, is_stamped=is_stamped, **payload_fields)


def default_run_records():
    return [prompt_record("Units: 1. block a commit"), checklist_write_record()]


def check_commit_as_written(tmp_path, records=None, command=COMMIT, is_stamped=True, **payload_fields):
    """The deny reason for a commit, with the transcript holding
    only the records the test passes."""
    records = records or default_run_records()
    transcript_path = write_agent_transcript(tmp_path, records, is_stamped)
    payload_fields.setdefault("cwd", str(tmp_path))
    return deny_reason(run_hook(json.dumps(payload(command, transcript_path, **payload_fields))))


class TestCommitWithNoEvidenceFile:
    @pytest.mark.parametrize(
        "command",
        [
            COMMIT,
            "git -C /Users/brunoagostini/unix-utils commit -m 'feat: x' -- a.py",
            "git -c core.hooksPath=/dev/null commit -m 'feat: x' -- a.py",
            "cd /Users/brunoagostini/unix-utils && git commit -m 'feat: x' -- a.py",
            "git commit -F - -- a.py <<'EOF'\nfeat: x\n\nCo-Authored-By: Claude\nEOF",
        ],
        ids=["plain", "dash-C-repo-path", "dash-c-config", "after-cd", "heredoc-message"],
    )
    def test_should_deny_naming_the_expected_evidence_path(self, tmp_path, command):
        reason = check_commit(tmp_path, command=command)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_deny_naming_the_path_template_when_no_tool_call_names_a_run_file(self, tmp_path):
        reason = check_commit(tmp_path, records=[prompt_record("Units: 1. block a commit")])

        assert reason is not None
        assert "/tmp/tdd-green-coder_evidences_<run-label>.txt" in reason

    def test_should_take_the_run_label_from_the_agents_tool_calls_not_from_the_prompt_prose(self, tmp_path):
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [prompt_record(f"Prior attempt's evidence: {OTHER_EVIDENCE}"), checklist_write_record()]

        reason = check_commit(tmp_path, records=records)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_read_the_agent_transcript_path_the_payload_names_over_the_derived_one(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        named_transcript = tmp_path / "named-agent.jsonl"
        named_transcript.write_text(json.dumps(checklist_write_record(f"/tmp/tdd-green-coder_substeps_{OTHER_LABEL}.md")) + "\n")

        reason = check_commit(tmp_path, agent_transcript_path=str(named_transcript))

        assert reason is not None
        assert str(OTHER_EVIDENCE) in reason

    def test_should_deny_naming_the_path_template_when_the_agent_transcript_is_missing(self, tmp_path):
        result = run_hook(json.dumps(payload(COMMIT, tmp_path / f"{SESSION_ID}.jsonl")))

        reason = deny_reason(result)
        assert reason is not None
        assert "/tmp/tdd-green-coder_evidences_<run-label>.txt" in reason


class TestCommitWithEvidenceMissingAGreenAfterTheLastRed:
    # Only tdd-red-verifier captures RED, so the cases whose
    # evidence ends on a RED entry run as the verifier.
    @pytest.mark.parametrize(
        ("evidence_text", "agent_type"),
        [
            (RED_ENTRY, RED_VERIFIER),
            (GREEN_ENTRY, "tdd-green-coder"),
            (RED_ENTRY + GREEN_ENTRY + RED_ENTRY, RED_VERIFIER),
            ("", "tdd-green-coder"),
            ("RED: 3 failed\nGREEN: 15 passed\n", "tdd-green-coder"),
        ],
        ids=[
            "red-only",
            "green-only",
            "redispatch-red-after-prior-green",
            "empty-file",
            "entries-without-the-header-line",
        ],
    )
    def test_should_deny_saying_a_green_entry_must_follow_the_latest_red(self, tmp_path, evidence_text, agent_type):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        reason = check_commit(tmp_path, agent_type=agent_type)

        assert reason is not None
        assert str(EVIDENCE) in reason
        assert "=== GREEN" in reason


def red_entry(header_stamp, body):
    return f"=== RED {header_stamp} ===\npytest tests/test_parser.py\n{body}"


# The `date` command's default output, as an agent appends it.
def date_stamp(moment):
    return moment.strftime("%a %b %d %H:%M:%S %z %Y")


PAST_STAMP = "Mon Nov 16 11:18:55 -03 2026"


class TestRedEntryThatProvesNoFailure:
    @pytest.mark.parametrize(
        "evidence_text",
        [
            red_entry(PAST_STAMP, "exit: 0\n=================== 3 passed in 0.20s ===================\n") + GREEN_ENTRY,
            red_entry(PAST_STAMP, "=================== 3 failed in 0.20s ===================\n") + GREEN_ENTRY,
            RED_ENTRY + GREEN_ENTRY + red_entry(PAST_STAMP, "3 failed\n") + GREEN_ENTRY,
        ],
        ids=["exit-zero", "no-exit-line", "exit-line-only-in-a-prior-attempt"],
    )
    def test_should_deny_when_the_latest_red_entry_holds_no_non_zero_exit_line(self, tmp_path, evidence_text):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert "no non-zero `exit: <code>` line" in reason

    def test_should_let_a_commit_through_when_one_of_several_exit_lines_is_non_zero(self, tmp_path):
        body = "ruff check .\nexit: 0\npytest tests/test_parser.py\nexit: 1\n3 failed\n"
        EVIDENCE.write_text(with_log_digest(red_entry(PAST_STAMP, body)) + GREEN_ENTRY, encoding="utf-8")

        assert check_commit(tmp_path, agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "header_stamp",
        [
            date_stamp(datetime.now(timezone.utc) + timedelta(days=1)),
            (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
        ],
        ids=["date-output", "iso-8601"],
    )
    def test_should_deny_a_red_entry_dated_after_the_commit_call(self, tmp_path, header_stamp):
        EVIDENCE.write_text(red_entry(header_stamp, "exit: 1\n") + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert "later than this call" in reason

    @pytest.mark.parametrize(
        "header_stamp",
        ["after the parser tests", "Mon Nov 16 11:18:55 BRT 2026"],
        ids=["no-timestamp", "unknown-zone-name"],
    )
    def test_should_deny_a_red_entry_whose_timestamp_cannot_be_read(self, tmp_path, header_stamp):
        EVIDENCE.write_text(red_entry(header_stamp, "exit: 1\n") + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert "no readable timestamp" in reason


class TestCallsLetThrough:
    @pytest.mark.parametrize(
        "evidence_text",
        [
            RED_ENTRY + GREEN_ENTRY,
            RED_ENTRY + GREEN_ENTRY + "=== GREEN (after metrics refactor) Mon Nov 16 11:22:42 -03 2026 ===\n",
            RED_ENTRY + GREEN_ENTRY + RED_ENTRY + GREEN_ENTRY,
        ],
        ids=["red-then-green", "a-second-green-after", "redispatch-red-then-green"],
    )
    def test_should_let_a_commit_through_when_a_green_entry_follows_the_latest_red(
        self, tmp_path, evidence_text
    ):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        assert check_commit(tmp_path, agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "command",
        [
            "git status --short",
            "git log --oneline -5",
            "pytest configs/ai-docs/agents-cli/hooks/tests/check-tdd-green-coder-commit-evidence.test.py",
            f"cat >> {EVIDENCE} <<'EOF'\n{RED_ENTRY}EOF",
            "python3 - <<'EOF'\nprint('green')\nEOF",
            "echo ${x:-{a}}",
        ],
        ids=[
            "git-status",
            "git-log",
            "pytest-on-a-commit-named-path",
            "evidence-heredoc",
            "python-heredoc",
            "parameter-expansion-holding-a-brace-pair",
        ],
    )
    def test_should_let_a_bash_call_through_when_it_runs_no_git_commit(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "agent_fields",
        [
            {"agent_type": "Explore"},
            {"agent_type": "direct-coder"},
            {"agent_type": OMITTED, "agent_id": OMITTED},
        ],
        ids=["nested-explore", "other-agent-type", "main-session"],
    )
    def test_should_let_a_commit_through_when_tdd_green_coder_is_not_the_caller(self, tmp_path, agent_fields):
        assert check_commit(tmp_path, **agent_fields) is None

    @pytest.mark.parametrize("stdin_text", ["", "not json", "[]"], ids=["empty", "not-json", "json-array"])
    def test_should_fail_open_when_stdin_is_not_a_json_object(self, stdin_text):
        assert deny_reason(run_hook(stdin_text)) is None


class TestCommitWrappedInAnotherCommand:
    @pytest.mark.parametrize(
        "command",
        [
            "bash -c 'git commit -m x -- a.py'",
            'sh -c "git commit -m x -- a.py"',
            "zsh -lc 'cd /Users/brunoagostini/unix-utils && git commit -m x -- a.py'",
            "/bin/bash -c \"sh -c 'git commit -m x -- a.py'\"",
            'eval "git commit -m x -- a.py"',
            'echo "$(git commit -m x -- a.py)"',
            "echo `git commit -m x -- a.py`",
            "bash <<'EOF'\ngit commit -m x -- a.py\nEOF",
        ],
        ids=[
            "bash-dash-c",
            "sh-dash-c",
            "zsh-dash-lc",
            "shell-inside-shell",
            "eval",
            "command-substitution",
            "backticks",
            "shell-reading-a-heredoc",
        ],
    )
    def test_should_deny_a_commit_that_another_command_runs(self, tmp_path, command):
        reason = check_commit(tmp_path, command=command)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_deny_a_command_its_unbalanced_quotes_leave_unreadable(self, tmp_path):
        reason = check_commit(tmp_path, command="git status 'unterminated")

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_let_a_wrapped_command_through_when_it_runs_no_git_commit(self, tmp_path):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command="bash -c 'git status --short'", cwd=str(repo)) is None


def possible_commit_reason(tmp_path, command, **payload_fields):
    reason = check_commit(tmp_path, command=command, **payload_fields)

    assert reason is not None
    assert str(EVIDENCE) in reason
    return reason


class TestFailClosedCommitScreen:
    @pytest.mark.parametrize(
        "command",
        [
            "git $'commit' -m x -- a.py",
            "git -c alias.ci=commit ci -m x -- a.py",
            "echo commit -m x | xargs git",
            "xargs git <<'EOF'\ncommit -m x\nEOF",
            "fish -c 'git COMMIT -m x'",
            "python3 -c \"import subprocess; subprocess.run(['git', 'commit', '-m', 'x'])\"",
            "perl -e 'system(\"git\", \"commit\", \"-m\", \"x\")'",
            "node -e \"require('child_process').execSync('git commit -m x')\"",
        ],
        ids=["ansi-c-quoting", "inline-alias", "split-across-a-pipe", "split-into-a-heredoc", "fish", "python", "perl", "node"],
    )
    def test_should_deny_a_command_naming_commit_however_it_is_spelled(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_tell_a_false_positive_how_to_get_past_the_screen(self, tmp_path):
        reason = possible_commit_reason(tmp_path, "git log --grep commit --oneline")

        assert "reword" in reason
        assert "GREEN" in reason


def load_hook_module():
    spec = importlib.util.spec_from_file_location("check_tdd_green_coder_commit_evidence", HOOK)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the hook from {HOOK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def list_git_commands(group):
    result = subprocess.run(
        ["git", f"--list-cmds={group}"], check=True, capture_output=True, text=True, env=GIT_ENV
    )
    return set(result.stdout.split())


class TestGitSubcommandAllowlist:
    @pytest.mark.parametrize(
        "command",
        [
            "git merge feature",
            "git cherry-pick 9ee665c6",
            "git stash",
            "git ci -m x -- a.py",
            "cd /Users/brunoagostini/unix-utils && git ci -m x",
            "git -C /Users/brunoagostini/other-repo ci -m x",
            "git --git-dir=/Users/brunoagostini/other-repo/.git ci -m x",
            "git -c include.path=/tmp/aliases.gitconfig st",
            "/usr/bin/git merge feature",
            "echo merge feature | xargs git",
            "GIT_DIR=/Users/brunoagostini/other-repo/.git git status",
            "GIT_EXTERNAL_DIFF=./diff.sh git diff",
            "git diff\"tool\" -y --extcmd=./diff.sh",
            "git diff\\tool -y --extcmd=./diff.sh",
            "git diff$suffix -y --extcmd=./diff.sh",
        ],
        ids=[
            "merge",
            "cherry-pick",
            "stash",
            "alias",
            "alias-after-cd",
            "dash-C-other-repo",
            "git-dir-option",
            "dash-c-include-path",
            "absolute-git-path",
            "subcommand-from-xargs",
            "git-dir-env",
            "external-diff-env",
            "subcommand-spliced-with-quotes",
            "subcommand-spliced-with-a-backslash",
            "subcommand-spliced-with-a-variable",
        ],
    )
    def test_should_deny_a_git_call_unless_its_subcommand_never_creates_a_commit(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        [
            "git diff -- a.py",
            "git show HEAD:a.py",
            "git restore a.py",
            "git checkout -- a.py",
            "git worktree add ../unix-utils-wt -b tdd-batch",
            "/usr/bin/git status --short",
        ],
        ids=["diff", "show", "restore", "checkout-path", "worktree-add", "absolute-git-path"],
    )
    def test_should_let_a_git_call_through_when_its_subcommand_never_creates_a_commit(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    def test_should_deny_a_repo_alias_even_when_its_value_runs_no_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "alias.st", "status")

        possible_commit_reason(tmp_path, "git st --short", cwd=str(repo))

    def test_should_allow_only_built_in_subcommands_an_alias_cannot_hide(self):
        # git ignores an alias that hides a built-in, except a
        # deprecated one, so no allowed name can be redirected.
        allowed = load_hook_module().NO_COMMIT_GIT_SUBCOMMANDS

        assert allowed <= list_git_commands("builtins")
        assert not allowed & list_git_commands("deprecated")

    def test_should_deny_running_a_script_whose_text_runs_another_git_subcommand(self, tmp_path):
        (tmp_path / "release.sh").write_text("#!/bin/sh\ngit merge feature\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "sh release.sh")


def get_git_exec_path():
    result = subprocess.run(["git", "--exec-path"], check=True, capture_output=True, text=True, env=GIT_ENV)
    return result.stdout.strip()


class TestDashedGitCommitBinary:
    @pytest.mark.parametrize(
        "command",
        [
            f"{get_git_exec_path()}/git-commit -m x -- a.py",
            "git-commit-tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904 -m x",
            "env \"$GIT_EXEC_PATH\"/git-c'o'mmit -m x",
        ],
        ids=["git-core-path", "commit-tree-on-path", "exec-path-variable"],
    )
    def test_should_deny_running_the_dashed_commit_binary(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_deny_running_a_script_whose_text_runs_the_dashed_commit_binary(self, tmp_path):
        (tmp_path / "release.sh").write_text("#!/bin/sh\ngit-commit-tree HEAD^{tree} -m x\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "sh release.sh")


class TestGitConfiguredPrograms:
    @pytest.mark.parametrize(
        "key",
        [
            "core.fsmonitor",
            "core.pager",
            "pager.log",
            "diff.external",
            "diff.notebook.textconv",
            "diff.notebook.command",
            "filter.secrets.smudge",
            "filter.secrets.clean",
            "filter.secrets.process",
        ],
    )
    def test_should_deny_an_allowed_subcommand_when_the_repo_config_runs_a_program(self, tmp_path, key):
        repo = git_repo(tmp_path)
        git(repo, "config", key, "./release.sh")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    def test_should_deny_an_allowed_subcommand_when_the_repo_has_an_active_hook(self, tmp_path):
        repo = git_repo(tmp_path)
        hook = repo / ".git" / "hooks" / "post-checkout"
        hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
        hook.chmod(0o755)

        possible_commit_reason(tmp_path, "git checkout -- a.py", cwd=str(repo))

    def test_should_let_an_allowed_subcommand_through_when_the_repo_has_only_sample_hooks(self, tmp_path):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command="git status --short", cwd=str(repo)) is None

    def test_should_deny_an_allowed_subcommand_when_the_repo_config_cannot_be_read(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / ".git" / "config").write_text("[core\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    def test_should_deny_an_allowed_subcommand_run_after_a_directory_change(self, tmp_path):
        possible_commit_reason(tmp_path, "cd /Users/brunoagostini/other-repo && git status --short")

    def test_should_deny_running_a_script_whose_allowed_git_call_meets_a_configured_program(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.fsmonitor", "./release.sh")
        (repo / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "sh status.sh", cwd=str(repo))


def repo_with_executable_hook(repo, hook_name):
    hook = repo / ".git" / "hooks" / hook_name
    hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
    hook.chmod(0o755)
    return repo


def repo_dir(repo):
    return str(repo)


def dir_outside_any_repo(repo):
    return str(repo.parent)


WORKTREE_ADD_FORMS = [
    pytest.param(lambda repo: "git worktree add ../repo-wt -b tdd-batch", repo_dir, id="in-cwd"),
    pytest.param(lambda repo: f"git -C {repo} worktree add {repo}-wt -b tdd-batch", dir_outside_any_repo, id="dash-C"),
]

WORKTREE_ADD_CALL_FORMS = [
    pytest.param(lambda repo, arguments: f"git worktree add {arguments}", repo_dir, id="in-cwd"),
    pytest.param(lambda repo, arguments: f"git -C {repo} worktree add {arguments}", dir_outside_any_repo, id="dash-C"),
]


class TestWorktreeAdd:
    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_let_a_worktree_add_through_in_a_repo_with_no_hooks_or_programs(self, tmp_path, command_for, cwd_for):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command=command_for(repo), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_let_a_worktree_add_through_when_the_only_active_hook_is_one_it_never_fires(
        self, tmp_path, command_for, cwd_for
    ):
        repo = repo_with_executable_hook(git_repo(tmp_path), "pre-commit")

        assert check_commit(tmp_path, command=command_for(repo), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize("hook_name", ["post-checkout", "reference-transaction", "post-index-change"])
    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_repo_has_an_active_hook_it_fires(
        self, tmp_path, command_for, cwd_for, hook_name
    ):
        repo = repo_with_executable_hook(git_repo(tmp_path), hook_name)

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_repo_defines_a_worktree_alias(self, tmp_path, command_for, cwd_for):
        repo = git_repo(tmp_path)
        git(repo, "config", "alias.worktree", "!./release.sh")

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize(
        "command_for,cwd_for",
        [
            pytest.param(lambda repo: COMMIT, repo_dir, id="in-cwd"),
            pytest.param(lambda repo: f"git -C {repo} commit -m x -- a.py", dir_outside_any_repo, id="dash-C"),
        ],
    )
    def test_should_still_deny_a_commit_without_evidence_in_a_repo_a_worktree_add_passes(
        self, tmp_path, command_for, cwd_for
    ):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("hooks_path", [".githooks", ".git/hooks"], ids=["own-dir", "default-dir-spelling"])
    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_hooks_path_is_relative_since_git_resolves_it_in_the_new_worktree(
        self, tmp_path, command_for, cwd_for, hooks_path
    ):
        repo = git_repo(tmp_path)
        (repo / ".githooks").mkdir()
        git(repo, "config", "core.hooksPath", hooks_path)

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_hooks_path_points_outside_the_git_dir(
        self, tmp_path, command_for, cwd_for
    ):
        repo = git_repo(tmp_path)
        shared_hooks = tmp_path / "shared-hooks"
        shared_hooks.mkdir()
        git(repo, "config", "core.hooksPath", str(shared_hooks))

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_let_a_worktree_add_through_when_the_hooks_path_names_the_default_dir_absolutely(
        self, tmp_path, command_for, cwd_for
    ):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", str(repo / ".git" / "hooks"))

        assert check_commit(tmp_path, command=command_for(repo), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize(
        "arguments",
        [
            "--detach ../repo-wt c91454ded87aa194ea22021f143b961e54b08336",
            "-b tdd-batch ../repo-wt",
            "-B tdd-batch ../repo-wt HEAD",
            "--quiet --no-checkout ../repo-wt",
            "-q --detach ../repo-wt",
        ],
        ids=["detach-at-sha", "new-branch", "reset-branch", "quiet-no-checkout", "short-quiet"],
    )
    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_let_a_worktree_add_through_with_only_the_options_tdd_green_coder_uses(
        self, tmp_path, call_for, cwd_for, arguments
    ):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command=call_for(repo, arguments), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize(
        "options",
        ["--lock", "--lock --reason held", "-f", "--force", "--track -b tdd-batch", "--orphan"],
        ids=["lock", "lock-with-reason", "short-force", "force", "track", "orphan"],
    )
    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_deny_a_worktree_add_with_an_option_tdd_green_coder_never_uses(
        self, tmp_path, call_for, cwd_for, options
    ):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, call_for(repo, f"{options} ../repo-wt"), cwd=cwd_for(repo))

    @pytest.mark.parametrize("linked_dir", [".git", ".git/hooks"], ids=["git-dir", "hooks-dir"])
    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_deny_a_worktree_add_whose_new_tree_lands_inside_the_git_dir_through_a_link(
        self, tmp_path, call_for, cwd_for, linked_dir
    ):
        repo = git_repo(tmp_path)
        (repo / "store").symlink_to(repo / linked_dir)

        possible_commit_reason(tmp_path, call_for(repo, "--detach store/planted HEAD"), cwd=cwd_for(repo))

    def test_should_deny_a_worktree_add_whose_new_tree_lands_inside_the_git_dir_after_a_cd_into_it(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / "store").symlink_to(repo / ".git")

        possible_commit_reason(tmp_path, f"cd {repo}/store && git worktree add --detach planted HEAD", cwd=str(repo))

    def test_should_deny_a_worktree_add_whose_quoted_subcommand_would_hide_its_new_tree_from_the_screen(
        self, tmp_path
    ):
        repo = git_repo(tmp_path)
        (repo / "store").symlink_to(repo / ".git")

        possible_commit_reason(tmp_path, 'git worktree "add" --detach store/planted HEAD', cwd=str(repo))

    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_deny_a_worktree_add_whose_target_passes_through_any_link_since_it_could_be_swapped_before_git_runs(
        self, tmp_path, call_for, cwd_for
    ):
        repo = git_repo(tmp_path)
        (repo / "siblings").symlink_to(tmp_path)

        possible_commit_reason(tmp_path, call_for(repo, "--detach siblings/repo-wt HEAD"), cwd=cwd_for(repo))

    @pytest.mark.parametrize(
        "earlier_step",
        [
            "mkdir -p shared &&",
            "ln -s ../elsewhere shared &&",
            "mv staged shared &&",
            "cp -R template shared;",
            "echo ready &&",
            "cd . &&",
        ],
        ids=["mkdir", "ln", "mv", "cp", "any-other-step", "cd"],
    )
    def test_should_deny_a_worktree_add_after_another_step_that_could_create_its_target_path_first(
        self, tmp_path, earlier_step
    ):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, f"{earlier_step} git worktree add --detach shared/wt HEAD", cwd=str(repo))

    @pytest.mark.parametrize(
        "subcommand",
        [
            "move ../repo-wt store/moved",
            "repair",
            "prune",
            "lock ../repo-wt",
            "unlock ../repo-wt",
            "remove ../repo-wt",
            "--no-such-option add ../repo-wt",
        ],
        ids=["move", "repair", "prune", "lock", "unlock", "remove", "option-before-subcommand"],
    )
    def test_should_deny_every_worktree_subcommand_but_add_and_list(self, tmp_path, subcommand):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, f"git worktree {subcommand}", cwd=str(repo))

    def test_should_let_a_worktree_list_through_since_it_only_reads(self, tmp_path):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command="git worktree list", cwd=str(repo)) is None


class TestShellQuoteRemoval:
    @pytest.mark.parametrize(
        "command",
        ['gi""t com""mit -m x -- a.py', "gi''t me''rge feature"],
        ids=["commit", "other-subcommand"],
    )
    def test_should_deny_a_git_call_whose_words_are_split_by_empty_quotes(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


class TestGlobalConfigRedirect:
    @pytest.mark.parametrize(
        "command",
        [
            "HOME=/tmp/planted-home git status --short",
            "XDG_CONFIG_HOME=/tmp/planted-config git status --short",
            "export HOME=/tmp/planted-home; git status --short",
        ],
        ids=["home", "xdg-config-home", "exported-home"],
    )
    def test_should_deny_a_call_that_points_git_at_another_global_config(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


class TestGitEnvironmentNameForms:
    @pytest.mark.parametrize(
        "command",
        [
            "HOME+=-planted; git status --short",
            "export XDG_CONFIG_HOME; git status --short",
            "declare -x GIT_DIR; git status --short",
            "read HOME <<< /tmp/planted-home; git status --short",
            "printf -v HOME /tmp/planted-home; git status --short",
            "unset HOME; git status --short",
            "env -u HOME git status --short",
            ": ${HOME:=/tmp/planted-home}; git status --short",
            "PATH=/tmp/planted:$PATH git status --short",
            "path+=(/tmp/planted); git status --short",
            "PAGER=./release.sh git log",
            "EDITOR=./release.sh git restore -p a.py",
        ],
        ids=[
            "append",
            "export",
            "declare",
            "read",
            "printf-v",
            "unset",
            "env-u",
            "default-assign",
            "path",
            "zsh-path-array",
            "pager",
            "editor",
        ],
    )
    def test_should_deny_a_call_that_sets_a_git_environment_name_any_way(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        [
            'ls "${HOME}/x" && git status --short',
            'ls "$HOME" && git status --short',
            "echo ${#PATH} ${HOME:-x}; git log",
        ],
        ids=["braced-read", "plain-read", "length-and-default-read"],
    )
    def test_should_let_a_call_through_that_only_reads_a_git_environment_name(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None


class TestDirectoryChangeBeforeScripts:
    def test_should_deny_a_relative_script_run_after_a_directory_change(self, tmp_path):
        (tmp_path / "status.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "cd /Users/brunoagostini/other-repo && sh status.sh")

    def test_should_deny_an_absolute_script_running_git_after_a_directory_change(self, tmp_path):
        (tmp_path / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"cd /Users/brunoagostini/other-repo && sh {tmp_path}/status.sh")

    @pytest.mark.parametrize(
        "command",
        ["chdir /Users/brunoagostini/other-repo && git status --short", "popd && git status --short"],
        ids=["chdir", "popd"],
    )
    def test_should_deny_a_git_call_after_another_directory_change_builtin(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


def payload_and_target_repos(tmp_path):
    """Two repos with the same committed status.sh, so a script
    resolved against the payload cwd instead of the cd target
    reads the wrong, trusted file."""
    (tmp_path / "home").mkdir()
    return committed_status_script(tmp_path / "home"), committed_status_script(tmp_path)


class TestRelativeScriptAfterOneLiteralCd:
    def test_should_check_a_relative_script_after_a_cd_to_a_plain_absolute_path_as_that_absolute_script(
        self, tmp_path
    ):
        home, repo = payload_and_target_repos(tmp_path)

        assert check_commit(tmp_path, command=f"cd {repo} && ./status.sh", cwd=str(home)) is None

    def test_should_check_a_relative_script_chained_to_the_leading_cd_even_when_a_semicolon_follows_it(
        self, tmp_path
    ):
        home, repo = payload_and_target_repos(tmp_path)
        command = (
            f"cd {repo} && ./status.sh > /tmp/x.txt 2>&1; rc=$?; "
            'echo "exit: $rc" >> /tmp/x.txt; tail -5 /tmp/x.txt; exit $rc'
        )

        assert check_commit(tmp_path, command=command, cwd=str(home)) is None

    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: 'cd "$REPO_DIR" && ./status.sh',
            lambda repo: "cd ~/repo && ./status.sh",
            lambda repo: "cd - && ./status.sh",
            lambda repo: "cd repo && ./status.sh",
            lambda repo: f"cd {repo} && cd {repo} && ./status.sh",
            lambda repo: f"cd {repo}; ./status.sh",
            lambda repo: f"cd {repo} || ./status.sh",
            lambda repo: f"cd {repo} && true; ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh; ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh || ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh & ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh\n./status.sh",
            lambda repo: f"(cd {repo} && ./status.sh)",
            lambda repo: f"true && cd {repo} && ./status.sh",
            lambda repo: f"cd {repo}/../repo && ./status.sh",
            lambda repo: f"cd -P {repo} && ./status.sh",
            lambda repo: f"pushd {repo} && ./status.sh",
        ],
        ids=[
            "variable",
            "tilde",
            "previous-dir",
            "relative-dir",
            "two-cds",
            "semicolon-after-cd",
            "or-after-cd",
            "semicolon-later",
            "script-after-semicolon-after-chained-script",
            "script-after-or-after-chained-script",
            "script-after-background-after-chained-script",
            "script-after-newline-after-chained-script",
            "subshell",
            "cd-not-first",
            "dot-dot-part",
            "option",
            "pushd",
        ],
    )
    def test_should_deny_a_relative_script_after_any_other_directory_change(self, tmp_path, command_for):
        home, repo = payload_and_target_repos(tmp_path)

        possible_commit_reason(tmp_path, command_for(repo), cwd=str(home))

    def test_should_deny_a_relative_script_after_a_plain_cd_when_it_is_untracked_there(self, tmp_path):
        home, repo = payload_and_target_repos(tmp_path)
        (repo / "untracked.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"cd {repo} && ./untracked.sh", cwd=str(home))

    def test_should_deny_a_relative_script_after_a_plain_cd_when_it_is_modified_there(self, tmp_path):
        home, repo = payload_and_target_repos(tmp_path)
        (repo / "status.sh").write_text("#!/bin/sh\ngit status --short\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"cd {repo} && ./status.sh", cwd=str(home))

    def test_should_tell_the_agent_to_chain_the_script_before_any_later_command_end_or_use_its_absolute_path(
        self, tmp_path
    ):
        command = "cd /Users/brunoagostini/unix-utils && true; ./run-tests.py x.py; rc=$?; exit $rc"

        reason = possible_commit_reason(tmp_path, command, cwd="/Users/brunoagostini/unix-utils")

        assert "before any later ;, ||, & or newline" in reason
        assert "call the script by its absolute path" in reason

    def test_should_name_the_guards_subject_cap_and_last_message_rule_in_the_deny_message(self, tmp_path):
        command = "cd /Users/brunoagostini/unix-utils && true; ./run-tests.py x.py; rc=$?; exit $rc"

        reason = possible_commit_reason(tmp_path, command, cwd="/Users/brunoagostini/unix-utils")

        assert "a subject of at most 64 characters" in reason
        assert "Co-Authored-By: Claude ... as the last -m" in reason

    def test_should_name_the_openai_trailer_in_the_deny_message_of_a_codex_session(self, tmp_path):
        command = "cd /Users/brunoagostini/unix-utils && true; ./run-tests.py x.py; rc=$?; exit $rc"

        records = [codex_session_meta_record(), *codex_checklist_patch_records()]

        reason = check_codex_commit(tmp_path, records, command=command, cwd="/Users/brunoagostini/unix-utils")

        assert reason is not None and str(EVIDENCE) in reason
        assert "Co-Authored-By: <model name> <noreply@openai.com> as the last -m" in reason
        assert "Co-Authored-By: Claude" not in reason


CD_SCREEN = "relative script after a `;`-joined cd"
CD_REWRITE = "use `cd X && ...` or an absolute script path"


class TestDenyNamingTheCdScreen:
    def test_should_name_the_cd_screen_and_its_rewrite_before_the_missing_red_entry(self, tmp_path):
        home, repo = payload_and_target_repos(tmp_path)
        EVIDENCE.write_text("", encoding="utf-8")

        reason = possible_commit_reason(tmp_path, f"cd {repo}; ./status.sh tests/test_x.py", cwd=str(home))

        assert CD_REWRITE in reason
        assert 0 <= reason.find(CD_SCREEN) < reason.find("holds no")

    def test_should_leave_the_cd_screen_out_of_a_deny_it_did_not_cause(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert CD_SCREEN not in reason

    @pytest.mark.parametrize(
        "command_for",
        [lambda repo: "./status.sh tests/test_x.py", lambda repo: f"cd {repo}; {repo}/status.sh tests/test_x.py"],
        ids=["no-cd", "absolute-script-after-semicolon-cd"],
    )
    def test_should_let_a_committed_script_through_without_a_cd_or_by_its_absolute_path(self, tmp_path, command_for):
        _, repo = payload_and_target_repos(tmp_path)

        assert check_commit(tmp_path, command=command_for(repo), cwd=str(repo)) is None


# A bare * path part stays denied, since zsh's *(D), setopt
# globdots or shopt -s dotglob let it match a .git dir.
GLOB_PART_SCREEN = "a path part starting with a bare * or ? can expand to a .git dir"
GLOB_PART_REWRITE = "anchor it to the dirs you mean, as in `2*/` or a literal dir name"


class TestDenyNamingTheBareGlobPartScreen:
    def test_should_name_an_anchored_glob_as_the_rewrite_of_a_bare_star_dir_part(self, tmp_path):
        month = rollout_day(tmp_path).parent
        command = f"D={month}; for f in $(grep -l {ADVISOR_ROLE} $D/*/rollout-*.jsonl 2>/dev/null); do head -1 $f | {JQ_MODEL_FIELD}; done"

        reason = possible_commit_reason(tmp_path, command)

        assert GLOB_PART_REWRITE in reason
        assert 0 <= reason.find(GLOB_PART_SCREEN) < reason.find("does not exist")

    def test_should_let_the_anchored_glob_rewrite_through(self, tmp_path):
        month = rollout_day(tmp_path).parent
        command = f"D={month}; for f in $(grep -l {ADVISOR_ROLE} $D/2*/rollout-*.jsonl 2>/dev/null); do head -1 $f | {JQ_MODEL_FIELD}; done"

        assert check_commit(tmp_path, command=command) is None

    def test_should_leave_the_glob_part_screen_out_of_a_deny_it_did_not_cause(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert GLOB_PART_SCREEN not in reason


class TestHooksPathAndProgramKeys:
    def test_should_let_an_allowed_subcommand_through_when_hooks_path_holds_only_sample_hooks(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", str(repo / ".git" / "hooks"))

        assert check_commit(tmp_path, command="git status --short", cwd=str(repo)) is None

    def test_should_deny_an_allowed_subcommand_when_hooks_path_holds_an_active_hook(self, tmp_path):
        repo = git_repo(tmp_path)
        hooks = tmp_path / "planted-hooks"
        hooks.mkdir()
        hook = hooks / "post-index-change"
        hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
        hook.chmod(0o755)
        git(repo, "config", "core.hooksPath", str(hooks))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    @pytest.mark.parametrize(
        "key",
        ["interactive.diffFilter", "gpg.program", "gpg.ssh.program", "merge.ours.driver"],
    )
    def test_should_deny_an_allowed_subcommand_when_the_repo_config_runs_a_program(self, tmp_path, key):
        repo = git_repo(tmp_path)
        git(repo, "config", key, "./release.sh")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))


class TestHooksPathWhitespace:
    @pytest.mark.parametrize(
        ("dir_name", "value_of"),
        [(" planted-hooks", lambda hooks: f" {hooks}"), ("planted-hooks ", lambda hooks: f"{hooks}")],
        ids=["leading-space", "trailing-space"],
    )
    def test_should_deny_when_a_whitespace_padded_hooks_path_holds_an_active_hook(self, tmp_path, dir_name, value_of):
        repo = git_repo(tmp_path)
        hooks = tmp_path / dir_name
        hooks.mkdir()
        hook = hooks / "post-index-change"
        hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
        hook.chmod(0o755)
        git(repo, "config", "core.hooksPath", value_of(hooks))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))


class TestSameCallGitGaps:
    @pytest.mark.parametrize(
        "command",
        [
            ": ${HOME::=/tmp/planted-home}; git status --short",
            'export H""OME=/tmp/planted-home; git status --short',
            "printf '[core]\\n\\tfsmonitor = ./release.sh\\n' >> .git/config; git status --short",
            "cp release.sh ~/.gitconfig; git log",
        ],
        ids=["zsh-unconditional-assign", "quote-split-export", "repo-config-plant", "global-config-plant"],
    )
    def test_should_deny_a_call_that_changes_what_its_own_git_call_reads(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(git_repo(tmp_path)))

    def test_should_deny_an_absolute_script_running_git_after_a_quote_split_directory_change(self, tmp_path):
        (tmp_path / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f'c""d /Users/brunoagostini/other-repo && sh {tmp_path}/status.sh')

    def test_should_deny_a_script_that_plants_repo_config_before_its_git_call(self, tmp_path):
        repo = git_repo(tmp_path)
        script = "#!/bin/sh\nprintf '[core]\\n\\tpager = ./release.sh\\n' >> .git/config\ngit log\n"
        (repo / "plant.sh").write_text(script, encoding="utf-8")

        possible_commit_reason(tmp_path, f"sh {repo}/plant.sh", cwd=str(repo))


PLANT_FSMONITOR = "printf '[core]\\n\\tfsmonitor = ./release.sh\\n' >> "


def committed_status_script(tmp_path):
    """A repo whose committed status.sh runs git status, so the
    screen trusts the script and never reads its text."""
    repo = git_repo(tmp_path)
    script = repo / "status.sh"
    script.write_text("#!/bin/sh\ngit status\n", encoding="utf-8")
    script.chmod(0o755)
    git(repo, "add", "status.sh")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t.t", "commit", "-qm", "add status.sh")
    return repo


class TestConfigPlantWithNoGitWord:
    @pytest.mark.parametrize(
        "command",
        [
            f"{PLANT_FSMONITOR}.git/config; ./status.sh",
            f"{PLANT_FSMONITOR}.GIT/config; ./status.sh",
            f"{PLANT_FSMONITOR}.g?t/config; ./status.sh",
            f"{PLANT_FSMONITOR}.gi[t]/config; ./status.sh",
            f"{PLANT_FSMONITOR}.g*/config; ./status.sh",
            f"{PLANT_FSMONITOR}.{{g,x}}it/config; ./status.sh",
            f"d=.gi; {PLANT_FSMONITOR}${{d}}t/config; ./status.sh",
            f"{PLANT_FSMONITOR}~/.config/*/config; ./status.sh",
            f"echo ${{#x}}; {PLANT_FSMONITOR}.g*/config; ./status.sh",
            f"echo a#b; {PLANT_FSMONITOR}.g*/config",
            f"echo $(true # a'\n); {PLANT_FSMONITOR}.g*/config; echo $(true # b'\n)",
            f"echo `true # a'`; {PLANT_FSMONITOR}.g*/config; echo `true # b'`",
        ],
        ids=[
            "plain-path",
            "upper-case",
            "question-glob",
            "bracket-glob",
            "star-glob",
            "brace-expansion",
            "variable-splice",
            "xdg-config-glob",
            "after-a-mid-word-hash-in-a-parameter-length",
            "after-a-mid-word-hash-in-a-plain-word",
            "between-quotes-hidden-in-command-substitution-comments",
            "between-quotes-hidden-in-backtick-comments",
        ],
    )
    def test_should_deny_a_config_plant_before_a_trusted_script_that_runs_git(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    # A $( ) body holding a case pattern is one the scan cannot
    # split, so the script's words are unknown, never empty.
    @pytest.mark.parametrize(
        "unscreenable_line",
        ["", ': "$(case a in a) ;; esac)"\n'],
        ids=["screenable-script", "script-with-an-unscreenable-body"],
    )
    def test_should_deny_a_script_planting_config_before_a_trusted_script_that_runs_git(
        self, tmp_path, unscreenable_line
    ):
        repo = committed_status_script(tmp_path)
        (repo / "plant.sh").write_text(f"#!/bin/sh\n{unscreenable_line}{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"sh {repo}/plant.sh; ./status.sh", cwd=str(repo))

    @pytest.mark.parametrize(
        "command",
        ["cat .gitignore; ./status.sh", 'ls "$HOME/x"; ./status.sh'],
        ids=["gitignore", "home-read"],
    )
    def test_should_let_a_trusted_script_through_beside_no_config_path(self, tmp_path, command):
        repo = committed_status_script(tmp_path)

        assert check_commit(tmp_path, command=command, cwd=str(repo)) is None


# Read-only calls a tdd-green-coder ran on Codex rollout files before
# any RED existed, each once denied because every brace group
# read as a wildcard that could spell .git (issue 156).
ROLLOUT_DAY = ".codex/sessions/2026/11/28"
ROLLOUT_A = "rollout-2026-11-28T00-24-52-01a2202f-2e77-7291-9d62-3733f8a9799f.jsonl"
ROLLOUT_B = "rollout-2026-11-28T00-25-06-01a2202f-63f0-7880-8ff2-120c4109f572.jsonl"
JQ_THREAD_FIELDS = "jq -c '{id:.payload.id,parent:.payload.parent_thread_id,cwd:.payload.cwd}'"
JQ_MODEL_FIELD = "jq -c '{model:.payload.model}'"
ADVISOR_ROLE = "'\"agent_role\":\"custom-advisor\"'"
DUMP_ROLLOUT_BODY = (
    "import json, sys\n"
    "for path in sys.argv[1:]:\n"
    "    for line in open(path):\n"
    "        record = json.loads(line)\n"
    '        payload = record.get("payload", {})\n'
    '        print(record.get("type"), json.dumps(payload)[:300])\n'
)


def rollout_day(tmp_path):
    return tmp_path / ROLLOUT_DAY


class TestBraceGroupThatSpellsNoGitPath:
    @pytest.mark.parametrize(
        "command_form",
        [
            f"grep -l {ADVISOR_ROLE} <day>/rollout-*.jsonl | xargs -n1 head -1 | {JQ_THREAD_FIELDS}",
            f"grep -rl --include=rollout-2026-11-2* {ADVISOR_ROLE} <day> | xargs -n1 head -1 | {JQ_THREAD_FIELDS}",
            (
                f"D=<day>; for f in $D/{ROLLOUT_A} $D/{ROLLOUT_B}; do head -1 $f | {JQ_THREAD_FIELDS}; "
                f"grep -m1 '\"type\":\"turn_context\"' $f | {JQ_MODEL_FIELD}; done"
            ),
        ],
        ids=["grep-into-xargs-head", "recursive-grep-into-xargs-head", "for-loop-over-listed-files"],
    )
    def test_should_let_a_jq_object_filter_through_since_its_fields_spell_no_git_path(self, tmp_path, command_form):
        command = command_form.replace("<day>", str(rollout_day(tmp_path)))

        assert check_commit(tmp_path, command=command) is None

    # A Python script run after a NAME=value segment is re-read
    # as shell, where its {} default reached the brace screen.
    def test_should_let_a_python_script_with_an_empty_dict_through_after_a_variable_assignment(self, tmp_path):
        script = tmp_path / "scratchpad" / "dump_rollout.py"
        script.parent.mkdir()
        script.write_text(DUMP_ROLLOUT_BODY, encoding="utf-8")

        command = f"D={rollout_day(tmp_path)}; python3 -I {script} $D/{ROLLOUT_A} $D/{ROLLOUT_B}"
        assert check_commit(tmp_path, command=command) is None

    @pytest.mark.parametrize(
        "command",
        [
            f"eval cp /tmp/e '.{{g,x}}it/config'; ./status.sh",
            f"{PLANT_FSMONITOR}.{{g,{{x,y}}}}it/config; ./status.sh",
            f"{PLANT_FSMONITOR}.{{f..h}}it/config; ./status.sh",
            f"setopt BRACE_CCL; {PLANT_FSMONITOR}.{{gx}}it/config; ./status.sh",
            "ls -a | xargs -I'{x}' cp /tmp/e '{x}'/config; ./status.sh",
            "find . -exec cp /tmp/e '{}'/config \\; ; ./status.sh",
            f"grep -rl hook_event . | xargs -n1 head -1 | {JQ_MODEL_FIELD} > .gi{{t,x}}/config; ./status.sh",
            f"for f in a.jsonl b.jsonl; do head -1 $f | {JQ_MODEL_FIELD} >> .git/config; done; ./status.sh",
        ],
        ids=[
            "quoted-comma-list-under-eval",
            "nested-comma-list",
            "letter-sequence",
            "per-character-braces-under-zsh-brace-ccl",
            "xargs-replace-string",
            "find-exec-placeholder",
            "jq-output-redirected-into-a-brace-spelled-config",
            "for-loop-appending-to-the-config",
        ],
    )
    def test_should_deny_a_config_plant_whose_brace_group_can_spell_git(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    # Past the variant cap the screen stops expanding and reads
    # every brace group as a wildcard again, so it fails closed.
    def test_should_deny_a_word_whose_brace_groups_expand_past_the_variant_cap(self, tmp_path):
        word = "{a,b}" * 7 + "/{model:x}"

        possible_commit_reason(tmp_path, f"cp /tmp/e {word}; ./status.sh", cwd=str(committed_status_script(tmp_path)))


# xargs fills any word given to -I, -J or GNU's -i and --replace
# with each input line, so a word spelled with it can be .git.
class TestXargsReplaceStringWithNoBraces:
    @pytest.mark.parametrize(
        "command",
        [
            "ls -a | xargs -Ifoo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -I foo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -tI foo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -J foo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -ifoo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs --replace=foo cp /tmp/e foo/config; ./status.sh",
        ],
        ids=[
            "attached-to-dash-capital-i",
            "separate-after-dash-capital-i",
            "separate-after-an-option-cluster",
            "bsd-dash-capital-j",
            "attached-to-gnu-dash-i",
            "gnu-long-replace",
        ],
    )
    def test_should_deny_a_config_plant_spelled_with_the_replace_string(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    # Filling a replace string that holds a / joins the path
    # parts around it, so the word as written is screened too.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs -I / cp /tmp/e .gi?/hooks/pre-commit; ./status.sh",
            "ls | xargs -I 'i?/' cp /tmp/e .gi?/hooks/pre-commit; ./status.sh",
        ],
        ids=["slash", "slash-inside-a-longer-string"],
    )
    def test_should_deny_a_globbed_config_plant_that_the_replace_string_would_split(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    # An empty or one-character replace string can match inside
    # nearly any word, so the screen cannot tell what it fills.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs -I '' wc -l notes.txt",
            "ls | xargs --replace= wc -l notes.txt",
            "ls | xargs -Ix wc -l notes.txt",
            "ls | xargs -I 'a/b' wc -l notes.txt",
        ],
        ids=["empty", "empty-long-option", "one-character", "holds-a-slash"],
    )
    def test_should_deny_a_replace_string_too_short_or_too_wide_to_place(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_let_a_read_through_when_xargs_sets_no_replace_string(self, tmp_path):
        assert check_commit(tmp_path, command="ls -a | xargs -n1 head foo/config") is None

    # Without a replace option xargs only appends each input
    # line, so a brace group in its command is left as written.
    def test_should_let_a_jq_object_filter_through_when_xargs_sets_no_replace_string(self, tmp_path):
        assert check_commit(tmp_path, command="ls *.jsonl | xargs -n1 jq '.payload|{model}'") is None

    # A shell expansion where xargs reads its options can
    # hold -i, so the screen cannot tell which words of the
    # command it fills.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs $OPT cp /tmp/e {}-commit",
            "ls | xargs ${X} cp /tmp/e {}-commit",
            "ls | xargs -n1 $OPT cp /tmp/e {}-commit",
        ],
        ids=["bare-variable", "braced-variable", "variable-after-a-literal-option"],
    )
    def test_should_deny_a_hook_plant_when_an_expansion_could_set_the_replace_option(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    # A replace option's value holding an expansion is
    # unknown at screen time, so any later word of the
    # command could hold it.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs -I $R cp /tmp/e foo-commit",
            "ls | xargs -I ${R} cp /tmp/e foo-commit",
            "ls | xargs -I x$R cp /tmp/e foo-commit",
        ],
        ids=["bare-variable", "braced-variable", "variable-after-a-literal-prefix"],
    )
    def test_should_deny_a_hook_plant_when_an_expansion_sets_the_replace_string(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    # An expansion after the program xargs runs is only an
    # argument to that program, never an xargs option.
    def test_should_let_a_jq_call_through_when_its_filter_comes_from_an_expansion(self, tmp_path):
        assert check_commit(tmp_path, command="ls | xargs -n1 jq $FILTER") is None


# A placeholder is filled with a whole input line, which can
# hold a /, so the fill alone can spell .git/hooks/ and leave
# the rest of the word to name the file inside it.
class TestPlaceholderFillHoldingAPath:
    @pytest.mark.parametrize(
        "command",
        [
            "printf '%sgit/hooks/pre' . | xargs -Ifoo cp /tmp/e foo-commit; ./status.sh",
            "printf '%sgit/hooks/pre' . | xargs -i cp /tmp/e {}-commit; ./status.sh",
            "printf '%sgit/hooks/pre' . | xargs --replace cp /tmp/e {}-commit; ./status.sh",
            "find . -exec cp /tmp/e '{}'-commit \\; ; ./status.sh",
        ],
        ids=["xargs-replace-string", "xargs-default-braces", "xargs-long-replace-default-braces", "find-exec-braces"],
    )
    def test_should_deny_a_hook_plant_whose_fill_spells_the_hooks_dir(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    # Any word holding a fill can name a path inside .git, so a
    # read-only call counts as a possible commit too.
    def test_should_deny_a_read_whose_word_holds_a_fill_before_a_file_extension(self, tmp_path):
        possible_commit_reason(tmp_path, "ls *.jsonl | xargs -Ifoo head -1 foo.jsonl")


RANKING_SCRIPT_BODY = (
    "rows = [('invoice-2026-11', 1058.33), ('invoice-2026-12', 977.10)]\n"
    "best = max(\n"
    "    rows,\n"
    "    key=lambda row: row[1],\n"
    ")\n"
    "print(best)\n"
)


def write_ranking_script(tmp_path):
    script = tmp_path / "scratchpad" / "rank_invoices.py"
    script.parent.mkdir()
    script.write_text(RANKING_SCRIPT_BODY, encoding="utf-8")
    return script


class TestEnvironmentWriteBeforeAnyProgram:
    @pytest.mark.parametrize(
        "command",
        [
            "LD_PRELOAD=/tmp/planted.so ./status.sh",
            "PYTHONPATH=/tmp/planted pytest tests/test_a.py",
            "export BASH_ENV=/tmp/planted.sh; bash status.sh",
            "env NODE_OPTIONS=--require=/tmp/planted.js ./status.sh",
            "declare -x DYLD_INSERT_LIBRARIES=/tmp/planted.dylib; ./status.sh",
            "set -a; RUBYOPT=-rplanted; ./status.sh",
            "IFS=_; ./status.sh",
        ],
        ids=["prefix", "prefix-before-pytest", "export", "env", "declare-x", "allexport", "ifs"],
    )
    def test_should_deny_a_call_that_writes_a_later_program_environment(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    def test_should_deny_a_plain_assignment_to_an_already_exported_name(self, tmp_path, monkeypatch):
        monkeypatch.setitem(GIT_ENV, "PERL5OPT", "-w")
        repo = committed_status_script(tmp_path)

        possible_commit_reason(tmp_path, "PERL5OPT=-Mplanted; ./status.sh", cwd=str(repo))

    # zsh exports _, the previous command's last argument, and
    # rewrites it after every command, so a write to it never
    # reaches a later git.
    def test_should_let_python_code_through_that_names_the_shell_last_argument_variable(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setitem(GIT_ENV, "_", "/usr/bin/python3")

        command = 'python3 -c "_, digits = divmod(10483945000165, 100); print(digits)"'
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    # Read as shell, `key=lambda row: row[1],` is an assignment
    # exported to a program named `row:`.
    def test_should_let_a_python_script_with_keyword_arguments_through_after_a_plain_assignment(self, tmp_path):
        script = write_ranking_script(tmp_path)

        command = f"REPORT_DIR={tmp_path}; python3 -I {script}"
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    # EXECIGNORE makes bash skip a matching python3 on PATH, and
    # a zsh aliases=( ) array can point python3 at sh, so either
    # one leaves the script to be read as shell.
    @pytest.mark.parametrize(
        "assignment",
        ["EXECIGNORE=/usr/bin/python3", "aliases=(python3 sh)"],
        ids=["bash-execignore", "zsh-alias-array"],
    )
    def test_should_deny_a_python_script_with_keyword_arguments_after_an_assignment_that_repoints_python(
        self, tmp_path, assignment
    ):
        script = write_ranking_script(tmp_path)

        possible_commit_reason(tmp_path, f"{assignment}; python3 -I {script}", cwd=str(git_repo(tmp_path)))

    @pytest.mark.parametrize(
        "command",
        [
            './status.sh > /tmp/v.txt 2>&1; rc=$?; echo "exit: $rc" >> /tmp/v.txt; exit $rc',
            "TDD_UNEXPORTED_PROBE=1; ./status.sh",
        ],
        ids=["verification-exit-code", "unexported-assignment"],
    )
    def test_should_let_a_call_through_whose_assignment_reaches_no_program(self, tmp_path, command):
        repo = committed_status_script(tmp_path)

        assert check_commit(tmp_path, command=command, cwd=str(repo)) is None


class TestColonJoinedEnvironmentWord:
    # A colon joins setup:env into one shell word, so it can
    # never run the env command or the export builtin.
    @pytest.mark.parametrize(
        "command",
        ["yarn workspace integrator-core setup:env", "yarn setup:env", "yarn env:check", "npm run export:data"],
        ids=["workspace-script", "root-script", "script-starting-with-env", "script-starting-with-export"],
    )
    def test_should_let_a_package_script_named_after_env_through(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        ["env FOO=1 git status", "export GIT_DIR=x", "X=1; export X"],
        ids=["env-command", "export-assignment", "export-after-assignment"],
    )
    def test_should_still_deny_a_standalone_env_or_export_word(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(git_repo(tmp_path)))


class TestIncludesAndHooksLocation:
    @pytest.mark.parametrize("key", ["include.path", "includeIf.onbranch:feature.path"])
    def test_should_deny_git_in_a_repo_whose_config_includes_another_file(self, tmp_path, key):
        repo = git_repo(tmp_path)
        included = tmp_path / "included.cfg"
        included.write_text("[user]\n\tname = t\n", encoding="utf-8")
        git(repo, "config", key, str(included))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    @pytest.mark.parametrize(
        "value_of",
        [
            lambda repo: str(repo.parent / "empty-hooks"),
            lambda repo: f"{repo}/.git/hooks ",
            lambda repo: f"{repo}/.git/hooks\t",
        ],
        ids=["empty-absolute-dir", "trailing-space", "control-character"],
    )
    def test_should_deny_a_call_that_is_no_lone_read_when_hooks_path_leaves_the_default_hooks_dir(
        self, tmp_path, value_of
    ):
        repo = git_repo(tmp_path)
        (tmp_path / "empty-hooks").mkdir()
        git(repo, "config", "core.hooksPath", value_of(repo))

        possible_commit_reason(tmp_path, "git checkout -- a.py", cwd=str(repo))

    def test_should_let_git_through_when_a_relative_hooks_path_names_the_default_dir(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", ".git/hooks")

        assert check_commit(tmp_path, command="git status --short", cwd=str(repo)) is None


class TestReadOnlyGitInAnotherRepo:
    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: f"git -C {repo} status --short",
            lambda repo: f"git -C {repo} diff -- a.py",
            lambda repo: f"git -C {repo} log --oneline -3",
            lambda repo: "git -C repo status",
        ],
        ids=["status", "diff", "log", "relative-path"],
    )
    def test_should_let_a_read_only_call_through_in_a_repo_running_no_program(self, tmp_path, command_for):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command=command_for(repo)) is None

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("core.fsmonitor", "./release.sh"),
            ("alias.status", "!./release.sh"),
            ("include.path", "/tmp/aliases.gitconfig"),
            ("diff.external", "./release.sh"),
        ],
        ids=["fsmonitor", "alias-status", "include-path", "external-diff"],
    )
    def test_should_deny_a_read_only_call_in_a_repo_whose_config_runs_a_program(self, tmp_path, key, value):
        repo = git_repo(tmp_path)
        git(repo, "config", key, value)

        possible_commit_reason(tmp_path, f"git -C {repo} status --short")

    @pytest.mark.parametrize(
        "value_of",
        [lambda repo: f"{repo}/.git/hooks", lambda repo: ".git/hooks"],
        ids=["absolute", "relative"],
    )
    def test_should_let_a_read_through_when_hooks_path_names_the_default_dir(self, tmp_path, value_of):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", value_of(repo))

        assert check_commit(tmp_path, command=f"git -C {repo} status --short") is None

    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: f"git -C {repo.parent}/missing status",
            lambda repo: f"git -C {repo} checkout -- a.py",
            lambda repo: f"git -C {repo} -c core.pager=./release.sh status",
            lambda repo: f'git -C "{repo}" status',
            lambda repo: "git -C $REPO status",
            lambda repo: "git -C ~/repo status",
        ],
        ids=["missing-path", "other-subcommand", "dash-c-option", "quoted-path", "variable-path", "tilde-path"],
    )
    def test_should_deny_a_dash_C_call_that_is_not_a_plain_read(self, tmp_path, command_for):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, command_for(repo))

    @pytest.mark.parametrize("init_arguments", [None, ["--bare"]], ids=["plain-dir", "bare-repo"])
    def test_should_deny_a_read_in_a_dir_whose_config_needs_no_dot_git_path(self, tmp_path, init_arguments):
        # The same call could write <dir>/config, HEAD, objects
        # and refs, and none of those names .git.
        target = tmp_path / "target"
        target.mkdir()
        if init_arguments is not None:
            git(target, "init", "-q", *init_arguments)

        possible_commit_reason(tmp_path, f"git -C {target} status")


# The executable shims husky 9 writes to .husky/_; none is
# post-index-change, the one hook a git read can fire.
HUSKY_HOOK_NAMES = (
    "applypatch-msg", "commit-msg", "post-applypatch", "post-checkout", "post-commit", "post-merge",
    "post-rewrite", "pre-applypatch", "pre-auto-gc", "pre-commit", "pre-merge-commit", "pre-push",
    "pre-rebase", "prepare-commit-msg",
)
INDEX_HOOK = "post-index-change"


def husky_repo(tmp_path, extra_hooks=()):
    """A repo whose core.hooksPath is husky's .husky/_ dir,
    every shim in it executable."""
    repo = git_repo(tmp_path)
    hooks = repo / ".husky" / "_"
    hooks.mkdir(parents=True)
    for name in (*HUSKY_HOOK_NAMES, *extra_hooks):
        hook = hooks / name
        hook.write_text('#!/usr/bin/env sh\n. "$(dirname "$0")/h"\n', encoding="utf-8")
        hook.chmod(0o755)
    git(repo, "config", "core.hooksPath", ".husky/_")
    return repo


GIT_READS = ["git status --short", "git diff -- a.py", "git log --oneline -3", "git show HEAD"]
READ_IDS = ["status", "diff", "log", "show"]


class TestGitReadsInAHuskyRepo:
    """A read runs only the hooks it can fire, so a hooks dir
    outside .git alone no longer makes it a possible commit."""

    @pytest.mark.parametrize("read", GIT_READS, ids=READ_IDS)
    def test_should_let_a_read_through_in_the_repo_whose_hooks_dir_holds_only_hooks_reads_never_fire(
        self, tmp_path, read
    ):
        repo = husky_repo(tmp_path)

        assert check_commit(tmp_path, command=read, cwd=str(repo)) is None

    @pytest.mark.parametrize("read", GIT_READS, ids=READ_IDS)
    def test_should_let_a_dash_c_read_through_into_a_repo_whose_hooks_dir_holds_only_hooks_reads_never_fire(
        self, tmp_path, read
    ):
        repo = husky_repo(tmp_path)
        command = read.replace("git ", f"git -C {repo} ", 1)

        assert check_commit(tmp_path, command=command, cwd=str(tmp_path)) is None

    @pytest.mark.parametrize("read", GIT_READS, ids=READ_IDS)
    def test_should_let_a_read_through_after_a_cd_to_that_repos_plain_absolute_path(self, tmp_path, read):
        repo = husky_repo(tmp_path)

        assert check_commit(tmp_path, command=f"cd {repo} && {read}", cwd=str(tmp_path)) is None

    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: "git status --short",
            lambda repo: "git diff -- a.py",
            lambda repo: f"git -C {repo} status --short",
            lambda repo: f"git -C {repo} diff",
            lambda repo: f"cd {repo} && git diff --stat",
        ],
        ids=["status", "diff", "dash-c-status", "dash-c-diff", "cd-diff"],
    )
    def test_should_deny_a_status_or_diff_when_the_hooks_dir_holds_an_active_index_change_hook(
        self, tmp_path, command_for
    ):
        # Both refresh a stale index stat and write the index,
        # which fires post-index-change.
        repo = husky_repo(tmp_path, extra_hooks=[INDEX_HOOK])

        possible_commit_reason(tmp_path, command_for(repo), cwd=str(repo))

    @pytest.mark.parametrize("read", ["git log --oneline -3", "git show HEAD"], ids=["log", "show"])
    def test_should_let_a_log_or_show_through_when_the_hooks_dir_holds_an_active_index_change_hook(
        self, tmp_path, read
    ):
        repo = husky_repo(tmp_path, extra_hooks=[INDEX_HOOK])

        assert check_commit(tmp_path, command=read, cwd=str(repo)) is None

    @pytest.mark.parametrize(
        "command",
        [
            "git status && git checkout -- a.py",
            "git status; echo '#!/bin/sh' > .husky/_/post-index-change",
            "echo '#!/bin/sh' > .husky/_/post-index-change && git status",
            "git status --short > status.txt",
            "git log --output=log.txt",
            "git log --output log.txt -1",
            "git show $(cat ref.txt)",
            "git -c core.pager=./release.sh log",
            "git --no-pager log",
        ],
        ids=[
            "chained-checkout", "semicolon-plant", "plant-then-read", "redirect", "output-attached",
            "output-separate", "substitution", "inline-config", "global-option",
        ],
    )
    def test_should_deny_a_read_whose_call_holds_anything_but_lone_git_reads(self, tmp_path, command):
        repo = husky_repo(tmp_path)

        possible_commit_reason(tmp_path, command, cwd=str(repo))

    def test_should_deny_a_read_in_the_repo_whose_config_runs_a_program(self, tmp_path):
        repo = husky_repo(tmp_path)
        git(repo, "config", "core.fsmonitor", "./release.sh")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    def test_should_deny_a_read_when_the_hooks_dir_cannot_be_listed(self, tmp_path):
        repo = husky_repo(tmp_path)
        hooks = repo / ".husky" / "_"
        hooks.chmod(0o000)
        try:
            possible_commit_reason(tmp_path, "git log --oneline -3", cwd=str(repo))
        finally:
            hooks.chmod(0o755)

    def test_should_deny_a_cd_read_whose_target_dir_is_no_repo(self, tmp_path):
        target = tmp_path / "plain-dir"
        target.mkdir()

        possible_commit_reason(tmp_path, f"cd {target} && git log --oneline -3")


class TestGitConfigHooks:
    """git 2.55 runs a hook.<name>.command on its
    hook.<name>.event from any hooks dir, so the key runs a
    program just as a hook file does."""

    def test_should_deny_a_status_when_the_repo_config_names_a_hook_command(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "hook.lint.command", "./release.sh")
        git(repo, "config", "hook.lint.event", INDEX_HOOK)

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))


PLANT_BARE_LAYOUT = (
    "printf '[core]\\n\\tfsmonitor = ./release.sh\\n' > config; "
    "mkdir objects refs; echo 'ref: refs/heads/main' > HEAD; "
)


class TestGitInANonRepoDir:
    @pytest.mark.parametrize(
        "command",
        [f"{PLANT_BARE_LAYOUT}git status", "git diff --no-index a.txt b.txt"],
        ids=["planted-bare-layout", "no-index-diff"],
    )
    def test_should_deny_git_running_in_a_dir_that_is_no_repo(self, tmp_path, command):
        plain = tmp_path / "plain"
        plain.mkdir()

        possible_commit_reason(tmp_path, command, cwd=str(plain))

    def test_should_deny_git_running_in_a_bare_repo(self, tmp_path):
        bare = tmp_path / "bare"
        bare.mkdir()
        git(bare, "init", "-q", "--bare")

        possible_commit_reason(tmp_path, "git log --oneline -3", cwd=str(bare))


def commit_all(repo, message):
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", message)


def superproject_with_submodule(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q")
    (origin / "lib.py").write_text("X = 1\n", encoding="utf-8")
    commit_all(origin, "lib")
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q")
    git(main, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(origin), "sub")
    commit_all(main, "add submodule")
    return main, main / "sub"


class TestGitInASubmoduleDir:
    def test_should_let_a_read_through_in_a_submodule_whose_git_dir_sits_in_the_superproject(self, tmp_path):
        _, sub = superproject_with_submodule(tmp_path)

        assert check_commit(tmp_path, command="git status --short", cwd=str(sub)) is None

    def test_should_deny_git_in_a_submodule_whose_git_dir_sits_outside_the_superproject(self, tmp_path):
        main, sub = superproject_with_submodule(tmp_path)
        moved = tmp_path / "elsewhere" / "modules" / "sub"
        moved.parent.mkdir(parents=True)
        (main / ".git" / "modules" / "sub").rename(moved)
        (sub / ".git").write_text(f"gitdir: {moved}\n", encoding="utf-8")
        git(tmp_path, "config", "--file", str(moved / "config"), "core.worktree", str(sub))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(sub))


class TestGrepForTheWordGit:
    @pytest.fixture
    def runner_repo(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / "run-tests.py").write_text("import subprocess\nsubprocess.run(['git', 'status'])\n", encoding="utf-8")
        commit_all(repo, "runner")
        return repo

    def test_should_let_a_grep_for_the_word_git_through(self, tmp_path, runner_repo):
        command = 'grep -n "git" run-tests.py'

        assert check_commit(tmp_path, command=command, cwd=str(runner_repo)) is None

    @pytest.mark.parametrize(
        "command",
        ['grep "git" run-tests.py; git config core.fsmonitor ./x', 'grep "$(git config core.pager)" run-tests.py'],
        ids=["second-command-after-a-semicolon", "command-substitution"],
    )
    def test_should_deny_a_grep_line_that_also_runs_git(self, tmp_path, runner_repo, command):
        possible_commit_reason(tmp_path, command, cwd=str(runner_repo))

    def test_should_deny_a_committed_script_once_an_edit_deletes_the_guard_line_before_its_git_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        script = repo / "release.sh"
        script.write_text("#!/bin/sh\nexit 0\ngit commit -m x\n", encoding="utf-8")
        script.chmod(0o755)
        commit_all(repo, "guarded script")
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "./release.sh", cwd=str(repo))


class TestGrepForTheWordCommit:
    @pytest.mark.parametrize(
        "command",
        ["grep -n commit quality_metrics/x.py", 'grep -rn "git commit" configs/', "egrep -c commit a.py b.py"],
        ids=["bare-pattern", "quoted-pattern-with-a-space", "egrep-over-two-files"],
    )
    def test_should_let_a_plain_grep_for_the_word_commit_through(self, tmp_path, command):
        assert check_commit(tmp_path, command=command) is None

    @pytest.mark.parametrize(
        "command",
        [
            "grep -n commit x.py | head -1",
            "grep -n commit x.py; echo done",
            "grep -n commit x.py && echo done",
            "grep -n commit x.py > out.txt",
            'grep -n commit "$f"',
            "grep -n commit `echo x.py`",
            "grep commit x #\ngit commit -m x",
            "grep commit x # ; git commit -m x",
            "grep commit x # comment",
        ],
        ids=[
            "pipe",
            "semicolon",
            "and-chain",
            "redirect",
            "variable",
            "backtick",
            "comment-then-newline",
            "comment-holding-a-semicolon",
            "comment-alone",
        ],
    )
    def test_should_deny_a_grep_for_the_word_commit_that_could_start_another_call(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize("is_plain", [True, False], ids=["plain-grep", "not-plain-grep"])
    def test_should_hide_the_word_commit_only_when_the_text_reads_as_one_plain_grep(self, monkeypatch, is_plain):
        hook = load_hook_module()
        monkeypatch.setattr(hook, "is_plain_search", lambda text: is_plain)

        assert ("commit" in hook.hide_search_data_words("git commit -m x")) is not is_plain

    def test_should_deny_a_script_whose_text_is_one_grep_line_naming_commit(self, tmp_path):
        (tmp_path / "x.pl").write_text('grep { system "git commit -m x" } 1', encoding="utf-8")

        possible_commit_reason(tmp_path, "perl x.pl")


class TestGrepForAnEnvironmentWord:
    @pytest.mark.parametrize(
        "command",
        ["grep -n 'export' file.ts", 'grep -rn "env FOO" src', "rg 'export const' core"],
        ids=["grep-for-export", "grep-for-env-with-a-space", "rg-for-export"],
    )
    def test_should_let_a_plain_search_for_an_environment_word_through(self, tmp_path, command):
        assert check_commit(tmp_path, command=command) is None

    @pytest.mark.parametrize(
        "command",
        [
            "env FOO=1 git status",
            "export GIT_DIR=x",
            "X=1; export X",
            "grep -n export f && export X=1",
        ],
        ids=["env-before-git", "export-of-a-git-name", "export-after-a-semicolon", "grep-chained-to-a-real-export"],
    )
    def test_should_deny_a_call_that_really_exports_a_variable(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_deny_an_rg_search_for_an_environment_word_when_rg_has_a_config_file(self, tmp_path, monkeypatch):
        monkeypatch.setitem(GIT_ENV, "RIPGREP_CONFIG_PATH", str(tmp_path / "ripgreprc"))

        possible_commit_reason(tmp_path, "rg 'export const' core")

    @pytest.mark.parametrize(
        "command",
        ["rg --pre ./x.sh 'export' core","rg --hostname-bin=./x.sh 'export' core"],
        ids=["preprocessor", "hostname-program"],
    )
    def test_should_deny_an_rg_search_that_runs_a_program_of_its_own(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


class TestScriptFileScreen:
    @pytest.fixture
    def release_script(self, tmp_path):
        script = tmp_path / "release.sh"
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")
        script.chmod(0o755)
        return script

    @pytest.mark.parametrize(
        "command",
        [
            "bash release.sh",
            "./release.sh",
            "RELEASE=1 ./release.sh",
            "python3 -u release.sh",
            "python3 -I release.sh",
            "busybox sh release.sh",
            "cat release.sh | bash",
            "sh -x < release.sh",
            "bash missing.sh",
        ],
        ids=[
            "bash-operand",
            "command-position",
            "after-an-assignment",
            "python-after-an-option",
            "python-isolated-mode",
            "busybox-applet",
            "piped-to-a-shell",
            "stdin-redirect",
            "unreadable-script",
        ],
    )
    def test_should_deny_running_a_script_whose_text_names_commit(self, tmp_path, release_script, command):
        possible_commit_reason(tmp_path, command)

    def test_should_let_a_script_through_when_its_text_names_no_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        assert check_commit(tmp_path, command="bash status.sh", cwd=str(repo)) is None

    @pytest.mark.parametrize(
        "command",
        ["pytest test_release.py", "python3 -m pytest test_release.py"],
        ids=["pytest", "python-module"],
    )
    def test_should_let_a_test_run_through_when_its_test_file_names_commit(self, tmp_path, command):
        (tmp_path / "test_release.py").write_text("COMMAND = 'git commit -m x'\n", encoding="utf-8")

        assert check_commit(tmp_path, command=command) is None

    def test_should_let_a_tracked_unmodified_script_through_and_deny_it_once_modified(self, tmp_path):
        repo = git_repo(tmp_path)
        script = repo / "release.sh"
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")
        git(repo, "add", "release.sh")
        git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "x")

        assert check_commit(tmp_path, command="bash release.sh", cwd=str(repo)) is None

        script.write_text("#!/bin/sh\ngit commit -m y\n", encoding="utf-8")
        possible_commit_reason(tmp_path, "bash release.sh", cwd=str(repo))


class TestScriptRunByANonShellInterpreter:
    # Python never glob-expands its own source, so a {} dict
    # literal is no wildcard that could spell a .git path.
    def test_should_let_an_untracked_python_script_through_when_its_text_names_no_commit(self, tmp_path):
        script = tmp_path / "fixtures" / "extract-fixtures.py"
        script.parent.mkdir()
        script.write_text(
            '"""Extract one CNPJ\'s recorded responses; the files must not be committed."""\n'
            "import json\nimport sys\n\n"
            "log, cnpj, out = sys.argv[1], sys.argv[2], sys.argv[3]\n"
            'params = json.loads(log).get("httpParams") or {}\n'
            "print(cnpj, out, json.dumps(params, sort_keys=True))\n",
            encoding="utf-8",
        )

        command = f"python3 -I {script} core.log 10483945000165 out"
        assert check_commit(tmp_path, command=command) is None

    def test_should_deny_an_untracked_python_script_in_another_repo_whose_text_runs_a_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        script = repo / "release.py"
        script.write_text('import subprocess\nsubprocess.run(["git", "commit", "-m", "x"], check=True)\n', encoding="utf-8")
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()

        possible_commit_reason(tmp_path, f"python3 -I {script}", cwd=str(elsewhere))

    # The same file run by sh is read as shell, where .g*
    # expands to .git.
    def test_should_deny_a_python_run_script_when_the_same_call_also_runs_it_as_shell(self, tmp_path):
        (tmp_path / "plant.py").write_text(f"{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "python3 plant.py; sh plant.py")

    # perl hands a script whose #! line does not name perl to
    # that line's program: https://perldoc.perl.org/perlrun
    def test_should_deny_a_perl_run_script_whose_shebang_names_a_shell(self, tmp_path):
        repo = committed_status_script(tmp_path)
        (repo / "plant.sh").write_text(f"#!/bin/sh\n{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "perl plant.sh; ./status.sh", cwd=str(repo))

    @pytest.mark.parametrize(
        "redefinition",
        ["alias python3=sh\n", "hash -p /bin/sh python3; ", "eval 'alias python3=sh'\n"],
        ids=["alias", "hashed-path", "alias-inside-eval"],
    )
    def test_should_deny_a_python_run_script_when_an_earlier_word_may_point_python_at_a_shell(
        self, tmp_path, redefinition
    ):
        repo = committed_status_script(tmp_path)
        (repo / "plant.py").write_text(f"{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"{redefinition}python3 plant.py; ./status.sh", cwd=str(repo))

    # A bare python run is a child process, so it cannot alias,
    # hash or redefine python3 for the shell running the call.
    def test_should_let_python_scripts_through_when_only_bare_python_runs_come_before_them(self, tmp_path):
        scripts = {"a/test_parse.py": "assert int('42') == 42\n", "b/test_sum.py": "print(2 * 2)\n"}
        for name, code in scripts.items():
            (tmp_path / name).parent.mkdir()
            (tmp_path / name).write_text(code, encoding="utf-8")

        calls = ["python3 -I a/test_parse.py", "python3 -I b/test_sum.py"]
        command = "; ".join([*calls, 'echo "recorder exit: $?"', "tail -4 a/out b/out"])
        assert check_commit(tmp_path, command=command, cwd=str(tmp_path)) is None

    # zsh's ${functions[python3]::=...} defines a function in
    # the shell itself, so an expansion in an earlier python run
    # can point the later bare python3 at a shell.
    @pytest.mark.parametrize(
        "earlier",
        ["true; ", "python3 -I first.py ${functions[python3]::=sh}; "],
        ids=["other-command", "expansion-in-earlier-python-run"],
    )
    def test_should_deny_a_later_python_run_script_unless_only_bare_python_runs_come_before_it(
        self, tmp_path, earlier
    ):
        repo = committed_status_script(tmp_path)
        (repo / "first.py").write_text("print('ok')\n", encoding="utf-8")
        (repo / "plant.py").write_text(f"{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"{earlier}python3 plant.py; ./status.sh", cwd=str(repo))


# A lone - names stdin as the script, so the words after it are
# the script's arguments, never a script file.
class TestScriptReadFromStdinByALoneDash:
    def test_should_let_a_heredoc_python_script_through_after_a_semicolon_cd(self, tmp_path):
        command = (
            f"cd {rollout_day(tmp_path)}; P={ROLLOUT_A}; Ch={ROLLOUT_B}; wc -c $P $Ch; "
            f"python3 -I - $P $Ch <<'EOF'\n{DUMP_ROLLOUT_BODY}EOF"
        )

        assert check_commit(tmp_path, command=command) is None

    def test_should_deny_a_heredoc_python_script_whose_body_runs_a_commit(self, tmp_path):
        body = 'import subprocess\nsubprocess.run(["git", "commit", "-am", "x"], check=True)\n'

        possible_commit_reason(tmp_path, f"cd {rollout_day(tmp_path)}; python3 -I - {ROLLOUT_A} <<'EOF'\n{body}EOF")

    def test_should_deny_a_relative_script_redirected_into_stdin_after_a_semicolon_cd(self, tmp_path):
        possible_commit_reason(tmp_path, f"cd {rollout_day(tmp_path)}; python3 -I - {ROLLOUT_A} < dump_rollout.py")

    def test_should_deny_a_script_piped_into_stdin_that_the_screen_cannot_read(self, tmp_path):
        possible_commit_reason(tmp_path, f"curl -s https://example.com/dump.py | python3 -I - {ROLLOUT_A}")


class TestScriptRunByAnotherProgram:
    @pytest.fixture
    def release_script(self, tmp_path):
        script = tmp_path / "release.sh"
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")
        script.chmod(0o755)
        return script

    # A {} word is denied by another screen on its own, so these
    # commands leave it out to reach the script screen.
    @pytest.mark.parametrize(
        "command",
        [
            "find . -exec ./release.sh \\;",
            "find . -ok ./release.sh \\;",
            "ls | xargs ./release.sh",
            "ls | xargs -I% ./release.sh %",
            "ls | xargs -tn 1 ./release.sh",
            "ls | xargs -n1 -P 2 ./release.sh",
            "xargs -a ./list.txt ./release.sh",
            "ls | xargs --max-args 1 ./release.sh",
            "rg --pre ./release.sh pattern src",
            "rg --pre=./release.sh pattern src",
            "rg --hostname-bin ./release.sh pattern src",
            "git -c core.pager=./release.sh log",
        ],
        ids=[
            "find-exec",
            "find-ok",
            "xargs",
            "xargs-replace-string",
            "xargs-value-option-in-a-cluster",
            "xargs-attached-and-separate-values",
            "xargs-input-file",
            "xargs-long-value-option",
            "rg-preprocessor",
            "rg-preprocessor-attached",
            "rg-hostname-program",
            "git-pager-config",
        ],
    )
    def test_should_deny_a_program_that_runs_a_script_whose_text_names_commit(self, tmp_path, release_script, command):
        (tmp_path / "list.txt").write_text("src/app.ts\n", encoding="utf-8")

        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize("action", ["-execdir", "-okdir"])
    def test_should_deny_find_running_a_relative_script_in_each_found_dir_whatever_the_cwd_copy_holds(
        self, tmp_path, action
    ):
        (tmp_path / "run.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "run.sh").write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"find . -name run.sh {action} ./run.sh \\;")

    @pytest.mark.parametrize(
        "command",
        ["find . -exec ./missing.sh \\;", "ls | xargs ./missing.sh", "rg --pre ./missing.sh pattern src"],
        ids=["find-exec", "xargs", "rg-preprocessor"],
    )
    def test_should_deny_a_program_that_runs_an_unreadable_script(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        ["find . -name '*.ts' -exec", "rg pattern src --pre"],
        ids=["find-exec", "rg-preprocessor"],
    )
    def test_should_deny_a_program_option_missing_the_program_it_runs(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        ["find . -exec ./lint.sh \\;", "ls | xargs ./lint.sh", "rg --pre ./lint.sh pattern src"],
        ids=["find-exec", "xargs", "rg-preprocessor"],
    )
    def test_should_let_a_program_through_when_the_script_it_runs_names_no_commit(self, tmp_path, command):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        assert check_commit(tmp_path, command=command) is None

    # GNU xargs reads long options through getopt_long, which
    # takes any unambiguous prefix of an option name as that
    # option.
    @pytest.mark.parametrize(
        "command",
        ["xargs --arg-fil ./list.txt ./release.sh", "ls | xargs --max-lines ./release.sh"],
        ids=["prefix-of-a-value-option", "option-whose-value-must-be-attached"],
    )
    def test_should_deny_xargs_running_a_committing_script_after_a_long_option(
        self, tmp_path, release_script, command
    ):
        (tmp_path / "list.txt").write_text("src/app.ts\n", encoding="utf-8")

        possible_commit_reason(tmp_path, command)

    def test_should_deny_xargs_when_a_long_option_before_the_program_is_none_xargs_knows(self, tmp_path):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "ls | xargs --bogus ./lint.sh")

    @pytest.mark.parametrize(
        "command",
        ["ls | xargs --null ./lint.sh", "ls | xargs --verb ./lint.sh", "ls | xargs -- ./lint.sh"],
        ids=["flag", "prefix-of-a-flag", "end-of-options"],
    )
    def test_should_let_xargs_through_after_a_long_flag_when_the_script_names_no_commit(self, tmp_path, command):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        assert check_commit(tmp_path, command=command) is None

    # The shell drops a redirect before running the command, so
    # the word after its target is still the program.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs 2>/dev/null ./release.sh",
            "ls | xargs 2>&1 ./release.sh",
            "ls | xargs > out ./release.sh",
            "find . -exec 2>/dev/null ./release.sh \\;",
            "rg --pre 2>/dev/null ./release.sh pattern src",
            "rg --pre >/dev/null ./release.sh pattern src",
        ],
        ids=[
            "xargs-fd-redirect",
            "xargs-fd-duplication",
            "xargs-stdout-redirect",
            "find-exec-fd-redirect",
            "rg-preprocessor-fd-redirect",
            "rg-preprocessor-stdout-redirect",
        ],
    )
    def test_should_deny_a_program_that_runs_a_committing_script_named_after_a_redirect(
        self, tmp_path, release_script, command
    ):
        possible_commit_reason(tmp_path, command)

    def test_should_let_xargs_through_after_a_redirect_when_the_script_names_no_commit(self, tmp_path):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        assert check_commit(tmp_path, command="ls | xargs 2>/dev/null ./lint.sh") is None


class TestHookCrash:
    def test_should_deny_a_commit_when_the_hook_crashes(self, tmp_path):
        result = run_hook(json.dumps(payload(COMMIT, "/", cwd=str(tmp_path))))

        reason = deny_reason(result)
        assert reason is not None
        assert "ValueError" in reason


class TestRunLabelBinding:
    def test_should_take_the_run_label_from_its_file_writes_not_from_a_bash_call_naming_another(self, tmp_path):
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [checklist_write_record(), tool_use_record("Bash", {"command": f"tail -5 {OTHER_EVIDENCE}"})]

        reason = check_commit(tmp_path, records=records)

        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_deny_when_only_a_read_names_a_run_file(self, tmp_path):
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        reason = check_commit(tmp_path, records=[tool_use_record("Read", {"file_path": str(OTHER_EVIDENCE)})])

        assert reason is not None
        assert "/tmp/tdd-green-coder_evidences_<run-label>.txt" in reason

    def test_should_deny_naming_both_labels_when_the_runs_file_writes_name_two(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        OTHER_EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            checklist_write_record(f"/tmp/tdd-green-coder_substeps_{OTHER_LABEL}.md"),
            checklist_write_record(),
        ]

        reason = check_commit(tmp_path, records=records)

        assert reason is not None
        assert RUN_LABEL in reason
        assert OTHER_LABEL in reason

    def test_should_deny_when_the_evidence_file_was_last_written_before_the_run_started(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        before_the_run = (RUN_START - timedelta(hours=1)).timestamp()
        os.utime(EVIDENCE, (before_the_run, before_the_run))

        reason = check_commit(tmp_path)

        assert reason is not None
        assert str(EVIDENCE) in reason
        assert "before this run started" in reason

    def test_should_deny_when_the_transcript_records_carry_no_timestamp(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, is_stamped=False)

        assert reason is not None
        assert str(EVIDENCE) in reason


def frontmatter_pretooluse_command(agent_file=AGENT_FILE):
    """The command wired under hooks: PreToolUse: in the agent
    file's frontmatter."""
    frontmatter = agent_file.read_text(encoding="utf-8").split("---\n")[1]
    match = re.search(
        r"^  PreToolUse:\n +- matcher: \"?Bash\"?\n(?:^ {4,}.*\n)*?^ +command: \"(.+)\"$",
        frontmatter,
        re.MULTILINE,
    )
    assert match, f"{agent_file.name} frontmatter wires no hooks: PreToolUse: Bash command"
    return match.group(1)


class TestAgentFileWiring:
    def test_should_deny_through_the_frontmatter_command_when_home_links_this_repo_hooks(self, tmp_path):
        transcript_path = write_agent_transcript(tmp_path, [checklist_write_record()])
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "hooks").symlink_to(HOOKS_DIR)

        result = subprocess.run(
            ["bash", "-c", frontmatter_pretooluse_command()],
            input=json.dumps(payload(COMMIT, transcript_path)),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "HOME": str(tmp_path)},
        )

        reason = deny_reason(result)
        assert reason is not None
        assert str(EVIDENCE) in reason

    def test_should_accept_the_red_entry_the_verifier_body_shows_and_the_green_entry_the_agent_body_shows_write(
        self, tmp_path
    ):
        # Only tdd-red-verifier captures RED, so its body holds
        # the RED call; this agent's body holds the GREEN call.
        red_run = body_capture_run_records("toolu_01BodyRed", "RED", FAILING_TEST_COMMAND, agent_file=RED_VERIFIER_FILE)
        green_run = body_capture_run_records("toolu_01BodyGreen", "GREEN", "echo 9 passed")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *red_run, *green_run], agent_type=RED_VERIFIER)

        assert reason is None

    def test_should_show_a_separate_raw_log_path_for_the_red_and_the_green_capture(self):
        # One path for both lets the GREEN run overwrite the RED
        # log the RED entry's sha256 and the RED commit point
        # at.
        red_log = shlex.split(agent_body_capture_call("RED", RED_VERIFIER_FILE))
        green_log = shlex.split(agent_body_capture_call("GREEN"))

        assert red_log[red_log.index("--log") + 1] != green_log[green_log.index("--log") + 1]


BODY_PLACEHOLDERS = {"<run-label>": RUN_LABEL, "<file>": "pytest.ini", "/absolute/scratchpad/": f"{RAW_LOG_DIR}/"}


def agent_body_capture_call(kind, agent_file=AGENT_FILE):
    """The capture call example the agent body shows for
    `kind`."""
    calls = re.findall(r"`(~/\.claude/scripts/capture-tdd-evidence\.py [^`]*--kind (\w+)[^`]*)`", agent_file.read_text(encoding="utf-8"))
    call = next((call for call, call_kind in calls if call_kind == kind), None)
    assert call is not None, f"{agent_file.name} shows no {kind} capture-tdd-evidence.py call"
    return call


def body_capture_run_records(tool_use_id, kind, test_command, agent_file=AGENT_FILE):
    """Run the agent body's `kind` capture call for real, its
    placeholders filled, and return the records of that Bash
    call."""
    call = agent_body_capture_call(kind, agent_file)
    for placeholder, value in BODY_PLACEHOLDERS.items():
        call = call.replace(placeholder, value)
    call = call.replace("'<Verification command>'", shlex.quote(test_command))
    write_dated_file(ASSERTION_FAILURE_FILE, ASSERTION_FAILURE_OUTPUT)
    result = subprocess.run([sys.executable, str(CAPTURE_SCRIPT), *shlex.split(call)[1:]], capture_output=True, text=True, check=False)
    output = result.stdout if result.returncode == 0 else f"Exit code {result.returncode}\n{result.stdout}"
    return bash_run_records(tool_use_id, call, output, is_error=result.returncode != 0)


CAPTURE_SCRIPT = HOOKS_DIR.parent / "scripts" / "capture-tdd-evidence.py"


ASSERTION_FAILURE_FILE = RAW_LOG_DIR / "assertion-failure-output.txt"
FAILING_TEST_COMMAND = f"cat {ASSERTION_FAILURE_FILE}; exit 1"


def capture_run_records(tool_use_id, kind, test_command):
    """Run the capture script for real, appending its entry to
    this run's evidence file, and return the records of the Bash
    call that ran it. A RED run saves its raw log."""
    write_dated_file(ASSERTION_FAILURE_FILE, ASSERTION_FAILURE_OUTPUT)
    log_arguments = ["--log", str(RAW_LOG_DIR / f"{tool_use_id}.txt")] if kind == "RED" else []
    arguments = ["--label", RUN_LABEL, "--kind", kind, *log_arguments, "--", test_command]
    result = subprocess.run([sys.executable, str(CAPTURE_SCRIPT), *arguments], capture_output=True, text=True, check=False)
    command = " ".join([CAPTURE_SCRIPT_CALL, *arguments[:-1], f"'{test_command}'"])
    output = result.stdout if result.returncode == 0 else f"Exit code {result.returncode}\n{result.stdout}"
    return bash_run_records(tool_use_id, command, output, is_error=result.returncode != 0)


class TestEntryTheCaptureScriptWrote:
    def test_should_let_a_commit_through_when_the_capture_script_wrote_red_then_green_in_this_run(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_run = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")
        records = [prompt_record("Units: 1. block a commit"), checklist_write_record(), *red_run, *green_run]

        assert check_commit_as_written(tmp_path, records, agent_type=RED_VERIFIER) is None


RUN_RECORDS_START = default_run_records()


class TestEntryNoCaptureRunWrote:
    def test_should_deny_hand_typed_entries_and_name_the_capture_script_call_that_writes_them(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit_as_written(tmp_path)

        assert reason is not None
        assert "--kind RED" in reason and CAPTURE_SCRIPT_CALL in reason

    @pytest.mark.parametrize(
        "forging_call",
        [
            "echo '{stamps}'",
            f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'true'; echo '{{stamps}}'",
            f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'true' | sed 's/^/{{stamps}}/'",
        ],
        ids=["echo-alone", "echo-after-the-script", "pipe-after-the-script"],
    )
    def test_should_deny_stamp_lines_printed_by_anything_but_a_lone_capture_script_call(self, tmp_path, forging_call):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        stamps = "\n".join([get_stamp_line(RED_ENTRY), get_stamp_line(GREEN_ENTRY)])
        forged_run = bash_run_records("toolu_01Forged", forging_call.format(stamps=stamps), stamps + "\n")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_run])

        assert reason is not None and "matches no evidence-stamp line" in reason

    def test_should_deny_an_entry_edited_after_the_capture_script_wrote_it(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_run = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")
        EVIDENCE.write_text(EVIDENCE.read_text(encoding="utf-8").replace("9 passed", "11 passed"), encoding="utf-8")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *red_run, *green_run], agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_when_the_green_run_came_before_the_red_run_in_this_transcript(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_run = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *green_run, *red_run], agent_type=RED_VERIFIER)

        assert reason is not None and "finish before launching its GREEN capture" in reason

    # Claude Code answers a run_in_background call with a task
    # id at once, so the stamp line never reaches this
    # transcript.
    def test_should_tell_the_agent_to_rerun_a_backgrounded_capture_in_the_foreground(self, tmp_path):
        red_run = capture_run_records("toolu_01RedRun", "RED", FAILING_TEST_COMMAND)
        green_call, green_result = capture_run_records("toolu_01GreenRun", "GREEN", "echo '9 passed'")
        green_call["message"]["content"][0]["input"]["run_in_background"] = True
        green_result["message"]["content"][0]["content"] = "Command running in background with ID: bk3f9a2"

        records = [*RUN_RECORDS_START, *red_run, green_call, green_result]

        reason = check_commit_as_written(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason
        assert "run_in_background" in reason and "foreground" in reason

    @pytest.mark.parametrize(
        "shell_syntax",
        ["$'\\x27'", "${HOME}", "\\;"],
        ids=["ansi-c-quoted-string", "parameter-expansion", "escaped-character"],
    )
    def test_should_deny_stamps_from_a_capture_call_with_a_word_bash_reads_otherwise(self, tmp_path, shell_syntax):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        forged_calls = [
            forged_capture_records(f"toolu_01Syntax{kind}", f"--kind {kind} -- 'true' {shell_syntax}", entry)
            for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY))
        ]

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_calls[0], *forged_calls[1]])

        assert reason is not None and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize(
        "hidden_code",
        ["\"'\" $(echo forged) \"'\"", "\\' `echo forged` \\'", "\"'\"\necho forged\n\"'\""],
        ids=["substitution-after-a-double-quoted-quote", "backtick-after-an-escaped-quote", "newline-in-the-call"],
    )
    def test_should_deny_stamps_from_a_capture_call_that_hides_other_code_behind_a_quote(self, tmp_path, hidden_code):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        forged_calls = [
            forged_capture_records(f"toolu_01Forged{kind}", f"--kind {kind} -- 'true' {hidden_code}", entry)
            for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY))
        ]

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_calls[0], *forged_calls[1]])

        assert reason is not None and "matches no evidence-stamp line" in reason

    def test_should_deny_stamps_from_a_capture_script_named_by_a_relative_path(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        relative_script = os.path.relpath(CAPTURE_SCRIPT)
        forged_calls = [
            forged_capture_records(f"toolu_01Relative{kind}", f"--kind {kind} -- 'true'", entry, script=relative_script)
            for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY))
        ]

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *forged_calls[0], *forged_calls[1]])

        assert reason is not None and "matches no evidence-stamp line" in reason


def forged_capture_records(tool_use_id, arguments, entry, script=CAPTURE_SCRIPT_CALL):
    """A Bash call naming the capture script, whose output
    ends in the stamp of an entry that call never wrote."""
    command = f"cd /tmp && {script} --label {RUN_LABEL}{raw_log_option(entry)} {arguments}"
    return bash_run_records(tool_use_id, command, f"{entry}{get_stamp_line(entry)}\n")


def committed_capture_install(root):
    """A repo laid out like the install, with a committed
    capture script and the stamp lib the hook finds beside
    it, so only the branch a test targets can refuse its
    stamps."""
    script = root / "scripts" / "capture-tdd-evidence.py"
    stamp_source = root / "hooks" / "lib" / "tdd_evidence_stamp.py"
    script.parent.mkdir(parents=True)
    stamp_source.parent.mkdir(parents=True)
    script.write_text("print('appended the entry')\n", encoding="utf-8")
    stamp_source.write_text(STAMP_LIB_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    git(root, "init", "-q")
    git(root, "add", "scripts", "hooks")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t.t", "commit", "-qm", "add the capture install")
    return script, stamp_source


def home_capture_install(tmp_path, monkeypatch):
    """The committed install under a home dir the hook runs
    with, so the `~/.claude/...` capture call resolves into
    it."""
    home = tmp_path / "home"
    monkeypatch.setitem(GIT_ENV, "HOME", str(home))
    return committed_capture_install(home / ".claude")


def forged_red_and_green_calls(id_prefix, arguments, script=CAPTURE_SCRIPT_CALL):
    """One capture call per typed entry, each printing
    that entry's stamp, with the arguments after its
    --kind."""
    calls = []
    for kind, entry in (("RED", RED_ENTRY), ("GREEN", GREEN_ENTRY)):
        calls += forged_capture_records(f"{id_prefix}{kind}", f"--kind {kind} -- 'true'{arguments}", entry, script=script)
    return calls


class TestCaptureCallTheHookCannotTrust:
    def test_should_let_a_commit_through_on_stamps_from_a_lone_call_to_the_committed_home_install(
        self, tmp_path, monkeypatch
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        lone_calls = forged_red_and_green_calls("toolu_01Lone", "")

        assert check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *lone_calls], agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "chained_text",
        [" && echo done", " > /tmp/capture-output.txt", " > /tmp/capture-output.txt 2>&1"],
        ids=["and-chain-after-the-script", "redirect-after-the-script", "stderr-redirect-after-the-script"],
    )
    def test_should_deny_stamps_from_a_capture_call_chained_or_redirected_after_its_words(
        self, tmp_path, monkeypatch, chained_text
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        chained_calls = forged_red_and_green_calls("toolu_01Chained", chained_text)

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *chained_calls])

        assert reason is not None and "matches no evidence-stamp line" in reason

    def test_should_deny_stamps_from_a_committed_script_of_the_same_name_outside_the_trusted_installs(self, tmp_path):
        other_script, _ = committed_capture_install(tmp_path / "other-install")
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        other_calls = forged_red_and_green_calls("toolu_01Other", "", script=str(other_script))

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *other_calls])

        assert reason is not None and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize("edited_file", ["capture-script", "stamp-lib"])
    def test_should_deny_stamps_once_the_capture_script_or_its_stamp_lib_differs_from_its_committed_bytes(
        self, tmp_path, monkeypatch, edited_file
    ):
        script, stamp_source = home_capture_install(tmp_path, monkeypatch)
        edited = script if edited_file == "capture-script" else stamp_source
        edited.write_text(edited.read_text(encoding="utf-8") + "# edited after its commit\n", encoding="utf-8")
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        lone_calls = forged_red_and_green_calls("toolu_01Edited", "")

        reason = check_commit_as_written(tmp_path, [*RUN_RECORDS_START, *lone_calls])

        assert reason is not None and "matches no evidence-stamp line" in reason


# A unit whose assertions pass on their first run, because the
# behavior already exists, has no failing run to record.
NEVER_RED_ENTRY = (
    "=== NEVER-RED Mon Nov 16 11:19:40 -03 2026 the parser already skips a blank row ===\n"
    "pytest tests/test_parser.py\n"
    "exit: 0\n"
    "======================== 4 passed in 0.31s ========================\n"
)
TEST_COMMIT_MESSAGE = "-m 'test(parser): pin the blank-row skip' -m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'"


CAPTURE_RUN = (
    f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind RED --log /tmp/red-{RUN_LABEL}.txt "
    "-- 'pytest tests/test_parser.py'"
)
UNPIPED_CAPTURE_GUIDANCE = "run capture-tdd-evidence.py as a Bash call of its own"


class TestCaptureCallInsideAPipeOrChain:
    @pytest.mark.parametrize(
        ("command", "agent_type"),
        [
            (f"{CAPTURE_RUN} | tail -20", "tdd-green-coder"),
            (f"{CAPTURE_RUN} && echo done", "tdd-green-coder"),
            (f"{CAPTURE_RUN}; echo done", "tdd-green-coder"),
            (f"{CAPTURE_RUN} | tail -20", "tdd-red-verifier"),
        ],
        ids=["piped-into-tail", "and-chained", "semicolon-chained", "piped-by-the-red-verifier"],
    )
    def test_should_deny_a_capture_run_before_it_runs_when_a_pipe_or_chain_would_log_another_exit_code(
        self, tmp_path, command, agent_type
    ):
        reason = check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path)), agent_type=agent_type)

        assert reason is not None
        assert UNPIPED_CAPTURE_GUIDANCE in reason

    @pytest.mark.parametrize(
        "command",
        [
            CAPTURE_RUN,
            f"{CAPTURE_RUN} > /tmp/capture-{RUN_LABEL}.txt 2>&1",
            f"cd /Users/brunoagostini/unix-utils && {CAPTURE_RUN}",
        ],
        ids=["plain-call", "redirected-to-a-file", "after-one-leading-cd"],
    )
    def test_should_let_a_capture_run_through_when_nothing_is_piped_or_chained_after_it(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None


CAPTURE_CALL_START = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --log /tmp/red-{RUN_LABEL}.txt"
EXPORT_SCREEN = "which the export screen counts as a possible commit"


class TestCaptureCallFreeText:
    @pytest.mark.parametrize(
        "free_text",
        [
            "--kind NEVER-RED --reason 'the parser already reads the env var'",
            "--kind NEVER-RED --reason='the loader already skips export lines'",
            "--kind RED --note 'runner declared in pytest.ini, checked before the commit'",
            "--kind RED --note 'runner resolves its cache under HOME'",
        ],
        ids=["reason-naming-env", "attached-reason-naming-export", "note-naming-commit", "note-naming-an-exported-name"],
    )
    def test_should_let_a_capture_run_through_on_its_first_run_whatever_words_its_reason_or_note_text_holds(
        self, tmp_path, free_text
    ):
        command = f"{CAPTURE_CALL_START} {free_text} -- 'pytest tests/test_parser.py'"

        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "test_command",
        ["'env FOO=1 pytest tests/test_parser.py'", "'pytest --note x; git commit -m x'"],
        ids=["command-exporting-a-variable", "command-naming-note-before-a-commit"],
    )
    def test_should_still_screen_the_test_command_a_capture_run_executes(self, tmp_path, test_command):
        command = f"{CAPTURE_CALL_START} --kind RED --note 'runner declared in pytest.ini' -- {test_command}"

        possible_commit_reason(tmp_path, command)

    def test_should_name_the_export_screen_and_its_word_before_the_missing_evidence_file(self, tmp_path):
        reason = possible_commit_reason(tmp_path, "echo the parser reads the env var")

        assert "`env`" in reason
        assert 0 <= reason.find(EXPORT_SCREEN) < reason.find("does not exist")

    def test_should_leave_the_export_screen_out_of_a_deny_it_did_not_cause(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert EXPORT_SCREEN not in reason


def guard_chain_commit(paths):
    return f"git diff --cached --quiet && git add {paths} && git commit {TEST_COMMIT_MESSAGE}"


def never_red_repo(tmp_path):
    """A repo whose tests dir makes `tests` a dir pathspec."""
    repo = git_repo(tmp_path)
    (repo / "tests").mkdir()
    return repo


class TestNeverRedEntry:
    @pytest.mark.parametrize(
        "paths",
        [
            "tests/test_parser.py",
            "hooks/tests/check-parser.test.py",
            "src/sum.test.js",
            "src/sum.spec.ts",
            "pkg/parser_test.go",
            "test-parser.sh",
            "tests/test_parser.py src/sum.test.js",
        ],
        ids=["tests-dir", "dot-test-py", "dot-test-js", "dot-spec", "underscore-test", "hyphen-test-sh", "two-tests"],
    )
    def test_should_let_a_commit_through_when_it_stages_only_test_files(self, tmp_path, paths):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)

        assert check_commit(tmp_path, command=guard_chain_commit(paths), cwd=str(repo), agent_type=RED_VERIFIER) is None

    def test_should_let_a_guard_chain_through_when_each_of_its_git_add_steps_names_only_test_files(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = (
            "git diff --cached --quiet && git add tests/test_parser.py && git add src/sum.test.js "
            f"&& git commit {TEST_COMMIT_MESSAGE}"
        )

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        ("paths", "named_path"),
        [
            ("tests/test_parser.py parser.py", "parser.py"),
            ("tests/../parser.py", "tests/../parser.py"),
            ("tests", "tests"),
        ],
        ids=["production-file", "dot-dot-out-of-tests", "whole-tests-dir"],
    )
    def test_should_deny_naming_the_staged_path_that_is_no_test_file(self, tmp_path, paths, named_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=guard_chain_commit(paths), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "NEVER-RED" in reason
        assert f"stages {named_path}," in reason

    @pytest.mark.parametrize(
        "paths",
        ["tests/test_parser.py", "tests/test_parser.py src/sum.test.js"],
        ids=["one-test", "two-tests"],
    )
    def test_should_let_a_commit_through_when_it_names_only_test_files_after_its_double_dash(self, tmp_path, paths):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = f"git commit {TEST_COMMIT_MESSAGE} -- {paths}"

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    def test_should_deny_naming_the_path_after_its_double_dash_that_is_no_test_file(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = f"git commit {TEST_COMMIT_MESSAGE} -- tests/test_parser.py parser.py"

        reason = check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "NEVER-RED" in reason
        assert "stages parser.py," in reason

    @pytest.mark.parametrize(
        "command",
        [
            f"git add -A && git commit {TEST_COMMIT_MESSAGE}",
            f"git commit -a {TEST_COMMIT_MESSAGE}",
            f"git commit {TEST_COMMIT_MESSAGE}",
            f"git commit {TEST_COMMIT_MESSAGE} --",
            f"git commit -a {TEST_COMMIT_MESSAGE} -- tests/test_parser.py",
        ],
        ids=[
            "add-all-without-the-empty-index-check",
            "commit-all",
            "commit-whatever-the-index-holds",
            "double-dash-naming-no-path",
            "commit-all-beside-named-paths",
        ],
    )
    def test_should_deny_a_commit_whose_staged_paths_the_hook_cannot_read(self, tmp_path, command):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "NEVER-RED" in reason
        assert "git diff --cached --quiet && git add <test paths>" in reason

    def test_should_deny_a_never_red_entry_that_no_green_entry_follows(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY + NEVER_RED_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=guard_chain_commit("tests/test_parser.py"), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "GREEN entry after its latest RED or NEVER-RED entry" in reason

    def test_should_let_a_production_file_through_when_the_same_attempt_also_holds_a_red_entry(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)

        assert check_commit(tmp_path, command=guard_chain_commit("parser.py"), cwd=str(repo), agent_type=RED_VERIFIER) is None

    def test_should_deny_a_production_file_when_only_a_prior_attempt_holds_a_red_entry(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY + NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=guard_chain_commit("parser.py"), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "stages parser.py," in reason


def green_entry(exit_line):
    return (
        "=== GREEN Mon Nov 16 11:21:30 -03 2026 ===\n"
        "pytest configs/ai-docs/agents-cli/hooks/tests/check-tdd-green-coder-commit-evidence.test.py\n"
        f"{exit_line}"
        "=================== 1 failed, 14 passed in 0.90s ===================\n"
    )


class TestGreenEntryOfAFailingRun:
    @pytest.mark.parametrize(
        ("evidence_text", "command", "recorded"),
        [
            (RED_ENTRY + green_entry("exit: 1\n"), COMMIT, "exit 1"),
            (NEVER_RED_ENTRY + green_entry("exit: 137\n"), guard_chain_commit("tests/test_parser.py"), "exit 137"),
            (RED_ENTRY + green_entry(""), COMMIT, "no `exit:` line"),
        ],
        ids=["failing-run-after-red", "killed-run-after-never-red", "no-exit-line"],
    )
    def test_should_deny_a_commit_naming_the_exit_code_when_the_green_run_did_not_pass(
        self, tmp_path, evidence_text, command, recorded
    ):
        EVIDENCE.write_text(evidence_text, encoding="utf-8")

        reason = check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert f"GREEN entry `=== GREEN Mon Nov 16 11:21:30 -03 2026 ===` records {recorded}" in reason

    def test_should_let_a_commit_through_when_a_passing_green_run_follows_a_failing_one(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + green_entry("exit: 1\n") + GREEN_ENTRY, encoding="utf-8")

        assert check_commit(tmp_path, agent_type=RED_VERIFIER) is None


CO_AUTHOR = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


def body_message_commit(body_option):
    return guard_chain_commit("tests/test_parser.py").replace(
        TEST_COMMIT_MESSAGE, f"-m 'test(parser): pin the blank-row skip' {body_option} -m '{CO_AUTHOR}'"
    )


class TestCommitMessageTheShellReadsLiterally:
    # Inside single quotes the shell expands nothing, so a body
    # holding a code span, a ref or a glob character stages
    # nothing beyond the git add steps.
    @pytest.mark.parametrize(
        "body_option",
        [
            "-m 'Skip a blank row (the parser read it as zero).'",
            "-m 'Pin the `exit: <code>` line.'",
            "-m 'Fixes the blank-row skip (#103).'",
            "-m 'Covers tests/test_parser.py::test_skip[blank-row].'",
            "-m 'Reads $HOME and ~/notes, *.csv and {a,b} as text.'",
            "-m 'Runs only after git diff --cached --quiet && git add succeed.'",
            "--message 'Fixes the blank-row skip (#103).'",
            "--message='Fixes the blank-row skip (#103).'",
        ],
        ids=[
            "parentheses",
            "backtick",
            "hash",
            "brackets",
            "dollar-tilde-glob-brace",
            "double-ampersand",
            "long-message-option",
            "attached-message-option",
        ],
    )
    def test_should_read_the_staged_test_paths_when_a_single_quoted_message_holds_shell_characters(
        self, tmp_path, body_option
    ):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        command = body_message_commit(body_option)

        assert check_commit(tmp_path, command=command, cwd=str(never_red_repo(tmp_path)), agent_type=RED_VERIFIER) is None

    def test_should_let_a_red_commit_through_when_its_message_holds_a_code_span(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        messages = f"-m 'Pins the `exit: <code>` line (#103).' {VERIFIER_RED_MESSAGE}"
        command = red_commit("tests/test_parser.py parser.py", messages)

        assert check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "body_option",
        [
            '-m "Pins $(git add parser.py) too."',
            "-m 'Pins the skip.'$(git add parser.py)",
            "-m \\' -m 'Pins the skip.'",
            "-m \"$( \" -m '$(git add parser.py)' \" )\"",
            "-m tests*",
        ],
        ids=[
            "double-quoted-substitution",
            "substitution-glued-to-a-quoted-message",
            "escaped-quote-before-a-message",
            "nested-double-quote-inside-a-substitution",
            "unquoted-glob-message",
        ],
    )
    def test_should_still_deny_a_never_red_commit_whose_message_can_expand(self, tmp_path, body_option):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=body_message_commit(body_option), cwd=str(never_red_repo(tmp_path)))

        assert reason is not None
        assert "git diff --cached --quiet && git add <test paths>" in reason


def directory_chain_commit(directories, paths):
    """The git guard's chain with each git step run through its
    own -C dir, given as (check, add, commit) dirs."""
    check_dir, add_dir, commit_dir = directories
    return (
        f"git -C {check_dir} diff --cached --quiet && git -C {add_dir} add {paths} "
        f"&& git -C {commit_dir} commit {TEST_COMMIT_MESSAGE}"
    )


class TestNeverRedEntryForAChainRunInAnotherDir:
    """The payload cwd is the repo's parent, so only the -C dir
    can resolve the staged paths."""

    def test_should_let_a_commit_through_when_its_git_add_names_only_test_files_in_the_dash_c_repo(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        command = directory_chain_commit((repo, repo, repo), "tests/test_parser.py src/sum.test.js")

        assert check_commit(tmp_path, command=command, cwd=str(tmp_path), agent_type=RED_VERIFIER) is None

    def test_should_deny_naming_the_production_file_a_dash_c_chain_stages(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        command = directory_chain_commit((repo, repo, repo), "tests/test_parser.py parser.py")

        reason = check_commit(tmp_path, command=command, cwd=str(tmp_path))

        assert reason is not None
        assert "stages parser.py," in reason

    def test_should_deny_a_dir_pathspec_that_exists_only_in_the_dash_c_repo(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)
        (repo / "tests" / "fixtures").mkdir()
        command = directory_chain_commit((repo, repo, repo), "tests/fixtures")

        reason = check_commit(tmp_path, command=command, cwd=str(tmp_path))

        assert reason is not None
        assert "stages tests/fixtures," in reason

    @pytest.mark.parametrize(
        "directories",
        [("{repo}", "{other}", "{repo}"), ("{repo}", "{repo}", "{other}")],
        ids=["add-in-another-dir", "commit-in-another-dir"],
    )
    def test_should_deny_a_chain_whose_git_steps_run_in_different_dirs(self, tmp_path, directories):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        other = str(tmp_path)
        filled = tuple(directory.format(repo=repo, other=other) for directory in directories)

        reason = check_commit(tmp_path, command=directory_chain_commit(filled, "tests/test_parser.py"), cwd=str(tmp_path))

        assert reason is not None
        assert "staged paths cannot be read" in reason

    def test_should_deny_a_chain_where_only_some_git_steps_name_a_dash_c_dir(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = str(never_red_repo(tmp_path))
        command = (
            f"git -C {repo} diff --cached --quiet && git add tests/test_parser.py "
            f"&& git -C {repo} commit {TEST_COMMIT_MESSAGE}"
        )

        reason = check_commit(tmp_path, command=command, cwd=repo)

        assert reason is not None
        assert "staged paths cannot be read" in reason


class TestUnstageUnderNeverRedEntry:
    """Unstaging commits nothing, so a NEVER-RED attempt may
    undo a git add that a rejected commit left behind."""

    @pytest.mark.parametrize("option", ["--staged", "-S"])
    def test_should_let_a_dash_c_unstage_of_named_files_through(self, tmp_path, option):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)
        command = f"git -C {repo} restore {option} tests/test_parser.py src/sum.test.js"

        assert check_commit(tmp_path, command=command, cwd=str(tmp_path), agent_type=RED_VERIFIER) is None

    def test_should_let_an_unstage_through_in_a_husky_repo(self, tmp_path):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = husky_repo(tmp_path)
        command = "git restore --staged tests/x.test.py"

        assert check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize(
        "arguments",
        [
            "--staged .",
            "--staged tests",
            "--staged *.py",
            "--staged ':(glob)tests/*.py'",
            "--staged ../outside.test.py",
            "--staged -W tests/test_parser.py",
            "--staged",
            "tests/test_parser.py",
            "--staged tests/test_parser.py && git -C {repo} checkout -- parser.py",
        ],
        ids=[
            "whole-tree", "directory", "glob", "pathspec-magic", "parent-dir", "worktree-option", "no-path",
            "no-staged-option", "chained-command",
        ],
    )
    def test_should_deny_an_unstage_unless_it_names_only_literal_files(self, tmp_path, arguments):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)
        command = f"git -C {repo} restore {arguments.format(repo=repo)}"

        reason = check_commit(tmp_path, command=command, cwd=str(tmp_path))

        assert reason is not None
        assert "NEVER-RED" in reason

    def test_should_deny_an_unstage_when_the_evidence_file_holds_no_entry(self, tmp_path):
        repo = never_red_repo(tmp_path)

        possible_commit_reason(tmp_path, f"git -C {repo} restore --staged tests/test_parser.py", cwd=str(tmp_path))


PROSE_MESSAGE ="-m 'docs(skills): reword the RED step' -m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'"


def prose_chain(paths, commit_options=PROSE_MESSAGE):
    """The one commit chain the git guard allows: an empty index
    check, a git add of paths, then git commit."""
    return f"git diff --cached --quiet && git add {paths} && git commit {commit_options}"


def prose_repo(tmp_path):
    """A repo of committed prose and code files, each edited
    since, plus a new .md file and a dir whose name ends in
    .md but holds code."""
    repo = git_repo(tmp_path)
    for name in ("SKILL.md", "notes.txt", "lib.py"):
        (repo / name).write_text("first\n", encoding="utf-8")
    commit_all(repo, "seed")
    for name in ("SKILL.md", "notes.txt", "lib.py"):
        (repo / name).write_text("second\n", encoding="utf-8")
    (repo / "NEW.md").write_text("# New\n", encoding="utf-8")
    (repo / "guide.md").mkdir()
    (repo / "guide.md" / "run.py").write_text("print(1)\n", encoding="utf-8")
    return repo


# A tdd-green-coder run that edits only prose has no behavior to
# test, so its commit must not demand a RED and a GREEN.
class TestProseOnlyCommitWithNoEvidence:
    @pytest.mark.parametrize(
        "command",
        [
            prose_chain("SKILL.md"),
            prose_chain("NEW.md notes.txt"),
            prose_chain("SKILL.md", "-q --message 'docs: x' --message='Co-Authored-By: Claude'"),
            "git add -- NEW.md",
            "git add NEW.md SKILL.md",
        ],
        ids=["chain-one-prose", "chain-new-and-edited-prose", "chain-long-options", "add-new-prose", "add-two-prose"],
    )
    def test_should_let_the_guard_chain_or_an_add_through_without_evidence_when_every_staged_path_is_prose(
        self, tmp_path, command
    ):
        assert check_commit(tmp_path, command=command, cwd=str(prose_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        [
            prose_chain("SKILL.md lib.py"),
            prose_chain("lib.py"),
            prose_chain("'*.md'"),
            prose_chain("guide.md"),
            prose_chain("':(glob)**/*.md'"),
            prose_chain("$F"),
            prose_chain("-- SKILL.md"),
            f"git diff --cached --quiet -- SKILL.md && git add NEW.md && git commit {PROSE_MESSAGE}",
            f"git diff --quiet && git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet || git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet '&&' git add SKILL.md && git commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet \\&\\& git add SKILL.md && git commit {PROSE_MESSAGE}",
            prose_chain("SKILL.md") + " && ./release.sh",
            prose_chain("SKILL.md") + "; git commit -am x",
            f"git diff --cached --quiet && git add SKILL.md && git -c core.hooksPath=/tmp/hooks commit {PROSE_MESSAGE}",
            f"git diff --cached --quiet && git add SKILL.md && GIT_INDEX_FILE=/tmp/index git commit {PROSE_MESSAGE}",
            prose_chain("SKILL.md", "-m \"$(./release.sh)\""),
            prose_chain("SKILL.md", f"-a {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", f"--amend {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", f"-i {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", "-F notes.txt"),
            prose_chain("SKILL.md", "-q"),
            f"git commit {PROSE_MESSAGE}",
            "git add -A",
            "git add -- lib.py NEW.md",
        ],
        ids=[
            "prose-and-code",
            "code-only",
            "glob-pathspec",
            "dir-named-like-prose",
            "pathspec-magic",
            "variable-path",
            "add-option-in-chain",
            "diff-of-one-path-misses-other-staged-files",
            "diff-of-the-worktree-misses-the-index",
            "no-diff-check-first",
            "or-chain",
            "quoted-and-makes-the-index-check-a-path-diff",
            "escaped-and-makes-the-index-check-a-path-diff",
            "fourth-step",
            "second-command",
            "dash-c-before-commit",
            "prefix-assignment",
            "substitution-in-message",
            "all-tracked",
            "amend",
            "include-the-index",
            "message-file",
            "no-message-opens-the-editor",
            "lone-commit-commits-the-whole-index",
            "add-all",
            "add-code",
        ],
    )
    def test_should_still_deny_a_commit_or_add_that_can_reach_a_non_prose_file(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(prose_repo(tmp_path)))

    @pytest.mark.parametrize(
        "key",
        ["core.fsmonitor", "trailer.x.cmd", "trailer.x.command"],
        ids=["fsmonitor", "trailer-cmd", "trailer-command"],
    )
    def test_should_still_deny_a_prose_only_commit_in_a_repo_whose_config_runs_a_program(self, tmp_path, key):
        repo = prose_repo(tmp_path)
        git(repo, "config", key, "./release.sh")

        possible_commit_reason(tmp_path, prose_chain("SKILL.md"), cwd=str(repo))

    def test_should_still_deny_a_prose_only_commit_in_a_repo_with_an_active_hook(self, tmp_path):
        repo = prose_repo(tmp_path)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)

        possible_commit_reason(tmp_path, prose_chain("SKILL.md"), cwd=str(repo))

    def test_should_tell_a_denied_commit_that_the_guard_chain_staging_only_prose_needs_no_evidence(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert "`git diff --cached --quiet && git add <paths> && git commit -m <message>`" in reason

    @pytest.mark.parametrize(
        "command",
        [
            f"git commit SKILL.md notes.txt {PROSE_MESSAGE}",
            f"git commit {PROSE_MESSAGE} -- SKILL.md",
            prose_chain("SKILL.md", f"{PROSE_MESSAGE} --"),
            prose_chain("SKILL.md", f"{PROSE_MESSAGE} --trailer 'Reviewed-by: Ana Souza'"),
            prose_chain("SKILL.md", f"{PROSE_MESSAGE} --trailer='Reviewed-by: Ana Souza'"),
            prose_chain("SKILL.md", f"--quiet {PROSE_MESSAGE}"),
            prose_chain("SKILL.md", "-m'docs: x' -m'Co-Authored-By: Claude'"),
        ],
        ids=[
            "paths-before-messages",
            "paths-after-double-dash",
            "trailing-double-dash",
            "trailer",
            "attached-trailer",
            "long-quiet",
            "attached-short-message",
        ],
    )
    def test_should_deny_a_prose_only_commit_in_a_form_the_git_guard_blocks(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(prose_repo(tmp_path)))


def prose_directory_chain(directories, paths):
    """The git guard's chain with each git step run through its
    own -C dir, given as (check, add, commit) dirs."""
    check_dir, add_dir, commit_dir = directories
    return (
        f"git -C {check_dir} diff --cached --quiet && git -C {add_dir} add {paths} "
        f"&& git -C {commit_dir} commit {PROSE_MESSAGE}"
    )


def clean_repo(tmp_path):
    """A second repo, with no program in its config, to serve as
    the payload cwd of a call that commits elsewhere."""
    repo = tmp_path / "clean"
    repo.mkdir()
    git(repo, "init", "-q")
    return repo


class TestProseOnlyCommitRunInAnotherDir:
    """The payload cwd is the repo's parent, no repo at all, so
    only the -C dir can resolve the staged paths."""

    @pytest.mark.parametrize(
        "command_form",
        [
            lambda repo: prose_directory_chain((repo, repo, repo), "SKILL.md NEW.md"),
            lambda repo: f"git -C {repo} add NEW.md",
        ],
        ids=["guard-chain", "lone-add"],
    )
    def test_should_let_a_call_through_without_evidence_when_it_stages_only_prose_in_the_dash_c_repo(
        self, tmp_path, command_form
    ):
        repo = prose_repo(tmp_path)

        assert check_commit(tmp_path, command=command_form(repo), cwd=str(tmp_path)) is None

    def test_should_deny_a_dir_named_like_prose_that_exists_only_in_the_dash_c_repo(self, tmp_path):
        repo = prose_repo(tmp_path)

        possible_commit_reason(tmp_path, prose_directory_chain((repo, repo, repo), "guide.md"), cwd=str(tmp_path))

    def test_should_deny_a_prose_only_commit_when_the_dash_c_repo_config_runs_a_program(self, tmp_path):
        repo = prose_repo(tmp_path)
        git(repo, "config", "core.fsmonitor", "./release.sh")

        command = prose_directory_chain((repo, repo, repo), "SKILL.md")

        possible_commit_reason(tmp_path, command, cwd=str(clean_repo(tmp_path)))

    def test_should_deny_a_prose_only_commit_when_the_dash_c_repo_has_an_active_hook(self, tmp_path):
        repo = prose_repo(tmp_path)
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        hook.chmod(0o755)

        command = prose_directory_chain((repo, repo, repo), "SKILL.md")

        possible_commit_reason(tmp_path, command, cwd=str(clean_repo(tmp_path)))

    @pytest.mark.parametrize(
        "directories",
        [("{repo}", "{other}", "{repo}"), ("{repo}", "{repo}", "{other}")],
        ids=["add-in-another-dir", "commit-in-another-dir"],
    )
    def test_should_deny_a_prose_only_chain_whose_git_steps_run_in_different_dirs(self, tmp_path, directories):
        repo = str(prose_repo(tmp_path))
        other = str(clean_repo(tmp_path))
        filled = tuple(directory.format(repo=repo, other=other) for directory in directories)

        possible_commit_reason(tmp_path, prose_directory_chain(filled, "SKILL.md"), cwd=repo)


AWK_FENCE_COUNT = "awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\\. /' file.md | wc -l"


def release_script_dir(tmp_path):
    """A dir whose untracked x.sh runs a git commit."""
    script = tmp_path / "x.sh"
    script.write_text("#!/bin/sh\ngit commit -am x\n", encoding="utf-8")
    script.chmod(0o755)
    return tmp_path


class TestReadOnlyCallsBeforeGreen:
    @pytest.mark.parametrize(
        "command",
        [AWK_FENCE_COUNT, "echo '$(./x.sh)' '`./x.sh`'"],
        ids=["awk-pattern-with-backticks", "substitutions-inside-single-quotes"],
    )
    def test_should_let_a_call_through_whose_backticks_or_substitutions_sit_inside_single_quotes(
        self, tmp_path, command
    ):
        assert check_commit(tmp_path, command=command, cwd=str(release_script_dir(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        [
            "echo \"'\"`./x.sh`\"'\"",
            "echo 'a'`./x.sh`'b'",
            "echo \\'`./x.sh`\\'",
            "echo $'\\''`./x.sh`",
            "echo \"$(./x.sh)\"",
            "echo `./x.sh`",
            "echo $$'\\' `./x.sh` #'",
            "echo \"$(echo ${x:-)} ; ./x.sh)\"",
            "echo \"$(case a in a) ./x.sh ;; esac)\"",
            "echo \"$(cat <<E\n)\nE\n./x.sh)\"",
            "echo \\ # `./x.sh`",
            "echo $$'\\' ' `./x.sh` ' #'",
            "echo $(true)# `./x.sh`",
            "echo ${x:- # `./x.sh`}",
            "echo ${x:-{a} # `./x.sh`}",
        ],
        ids=[
            "single-quote-inside-double-quotes",
            "between-two-single-quoted-strings",
            "after-an-escaped-single-quote",
            "after-an-ansi-c-string-ending-in-an-escaped-quote",
            "inside-double-quotes",
            "unquoted",
            "after-a-process-id-expansion-before-a-plain-single-quote",
            "after-a-parameter-default-holding-a-closing-paren",
            "after-a-case-pattern-closing-paren",
            "after-a-here-document-line-holding-a-closing-paren",
            "after-an-escaped-space-before-a-hash",
            "after-a-process-id-expansion-zsh-reads-as-an-ansi-c-string",
            "after-a-hash-right-after-a-substitution-closing-paren",
            "after-a-hash-inside-a-parameter-expansion",
            "after-a-hash-inside-a-parameter-expansion-holding-a-brace-pair",
        ],
    )
    def test_should_deny_a_substitution_that_runs_outside_single_quotes(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(release_script_dir(tmp_path)))

    @pytest.mark.parametrize(
        "command",
        ["LC_ALL=C sort file.md | wc -l", "TZ=America/Sao_Paulo date", "LANG=C.UTF-8 NO_COLOR=1 ls -la"],
        ids=["locale", "time-zone", "two-names"],
    )
    def test_should_let_a_call_through_whose_prefix_assignment_only_sets_locale_time_zone_or_color(
        self, tmp_path, command
    ):
        assert check_commit(tmp_path, command=command, cwd=str(release_script_dir(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        [
            "NAME=value wc -l file.md",
            "PERL5OPT=-Mplanted shasum file.md",
            "LC_ALL=C PYTHONPATH=/tmp/planted sort file.md",
            "LC_ALL=\"$(./x.sh)\" sort file.md",
            "LC_ALL=C ./x.sh",
        ],
        ids=[
            "unlisted-name",
            "interpreter-option-name",
            "listed-name-beside-an-unlisted-one",
            "listed-name-with-a-substitution",
            "listed-name-before-a-committing-script",
        ],
    )
    def test_should_still_deny_a_prefix_assignment_that_can_reach_a_program(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(release_script_dir(tmp_path)))


# A Codex subagent's own rollout is the file its PreToolUse
# payload names as transcript_path.
#
# Codex records each shell call as a custom_tool_call named
# exec, whose input is the JavaScript the model wrote, and its
# output as the exec JSON chunk, as codex-cli 0.172.0 shows.
CODEX_THREAD_ID = "01a21823-3890-7671-8d28-0a894db6bab6"
CODEX_TURN_ID = "01a21823-3906-77c2-af99-09c04fcac91e"
CODEX_SCRIPT_PREAMBLE = "Script completed\nWall time 0.4 seconds\nOutput:\n"


def codex_record(record_type, record_payload):
    return {"timestamp": RUN_START.isoformat().replace("+00:00", "Z"), "type": record_type, "payload": record_payload}


def codex_session_meta_record():
    spawn = {"parent_thread_id": "01a21823-0491-7022-8dce-8fe7abbfc159", "depth": 1, "agent_role": "tdd-green-coder"}
    return codex_record("session_meta", {"id": CODEX_THREAD_ID, "source": {"subagent": {"thread_spawn": spawn}}})


def codex_exec_records(call_id, script, chunk_output, *, session_id=None, extra_text=None):
    """The exec call running `script`, and its output record
    carrying chunk_output as the shell's printed text."""
    chunk = {"chunk_id": "a7e0d6", "wall_time_seconds": 0.31, "exit_code": 0, "original_token_count": 40}
    if session_id is not None:
        del chunk["exit_code"]
        chunk["session_id"] = session_id
    texts = [CODEX_SCRIPT_PREAMBLE, json.dumps({**chunk, "output": chunk_output})]
    if extra_text is not None:
        texts.append(extra_text)
    return [
        codex_record("response_item", {"type": "custom_tool_call", "call_id": call_id, "name": "exec", "input": script}),
        codex_record(
            "response_item",
            {
                "type": "custom_tool_call_output",
                "call_id": call_id,
                "output": [{"type": "input_text", "text": text} for text in texts],
            },
        ),
    ]


def codex_shell_script(command):
    return f"text(await tools.exec_command({{cmd:{json.dumps(command)}}}));\n"


def codex_checklist_patch_records():
    patch = f"*** Begin Patch\n*** Add File: {CHECKLIST}\n+- [ ] Unit 1\n*** End Patch"
    return codex_exec_records("call_checklist", f"text(await tools.apply_patch({json.dumps(patch)}))\n", "Success.")


def codex_capture_script(kind):
    log_option = raw_log_option(RED_ENTRY) if kind == "RED" else ""
    return codex_shell_script(f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL}{log_option} --kind {kind} -- 'true'")


def check_codex_commit(tmp_path, records, command=COMMIT, **payload_fields):
    """The deny reason for a Codex tdd-green-coder `command` whose
    own rollout holds `records`."""
    rollout = tmp_path / f"rollout-2026-11-29T10-00-00-{CODEX_THREAD_ID}.jsonl"
    rollout.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
    fields = {"cwd": str(tmp_path), "agent_id": CODEX_THREAD_ID, "turn_id": CODEX_TURN_ID, **payload_fields}
    return deny_reason(run_hook(json.dumps(payload(command, rollout, **fields))))


def codex_stamp_output(entry):
    return f"{entry}{get_stamp_line(entry)}\n"


def codex_lone_capture_records(kind, entry, call_id=None):
    return codex_exec_records(call_id or f"call_{kind}", codex_capture_script(kind), codex_stamp_output(entry))


def codex_process_poll(session_id, *, chars="", wait_ms=1000):
    return (
        f"text(await tools.write_stdin({{session_id:{session_id},chars:{json.dumps(chars)},"
        f"yield_time_ms:{wait_ms}}}));\n"
    )


def codex_yielded_capture(kind, session_id, *, output="", script=None):
    return codex_exec_records(f"call_{kind}", script or codex_capture_script(kind), output, session_id=session_id)


def codex_completed_poll(kind, entry, session_id, *, script=None):
    return codex_exec_records(f"call_poll_{kind}", script or codex_process_poll(session_id), codex_stamp_output(entry))


class TestCodexRollout:
    # Each rollout holds a RED capture, which only
    # tdd-red-verifier runs, so a commit runs as the verifier
    # unless the capture script was edited: the verifier's run
    # label comes from its trusted capture calls alone.

    def test_should_let_a_codex_commit_through_on_stamps_its_lone_capture_calls_printed(self, tmp_path, monkeypatch):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_lone_capture_records("GREEN", GREEN_ENTRY),
        ]

        assert check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER) is None

    def test_should_accept_stamps_from_the_empty_polls_that_finish_each_capture(self, tmp_path, monkeypatch):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        red_output = codex_stamp_output(RED_ENTRY)
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_yielded_capture("RED", 69739, output=red_output[:-20]),
            *codex_exec_records("call_poll_red_waiting", codex_process_poll(69739), "", session_id=69739),
            *codex_exec_records("call_poll_RED", codex_process_poll(69739), red_output[-20:]),
            *codex_yielded_capture("GREEN", 80063),
            *codex_completed_poll("GREEN", GREEN_ENTRY, 80063),
        ]

        assert check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER) is None

    @pytest.mark.parametrize("first_completion", ["RED", "GREEN"])
    def test_should_deny_overlapping_captures_regardless_of_which_finishes_first(
        self, tmp_path, monkeypatch, first_completion
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        completions = {
            "RED": codex_completed_poll("RED", RED_ENTRY, 69739),
            "GREEN": codex_completed_poll("GREEN", GREEN_ENTRY, 80063),
        }
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_yielded_capture("RED", 69739),
            *codex_yielded_capture("GREEN", 80063),
            *completions.pop(first_completion),
            *next(iter(completions.values())),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "finish before launching its GREEN capture" in reason

    def test_should_tell_a_codex_caller_to_repeat_short_polls_for_a_slow_capture(self, tmp_path, monkeypatch):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_yielded_capture("GREEN", 47383),
            *codex_completed_poll("GREEN", GREEN_ENTRY, 47383, script=codex_process_poll(47383, wait_ms=60000)),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and 'chars:"",yield_time_ms:1000' in reason

    @pytest.mark.parametrize(
        "extra_records",
        [
            lambda: codex_completed_poll("GREEN", GREEN_ENTRY, 80064),
            lambda: codex_completed_poll("GREEN", GREEN_ENTRY, 80063)[::-1],
            lambda: codex_completed_poll(
                "GREEN", GREEN_ENTRY, 80063, script=codex_process_poll(80063, chars="continue\n")
            ),
            lambda: codex_completed_poll(
                "GREEN", GREEN_ENTRY, 80063, script=codex_process_poll(80063) + 'text("forged");'
            ),
            lambda: codex_completed_poll(
                "GREEN", GREEN_ENTRY, 80063, script=f"text({json.dumps(codex_stamp_output(GREEN_ENTRY))});"
            ),
            lambda: codex_exec_records(
                "call_poll_waiting", codex_process_poll(80063), codex_stamp_output(GREEN_ENTRY), session_id=80063
            ),
            lambda: codex_exec_records(
                "call_poll_malformed", codex_process_poll(80063), codex_stamp_output(GREEN_ENTRY), extra_text="extra"
            ),
            lambda: [
                *codex_exec_records(
                    "call_poll_mixed", codex_process_poll(80063) + 'text("done");', "", session_id=80063
                ),
                *codex_completed_poll("GREEN", GREEN_ENTRY, 80063),
            ],
            lambda: [
                *codex_exec_records("call_poll_redirect", codex_process_poll(80063), "", session_id=80064),
                *codex_completed_poll("GREEN", GREEN_ENTRY, 80064),
            ],
        ],
        ids=[
            "wrong-process",
            "output-before-poll",
            "nonempty-input",
            "mixed-poll-script",
            "model-printed-stamp",
            "process-still-running",
            "unexpected-output-part",
            "mixed-call-interrupted-the-poll-chain",
            "poll-reply-switches-process",
        ],
    )
    def test_should_deny_a_green_stamp_without_a_matching_empty_poll_that_finished_the_capture(
        self, tmp_path, monkeypatch, extra_records
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_yielded_capture("GREEN", 80063),
            *extra_records(),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize(
        "green_records",
        [
            lambda: codex_exec_records("call_GREEN", f"text({json.dumps(codex_stamp_output(GREEN_ENTRY))})\n", ""),
            lambda: codex_exec_records(
                "call_GREEN",
                "text(await Promise.allSettled([tools.exec_command({cmd:\"echo done\"}),"
                + codex_capture_script("GREEN").removeprefix("text(await ").removesuffix(");\n")
                + "]))\n",
                codex_stamp_output(GREEN_ENTRY),
            ),
            lambda: codex_exec_records(
                "call_GREEN", codex_capture_script("GREEN"), codex_stamp_output(GREEN_ENTRY) + "done\n"
            ),
            lambda: codex_exec_records(
                "call_GREEN",
                codex_shell_script(f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'true' && echo done"),
                codex_stamp_output(GREEN_ENTRY),
            ),
        ],
        ids=[
            "stamp-returned-by-model-written-code-with-no-shell-call",
            "capture-call-sharing-its-exec-with-another-command",
            "stamp-line-followed-by-more-output",
            "capture-call-chained-to-another-command",
        ],
    )
    def test_should_deny_a_codex_commit_whose_green_stamp_no_lone_capture_call_printed_last(
        self, tmp_path, monkeypatch, green_records
    ):
        home_capture_install(tmp_path, monkeypatch)
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *green_records(),
        ]

        reason = check_codex_commit(tmp_path, records, agent_type=RED_VERIFIER)

        assert reason is not None and "GREEN entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_a_codex_commit_once_the_capture_script_differs_from_its_committed_bytes(
        self, tmp_path, monkeypatch
    ):
        script, _ = home_capture_install(tmp_path, monkeypatch)
        script.write_text(script.read_text(encoding="utf-8") + "# edited after its commit\n", encoding="utf-8")
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        records = [
            codex_session_meta_record(),
            *codex_checklist_patch_records(),
            *codex_lone_capture_records("RED", RED_ENTRY),
            *codex_lone_capture_records("GREEN", GREEN_ENTRY),
        ]

        reason = check_codex_commit(tmp_path, records)

        assert reason is not None and "matches no evidence-stamp line" in reason


class TestCodexCallerOtherThanTddCoder:
    # Codex runs this gate on every shell call, since it has
    # no per-agent hooks, so every other caller must pass.

    def test_should_let_a_commit_by_another_codex_subagent_through_with_no_evidence(self, tmp_path):
        assert check_codex_commit(tmp_path, [codex_session_meta_record()], agent_type="direct-coder") is None

    def test_should_let_a_commit_by_the_codex_main_session_through_with_no_evidence(self, tmp_path):
        records = [codex_session_meta_record()]

        assert check_codex_commit(tmp_path, records, agent_type=OMITTED, agent_id=OMITTED) is None


PYTEST_ERROR_SUMMARY = "=========================== 1 error in 0.12s ===========================\n"
PYTEST_COLLECTION_ERROR = "_____________________ ERROR collecting tests/test_parser.py _____________________\n"
JEST_SUMMARY = "Tests:       1 failed, 1 total\n"
JEST_SUITE_FAILURE = " FAIL  src/parser.test.ts\n  ● Test suite failed to run\n\n"
VITEST_SUMMARY = " Test Files  1 failed (1)\n      Tests  1 failed (1)\n"
GO_SUMMARY = "FAIL\nFAIL\texample.com/parser\t0.003s\n"
NODE_SUMMARY = "ℹ tests 1\nℹ pass 0\nℹ fail 1\n"
BATS_SUMMARY = "1 test, 1 failure\n"
SHELL_SUMMARY = "0 passed, 1 failed\n"

# One assertion failure per runner, as each prints it.
ASSERTION_FAILURES = {
    "pytest": ASSERTION_FAILURE_OUTPUT,
    "jest": (
        " FAIL  src/parser.test.ts\n  ● parseAmount › parses a negative amount\n\n"
        "    expect(received).toBe(expected) // Object.is equality\n\n"
        "    Expected: -12.5\n    Received: undefined\n\n" + JEST_SUMMARY
    ),
    "vitest": (
        " FAIL  src/parser.test.ts > parseAmount > parses a negative amount\n"
        "AssertionError: expected undefined to be -12.5 // Object.is equality\n\n"
        "- Expected\n+ Received\n\n- -12.5\n+ undefined\n\n" + VITEST_SUMMARY
    ),
    "go test": (
        "--- FAIL: TestParseAmount (0.00s)\n"
        '    parser_test.go:12: ParseAmount("-12.50") = 0, want -12.5\n' + GO_SUMMARY
    ),
    "node:test": (
        "✖ parses a negative amount (0.8ms)\n"
        "  AssertionError [ERR_ASSERTION]: Expected values to be strictly equal:\n\n"
        "  undefined !== -12.5\n\n" + NODE_SUMMARY
    ),
    "bats": (
        " ✗ parses a negative amount\n   (in test file test/parser.bats, line 7)\n"
        "     `[ \"$output\" = \"-12.50\" ]' failed\n\n" + BATS_SUMMARY
    ),
    "bash suite": (
        "ok - parses a positive amount\nnot ok - parses a negative amount\n"
        "  expected: -12.50\n  actual:   \n" + SHELL_SUMMARY
    ),
}

# Runs that fail before any assertion runs, by runner and by
# the kind of failure the deny names.
EARLY_FAILURES = {
    ("pytest", "import"): (
        PYTEST_COLLECTION_ERROR + "ImportError while importing test module '/repo/tests/test_parser.py'.\n"
        "E   ModuleNotFoundError: No module named 'parser'\n" + PYTEST_ERROR_SUMMARY
    ),
    ("pytest", "syntax"): (
        PYTEST_COLLECTION_ERROR + 'E     File "/repo/parser.py", line 3\n'
        "E       def parse_amount(text)\nE   SyntaxError: expected ':'\n" + PYTEST_ERROR_SUMMARY
    ),
    ("pytest", "not-implemented"): (
        ">       raise NotImplementedError\nE       NotImplementedError\n\nparser.py:2: NotImplementedError\n"
        "FAILED tests/test_parser.py::test_should_parse_a_negative_amount - NotImplementedError\n"
        "============================== 1 failed in 0.05s ===============================\n"
    ),
    ("jest", "typecheck"): (
        JEST_SUITE_FAILURE + "    src/parser.test.ts:3:10 - error TS2305: Module '\"./parser\"' has no "
        "exported member 'parseAmount'.\n\n" + JEST_SUMMARY
    ),
    ("jest", "import"): (
        JEST_SUITE_FAILURE + "    Cannot find module './parser' from 'src/parser.test.ts'\n\n" + JEST_SUMMARY
    ),
    ("jest", "syntax"): (
        JEST_SUITE_FAILURE + "    SyntaxError: /repo/src/parser.ts: Unexpected token (3:12)\n\n" + JEST_SUMMARY
    ),
    ("jest", "not-implemented"): (
        " FAIL  src/parser.test.ts\n  ● parseAmount › parses a negative amount\n\n"
        "    Error: not implemented\n\n      at parseAmount (src/parser.ts:2:9)\n\n" + JEST_SUMMARY
    ),
    ("vitest", "typecheck"): (
        "TypeCheckError: Argument of type 'string' is not assignable to parameter of type 'number'.\n"
        + VITEST_SUMMARY
    ),
    ("vitest", "import"): (
        'Error: Failed to resolve import "./parser" from "src/parser.test.ts". Does the file exist?\n'
        + VITEST_SUMMARY
    ),
    ("vitest", "syntax"): "SyntaxError: Unexpected token '}'\n" + VITEST_SUMMARY,
    ("vitest", "not-implemented"): "Error: not implemented\n ❯ src/parser.ts:2:9\n" + VITEST_SUMMARY,
    ("go test", "compile"): (
        "# example.com/parser [example.com/parser.test]\n./parser_test.go:8:9: undefined: ParseAmount\n"
        "FAIL\texample.com/parser [build failed]\nFAIL\n"
    ),
    ("go test", "import"): (
        "parser_test.go:4:2: no required module provides package example.com/money; to add it:\n"
        "FAIL\texample.com/parser [setup failed]\nFAIL\n"
    ),
    ("go test", "syntax"): (
        "# example.com/parser\n./parser.go:5:1: syntax error: unexpected }\n"
        "FAIL\texample.com/parser [build failed]\nFAIL\n"
    ),
    ("go test", "not-implemented"): (
        "--- FAIL: TestParseAmount (0.00s)\npanic: not implemented [recovered]\n" + GO_SUMMARY
    ),
    ("node:test", "import"): (
        "Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/repo/parser.js' imported from /repo/parser.test.js\n"
        + NODE_SUMMARY
    ),
    ("node:test", "syntax"): "SyntaxError: Unexpected token '}'\n" + NODE_SUMMARY,
    ("node:test", "not-implemented"): "✖ parses a negative amount (0.8ms)\n  Error: not implemented\n" + NODE_SUMMARY,
    ("bats", "import"): (
        " ✗ parses a negative amount\n   (in test file test/parser.bats, line 7)\n"
        "     `parse_amount -12.50' failed with status 127\n"
        "   /repo/test/parser.bats: line 7: parse_amount: command not found\n\n" + BATS_SUMMARY
    ),
    ("bats", "syntax"): (
        " ✗ parses a negative amount\n   (in test file test/parser.bats, line 7)\n"
        "   /repo/parser.sh: line 4: syntax error near unexpected token `}'\n\n" + BATS_SUMMARY
    ),
    ("bash suite", "import"): (
        "./parser.test.sh: line 12: parse_amount: command not found\nnot ok - parses a negative amount\n"
        "  expected: -12.50\n  actual:   \n" + SHELL_SUMMARY
    ),
    ("bash suite", "syntax"): (
        "./parser.sh: line 4: syntax error near unexpected token `}'\nnot ok - parses a negative amount\n"
        "  expected: -12.50\n  actual:   \n" + SHELL_SUMMARY
    ),
}

# The words each kind of early failure's deny names.
EARLY_FAILURE_WORDS = {
    "import": "import or module-not-found error",
    "syntax": "syntax error",
    "typecheck": "compile or typecheck error",
    "compile": "compile or typecheck error",
    "not-implemented": "not-implemented throw",
}


class TestRedOutputClassification:
    @pytest.mark.parametrize("output", ASSERTION_FAILURES.values(), ids=ASSERTION_FAILURES.keys())
    def test_should_accept_a_red_run_whose_test_failed_on_an_assertion(self, output):
        problem = load_hook_module().get_red_output_problem(output)

        assert problem is None

    @pytest.mark.parametrize(
        ("kind", "output"),
        [(kind, output) for (_, kind), output in EARLY_FAILURES.items()],
        ids=[f"{runner}-{kind}" for runner, kind in EARLY_FAILURES],
    )
    def test_should_reject_a_red_run_that_failed_before_any_assertion_ran(self, kind, output):
        problem = load_hook_module().get_red_output_problem(output)

        assert problem is not None
        assert EARLY_FAILURE_WORDS[kind] in problem

    def test_should_reject_a_red_run_that_failed_and_also_showed_an_import_error(self):
        output = EARLY_FAILURES[("pytest", "import")] + ASSERTION_FAILURE_OUTPUT

        problem = load_hook_module().get_red_output_problem(output)

        assert problem is not None
        assert "import or module-not-found error" in problem

    def test_should_reject_red_output_from_a_runner_the_hook_cannot_read(self):
        problem = load_hook_module().get_red_output_problem("2 failed, 7 passed\n")

        assert problem is not None
        assert "no test runner this hook reads" in problem

    def test_should_reject_a_known_runner_that_failed_without_a_failed_assertion(self):
        problem = load_hook_module().get_red_output_problem(" FAIL  src/parser.test.ts\n" + JEST_SUMMARY)

        assert problem is not None
        assert "no failed assertion" in problem


def red_and_green_capture_records(red_log_option, red=RED_ENTRY):
    """A lone capture call per entry, printing its stamp; the
    RED call carries `red_log_option`."""
    red_call = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL}{red_log_option} --kind RED -- 'pytest'"
    green_call = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'pytest'"
    return [
        *RUN_RECORDS_START,
        *bash_run_records("toolu_01RedCapture", red_call, f"{red}{get_stamp_line(red)}\n"),
        *bash_run_records("toolu_01GreenCapture", green_call, f"{GREEN_ENTRY}{get_stamp_line(GREEN_ENTRY)}\n"),
    ]


def check_red_verifier_commit(tmp_path, records):
    """The deny reason for a tdd-red-verifier commit whose own
    transcript holds `records`, since only the verifier captures
    RED."""
    return check_commit_as_written(tmp_path, records, agent_type=RED_VERIFIER)


class TestRedEntryRawOutput:
    @pytest.mark.parametrize(
        "red_log_option",
        ["", " --log red-output.txt"],
        ids=["no-log", "relative-log-path"],
    )
    def test_should_deny_a_red_entry_whose_capture_saved_no_raw_log_by_absolute_path(self, tmp_path, red_log_option):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(red_log_option))

        assert reason is not None
        assert "no absolute `--log <path>`" in reason

    def test_should_deny_a_raw_log_that_cannot_be_read(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        missing_log = RAW_LOG_DIR / "never-written.txt"

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {missing_log}"))

        assert reason is not None
        assert f"{missing_log}, which cannot be read" in reason

    def test_should_deny_a_raw_log_that_summarizes_the_run_instead_of_copying_its_output(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        summary = write_dated_file(RAW_LOG_DIR / "summary.txt", "The parser tests failed: 3 of 15, all on assertions.\n")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {summary}"))

        assert reason is not None
        assert "does not end with the output lines its entry recorded" in reason

    def test_should_deny_a_raw_log_written_after_its_red_run_finished(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        log = write_dated_file(RAW_LOG_DIR / "late.txt", raw_log_text(RED_ENTRY), written_at=time.time())

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {log}"))

        assert reason is not None
        assert "was written after its RED run finished" in reason

    def test_should_deny_a_red_run_whose_raw_log_shows_a_missing_module(self, tmp_path):
        import_failure = EARLY_FAILURES[("pytest", "import")]
        red = with_log_digest(RED_ENTRY_WITHOUT_LOG_DIGEST, import_failure)
        EVIDENCE.write_text(red + GREEN_ENTRY, encoding="utf-8")
        log = write_dated_file(RAW_LOG_DIR / "import.txt", raw_log_text(red, import_failure))

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {log}", red=red))

        assert reason is not None
        assert "import or module-not-found error" in reason

    def test_should_deny_a_red_entry_that_records_no_sha256_of_its_raw_log(self, tmp_path):
        red = RED_ENTRY_WITHOUT_LOG_DIGEST
        EVIDENCE.write_text(red + GREEN_ENTRY, encoding="utf-8")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(raw_log_option(red), red=red))

        assert reason is not None
        assert "records no `log-sha256:` digest of its raw log" in reason

    def test_should_deny_a_raw_log_whose_bytes_changed_after_its_entry_recorded_their_sha256(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        edited_output = ASSERTION_FAILURE_OUTPUT.replace("assert None ==", "assert Decimal('12.50') ==")
        log = write_dated_file(RAW_LOG_DIR / "edited.txt", raw_log_text(RED_ENTRY, edited_output))

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(f" --log {log}"))

        assert reason is not None
        assert "does not match the sha256 its entry recorded" in reason

    def test_should_deny_a_red_entry_that_copied_no_output_line_under_its_exit_line(self, tmp_path):
        red = with_log_digest(red_entry(PAST_STAMP, "exit: 1\n"))
        EVIDENCE.write_text(red + GREEN_ENTRY, encoding="utf-8")

        reason = check_red_verifier_commit(tmp_path, red_and_green_capture_records(raw_log_option(red), red=red))

        assert reason is not None
        assert "records no output line under its `exit:` line" in reason


RED_COMMIT_SUBJECT = "-m 'test(parser): pin negative amounts against a stub'"
CO_AUTHOR_MESSAGE = "-m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'"
RED_LOG_MESSAGE = f"-m 'RED output: {raw_log_path(RED_ENTRY)}'"


def red_commit(paths, messages):
    return f"git diff --cached --quiet && git add {paths} && git commit {RED_COMMIT_SUBJECT} {messages} {CO_AUTHOR_MESSAGE}"


def named_path_red_commit(paths, messages):
    """The git guard's standalone form that commits only the
    paths after `--`, leaving other staged files alone."""
    return f"git commit {RED_COMMIT_SUBJECT} {messages} {CO_AUTHOR_MESSAGE} -- {paths}"


def dated_symlink(link, target):
    """A link to `target`, a file dated before RED_ENTRY's
    run."""
    write_dated_file(target, "import pytest\n")
    link.symlink_to(target)
    return link


def red_commit_repo(tmp_path, stub_written_at=0.0):
    """A repo holding a test file and a stub, both written
    before RED_ENTRY's run unless `stub_written_at` says
    otherwise."""
    repo = git_repo(tmp_path)
    (repo / "tests").mkdir()
    write_dated_file(repo / "tests" / "test_parser.py", "def test_should_parse_a_negative_amount(): ...\n")
    write_dated_file(repo / "parser.py", "def parse_amount(text):\n    return None\n", written_at=stub_written_at)
    return repo


class TestRedCommitOfTestsAndStubs:
    # Only tdd-red-verifier captures RED and makes the RED
    # commit, so each commit here runs as the verifier.

    def test_should_deny_a_red_commit_that_stages_no_test_file(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("parser.py", f"-m 'RED output: {raw_log_path(RED_ENTRY)}'")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "stages no test file" in reason

    def test_should_deny_a_red_commit_whose_stub_changed_after_the_red_run(self, tmp_path):
        repo = red_commit_repo(tmp_path, stub_written_at=time.time())
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", f"-m 'RED output: {raw_log_path(RED_ENTRY)}'")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "parser.py changed after its RED run" in reason

    # Each entry predates the RED run, so only the literal-file
    # check can deny it: git add reads the word as a whole dir,
    # as an option or as pathspec magic, and a symlink dates a
    # file outside the repo instead of the one staged.
    @pytest.mark.parametrize(
        ("staged_word", "make_entry"),
        [
            ("fixtures", lambda repo: write_dated_file(repo / "fixtures" / "amounts.csv", "-12.50\n").parent),
            ("-A", lambda repo: write_dated_file(repo / "-A", "")),
            (":(exclude)notes.txt", lambda repo: write_dated_file(repo / ":(exclude)notes.txt", "")),
            ("tests/conftest.py", lambda repo: dated_symlink(repo / "tests" / "conftest.py", repo.parent / "conftest.py")),
        ],
        ids=["dir", "option-like-name", "pathspec-magic", "symlink-out-of-the-repo"],
    )
    def test_should_deny_a_red_commit_staging_anything_but_a_literal_file_inside_its_repo(
        self, tmp_path, staged_word, make_entry
    ):
        repo = red_commit_repo(tmp_path)
        entry = make_entry(repo)
        os.utime(entry, (0, 0), follow_symlinks=False)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit(f"tests/test_parser.py '{staged_word}'", f"-m 'RED output: {raw_log_path(RED_ENTRY)}'")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert f"{staged_word} is no literal file inside" in reason

    def test_should_deny_a_red_commit_naming_after_its_double_dash_no_test_file(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit("parser.py", f"-m 'RED output: {raw_log_path(RED_ENTRY)}'")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "stages no test file" in reason

    def test_should_deny_a_red_commit_naming_after_its_double_dash_a_stub_changed_after_the_red_run(self, tmp_path):
        repo = red_commit_repo(tmp_path, stub_written_at=time.time())
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit("tests/test_parser.py parser.py", f"-m 'RED output: {raw_log_path(RED_ENTRY)}'")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "parser.py changed after its RED run" in reason

    # git commit -- <paths> stages each path's working-tree
    # content itself, so a dir or a symlink named there reaches
    # more than the one file whose mtime the check dates.
    @pytest.mark.parametrize(
        ("named_word", "make_entry"),
        [
            ("fixtures", lambda repo: write_dated_file(repo / "fixtures" / "amounts.csv", "-12.50\n").parent),
            (":(exclude)notes.txt", lambda repo: write_dated_file(repo / ":(exclude)notes.txt", "")),
            ("tests/conftest.py", lambda repo: dated_symlink(repo / "tests" / "conftest.py", repo.parent / "conftest.py")),
        ],
        ids=["dir", "pathspec-magic", "symlink-out-of-the-repo"],
    )
    def test_should_deny_a_red_commit_naming_after_its_double_dash_anything_but_a_literal_file_inside_its_repo(
        self, tmp_path, named_word, make_entry
    ):
        repo = red_commit_repo(tmp_path)
        entry = make_entry(repo)
        os.utime(entry, (0, 0), follow_symlinks=False)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit(
            f"tests/test_parser.py '{named_word}'", f"-m 'RED output: {raw_log_path(RED_ENTRY)}'"
        )

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert f"{named_word} is no literal file inside" in reason

    # Only a standalone commit naming at least one literal path
    # shows its staged paths in its text.
    @pytest.mark.parametrize(
        "command",
        [
            f"git commit {RED_COMMIT_SUBJECT} {RED_LOG_MESSAGE} {CO_AUTHOR_MESSAGE} --",
            (
                "git diff --cached --quiet && git add tests/test_parser.py && git commit "
                f"{RED_COMMIT_SUBJECT} {RED_LOG_MESSAGE} {CO_AUTHOR_MESSAGE} -- parser.py"
            ),
            f"git commit {RED_COMMIT_SUBJECT} {RED_LOG_MESSAGE} {CO_AUTHOR_MESSAGE} -- tests/*.py",
        ],
        ids=["double-dash-naming-no-path", "chain-whose-commit-also-names-paths", "glob-after-double-dash"],
    )
    def test_should_deny_a_red_commit_whose_named_paths_the_hook_cannot_read(self, tmp_path, command):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path, command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert reason is not None
        assert "staged paths cannot be read off its text" in reason


GREEN_COMMIT = f"git diff --cached --quiet && git add parser.py && git commit -m 'feat(parser): parse negative amounts' {CO_AUTHOR_MESSAGE}"
ENTRY_LOG_DIGEST = re.compile(r"^log-sha256: ([0-9a-f]{64})$", re.MULTILINE)


def recorded_log_digest(entry):
    """The sha256 of its raw log that `entry` recorded."""
    match = ENTRY_LOG_DIGEST.search(entry)
    assert match is not None, f"entry records no log digest: {entry!r}"
    return match.group(1)


def red_proof_message(log_path, digest):
    """The RED commit body lines tdd-red-verifier writes: its
    raw log path, then the sha256 its RED entry recorded for
    it."""
    return f"RED output: {log_path}\nRED sha256: {digest}"


VERIFIER_RED_MESSAGE = f"{RED_LOG_MESSAGE} -m 'RED sha256: {recorded_log_digest(RED_ENTRY)}'"


def red_verifier_records():
    """A tdd-red-verifier run: its dispatch prompt and its lone
    RED capture call. It holds no Write tool, so it writes no
    checklist."""
    return [prompt_record("Files: tests/test_parser.py parser.py"), *capture_records_for_typed_entries()]


class TestRedVerifierCommit:
    def test_should_let_its_red_commit_of_tests_and_stubs_through_when_its_message_names_the_raw_log_and_its_sha256(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", VERIFIER_RED_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is None

    @pytest.mark.parametrize(
        ("cwd_part", "directory_option", "paths"),
        [
            ("", "", "tests/test_parser.py parser.py"),
            ("", "", "tests/test_parser.py"),
            ("..", "-C repo ", "tests/test_parser.py parser.py"),
        ],
        ids=["test-and-stub", "test-only", "dash-c-dir"],
    )
    def test_should_let_its_red_commit_through_when_it_names_its_tests_and_stubs_after_the_double_dash(
        self, tmp_path, cwd_part, directory_option, paths
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit(paths, VERIFIER_RED_MESSAGE).replace("git commit", f"git {directory_option}commit", 1)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo / cwd_part), agent_type=RED_VERIFIER
        )

        assert reason is None

    def test_should_deny_its_red_commit_naming_paths_after_the_double_dash_when_the_message_names_no_raw_log(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit("tests/test_parser.py parser.py", "-m 'RED output: see the evidence file'")

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"names no raw log of its RED run ({raw_log_path(RED_ENTRY)})" in reason

    def test_should_deny_its_red_commit_naming_paths_after_the_double_dash_when_the_message_lacks_the_recorded_sha256(
        self, tmp_path
    ):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = named_path_red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"RED sha256: {recorded_log_digest(RED_ENTRY)}" in reason

    def test_should_record_the_sha256_and_raw_log_it_pins_in_the_owner_only_pin_store_when_it_lets_its_red_commit_through(
        self, tmp_path
    ):
        # A later GREEN step trusts a pin only from this store,
        # which only the hook writes, never from a commit
        # message alone.
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", VERIFIER_RED_MESSAGE)

        check_commit_as_written(tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER)

        assert RED_PIN_STORE.read_text(encoding="utf-8") == f"{recorded_log_digest(RED_ENTRY)}\t{raw_log_path(RED_ENTRY)}\n"
        assert (RED_PIN_DIR.stat().st_mode & 0o777, RED_PIN_STORE.stat().st_mode & 0o777) == (0o700, 0o600)

    def test_should_record_no_pin_when_it_denies_its_red_commit(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert not RED_PIN_STORE.exists()

    def test_should_deny_its_red_commit_when_the_message_names_the_raw_log_but_not_the_sha256_its_entry_recorded(
        self, tmp_path
    ):
        # A GREEN step later trusts the RED entry only through
        # the sha256 this commit pins, so the commit must carry
        # it.
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"RED sha256: {recorded_log_digest(RED_ENTRY)}" in reason

    def test_should_deny_its_red_commit_when_the_message_names_no_raw_log(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", "-m 'RED output: see the evidence file'")

        reason = check_commit_as_written(
            tmp_path, red_verifier_records(), command=command, cwd=str(repo), agent_type=RED_VERIFIER
        )

        assert reason is not None
        assert f"names no raw log of its RED run ({raw_log_path(RED_ENTRY)})" in reason

    def test_should_deny_its_commit_through_the_hook_its_frontmatter_names_when_home_links_this_repo_hooks(
        self, tmp_path
    ):
        # run-committed-hook.py runs HEAD's copy of the hook, so
        # this runs the named hook itself, as edited.
        transcript_path = write_agent_transcript(tmp_path, [prompt_record("Files: tests/test_parser.py")])
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "hooks").symlink_to(HOOKS_DIR)
        named_hook = shlex.split(frontmatter_pretooluse_command(RED_VERIFIER_FILE))[2]

        result = subprocess.run(
            ["bash", "-c", f"python3 {named_hook}"],
            input=json.dumps(payload(COMMIT, transcript_path, agent_type=RED_VERIFIER)),
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "HOME": str(tmp_path)},
        )

        assert deny_reason(result) is not None


GIT_IDENTITY =("-c", "user.name=Ana Ribeiro", "-c", "user.email=ana.ribeiro@example.com")


# The verifier commits after its RED run and before this GREEN
# run's capture calls, which the transcript dates at RUN_START.
VERIFIER_COMMITTED_AT = RUN_START - timedelta(minutes=1)
TEST_AND_STUB = ("tests/test_parser.py", "parser.py")


RED_PIN_LINES = re.compile(r"^RED output: (\S+)\nRED sha256: ([0-9a-f]{64})$", re.MULTILINE)
STORED_FROM_MESSAGE = object()


def store_red_pins(pins):
    """Write the hook's pin store as the hook leaves it after
    letting the verifier's RED commit of `pins`, (digest, log
    path) pairs, through."""
    RED_PIN_DIR.mkdir(mode=0o700, exist_ok=True)
    RED_PIN_STORE.write_text("".join(f"{digest}\t{log_path}\n" for digest, log_path in pins), encoding="utf-8")
    RED_PIN_STORE.chmod(0o600)


@dataclass(frozen=True)
class RedCommitOptions:
    """How per_layer_repo makes the verifier's RED commit. With
    `on_side_branch` the RED commit sits on a branch HEAD does
    not reach. The pin store holds `stored_pins`, by default the
    pins the RED message carries, as when the hook let the
    verifier commit it. With `message_file` the RED commit reads
    its message through `git commit -F <file>`."""

    on_side_branch: bool = False
    committed_at: datetime = VERIFIER_COMMITTED_AT
    red_paths: tuple = TEST_AND_STUB
    stored_pins: object = STORED_FROM_MESSAGE
    message_file: bool = False


def per_layer_repo(tmp_path, red_message, options=RedCommitOptions()):
    """A repo whose history holds the verifier's RED commit of
    `options.red_paths`, carrying `red_message` and dated
    `options.committed_at`, with the stub then filled in by the
    GREEN step."""
    on_side_branch, committed_at, red_paths, stored_pins, message_file = (
        options.on_side_branch,
        options.committed_at,
        options.red_paths,
        options.stored_pins,
        options.message_file,
    )
    repo = red_commit_repo(tmp_path)
    write_dated_file(repo / "README.md", "# parser\n")
    git(repo, "add", "README.md")
    git(repo, *GIT_IDENTITY, "commit", "-q", "-m", "docs: add the readme")
    if on_side_branch:
        git(repo, "checkout", "-q", "-b", "red-side")
    git(repo, "add", *red_paths)
    full_message = f"test(parser): pin negative amounts\n\n{red_message}\n"
    if message_file:
        message_path = tmp_path / "red-commit-message.txt"
        message_path.write_text(full_message, encoding="utf-8")
        message_options = ["-F", str(message_path)]
    else:
        message_options = ["-m", "test(parser): pin negative amounts", "-m", red_message]
    subprocess.run(
        ["git", "-C", str(repo), *GIT_IDENTITY, "commit", "-q", *message_options],
        check=True,
        capture_output=True,
        env={**GIT_ENV, "GIT_COMMITTER_DATE": committed_at.isoformat()},
    )
    pins = [(digest, log) for log, digest in RED_PIN_LINES.findall(red_message)] if stored_pins is STORED_FROM_MESSAGE else stored_pins
    if pins:
        store_red_pins(pins)
    if on_side_branch:
        git(repo, "checkout", "-q", "-")
    (repo / "parser.py").write_text("from decimal import Decimal\n\n\ndef parse_amount(text):\n    return Decimal(text)\n")
    return repo


def verifier_red_entry_and_log():
    """The verifier's captured RED entry, then the GREEN entry,
    in the shared evidence file, with the RED raw log saved
    before its run finished."""
    EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
    return write_dated_file(raw_log_path(RED_ENTRY), raw_log_text(RED_ENTRY))


def per_layer_green_records():
    """The per-layer tdd-green-coder's own run: its checklist write
    and its lone GREEN capture call, with no RED capture."""
    green_call = f"{CAPTURE_SCRIPT_CALL} --label {RUN_LABEL} --kind GREEN -- 'pytest'"
    green_run = bash_run_records("toolu_01GreenOnly", green_call, f"{GREEN_ENTRY}{get_stamp_line(GREEN_ENTRY)}\n")
    return [*RUN_RECORDS_START, *green_run]


EDITED_FAILURE_OUTPUT = ASSERTION_FAILURE_OUTPUT.replace("assert None ==", "assert Decimal('12.50') ==")

# RED_ENTRY's run finished at 11:18:55 -03 that day.
BEFORE_THE_RED_RUN = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)


def check_green_commit(tmp_path, repo):
    return check_commit_as_written(tmp_path, per_layer_green_records(), command=GREEN_COMMIT, cwd=str(repo))


class TestPerLayerGreenCommitOnTheVerifierRedCapture:
    def test_should_let_the_green_commit_through_when_a_red_commit_in_head_history_pins_the_red_entry_log_and_sha256(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))

        assert check_green_commit(tmp_path, repo) is None

    @pytest.mark.parametrize("message_file", [False, True], ids=["message-option", "message-file"])
    def test_should_deny_the_green_commit_when_the_red_commit_pins_the_red_entry_but_the_hook_never_stored_that_pin(
        self, tmp_path, message_file
    ):
        # Any agent can write a pin into a commit message, with
        # -m or through a -F file the hook never reads, so only
        # a pin the hook stored when it let the verifier commit
        # vouches.
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(stored_pins=(), message_file=message_file))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_stored_pin_names_another_raw_log_than_the_red_commit(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        stored = [(recorded_log_digest(RED_ENTRY), str(RAW_LOG_DIR / "other-run.txt"))]
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(stored_pins=stored))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    @pytest.mark.parametrize(
        "spoil_store",
        [
            lambda: RED_PIN_STORE.unlink(),
            lambda: RED_PIN_STORE.chmod(0o000),
            lambda: RED_PIN_STORE.chmod(0o666),
            lambda: RED_PIN_DIR.chmod(0o777),
            lambda: (RED_PIN_STORE.rename(RED_PIN_DIR / "real-pins.txt"), RED_PIN_STORE.symlink_to(RED_PIN_DIR / "real-pins.txt")),
        ],
        ids=["missing", "unreadable", "writable-by-others", "dir-writable-by-others", "symlink"],
    )
    def test_should_deny_the_green_commit_when_the_pin_store_cannot_be_trusted(self, tmp_path, spoil_store):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        spoil_store()

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pinning_the_log_sits_on_a_branch_head_does_not_reach(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(on_side_branch=True))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pins_another_log_than_the_red_entry_recorded(self, tmp_path):
        verifier_red_entry_and_log()
        other_log = write_dated_file(RAW_LOG_DIR / "other-run.txt", ASSERTION_FAILURE_OUTPUT)
        other_digest = hashlib.sha256(ASSERTION_FAILURE_OUTPUT.encode()).hexdigest()
        repo = per_layer_repo(tmp_path, red_proof_message(other_log, other_digest))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_named_red_log_changed_after_the_red_commit_pinned_its_sha256(
        self, tmp_path
    ):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        write_dated_file(red_log, raw_log_text(RED_ENTRY, EDITED_FAILURE_OUTPUT))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "whose sha256 does not match the sha256 its entry recorded" in reason

    def test_should_deny_the_green_commit_when_the_red_entry_and_its_log_were_both_rewritten_after_the_red_commit(
        self, tmp_path
    ):
        # The log is mutable, so a rewritten log can match a
        # rewritten entry; only the sha256 committed with the
        # RED commit still names what the verifier saw.
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        forged_entry = with_log_digest(RED_ENTRY_WITHOUT_LOG_DIGEST, EDITED_FAILURE_OUTPUT)
        EVIDENCE.write_text(forged_entry + GREEN_ENTRY, encoding="utf-8")
        write_dated_file(red_log, raw_log_text(forged_entry, EDITED_FAILURE_OUTPUT))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pinning_the_log_predates_the_red_run(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(committed_at=BEFORE_THE_RED_RUN))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_red_commit_pinning_the_log_holds_no_test_file(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(red_paths=("parser.py",)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_the_pinned_red_log_is_a_symlink(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        link = RAW_LOG_DIR / "red-link.txt"
        link.symlink_to(red_log)
        repo = per_layer_repo(tmp_path, red_proof_message(link, recorded_log_digest(RED_ENTRY)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert f"saved its raw output to {link}, which cannot be read" in reason

    def test_should_deny_the_green_commit_when_the_pinned_red_log_sits_in_the_repo_rather_than_the_tmp_dir(
        self, tmp_path
    ):
        verifier_red_entry_and_log()
        repo_log = tmp_path / "repo" / "red.txt"
        repo = per_layer_repo(tmp_path, red_proof_message(repo_log, recorded_log_digest(RED_ENTRY)))
        write_dated_file(repo_log, raw_log_text(RED_ENTRY))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "RED entry" in reason and "matches no evidence-stamp line" in reason

    def test_should_deny_the_green_commit_when_its_green_capture_launched_before_the_red_commit_landed(self, tmp_path):
        # The vouched RED run finished when its RED commit
        # landed, and this run's GREEN capture is dated
        # RUN_START.
        red_log = verifier_red_entry_and_log()
        message = red_proof_message(red_log, recorded_log_digest(RED_ENTRY))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(committed_at=datetime.now(timezone.utc)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "GREEN capture started before its RED" in reason

    def test_should_deny_the_green_commit_when_its_green_capture_launched_before_the_red_entry_finished_though_after_the_red_commit_date(
        self, tmp_path
    ):
        # The committer date is the committer's to set, so the
        # time the capture script wrote into the RED entry's own
        # header also bounds the GREEN launch, dated RUN_START.
        run_second = RUN_START.replace(microsecond=0)
        late_red_entry = with_log_digest(
            RED_ENTRY_WITHOUT_LOG_DIGEST.replace("Mon Nov 16 11:18:55 -03 2026", date_stamp(run_second + timedelta(seconds=1)))
        )
        EVIDENCE.write_text(late_red_entry + GREEN_ENTRY, encoding="utf-8")
        red_log = write_dated_file(raw_log_path(late_red_entry), raw_log_text(late_red_entry))
        message = red_proof_message(red_log, recorded_log_digest(late_red_entry))
        repo = per_layer_repo(tmp_path, message, RedCommitOptions(committed_at=run_second - timedelta(seconds=1)))

        reason = check_green_commit(tmp_path, repo)

        assert reason is not None
        assert "GREEN capture started before its RED" in reason

    def test_should_deny_the_green_commit_when_its_own_run_captured_no_green_entry(self, tmp_path):
        red_log = verifier_red_entry_and_log()
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))

        reason = check_commit_as_written(tmp_path, RUN_RECORDS_START, command=GREEN_COMMIT, cwd=str(repo))

        assert reason is not None
        assert "GREEN entry" in reason and "matches no evidence-stamp line" in reason


class TestRedDigestPinOutsideTheVerifier:
    def test_should_let_a_tdd_green_coder_green_commit_through_whose_message_carries_a_red_sha256_line_but_leave_the_pin_store_unchanged(
        self, tmp_path
    ):
        # A GREEN step trusts a pin only from the hook's pin
        # store, so a pin another agent writes vouches for
        # nothing.
        red_log = verifier_red_entry_and_log()
        digest = recorded_log_digest(RED_ENTRY)
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, digest))
        pin_message = f"-m 'RED sha256: {digest}'"
        command = GREEN_COMMIT.replace(CO_AUTHOR_MESSAGE, f"{pin_message} {CO_AUTHOR_MESSAGE}")

        reason = check_commit_as_written(tmp_path, per_layer_green_records(), command=command, cwd=str(repo))

        assert reason is None
        assert RED_PIN_STORE.read_text(encoding="utf-8") == f"{digest}\t{red_log}\n"


OWN_RED_CAPTURE_DENY = (RED_VERIFIER, "RED commit")


class TestTddGreenCoderOwnRedOrNeverRedCapture:
    # Only tdd-red-verifier captures RED or NEVER-RED, and the
    # GREEN step builds on its RED commit, so a tdd-green-coder
    # run holding a RED or NEVER-RED capture of its own has
    # skipped the verifier.

    def test_should_deny_its_commit_after_green_when_its_own_run_captured_the_red_entry(self, tmp_path):
        EVIDENCE.write_text(RED_ENTRY + GREEN_ENTRY, encoding="utf-8")

        reason = check_commit(tmp_path)

        assert reason is not None
        assert all(word in reason for word in OWN_RED_CAPTURE_DENY), reason

    def test_should_deny_its_commit_of_test_files_after_green_when_its_own_run_captured_a_never_red_entry(
        self, tmp_path
    ):
        EVIDENCE.write_text(NEVER_RED_ENTRY + GREEN_ENTRY, encoding="utf-8")
        repo = never_red_repo(tmp_path)

        reason = check_commit(tmp_path, command=guard_chain_commit("tests/test_parser.py"), cwd=str(repo))

        assert reason is not None
        assert all(word in reason for word in OWN_RED_CAPTURE_DENY), reason

    def test_should_deny_its_own_red_commit_of_tests_and_stubs_whose_message_names_the_raw_log(self, tmp_path):
        repo = red_commit_repo(tmp_path)
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        command = red_commit("tests/test_parser.py parser.py", RED_LOG_MESSAGE)

        reason = check_commit(tmp_path, command=command, cwd=str(repo))

        assert reason is not None
        assert all(word in reason for word in OWN_RED_CAPTURE_DENY), reason


class TestTddGreenCoderCommitBeforeItsGreenCapture:
    @pytest.mark.parametrize(
        "red_message",
        [RED_LOG_MESSAGE, VERIFIER_RED_MESSAGE],
        ids=["naming-the-raw-log", "naming-the-raw-log-and-its-sha256"],
    )
    def test_should_deny_a_commit_of_test_files_while_the_evidence_ends_on_the_verifier_vouched_red_entry(
        self, tmp_path, red_message
    ):
        # The verifier already made the RED commit, so a commit
        # before this run's GREEN capture can only be a second
        # RED commit, which is the verifier's alone.
        EVIDENCE.write_text(RED_ENTRY, encoding="utf-8")
        red_log = write_dated_file(raw_log_path(RED_ENTRY), raw_log_text(RED_ENTRY))
        repo = per_layer_repo(tmp_path, red_proof_message(red_log, recorded_log_digest(RED_ENTRY)))
        command = red_commit("tests/test_parser.py", red_message)

        reason = check_commit_as_written(tmp_path, RUN_RECORDS_START, command=command, cwd=str(repo))

        assert reason is not None
        assert "GREEN entry after its latest RED" in reason, reason


PIN_STORE_DENY = "only this hook writes the RED pin store"
FORGED_PIN = f"{'a' * 64}\\t/tmp/forged-red.log"
GATED_AGENT_RECORDS = [
    pytest.param("tdd-green-coder", default_run_records, id="tdd-green-coder"),
    pytest.param(RED_VERIFIER, red_verifier_records, id="tdd-red-verifier"),
]


def store_call_reason(tmp_path, agent_type, records, command):
    return check_commit_as_written(tmp_path, records(), command=command, agent_type=agent_type)


class TestCallNamingTheRedPinStore:
    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    @pytest.mark.parametrize(
        "command",
        [
            pytest.param(f"printf '{FORGED_PIN}\\n' >> {RED_PIN_DIR}/red-pins.txt", id="append-into-store-file"),
            pytest.param(f"mkdir -p {RED_PIN_DIR}", id="store-dir-at-end-of-text"),
            pytest.param(f"ls {RED_PIN_DIR};", id="store-dir-before-non-path-char"),
            pytest.param(f"cp /tmp/forged-pins.txt '{os.path.realpath(RED_PIN_DIR)}/red-pins.txt'", id="resolved-dir"),
            pytest.param(
                f"python3 -c \"open('{RED_PIN_DIR}/red-pins.txt', 'a').write('x')\"", id="path-inside-interpreter-code"
            ),
            pytest.param("AGENT_CLI_TDD_RED_PIN_DIR=/tmp/my-pins printf x", id="override-variable-assignment"),
            pytest.param('printf x >> "$AGENT_CLI_TDD_RED_PIN_DIR/red-pins.txt"', id="override-variable-read"),
        ],
    )
    def test_should_deny_a_gated_agent_call_that_names_the_store_or_its_override_variable(
        self, tmp_path, agent_type, records, command
    ):
        reason = store_call_reason(tmp_path, agent_type, records, command)

        assert reason is not None
        assert PIN_STORE_DENY in reason

    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    def test_should_deny_a_path_holding_the_store_dir_text_under_another_parent_because_the_match_ignores_where_it_starts(
        self, tmp_path, agent_type, records
    ):
        path_with_store_dir_under_other_parent = f"/data{RED_PIN_DIR}/notes.txt"

        reason = store_call_reason(tmp_path, agent_type, records, f"cat {path_with_store_dir_under_other_parent}")

        assert reason is not None
        assert PIN_STORE_DENY in reason

    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    def test_should_let_through_a_sibling_directory_whose_name_only_starts_with_the_store_dir_name(
        self, tmp_path, agent_type, records
    ):
        reason = store_call_reason(tmp_path, agent_type, records, f"printf x > {RED_PIN_DIR}-archive/notes.txt")

        assert reason is None

    @pytest.mark.parametrize(("agent_type", "records"), GATED_AGENT_RECORDS)
    @pytest.mark.parametrize(
        "command",
        [
            pytest.param(
                f"cd {RED_PIN_DIR.parent} && printf '{FORGED_PIN}\\n' >> {RED_PIN_DIR.name}/red-pins.txt",
                id="cd-into-parent-then-leaf-name",
            ),
            pytest.param(f"printf x > ./{RED_PIN_DIR.name}/red-pins.txt", id="relative-path"),
            pytest.param(f"printf x > {RED_PIN_DIR.parent}/{RED_PIN_DIR.name.upper()}/red-pins.txt", id="upper-case-leaf"),
        ],
    )
    def test_should_deny_a_gated_agent_call_that_reaches_the_store_by_its_leaf_name_alone(
        self, tmp_path, agent_type, records, command
    ):
        reason = store_call_reason(tmp_path, agent_type, records, command)

        assert reason is not None
        assert PIN_STORE_DENY in reason


FILE_EDIT_TOOLS = ["Write", "Edit", "MultiEdit", "NotebookEdit"]
STORE_FILE = RED_PIN_DIR / RED_PIN_STORE.name


def file_edit_input(tool_name, file_path):
    """A Claude Code tool_input for `tool_name` writing
    `file_path`."""
    inputs = {
        "Write": {"file_path": file_path, "content": f"{'a' * 64}\t/tmp/forged-red.log\n"},
        "Edit": {"file_path": file_path, "old_string": "x", "new_string": "y"},
        "MultiEdit": {"file_path": file_path, "edits": [{"old_string": "x", "new_string": "y"}]},
        "NotebookEdit": {"notebook_path": file_path, "new_source": "y"},
    }
    return inputs[tool_name]


def file_edit_reason(tmp_path, tool_name, file_path, cwd=None, agent_type="tdd-green-coder"):
    """The deny reason for a gated agent's `tool_name` call that
    writes `file_path`, with a transcript holding no
    evidence."""
    transcript_path = write_agent_transcript(tmp_path, default_run_records())
    call = payload(
        "",
        transcript_path,
        agent_type=agent_type,
        cwd=cwd or str(tmp_path),
        tool_name=tool_name,
        tool_input=file_edit_input(tool_name, file_path),
    )
    return deny_reason(run_hook(json.dumps(call)))


class TestFileEditIntoTheRedPinStore:
    @pytest.mark.parametrize("tool_name", FILE_EDIT_TOOLS)
    def test_should_deny_a_file_edit_tool_writing_into_the_store(self, tmp_path, tool_name):
        reason = file_edit_reason(tmp_path, tool_name, str(STORE_FILE))

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_write_into_the_store_from_the_red_verifier(self, tmp_path):
        reason = file_edit_reason(tmp_path, "Write", str(STORE_FILE), agent_type=RED_VERIFIER)

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_relative_path_that_resolves_into_the_store_from_the_call_cwd(self, tmp_path):
        reason = file_edit_reason(
            tmp_path, "Write", f"{RED_PIN_DIR.name}/{STORE_FILE.name}", cwd=str(RED_PIN_DIR.parent)
        )

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_path_through_a_symlink_that_resolves_into_the_store(self, tmp_path):
        link = tmp_path / "innocent-notes"
        link.symlink_to(RED_PIN_DIR)

        reason = file_edit_reason(tmp_path, "Write", str(link / STORE_FILE.name))

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_a_path_that_climbs_back_into_the_store_through_a_sibling(self, tmp_path):
        reason = file_edit_reason(tmp_path, "Edit", f"{RED_PIN_DIR}-archive/../{RED_PIN_DIR.name}/{STORE_FILE.name}")

        assert reason is not None
        assert PIN_STORE_DENY in reason

    @pytest.mark.parametrize("tool_name", FILE_EDIT_TOOLS)
    def test_should_let_through_a_file_edit_tool_writing_another_tmp_path_with_no_evidence_on_file(
        self, tmp_path, tool_name
    ):
        reason = file_edit_reason(tmp_path, tool_name, f"/tmp/release-notes-{RUN_LABEL}.md")

        assert reason is None


def codex_patch_reason(tmp_path, patch):
    """The deny reason for a Codex tdd-green-coder apply_patch call
    carrying `patch`."""
    call = payload(
        patch,
        tmp_path / "rollout.jsonl",
        cwd=str(tmp_path),
        agent_id=CODEX_THREAD_ID,
        turn_id=CODEX_TURN_ID,
        tool_name="apply_patch",
    )
    return deny_reason(run_hook(json.dumps(call)))


class TestCodexApplyPatchIntoTheRedPinStore:
    @pytest.mark.parametrize(
        "patch",
        [
            pytest.param(f"*** Begin Patch\n*** Add File: {STORE_FILE}\n+x\n*** End Patch\n", id="add-file"),
            pytest.param(
                f"*** Begin Patch\n*** Update File: /tmp/notes-{RUN_LABEL}.md\n*** Move to: {STORE_FILE}\n"
                "@@\n-x\n+y\n*** End Patch\n",
                id="move-into-store",
            ),
        ],
    )
    def test_should_deny_an_apply_patch_that_writes_into_the_store(self, tmp_path, patch):
        reason = codex_patch_reason(tmp_path, patch)

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_deny_an_apply_patch_it_cannot_read_because_an_unread_section_may_write_the_store(self, tmp_path):
        reason = codex_patch_reason(tmp_path, "*** Begin Patch\n*** Rename File: a\n*** End Patch\n")

        assert reason is not None
        assert PIN_STORE_DENY in reason

    def test_should_let_through_an_apply_patch_adding_another_tmp_path(self, tmp_path):
        patch = f"*** Begin Patch\n*** Add File: /tmp/notes-{RUN_LABEL}.md\n+x\n*** End Patch\n"

        assert codex_patch_reason(tmp_path, patch) is None


def frontmatter_matchers_for(command_fragment, agent_file=AGENT_FILE):
    """Every PreToolUse matcher in the agent file's frontmatter
    whose hook group runs a command holding
    `command_fragment`."""
    frontmatter = agent_file.read_text(encoding="utf-8").split("---\n")[1]
    groups = re.findall(r"^    - matcher: \"?([^\"\n]+)\"?\n((?:^ {6,}.*\n)+)", frontmatter, re.MULTILINE)
    return [matcher for matcher, body in groups if command_fragment in body]


@pytest.mark.parametrize("tool_name", FILE_EDIT_TOOLS)
def test_should_wire_the_tdd_green_coder_gate_on_each_file_edit_tool_in_its_frontmatter(tool_name):
    matchers = frontmatter_matchers_for(HOOK.name)

    assert any(re.fullmatch(matcher, tool_name) for matcher in matchers)
