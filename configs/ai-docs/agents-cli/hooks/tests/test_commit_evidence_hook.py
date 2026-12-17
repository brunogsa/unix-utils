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


@pytest.mark.parametrize("command", [
    "rg 'git commit' notes.md", "pytest tests/test_parser.py", "ls -a | xargs -n1 head foo/config",
])
def test_does_not_require_commit_evidence_for_reading_notes_or_running_tests(
    hook, tmp_path, monkeypatch, capsys, command,
):
    payload = {
        "agent_type": "tdd-green-coder",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(tmp_path),
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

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
    payload = {
        "agent_type": "tdd-green-coder",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(tmp_path),
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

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
    payload = {
        "agent_type": "tdd-green-coder",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(tmp_path),
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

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


def test_lists_each_label_when_one_agent_writes_two_checklists(screen_commit):
    reason = screen_commit([checklist_write("blank-rows", "headers")], "agent_transcript_path")

    assert "file writes name 2 run labels" in reason
    assert "tdd-green-coder_evidences_blank-rows.txt" in reason
    assert "tdd-green-coder_evidences_headers.txt" in reason


@pytest.mark.parametrize(
    ("command", "diagnostic"),
    [
        pytest.param("printf '%s' *", "in this call, a path part starting with a bare * or ?", id="bare-glob"),
        pytest.param("export PREVIEW_MODE=short", "this call names `export`", id="environment-export"),
    ],
)
def test_ambiguous_shell_input_names_its_screen_before_the_missing_evidence(
    screen_commit, command, diagnostic,
):
    reason = screen_commit(
        [checklist_write("blank-rows")], "agent_transcript_path", tool_input={"command": command},
    )

    assert "tdd-green-coder_evidences_blank-rows.txt does not exist" in reason
    assert reason.startswith(diagnostic)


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
