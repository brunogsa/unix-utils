import hashlib
import importlib.util
import io
import json
import os
import shlex
import subprocess
import sys
from importlib import import_module
from pathlib import Path

import pytest

HOOK_PATH = Path(__file__).resolve().parents[1] / "check-tdd-green-coder-commit-evidence.py"


def load_hook():
    spec = importlib.util.spec_from_file_location("check-tdd-green-coder-commit-evidence", HOOK_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def stock_hook():
    return load_hook()


@pytest.fixture
def hook(monkeypatch):
    hooks_dir = HOOK_PATH.parent
    stock_hooks_dir = HOOK_PATH.resolve().parent
    assert hooks_dir in (stock_hooks_dir, stock_hooks_dir / "mutants")
    monkeypatch.syspath_prepend(str(hooks_dir))
    tdd_commit_evidence = import_module("lib.tdd_commit_evidence")

    package_file = Path("lib/tdd_commit_evidence/__init__.py")
    loaded_package_file = tdd_commit_evidence.__file__
    assert loaded_package_file is not None
    assert Path(loaded_package_file).samefile(hooks_dir / package_file)
    package_key = "_tdd_commit_evidence_" + hashlib.sha256(os.fsencode(stock_hooks_dir / package_file)).hexdigest()
    monkeypatch.setitem(sys.modules, package_key, tdd_commit_evidence)
    module = load_hook()

    assert module.evidence_checks is tdd_commit_evidence
    component_modules = (
        "lib.tdd_commit_evidence.capture_calls",
        "lib.tdd_commit_evidence.captured_evidence",
        "lib.tdd_commit_evidence.command_screen",
        "lib.tdd_commit_evidence.commit_paths",
        "lib.tdd_commit_evidence.evidence_entries",
        "lib.tdd_commit_evidence.git_reads",
        "lib.tdd_commit_evidence.shell_words",
    )
    for component_name in component_modules:
        component = import_module(component_name)
        assert getattr(module, component_name.rsplit(".", 1)[-1]) is component
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")
    assert module.command_screen.split_xargs_options is script_operands.split_xargs_options
    return module


@pytest.mark.parametrize("agent_type", ["tdd-green-coder", "tdd-red-verifier"])
def test_a_check_failure_produces_a_denial_with_the_error(hook, monkeypatch, capsys, agent_type):
    def fail(*_):
        raise OSError("evidence file unreadable")

    payload = {"agent_type": agent_type, "tool_name": "Bash", "tool_input": {"command": "git commit"}}
    monkeypatch.setattr(hook, "get_commit_problem", fail)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert "OSError: evidence file unreadable" in output["permissionDecisionReason"]


def test_gated_calls_ignore_payloads_without_a_command(hook, monkeypatch, capsys):
    payload = {"agent_type": "tdd-green-coder", "tool_name": "Bash", "tool_input": {"command": 7}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    assert capsys.readouterr().out == ""


def set_green_coder_bash_input(monkeypatch, cwd, command):
    payload = {
        "agent_type": "tdd-green-coder",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(cwd),
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))


@pytest.mark.parametrize("command", [
    "rg 'git commit' notes.md", "pytest tests/test_parser.py", "ls -a | xargs -n1 head foo/config",
])
def test_does_not_require_commit_evidence_for_reading_notes_or_running_tests(
    hook, tmp_path, monkeypatch, capsys, command,
):
    set_green_coder_bash_input(monkeypatch, tmp_path, command)

    assert hook.main() == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("changes_directory", [False, True], ids=["call-directory", "explicit-directory"])
def test_does_not_require_commit_evidence_for_a_script_that_prints_a_preview(
    hook, tmp_path, monkeypatch, capsys, changes_directory,
):
    directory = tmp_path
    command = "sh ./preview.sh"
    if changes_directory:
        directory = tmp_path / "reports"
        directory.mkdir()
        command = f"cd {shlex.quote(str(directory))} && {command}"
    (directory / "preview.sh").write_text("printf 'preview ready\\n'\n", encoding="utf-8")
    set_green_coder_bash_input(monkeypatch, tmp_path, command)

    assert hook.main() == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "command",
    [
        pytest.param("git status --short", id="status"),
        pytest.param(
            "git diff --cached --quiet && git add notes.md && git commit -m 'docs: update notes'",
            id="prose-only-commit",
        ),
    ],
)
def test_git_status_and_prose_updates_do_not_need_evidence_in_the_call_checkout(
    hook, tmp_path, monkeypatch, capsys, command,
):
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    subprocess.run(["git", "init", "-q", "--template=", str(tmp_path)], check=True)
    (tmp_path / "notes.md").write_text("Release notes\n", encoding="utf-8")
    set_green_coder_bash_input(monkeypatch, tmp_path, command)

    assert hook.main() == 0
    assert capsys.readouterr().out == ""


