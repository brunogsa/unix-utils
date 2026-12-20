import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from functools import cache
from io import StringIO
from pathlib import Path
from unittest.mock import patch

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
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (written_at, written_at))
    return path


def raw_log_option(entry):
    if not entry.startswith("=== RED"):
        return ""
    return f" --log {write_dated_file(raw_log_path(entry), raw_log_text(entry))}"


LOG_DIGEST_PREFIX = "log-sha256: "


def raw_log_text(entry, output=ASSERTION_FAILURE_OUTPUT):
    kept_lines = [line for line in entry.splitlines(keepends=True) if not line.startswith(LOG_DIGEST_PREFIX)]
    return output + "".join(kept_lines)


def with_log_digest(entry, output=ASSERTION_FAILURE_OUTPUT):
    header, rest = entry.split("\n", 1)
    digest = hashlib.sha256(raw_log_text(entry, output).encode()).hexdigest()
    return f"{header}\n{LOG_DIGEST_PREFIX}{digest}\n{rest}"


RED_ENTRY = with_log_digest(RED_ENTRY_WITHOUT_LOG_DIGEST)


_capture_home = None


@pytest.fixture(autouse=True)
def remove_evidence_files(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "_capture_home", tmp_path_factory.getbasetemp() / "evidence-default-home")
    yield
    EVIDENCE.unlink(missing_ok=True)
    OTHER_EVIDENCE.unlink(missing_ok=True)
    shutil.rmtree(RAW_LOG_DIR, ignore_errors=True)
    if RED_PIN_STORE.exists() and not RED_PIN_STORE.is_symlink():
        RED_PIN_STORE.chmod(0o600)
    shutil.rmtree(RED_PIN_DIR, ignore_errors=True)


def tool_use_record(name, tool_input):
    return {
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": "toolu_01Abc", "name": name, "input": tool_input}],
        },
    }


def prompt_record(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def checklist_write_record(checklist_path=CHECKLIST):
    return tool_use_record("Write", {"file_path": checklist_path, "content": "- [ ] Unit 1\n"})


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
DEFAULT_HOOK_ENV = GIT_ENV.copy()


def run_hook(stdin_text):
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
        env=GIT_ENV,
    )


def fresh_hook():
    with patch.dict(sys.modules):
        for name in tuple(sys.modules):
            if name.startswith("_tdd_commit_evidence_"):
                del sys.modules[name]
        return load_hook_module()


@cache
def default_hook():
    return fresh_hook()


@cache
def default_capture_install(home):
    home.mkdir()
    paths = committed_capture_install(home / ".claude", script_contents=CAPTURE_SCRIPT.read_bytes())
    return home, {path.resolve(): path.read_bytes() for path in paths}


@cache
def check_default_capture_file(check, path):
    return check(path)


def run_hook_in_process(stdin_text):
    default_env = GIT_ENV == DEFAULT_HOOK_ENV
    env = GIT_ENV.copy()
    capture_files = {}
    if default_env and _capture_home is not None:
        home, capture_files = default_capture_install(_capture_home)
        env["HOME"] = str(home)
    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(sys, "stdin", StringIO(stdin_text)),
        redirect_stdout(StringIO()) as stdout,
        redirect_stderr(StringIO()) as stderr,
    ):
        hook = default_hook() if capture_files else fresh_hook()
        hook.git_reads.runs_configured_program.cache_clear()
        hook.git_reads.fires_program_in_repo.cache_clear()
        check = hook.capture_calls.is_committed_unchanged

        @cache
        def check_installed_file(path):
            if path in capture_files and path.is_file() and path.read_bytes() == capture_files[path]:
                return check_default_capture_file(check, path)
            return check(path)

        with patch.object(hook.capture_calls, "is_committed_unchanged", check_installed_file):
            status = hook.main()
    return subprocess.CompletedProcess([str(HOOK)], status, stdout.getvalue(), stderr.getvalue())


def git(repo, *arguments, **env_overrides):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "maintenance.auto=false", *arguments],
        check=True, capture_output=True, env={**GIT_ENV, **env_overrides},
    )


def copy_repo_template(destination, template, prepare):
    if not template.exists():
        prepare(template)
    shutil.copytree(template, destination)
    return destination


def git_repo(tmp_path):
    return copy_repo_template(tmp_path / "repo", tmp_path.parent / "evidence-empty-repo", init_repo)


def init_repo(repo):
    repo.mkdir()
    git(repo, "init", "-q", "--template=")
    (repo / ".git" / "hooks").mkdir()