def test_capture_screen_denial_explains_why_the_capture_must_run_alone(hook, monkeypatch, capsys):
    payload = {"agent_type": "tdd-green-coder", "tool_name": "Bash", "tool_input": {"command": "capture"}}
    monkeypatch.setattr(hook.capture_calls, "runs_capture_in_pipe_or_chain", lambda _: True)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["permissionDecision"] == "deny"
    assert output["permissionDecisionReason"] == hook.capture_calls.CAPTURE_IN_PIPE_OR_CHAIN_PROBLEM


def test_loads_each_checkouts_own_package_and_reuses_it(stock_hook, tmp_path, monkeypatch):
    packages = []
    try:
        for checkout_name in ("committed", "working"):
            checkout = tmp_path / checkout_name
            package_dir = checkout / "lib" / "tdd_commit_evidence"
            package_dir.mkdir(parents=True)
            (package_dir / "__init__.py").write_text(f"CHECKOUT = {checkout_name!r}\n")
            monkeypatch.setattr(stock_hook, "__file__", str(checkout / "check-tdd-green-coder-commit-evidence.py"))

            package = stock_hook.load_evidence_package()
            packages.append(package)

            assert getattr(package, "CHECKOUT") == checkout_name
            assert stock_hook.load_evidence_package() is package

        assert packages[0] is not packages[1]
    finally:
        for package in packages:
            sys.modules.pop(package.__name__, None)


def test_reports_the_package_path_when_python_cannot_load_it(stock_hook, tmp_path, monkeypatch):
    monkeypatch.setattr(stock_hook, "__file__", str(tmp_path / "check-tdd-green-coder-commit-evidence.py"))
    monkeypatch.setattr(stock_hook.importlib.util, "spec_from_file_location", lambda *_: None)

    with pytest.raises(ImportError, match="cannot load commit evidence checks from") as failure:
        stock_hook.load_evidence_package()

    assert str(tmp_path / "lib" / "tdd_commit_evidence" / "__init__.py") in str(failure.value)


@pytest.mark.parametrize(
    ("tool", "field"),
    [("Write", "file_path"), ("Edit", "file_path"), ("NotebookEdit", "notebook_path")],
)
def test_reads_the_path_from_the_edit_tools_own_field(hook, tool, field):
    payload = {"tool_name": tool, "tool_input": {field: "report.txt"}}

    assert hook.get_edited_paths(payload) == ["report.txt"]


@pytest.mark.parametrize(
    ("entries", "problem"),
    [
        ("=== GREEN 2000-01-01T00:00:01Z ===\nexit: 0\n", "holds no === RED"),
        ("=== RED 2000-01-01T00:00:00Z ===\nexit: 0\n", "holds no non-zero"),
        ("=== NEVER-RED 2000-01-01T00:00:00Z ===\nexit: 0\n", "holds no GREEN entry"),
        (
            "=== RED 2000-01-01T00:00:00Z ===\nexit: 1\n=== GREEN 2000-01-01T00:00:01Z ===\nexit: 1\n",
            "records exit 1, so its run did not pass",
        ),
    ],
)
def test_names_the_problem_in_an_incomplete_or_failing_evidence_attempt(hook, tmp_path, entries, problem):
    evidence = tmp_path / "test-evidence.txt"
    evidence.write_text(entries)

    result = hook.get_evidence_problem(evidence, "git commit", str(tmp_path))

    assert result is not None
    assert str(evidence) in result
    assert problem in result


def test_never_red_evidence_allows_a_commit_that_stages_only_tests(hook, tmp_path):
    evidence = tmp_path / "test-evidence.txt"
    evidence.write_text(
        "=== NEVER-RED 2000-01-01T00:00:00Z ===\nexit: 0\n"
        "=== GREEN 2000-01-01T00:00:01Z ===\nexit: 0\n"
    )
    command = "git diff --cached --quiet && git add tests/test_parser.py && git commit -m 'test: check blank rows'"

    assert hook.get_evidence_problem(evidence, command, str(tmp_path)) is None


def test_never_red_evidence_denies_a_commit_that_stages_production_code(hook, tmp_path):
    evidence = tmp_path / "test-evidence.txt"
    evidence.write_text(
        "=== NEVER-RED 2000-01-01T00:00:00Z ===\nexit: 0\n"
        "=== GREEN 2000-01-01T00:00:01Z ===\nexit: 0\n"
    )
    command = "git diff --cached --quiet && git add parser.py && git commit -m 'fix: handle blank rows'"

    result = hook.get_evidence_problem(evidence, command, str(tmp_path))

    assert result is not None
    assert str(evidence) in result
    assert "stages parser.py, which is no test file" in result


@pytest.fixture
def screen_commit(hook, tmp_path, monkeypatch, capsys):
    def screen(records, transcript_key, **payload_fields):
        transcript = tmp_path / "agent.jsonl"
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))
        payload = {
            "agent_type": "tdd-green-coder",
            "tool_name": "Bash",
            "tool_input": {"command": "git commit -m 'test: check blank rows'"},
            "cwd": str(tmp_path),
            transcript_key: str(transcript),
            **payload_fields,
        }
        monkeypatch.setattr(hook, "EVIDENCE_PATH", str(tmp_path / "tdd-green-coder_evidences_{label}.txt"))
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

        assert hook.main() == 0
        output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert output["permissionDecision"] == "deny"
        return output["permissionDecisionReason"]

    return screen


def checklist_write(*labels):
    return {
        "type": "assistant",
        "message": {
            "content": [
                {
                    "type": "tool_use", "name": "Write",
                    "input": {"file_path": f"/tmp/tdd-green-coder_substeps_{label}.md"},
                }
                for label in labels
            ],
        },
    }


def test_reports_the_missing_evidence_file_for_a_claude_agent(screen_commit):
    reason = screen_commit([checklist_write("blank-rows")], "agent_transcript_path")

    assert "tdd-green-coder_evidences_blank-rows.txt does not exist" in reason


def test_denies_a_commit_when_no_run_label_can_be_found_in_the_transcript(screen_commit):
    reason = screen_commit([], "agent_transcript_path")

    assert "no Write or Edit of this run created its checklist or evidence file, so its run label is unknown" in reason


def codex_checklist_write():
    patch = "*** Begin Patch\n*** Add File: /tmp/tdd-green-coder_substeps_blank-rows.md\n+Check blank rows\n*** End Patch"
    return {
        "type": "response_item",
        "payload": {
            "type": "custom_tool_call", "name": "exec", "call_id": "create-checklist",
            "input": f"text(await tools.apply_patch({json.dumps(patch)}));",
        },
    }


def test_reports_the_missing_evidence_file_for_a_codex_agent(screen_commit):
    reason = screen_commit([codex_checklist_write()], "transcript_path", turn_id="blank-rows")

    assert "tdd-green-coder_evidences_blank-rows.txt does not exist" in reason


def test_lists_evidence_paths_in_label_order_when_one_agent_writes_two_checklists(screen_commit, tmp_path):
    reason = screen_commit([checklist_write("headers", "blank-rows")], "agent_transcript_path")

    assert "file writes name 2 run labels" in reason
    blank_rows = tmp_path / "tdd-green-coder_evidences_blank-rows.txt"
    headers = tmp_path / "tdd-green-coder_evidences_headers.txt"
    assert f"({blank_rows}, {headers})" in reason


@pytest.mark.parametrize(
    ("command", "diagnostic"),
    [
        pytest.param("printf '%s' *", "in this call, a path part starting with a bare * or ?", id="bare-glob"),
        pytest.param("export PREVIEW_MODE=short", "this call names `export`", id="environment-export"),
    ],
)
def test_ambiguous_shell_input_names_its_screen_before_the_missing_evidence(
    screen_commit, tmp_path, command, diagnostic,
):
    reason = screen_commit(
        [checklist_write("blank-rows")], "agent_transcript_path", tool_input={"command": command},
    )

    assert reason.startswith(diagnostic)
    missing_evidence = tmp_path / "tdd-green-coder_evidences_blank-rows.txt"
    assert f"; {missing_evidence} does not exist." in reason


@pytest.mark.parametrize(
    ("previous_run", "expected_problem"),
    [
        (True, "was last written before this run started"),
        (False, "matches no evidence-stamp line"),
    ],
    ids=["previous-run-file", "current-run-file-without-stamps"],
)
def test_checks_the_age_and_capture_of_a_complete_evidence_file(
    tmp_path, screen_commit, previous_run, expected_problem,
):
    record = {
        **checklist_write("blank-rows"),
        "timestamp": "2009-12-31T23:59:59Z",
    }
    evidence = tmp_path / "tdd-green-coder_evidences_blank-rows.txt"
    evidence.write_text(
        "=== RED 2009-12-31T23:59:59Z ===\nexit: 1\n"
        "=== GREEN 2010-01-01T00:00:00Z ===\nexit: 0\n",
        encoding="utf-8",
    )
    if previous_run:
        os.utime(evidence, (0, 0))

    reason = screen_commit([record], "agent_transcript_path")

    assert str(evidence) in reason
    assert expected_problem in reason