def deny_reason(result):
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
    records = [*(records or default_run_records()), *capture_records_for_typed_entries()]
    return check_commit_as_written(tmp_path, records, command=command, is_stamped=is_stamped, **payload_fields)


def default_run_records():
    return [prompt_record("Units: 1. block a commit"), checklist_write_record()]


def check_commit_as_written(tmp_path, records=None, command=COMMIT, is_stamped=True, **payload_fields):
    records = records or default_run_records()
    transcript_path = write_agent_transcript(tmp_path, records, is_stamped)
    payload_fields.setdefault("cwd", str(tmp_path))
    return deny_reason(run_hook_in_process(json.dumps(payload(command, transcript_path, **payload_fields))))


def red_entry(header_stamp, body):
    return f"=== RED {header_stamp} ===\npytest tests/test_parser.py\n{body}"


# The `date` command's default output, as an agent appends it.
def date_stamp(moment):
    return moment.strftime("%a %b %d %H:%M:%S %z %Y")


PAST_STAMP = "Mon Nov 16 11:18:55 -03 2026"


def possible_commit_reason(tmp_path, command, **payload_fields):
    reason = check_commit(tmp_path, command=command, **payload_fields)

    assert reason is not None
    assert str(EVIDENCE) in reason
    return reason


def load_hook_module():
    spec = importlib.util.spec_from_file_location("check_tdd_green_coder_commit_evidence", HOOK)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the hook from {HOOK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The executable shims husky 9 writes to .husky/_; none is
# post-index-change, the one hook a git read can fire.
HUSKY_HOOK_NAMES = (
    "applypatch-msg", "commit-msg", "post-applypatch", "post-checkout", "post-commit", "post-merge",
    "post-rewrite", "pre-applypatch", "pre-auto-gc", "pre-commit", "pre-merge-commit", "pre-push",
    "pre-rebase", "prepare-commit-msg",
)


def husky_repo(tmp_path, extra_hooks=()):
    template = tmp_path.parent / "-".join(("husky-repo", *extra_hooks))
    return copy_repo_template(tmp_path / "repo", template, lambda repo: prepare_husky_repo(repo, extra_hooks))


def prepare_husky_repo(repo, extra_hooks):
    init_repo(repo)
    hooks = repo / ".husky" / "_"
    hooks.mkdir(parents=True)
    for name in (*HUSKY_HOOK_NAMES, *extra_hooks):
        hook = hooks / name
        hook.write_text('#!/usr/bin/env sh\n. "$(dirname "$0")/h"\n', encoding="utf-8")
        hook.chmod(0o755)
    git(repo, "config", "core.hooksPath", ".husky/_")


def commit_all(repo, message):
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", message)


def frontmatter_pretooluse_command(agent_file=AGENT_FILE):
    frontmatter = agent_file.read_text(encoding="utf-8").split("---\n")[1]
    match = re.search(
        r"^  PreToolUse:\n +- matcher: \"?Bash\"?\n(?:^ {4,}.*\n)*?^ +command: \"(.+)\"$",
        frontmatter,
        re.MULTILINE,
    )
    assert match, f"{agent_file.name} frontmatter wires no hooks: PreToolUse: Bash command"
    return match.group(1)


CAPTURE_SCRIPT = HOOKS_DIR.parent / "scripts" / "capture-tdd-evidence.py"


ASSERTION_FAILURE_FILE = RAW_LOG_DIR / "assertion-failure-output.txt"
FAILING_TEST_COMMAND = f"cat {ASSERTION_FAILURE_FILE}; exit 1"


def capture_run_records(tool_use_id, kind, test_command):
    write_dated_file(ASSERTION_FAILURE_FILE, ASSERTION_FAILURE_OUTPUT)
    log_arguments = ["--log", str(RAW_LOG_DIR / f"{tool_use_id}.txt")] if kind == "RED" else []
    arguments = ["--label", RUN_LABEL, "--kind", kind, *log_arguments, "--", test_command]
    result = subprocess.run([sys.executable, str(CAPTURE_SCRIPT), *arguments], capture_output=True, text=True, check=False)
    command = " ".join([CAPTURE_SCRIPT_CALL, *arguments[:-1], f"'{test_command}'"])
    output = result.stdout if result.returncode == 0 else f"Exit code {result.returncode}\n{result.stdout}"
    return bash_run_records(tool_use_id, command, output, is_error=result.returncode != 0)


RUN_RECORDS_START = default_run_records()


def committed_capture_install(root, *, script_contents=b"print('appended the entry')\n"):
    script = root / "scripts" / "capture-tdd-evidence.py"
    stamp_source = root / "hooks" / "lib" / "tdd_evidence_stamp.py"
    script.parent.mkdir(parents=True)
    stamp_source.parent.mkdir(parents=True)
    script.write_bytes(script_contents)
    stamp_source.write_text(STAMP_LIB_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    git(root, "init", "-q", "--template=")
    git(root, "add", "scripts", "hooks")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t.t", "commit", "-qm", "add the capture install")
    return script, stamp_source


def home_capture_install(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setitem(GIT_ENV, "HOME", str(home))
    root = copy_repo_template(home / ".claude", tmp_path.parent / "evidence-capture-install", committed_capture_install)
    return root / "scripts" / "capture-tdd-evidence.py", root / "hooks" / "lib" / "tdd_evidence_stamp.py"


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


def codex_checklist_patch_records():
    patch = f"*** Begin Patch\n*** Add File: {CHECKLIST}\n+- [ ] Unit 1\n*** End Patch"
    return codex_exec_records("call_checklist", f"text(await tools.apply_patch({json.dumps(patch)}))\n", "Success.")


def check_codex_commit(tmp_path, records, command=COMMIT, **payload_fields):
    rollout = tmp_path / f"rollout-2026-11-29T10-00-00-{CODEX_THREAD_ID}.jsonl"
    rollout.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
    fields = {"cwd": str(tmp_path), "agent_id": CODEX_THREAD_ID, "turn_id": CODEX_TURN_ID, **payload_fields}
    return deny_reason(run_hook_in_process(json.dumps(payload(command, rollout, **fields))))


PYTEST_ERROR_SUMMARY = "=========================== 1 error in 0.12s ===========================\n"
PYTEST_COLLECTION_ERROR = "_____________________ ERROR collecting tests/test_parser.py _____________________\n"
JEST_SUMMARY = "Tests:       1 failed, 1 total\n"
JEST_SUITE_FAILURE = " FAIL  src/parser.test.ts\n  ● Test suite failed to run\n\n"
VITEST_SUMMARY = " Test Files  1 failed (1)\n      Tests  1 failed (1)\n"
GO_SUMMARY = "FAIL\nFAIL\texample.com/parser\t0.003s\n"
NODE_SUMMARY = "ℹ tests 1\nℹ pass 0\nℹ fail 1\n"
BATS_SUMMARY = "1 test, 1 failure\n"
SHELL_SUMMARY = "0 passed, 1 failed\n"


EARLY_FAILURES = {
    ("pytest", "import"): (
        PYTEST_COLLECTION_ERROR + "ImportError while importing test module '/repo/tests/test_parser.py'.\n"
        "E   ModuleNotFoundError: No module named 'parser'\n" + PYTEST_ERROR_SUMMARY
    ),
    ("pytest -q", "import"): (
        "\n==================================== ERRORS ====================================\n"
        "_______________________ ERROR collecting tests/test_x.py _______________________\n"
        "ImportError while importing test module '/repo/tests/test_x.py'.\n"
        "E   ModuleNotFoundError: No module named 'x'\n"
        "=========================== short test summary info ============================\n"
        "ERROR tests/test_x.py\n"
        "!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!\n"
        "1 error in 0.12s\n"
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


RED_COMMIT_SUBJECT = "-m 'test(parser): pin negative amounts against a stub'"
CO_AUTHOR_MESSAGE = "-m 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'"


def red_commit(paths, messages):
    return f"git diff --cached --quiet && git add {paths} && git commit {RED_COMMIT_SUBJECT} {messages} {CO_AUTHOR_MESSAGE}"


def red_commit_repo(tmp_path, stub_written_at=0.0):
    repo = copy_repo_template(tmp_path / "repo", tmp_path.parent / "evidence-red-repo", prepare_red_commit_repo)
    os.utime(repo / "parser.py", (stub_written_at, stub_written_at))
    return repo


def prepare_red_commit_repo(repo):
    init_repo(repo)
    (repo / "tests").mkdir()
    write_dated_file(repo / "tests" / "test_parser.py", "def test_should_parse_a_negative_amount(): ...\n")
    write_dated_file(repo / "parser.py", "def parse_amount(text):\n    return None\n")


ENTRY_LOG_DIGEST = re.compile(r"^log-sha256: ([0-9a-f]{64})$", re.MULTILINE)


def recorded_log_digest(entry):
    match = ENTRY_LOG_DIGEST.search(entry)
    assert match is not None, f"entry records no log digest: {entry!r}"
    return match.group(1)


FILE_EDIT_TOOLS = ["Write", "Edit", "MultiEdit", "NotebookEdit"]