def test_unstamped_never_red_evidence_is_reported_after_validating_the_staged_tests(
    tmp_path, screen_commit,
):
    evidence = tmp_path / "tdd-green-coder_evidences_blank-rows.txt"
    evidence.write_text(
        "=== NEVER-RED 2009-12-31T23:59:59Z covers existing behavior ===\nexit: 0\n"
        "=== GREEN 2010-01-01T00:00:00Z ===\nexit: 0\n",
        encoding="utf-8",
    )
    test_file = tmp_path / "test_parser.py"
    test_file.write_text("def test_reads_integer(): ...\n", encoding="utf-8")
    command = "git diff --cached --quiet && git add test_parser.py && git commit -m 'test: read an integer'"
    record = {**checklist_write("blank-rows"), "timestamp": "2009-12-31T23:59:59Z"}

    reason = screen_commit([record], "agent_transcript_path", tool_input={"command": command})

    assert str(evidence) in reason
    assert "matches no evidence-stamp line" in reason


def test_unstamped_codex_evidence_includes_process_polling_guidance(tmp_path, screen_commit):
    record = {**codex_checklist_write(), "timestamp": "2009-12-31T23:59:59Z"}
    evidence = tmp_path / "tdd-green-coder_evidences_blank-rows.txt"
    evidence.write_text("=== RED 2010-01-01T00:00:00Z ===\nexit: 1\n", encoding="utf-8")

    reason = screen_commit([record], "transcript_path", turn_id="blank-rows")

    assert "matches no evidence-stamp line" in reason
    assert "If Codex yields an outer cell ID" in reason


@pytest.fixture
def red_capture(hook, tmp_path, monkeypatch):
    raw_log = tmp_path / "red.txt"
    output = (
        "E       AssertionError: assert None == 1\n"
        "FAILED tests/test_parser.py::test_reads_integer - AssertionError\n"
        "============================== 1 failed in 0.05s ===============================\n"
    )
    raw_log.write_text(output, encoding="utf-8")
    os.utime(raw_log, (0, 0))

    log_digest = hashlib.sha256(output.encode()).hexdigest()
    entry = f"=== RED 2010-01-01T00:00:00Z ===\nlog-sha256: {log_digest}\nexit: 1\n{output}"
    evidence = tmp_path / "tdd-green-coder_evidences_blank-rows.txt"
    evidence.write_text(entry, encoding="utf-8")
    stamp_lib = hook.captured_evidence.stamp_lib
    stamp = stamp_lib.format_stamp_line("RED", stamp_lib.get_entry_digest(entry))
    capture_command = (
        f"{hook.capture_calls.CAPTURE_CALL} --label blank-rows --kind RED "
        f"--log {shlex.quote(str(raw_log))} -- pytest"
    )
    records = [
        {**checklist_write("blank-rows"), "timestamp": "2009-12-31T23:59:59Z"},
        {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "id": "red-capture", "input": {"command": capture_command}},
        ]}},
        {"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "red-capture", "content": stamp},
        ]}},
    ]
    monkeypatch.setattr(hook.capture_calls, "is_committed_unchanged", lambda _path: True)
    return evidence, raw_log, log_digest, records


def test_stamped_red_does_not_read_vouch_history(hook, red_capture, tmp_path, monkeypatch):
    evidence, _, _, records = red_capture
    captured_evidence = hook.captured_evidence
    history_reads = []
    monkeypatch.setattr(captured_evidence, "run_git", lambda *arguments: history_reads.append(arguments))
    monkeypatch.setenv(hook.red_proof.RED_PIN_DIR_ENV, str(tmp_path / "pins"))

    vouched_logs = captured_evidence.get_vouched_red_logs(evidence, records, "git commit", str(tmp_path))

    assert vouched_logs == {}
    assert history_reads == []


@pytest.mark.parametrize(
    ("has_raw_log", "expected_problem"),
    [
        pytest.param(False, "which cannot be read", id="missing-raw-output"),
        pytest.param(True, "this call's staged paths cannot be read", id="unstaged-red-commit"),
    ],
)
def test_current_red_evidence_requires_the_raw_output_and_explicit_test_paths(
    hook, red_capture, screen_commit, has_raw_log, expected_problem,
):
    evidence, raw_log, _, records = red_capture
    if not has_raw_log:
        raw_log.unlink()

    reason = screen_commit(records, "agent_transcript_path", agent_type=hook.red_proof.RED_VERIFIER_AGENT_TYPE)

    assert str(evidence) in reason
    assert expected_problem in reason, reason


def test_red_verifier_records_the_digest_and_path_of_its_validated_log(
    hook, tmp_path, monkeypatch, red_capture,
):
    _, raw_log, digest, records = red_capture
    transcript = tmp_path / "verifier.jsonl"
    transcript.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
    test_file = tmp_path / "test_parser.py"
    test_file.write_text("def test_reads_integer(): ...\n", encoding="utf-8")
    os.utime(test_file, (0, 0))
    monkeypatch.setattr(hook, "EVIDENCE_PATH", str(tmp_path / "tdd-green-coder_evidences_{label}.txt"))
    store_dir = tmp_path / "pins"
    monkeypatch.setenv(hook.red_proof.RED_PIN_DIR_ENV, str(store_dir))
    payload = {
        "agent_type": hook.red_proof.RED_VERIFIER_AGENT_TYPE,
        "agent_transcript_path": str(transcript),
    }
    command = (
        "git diff --cached --quiet && git add test_parser.py && git commit -m 'test: read an integer' "
        f"-m {shlex.quote(f'RED output: {raw_log}')} -m 'RED sha256: {digest}'"
    )

    reason = hook.get_run_problem(payload, command, str(tmp_path))

    assert reason is None, reason
    assert (store_dir / "red-pins.txt").read_text(encoding="utf-8") == f"{digest}\t{raw_log}\n"


@pytest.fixture
def run_hook(hook, monkeypatch, capsys):
    def run(payload):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        assert hook.main() == 0
        output = capsys.readouterr().out
        return json.loads(output) if output else None

    return run


def denial(reason):
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


@pytest.mark.parametrize("payload", [None, [], 7, "not an object", {"tool_name": "Write"}])
def test_non_agent_or_non_object_payloads_do_not_emit_a_decision(run_hook, payload):
    assert run_hook(payload) is None


@pytest.fixture
def pin_directory(hook, tmp_path, monkeypatch):
    store = tmp_path / "private-pins"
    store.mkdir()
    monkeypatch.setenv(hook.red_proof.RED_PIN_DIR_ENV, str(store))
    (tmp_path / "alias").symlink_to(store, target_is_directory=True)
    return tmp_path


@pytest.mark.parametrize("tool_name", ["Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch"])
@pytest.mark.parametrize("targets_pin_store", [True, False], ids=["private-store", "ordinary-file"])
def test_file_edit_screen_follows_the_call_directory_and_blocks_private_pin_writes(
    hook, run_hook, pin_directory, tool_name, targets_pin_store,
):
    path = "alias/red-pins.txt" if targets_pin_store else "notes.txt"
    if tool_name == "apply_patch":
        tool_input = {"command": f"*** Begin Patch\n*** Add File: {path}\n+proof\n*** End Patch"}
    else:
        field = "notebook_path" if tool_name == "NotebookEdit" else "file_path"
        tool_input = {field: path}
    payload = {
        "agent_type": "tdd-green-coder", "tool_name": tool_name,
        "tool_input": tool_input, "cwd": str(pin_directory),
    }
    expected = denial(hook.red_proof.RED_PIN_STORE_WRITE_PROBLEM) if targets_pin_store else None

    assert run_hook(payload) == expected


@pytest.mark.parametrize("tool_input", [None, {}, {"file_path": 7}])
def test_unreadable_file_edits_are_denied(hook, run_hook, tool_input):
    payload = {"agent_type": "tdd-green-coder", "tool_name": "Write", "tool_input": tool_input}

    assert run_hook(payload) == denial(hook.red_proof.RED_PIN_STORE_WRITE_PROBLEM)


def test_shell_cannot_name_the_private_pin_store(hook, run_hook, pin_directory):
    command = f"cat {pin_directory / 'private-pins' / 'red-pins.txt'}"
    payload = {"agent_type": "tdd-red-verifier", "tool_name": "Bash", "tool_input": {"command": command}}

    assert run_hook(payload) == denial(hook.red_proof.RED_PIN_STORE_PROBLEM)


def test_invalid_shell_input_does_not_crash_the_gate(run_hook):
    payload = {"agent_type": "tdd-green-coder", "tool_name": "Bash", "tool_input": []}

    assert run_hook(payload) is None


def test_file_edit_does_not_treat_non_string_cwd_as_a_path(run_hook):
    payload = {
        "agent_type": "tdd-green-coder", "tool_name": "Write", "cwd": 7,
        "tool_input": {"file_path": "notes.txt"},
    }

    assert run_hook(payload) is None


@pytest.mark.parametrize("agent_id", [None, "../other-run", 7])
def test_agent_transcript_rejects_missing_or_unsafe_agent_ids(hook, tmp_path, agent_id):
    payload = {"transcript_path": str(tmp_path / "session.jsonl"), "agent_id": agent_id}

    assert hook.get_agent_transcript_path(payload) is None


def test_agent_transcript_uses_the_session_subdirectory(hook, tmp_path):
    payload = {"transcript_path": str(tmp_path / "session.jsonl"), "agent_id": "agent-17"}

    assert hook.get_agent_transcript_path(payload) == tmp_path / "session" / "subagents" / "agent-agent-17.jsonl"


def test_non_string_explicit_transcript_path_falls_back_to_the_session(hook, tmp_path):
    payload = {
        "agent_transcript_path": 7, "transcript_path": str(tmp_path / "session.jsonl"), "agent_id": "17",
    }

    assert hook.get_agent_transcript_path(payload) == tmp_path / "session" / "subagents" / "agent-17.jsonl"


@pytest.mark.parametrize("block", [
    {"type": "text", "name": "Write", "input": {"file_path": "/tmp/tdd-green-coder_substeps_other.md"}},
    {"type": "tool_use", "name": "Read", "input": {"file_path": "/tmp/tdd-green-coder_substeps_other.md"}},
    {"type": "tool_use", "name": "Write", "input": "missing object"},
    {"type": "tool_use", "name": "Write", "input": {}},
    {"type": "tool_use", "name": "Write", "input": {"file_path": "notes.md"}},
])
def test_run_label_ignores_non_writes_or_unrelated_paths(hook, block):
    assert hook.get_written_label(block) is None


def test_green_step_refuses_its_own_red_capture(hook, red_capture):
    evidence, _, _, records = red_capture

    assert hook.get_green_step_problem(evidence, records) == (
        f"this run captured its own RED or NEVER-RED entry in {evidence}, but RED belongs to "
        "tdd-red-verifier: the GREEN step runs only after the verifier's RED commit and captures GREEN alone"
    )


def test_green_step_requires_a_closing_green_after_the_latest_red(hook, red_capture):
    evidence, _, _, _ = red_capture

    assert hook.get_green_step_problem(evidence, []) == (
        f"{evidence} holds no GREEN entry after its latest RED entry, and only "
        "tdd-red-verifier makes the RED commit; capture GREEN before committing"
    )


def test_green_step_accepts_a_closing_green_even_with_malformed_output_bytes(hook, red_capture):
    evidence, _, _, _ = red_capture
    evidence.write_bytes(evidence.read_bytes() + b"=== GREEN 2010-01-01T00:00:01Z ===\nexit: 0\n\xff\n")

    assert hook.get_green_step_problem(evidence, []) is None


def test_evidence_reader_accepts_a_valid_red_with_malformed_output_bytes(hook, red_capture):
    evidence, _, _, _ = red_capture
    evidence.write_bytes(evidence.read_bytes() + b"\xff\n")

    assert hook.get_evidence_problem(evidence, "git commit", None) is None


@pytest.mark.parametrize("kind", ["RED", "GREEN"])
def test_malformed_proof_headers_are_rejected_even_in_an_ascii_runtime(hook, tmp_path, kind):
    evidence = tmp_path / "evidence.txt"
    if kind == "RED":
        evidence.write_text("=== REDé 2010-01-01T00:00:00Z ===\nexit: 1\n", encoding="utf-8")
        parent_problem = hook.get_evidence_problem(evidence, "git commit", None)
        expected = f"{evidence} holds no === RED <timestamp> === entry"
    else:
        evidence.write_text(
            "=== RED 2010-01-01T00:00:00Z ===\nexit: 1\n"
            "=== GREENé 2010-01-01T00:00:01Z ===\nexit: 0\n", encoding="utf-8",
        )
        parent_problem = hook.get_green_step_problem(evidence, [])
        expected = (
            f"{evidence} holds no GREEN entry after its latest RED entry, and only "
            "tdd-red-verifier makes the RED commit; capture GREEN before committing"
        )
    assert parent_problem == expected
    child_code = """
import codecs
import importlib.util
import json
import locale
import sys
from pathlib import Path

assert codecs.lookup(locale.getpreferredencoding(False)).name == "ascii"
spec = importlib.util.spec_from_file_location("check-tdd-green-coder-commit-evidence", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
evidence = Path(sys.argv[2])
if sys.argv[3] == "RED":
    problem = module.get_evidence_problem(evidence, "git commit", None)
else:
    problem = module.get_green_step_problem(evidence, [])
print(json.dumps(problem))
"""
    result = subprocess.run(
        [sys.executable, "-X", "utf8=0", "-c", child_code, str(HOOK_PATH), str(evidence), kind],
        env={**os.environ, "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"},
        capture_output=True, text=True, encoding="utf-8", check=True,
    )

    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize(("vendor", "trailer"), [
    ("claude", "Co-Authored-By: Claude <model> <version> <noreply@anthropic.com>"),
    ("codex", "Co-Authored-By: Codex <model> <version> <noreply@openai.com>"),
])
def test_missing_evidence_guidance_names_the_callers_attribution_trailer(hook, vendor, trailer):
    assert trailer in hook.get_prose_guidance(vendor)


def test_prose_commit_guidance_gives_a_shell_command_with_valid_git_options(hook):
    guidance = hook.get_prose_guidance("claude")

    assert "`git diff --cached --quiet && git add <paths> && git commit -m <message>`" in guidance
    assert "literal .md or .txt file" in guidance.lower()
    assert "-m or --message" in guidance
    assert "-q" in guidance
    assert "no pathspec after git commit" in guidance.lower()


def test_plain_search_does_not_introduce_a_name_that_is_exported_in_the_environment(hook, monkeypatch):
    monkeypatch.setenv("XX", "present")
    package_path = HOOK_PATH.resolve().parent / "lib" / "tdd_commit_evidence" / "__init__.py"
    package_name = "_tdd_commit_evidence_" + hashlib.sha256(os.fsencode(package_path)).hexdigest()
    existing_names = set(sys.modules)
    with monkeypatch.context() as isolated:
        for name in existing_names:
            if name == package_name or name.startswith(package_name + "."):
                isolated.delitem(sys.modules, name)
        try:
            fresh_hook = load_hook()
            assert fresh_hook.is_possible_commit("grep commit notes.md", None) is False
        finally:
            new_submodules = [
                name for name in sys.modules if name not in existing_names and name.startswith(package_name + ".")
            ]
            for name in new_submodules:
                sys.modules.pop(name)


@pytest.mark.parametrize("path", [None, 7, ""])
def test_codex_transcript_requires_a_nonempty_string_path(hook, path):
    assert hook.get_run_records({"turn_id": "turn-1", "transcript_path": path}) == []


def test_verifier_does_not_bind_its_label_from_an_unrelated_file_write(hook, red_capture):
    _, _, _, records = red_capture
    records[0]["message"]["content"][0]["input"]["file_path"] = "/tmp/tdd-green-coder_substeps_unrelated.md"

    assert hook.get_run_labels({"agent_type": "tdd-red-verifier"}, records) == ["blank-rows"]


def test_green_coder_cannot_commit_tests_with_its_own_red_capture(hook, tmp_path, monkeypatch, red_capture):
    evidence, raw_log, digest, records = red_capture
    transcript = tmp_path / "green-agent.jsonl"
    transcript.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
    test_file = tmp_path / "test_parser.py"
    test_file.write_text("def test_reads_integer(): ...\n", encoding="utf-8")
    os.utime(test_file, (0, 0))
    monkeypatch.setattr(hook, "EVIDENCE_PATH", str(evidence).replace("blank-rows", "{label}"))
    pin_store = tmp_path / "pins"
    monkeypatch.setenv(hook.red_proof.RED_PIN_DIR_ENV, str(pin_store))
    command = (
        "git diff --cached --quiet && git add test_parser.py && git commit -m 'test: read an integer' "
        f"-m 'RED output: {raw_log}' -m 'RED sha256: {digest}'"
    )
    payload = {"agent_type": "tdd-green-coder", "agent_transcript_path": str(transcript)}

    assert hook.get_run_problem(payload, command, str(tmp_path)) == (
        f"this run captured its own RED or NEVER-RED entry in {evidence}, but RED belongs to "
        "tdd-red-verifier: the GREEN step runs only after the verifier's RED commit and captures GREEN alone"
    )
    assert not (pin_store / "red-pins.txt").exists()


@pytest.mark.parametrize("command", ['gi""t com""mit', "g'i't c'o'mmit"])
def test_commit_screen_recognizes_quoted_shell_words(hook, tmp_path, command):
    assert hook.is_possible_commit(command, str(tmp_path)) is True


def test_commit_screen_does_not_ignore_commit_words_in_a_heredoc(hook, tmp_path):
    command = "cat <<'EOF'\ngit commit\nEOF"

    assert hook.is_possible_commit(command, str(tmp_path))


@pytest.mark.parametrize("command", [
    "cd /other; sh ./preview.sh",
    'c"d" /other; sh ./preview.sh',
    "cat <<'EOF'\ncd /other\nEOF\nsh ./preview.sh",
])
def test_relative_script_requires_evidence_after_an_unplaced_directory_change(hook, tmp_path, command):
    (tmp_path / "preview.sh").write_text("printf 'preview ready\\n'\n", encoding="utf-8")

    assert hook.is_possible_commit(command, str(tmp_path))


def test_non_string_call_directory_does_not_prevent_a_safe_preview(hook, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "preview.sh").write_text("printf 'preview ready\\n'\n", encoding="utf-8")

    assert hook.get_screened_problem({"cwd": 7}, "sh ./preview.sh") is None


def test_missing_transcript_never_reads_a_file_named_none(hook, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "None").write_text(json.dumps(checklist_write("unrelated")) + "\n", encoding="utf-8")

    assert hook.get_run_records({"agent_type": "tdd-green-coder"}) == []


def test_pin_store_screen_failure_denies_the_shell_call(hook, run_hook, monkeypatch):
    def unreadable_store(_command):
        raise OSError("unreadable pin directory")

    monkeypatch.setattr(hook.red_proof, "names_red_pin_store", unreadable_store)
    payload = {
        "agent_type": "tdd-red-verifier", "tool_name": "Bash",
        "tool_input": {"command": "printf 'preview'"},
    }

    assert run_hook(payload) == denial(hook.red_proof.RED_PIN_STORE_PROBLEM)


def test_verifier_cannot_record_red_pins_before_its_commit_message_names_the_digest(
    hook, tmp_path, monkeypatch, red_capture,
):
    evidence, raw_log, digest, records = red_capture
    transcript = tmp_path / "verifier.jsonl"
    transcript.write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
    test_file = tmp_path / "test_parser.py"
    test_file.write_text("def test_reads_integer(): ...\n", encoding="utf-8")
    os.utime(test_file, (0, 0))
    monkeypatch.setattr(hook, "EVIDENCE_PATH", str(evidence).replace("blank-rows", "{label}"))
    store_dir = tmp_path / "pins"
    monkeypatch.setenv(hook.red_proof.RED_PIN_DIR_ENV, str(store_dir))
    payload = {"agent_type": "tdd-red-verifier", "agent_transcript_path": str(transcript)}
    command = (
        "git diff --cached --quiet && git add test_parser.py && git commit -m 'test: read an integer' "
        f"-m 'RED output: {raw_log}'"
    )

    reason = hook.get_run_problem(payload, command, str(tmp_path))

    assert reason is not None
    assert f"pins no sha256 of its raw log (RED sha256: {digest})" in reason
    assert not (store_dir / "red-pins.txt").exists()


def test_green_coder_can_find_the_verifiers_red_pin_in_the_repo_named_by_the_command(
    hook, tmp_path, monkeypatch, red_capture,
):
    evidence, raw_log, digest, records = red_capture
    transcript = tmp_path / "green-agent.jsonl"
    transcript.write_text(json.dumps(records[0]) + "\n", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    subprocess.run(["git", "-C", str(repo), "init", "-q", "--template="], check=True)
    test_file = repo / "test_parser.py"
    test_file.write_text("def test_reads_integer(): ...\n", encoding="utf-8")
    os.utime(test_file, (0, 0))
    subprocess.run(["git", "-C", str(repo), "add", "test_parser.py"], check=True)
    subprocess.run([
        "git", "-C", str(repo), "-c", "user.name=Verifier", "-c", "user.email=verifier@example.com",
        "commit", "-qm", "test: pin parser proof", "-m", f"RED output: {raw_log}\nRED sha256: {digest}",
    ], check=True)
    monkeypatch.setattr(hook, "EVIDENCE_PATH", str(evidence).replace("blank-rows", "{label}"))
    monkeypatch.setattr(hook.red_proof, "RAW_LOG_ROOT", tmp_path)
    monkeypatch.setenv(hook.red_proof.RED_PIN_DIR_ENV, str(tmp_path / "pins"))
    hook.red_proof.append_red_pins_or_raise([(digest, str(raw_log))])
    payload = {"agent_type": "tdd-green-coder", "agent_transcript_path": str(transcript)}
    command = (
        "git -C repo diff --cached --quiet && git -C repo add test_parser.py "
        "&& git -C repo commit -m 'test: read an integer' "
        f"-m 'RED output: {raw_log}'"
    )

    reason = hook.get_run_problem(payload, command, str(tmp_path))

    assert reason == (
        f"{evidence} holds no GREEN entry after its latest RED entry, and only "
        "tdd-red-verifier makes the RED commit; capture GREEN before committing"
    )
