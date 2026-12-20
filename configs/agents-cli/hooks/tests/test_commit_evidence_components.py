from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
from shlex import split
from subprocess import CompletedProcess

import pytest

@pytest.fixture(autouse=True)
def hooks_import_path(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))


def test_capture_reader_keeps_text_blocks_in_transcript_order():
    capture_calls = import_module("lib.tdd_commit_evidence.capture_calls")
    timestamp = "2026-11-16T14:30:00Z"
    block = {"content": [{"text": "first"}, None, {"text": "second"}]}
    records = [{"type": "user", "message": {"content": [None, block]}, "timestamp": timestamp}]

    assert list(capture_calls.iter_content_blocks(records)) == [("user", block, timestamp)]
    assert capture_calls.get_result_text(block) == "first\nsecond"
    assert capture_calls.get_result_text({"content": 12}) == ""


def test_red_log_receipt_list_reports_the_missing_path():
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    problem = captured_evidence.get_unnamed_log_problem("git commit -m 'RED log: /tmp/one.txt'", [
        "/tmp/one.txt", "/tmp/two.txt",
    ])

    assert problem is not None and "(/tmp/two.txt)" in problem
    assert captured_evidence.get_unnamed_log_problem("git commit -m 'RED log: /tmp/one.txt'", ["/tmp/one.txt"]) is None


def test_verifier_pins_the_stamped_red_but_skips_the_later_unstamped_red(tmp_path, capture_records, monkeypatch):
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    support = import_module("tdd_commit_evidence_test_support")
    log_path = tmp_path / "parser-red.txt"
    records = capture_records(entry=support.RED_ENTRY, call_id="parser", command="pytest tests/test_parser.py", log_path=log_path)
    evidence = tmp_path / "evidence.md"
    typed_red = support.RED_ENTRY.replace("11:18:55", "11:19:35")
    evidence.write_text(support.RED_ENTRY + typed_red, encoding="utf-8")
    monkeypatch.setenv("AGENT_CLI_TDD_RED_PIN_DIR", str(tmp_path / "pins"))

    captured_evidence.record_verifier_stamped_red_pins(evidence, records)

    expected = (support.recorded_log_digest(support.RED_ENTRY), str(log_path))
    assert captured_evidence.red_proof.read_trusted_red_pins_or_empty() == {expected}


@pytest.mark.parametrize("same_run", [True, False], ids=["same-command", "different-command"])
def test_a_red_with_an_import_failure_is_replaced_only_by_an_assertion_failure_of_the_same_run(
    tmp_path, capture_records, same_run,
):
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    support = import_module("tdd_commit_evidence_test_support")
    early_output = support.EARLY_FAILURES["pytest", "import"]
    early_red = support.with_log_digest(support.RED_ENTRY_WITHOUT_LOG_DIGEST, early_output)
    assertion_red = support.with_log_digest(support.RED_ENTRY_WITHOUT_LOG_DIGEST.replace("11:18:55", "11:19:35"))
    early_log = support.write_dated_file(tmp_path / "early.txt", support.raw_log_text(early_red, early_output))
    assertion_log = support.write_dated_file(tmp_path / "assertion.txt", support.raw_log_text(assertion_red))
    first_command = "pytest tests/test_parser.py"
    second_command = first_command if same_run else "pytest tests/test_serializer.py"
    records = [
        *capture_records(entry=early_red, call_id="early", command=first_command, log_path=early_log),
        *capture_records(entry=assertion_red, call_id="assertion", command=second_command, log_path=assertion_log),
    ]
    entries = captured_evidence.get_entries(early_red + assertion_red)

    assert captured_evidence.get_superseded_red_entries(entries, records) == ({early_red} if same_run else set())


@pytest.mark.parametrize(("overlaps_red", "has_first_red", "malformed_prelude"), [
    pytest.param(True, True, False, id="while-last-red-running"),
    pytest.param(False, True, False, id="after-last-red-finished"),
    pytest.param(True, False, False, id="while-single-red-running"),
    pytest.param(True, True, True, id="with-malformed-utf8-prelude"),
])
def test_green_capture_waits_for_the_last_finishing_red_capture(
    tmp_path, capture_records, overlaps_red, has_first_red, malformed_prelude,
):
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    support = import_module("tdd_commit_evidence_test_support")
    first_launch, first_finish = capture_records(
        entry=support.RED_ENTRY, call_id="red-parser", command="pytest tests/test_parser.py"
    )
    later_red = support.RED_ENTRY.replace("11:18:55", "11:19:35")
    later_launch, later_finish = capture_records(
        entry=later_red, call_id="red-serializer", command="pytest tests/test_serializer.py"
    )
    green_launch, green_finish = capture_records(
        entry=support.GREEN_ENTRY, call_id="green", command="pytest tests/"
    )
    evidence = tmp_path / "evidence.md"
    first_red_text = support.RED_ENTRY if has_first_red else ""
    prelude = b"\xff\n" if malformed_prelude else b""
    evidence.write_bytes(prelude + (first_red_text + later_red + support.GREEN_ENTRY).encode("utf-8"))
    remaining_records = (
        [green_launch, later_finish, green_finish]
        if overlaps_red else [later_finish, green_launch, green_finish]
    )
    first_records = [first_launch, first_finish] if has_first_red else []
    records = [*first_records, later_launch, *remaining_records]

    problem = captured_evidence.get_stamp_problem(evidence, records, vendor="claude", vouched_logs={})

    if overlaps_red:
        assert problem == (
            f"{evidence}'s GREEN capture started before its RED or NEVER-RED capture finished; "
            "let the RED or NEVER-RED capture finish before launching its GREEN capture"
        )
    else:
        assert problem is None


@pytest.mark.parametrize(("launched_at", "is_accepted"), [
    pytest.param("2026-11-16T14:20:45Z", False, id="at-red-commit-time"),
    pytest.param("2026-11-16T14:20:46Z", True, id="after-red-commit-time"),
])
def test_green_capture_waits_for_the_red_commit_that_vouches_for_the_run(
    tmp_path, capture_records, launched_at, is_accepted,
):
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    support = import_module("tdd_commit_evidence_test_support")
    green_launch, green_finish = capture_records(
        entry=support.GREEN_ENTRY, call_id="green", command="pytest tests/test_parser.py"
    )
    green_launch["timestamp"] = launched_at
    red_finished_at = datetime(2026, 11, 16, 14, 20, 45, tzinfo=timezone.utc)
    vouched_logs = {
        support.RED_ENTRY: captured_evidence.red_proof.RedVouch(str(tmp_path / "parser-red.log"), red_finished_at),
    }
    evidence = tmp_path / "evidence.md"
    evidence.write_text(support.RED_ENTRY + support.GREEN_ENTRY, encoding="utf-8")

    problem = captured_evidence.get_stamp_problem(
        evidence, [green_launch, green_finish], vendor="claude", vouched_logs=vouched_logs,
    )

    if is_accepted:
        assert problem is None
    else:
        assert problem == (
            f"{evidence}'s GREEN capture started before its RED run finished at 2026-11-16T14:20:45+00:00, "
            "the later of the RED entry's header time and the RED commit date of the run tdd-red-verifier "
            "captured; launch the GREEN capture after both"
        )


def test_red_entry_uses_the_last_digest_before_its_copied_output():
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    expected_digest = "b" * 64
    entry = (
        "pytest tests/test_parser.py\n"
        f"log-sha256: {'a' * 64}\n"
        f"log-sha256: {expected_digest}\n"
        "exit: 1\n"
        f"log-sha256: {'c' * 64}\n"
    )

    assert captured_evidence.get_recorded_log_digest(entry) == expected_digest


def test_red_entry_without_a_digest_before_its_output_has_no_recorded_digest():
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    entry = f"pytest tests/test_parser.py\nexit: 1\nlog-sha256: {'c' * 64}\n"

    assert captured_evidence.get_recorded_log_digest(entry) is None


def test_search_arguments_are_data_only_for_a_single_plain_search():
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")

    assert command_screen.is_plain_search("rg 'git commit' notes.md") is True
    assert command_screen.is_plain_search("printf 'git commit' && rg 'git commit' notes.md") is False


@pytest.mark.parametrize(("content", "expected"), [
    pytest.param("echo café\n".encode(), "echo café\n", id="utf8-script"),
    pytest.param(b"echo caf\xff\n", "echo caf\ufffd\n", id="invalid-utf8-byte"),
    pytest.param(b"fixture\x00data", "", id="binary-file"),
])
def test_script_reader_distinguishes_text_from_binary_content(tmp_path, content, expected):
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")
    script = tmp_path / "verify"
    script.write_bytes(content)

    assert command_screen.read_script_text(script) == expected


@pytest.mark.parametrize(("content", "requires_screening"), [
    pytest.param("echo ready\n", False, id="readable-shell-script"),
    pytest.param("echo 'commit review complete'\n", True, id="commit-word-in-readable-content"),
    pytest.param("echo 'incomplete\n", True, id="unreadable-shell-syntax"),
])
def test_script_screen_reads_relative_files_in_the_command_directory(tmp_path, content, requires_screening):
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")
    script = tmp_path / "verify.sh"
    script.write_text(content, encoding="utf-8")

    assert command_screen.names_commit_in_script("./verify.sh", str(tmp_path), False, None) is requires_screening


@pytest.mark.parametrize("is_directory", [False, True], ids=["missing", "directory"])
def test_script_screen_rejects_paths_without_readable_file_content(tmp_path, is_directory):
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")
    script = tmp_path / "verify.sh"
    if is_directory:
        script.mkdir()

    assert command_screen.names_commit_in_script("./verify.sh", str(tmp_path), False, None) is True


@pytest.mark.parametrize(("command", "is_unplaced"), [
    pytest.param("./verify.sh", False, id="initial-directory"),
    pytest.param("cd /tmp/reports && ./verify.sh", False, id="known-directory"),
    pytest.param("cd /tmp/reports && echo ready; ./verify.sh", True, id="after-conditional-directory-change"),
    pytest.param("cd reports; ./verify.sh", True, id="directory-change-may-fail"),
    pytest.param("cd reports; /opt/tools/verify.sh", False, id="absolute-path"),
    pytest.param("cd reports && echo 'incomplete", False, id="no-script-identified-from-invalid-syntax"),
])
def test_script_placement_requires_a_known_directory_for_relative_paths(command, is_unplaced):
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")

    assert command_screen.runs_unplaced_script(command) is is_unplaced


def test_staged_paths_require_the_entire_guard_chain_in_the_same_repository():
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")
    good = "git -C repo diff --cached --quiet && git -C repo add test_report.py && git -C repo commit -m 'Check report'"

    assert commit_paths.get_committed_paths(good) == ("repo", ["test_report.py"])
    assert commit_paths.get_committed_paths(good.replace("-C repo add", "-C other add")) is None


CHECK_EMPTY_INDEX = "git diff --cached --quiet"
STAGE_README = "git add README.md"
COMMIT_DOCS = "git commit -m 'Update guides'"
GIT_STATUS = "git status"


@pytest.mark.parametrize(("commands", "expected"), [
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git add -- 'release notes.md'", COMMIT_DOCS),
        (None, ["README.md", "release notes.md"]),
        id="multiple-adds-after-empty-index-check",
    ),
    pytest.param(("git diff --quiet", STAGE_README, COMMIT_DOCS), None, id="checks-working-tree"),
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git tag -m 'Update guides' docs-v2"),
        None,
        id="ends-with-tag-instead-of-commit",
    ),
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git restore --staged README.md", COMMIT_DOCS),
        None,
        id="changes-index-between-add-and-commit",
    ),
])
def test_committed_paths_require_an_empty_index_check_and_only_add_steps_before_commit(commands, expected):
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")

    assert commit_paths.get_committed_paths(" && ".join(commands)) == expected


@pytest.mark.parametrize(("commands", "expected_paths"), [
    pytest.param((CHECK_EMPTY_INDEX, STAGE_README, COMMIT_DOCS), ["README.md"], id="guarded-commit"),
    pytest.param(("git diff --quiet", STAGE_README, COMMIT_DOCS), None, id="checks-working-tree"),
    pytest.param((CHECK_EMPTY_INDEX, GIT_STATUS, COMMIT_DOCS), None, id="missing-add"),
    pytest.param((CHECK_EMPTY_INDEX, STAGE_README, GIT_STATUS), None, id="missing-commit"),
    pytest.param((STAGE_README,), ["README.md"], id="standalone-add"),
    pytest.param((GIT_STATUS,), None, id="standalone-status"),
    pytest.param((STAGE_README, COMMIT_DOCS), None, id="missing-index-check"),
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git add CONTRIBUTING.md", COMMIT_DOCS),
        None,
        id="extra-staging-step",
    ),
    pytest.param(
        (CHECK_EMPTY_INDEX, STAGE_README, "git commit -a -m 'Update guides'"),
        None,
        id="commit-stages-tracked-files",
    ),
])
def test_prose_paths_come_from_a_standalone_add_or_a_guarded_commit(commands, expected_paths):
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")
    segments = [split(command) for command in commands]

    assert commit_paths.get_prose_call_paths(segments) == expected_paths


UNSTAGE_PARSER_TEST = "git restore --staged tests/test_parser.py"


@pytest.mark.parametrize(("command", "expected"), [
    pytest.param(UNSTAGE_PARSER_TEST, (None, ["tests/test_parser.py"]), id="long-option"),
    pytest.param(
        "git -C repo restore -S -- 'tests/test parser.py' src/parser.py",
        ("repo", ["tests/test parser.py", "src/parser.py"]),
        id="short-option-in-named-repository",
    ),
    pytest.param("git restore --staged", (None, []), id="omitted-paths"),
    pytest.param("git restore", None, id="omitted-option"),
    pytest.param("git restore --worktree tests/test_parser.py", None, id="worktree-option"),
    pytest.param("git add --staged tests/test_parser.py", None, id="other-subcommand"),
    pytest.param(f"{UNSTAGE_PARSER_TEST} && git status", None, id="chained-command"),
    pytest.param(f"{UNSTAGE_PARSER_TEST} # note", None, id="comment"),
    pytest.param("git restore --staged 'unfinished", None, id="unclosed-quote"),
])
def test_unstage_parser_returns_repository_and_paths_for_a_single_index_restore(command, expected):
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")

    assert commit_paths.get_unstaged_paths(command) == expected


@pytest.mark.parametrize(("command", "may_skip_evidence"), [
    pytest.param(UNSTAGE_PARSER_TEST, True, id="current-repository-without-hook"),
    pytest.param("git -C repo restore -S src/parser.py", True, id="named-repository-without-hook"),
    pytest.param("git -C hooked restore -S src/parser.py", False, id="named-repository-with-hook"),
    pytest.param("git -C repo restore -S src/parser.py tests", False, id="file-and-directory"),
    pytest.param("git restore --staged", False, id="no-paths"),
    pytest.param("git restore --worktree tests/test_parser.py", False, id="worktree-option"),
])
def test_unstage_skips_red_evidence_for_literal_files_in_a_repository_without_restore_hooks(
    tmp_path, monkeypatch, command, may_skip_evidence,
):
    commit_paths = import_module("lib.tdd_commit_evidence.commit_paths")
    (tmp_path / "repo" / "tests").mkdir(parents=True)
    (tmp_path / "hooked").mkdir()
    hook_free_repositories = {str(tmp_path), str(tmp_path / "repo")}

    def fires_program_in_repo(repo, subcommand):
        return repo not in hook_free_repositories or subcommand != "restore"

    monkeypatch.setattr(commit_paths, "fires_program_in_repo", fires_program_in_repo)

    assert commit_paths.is_lone_unstage(command, str(tmp_path)) is may_skip_evidence


def test_dependency_loader_reports_an_unloadable_artifact(tmp_path):
    dependencies = import_module("lib.tdd_commit_evidence.dependencies")

    with pytest.raises(ImportError, match="cannot load fixture"):
        dependencies.load_module("fixture", tmp_path / "missing.txt")


def test_dependency_loader_executes_the_file_under_the_requested_name(tmp_path):
    dependencies = import_module("lib.tdd_commit_evidence.dependencies")
    path = tmp_path / "example-dependency.py"
    path.write_text("LOADED_AS = __name__\n", encoding="utf-8")

    module = dependencies.load_module("example_dependency", path)

    assert module.__name__ == "example_dependency"
    assert vars(module)["LOADED_AS"] == "example_dependency"


def test_the_latest_attempt_excludes_proof_from_the_closed_attempt():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    previous_red = ("RED", "first red", "body")
    previous_green = ("GREEN", "first green", "body")
    latest_red = ("RED", "second red", "body")

    assert evidence_entries.get_latest_attempt([previous_red, previous_green, latest_red]) == [latest_red]


def test_the_first_attempt_keeps_all_proof_records_before_green():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    proofs = [
        ("RED", "failed parser case", ""),
        ("RED", "failed output case", ""),
        ("NEVER-RED", "existing error case", ""),
    ]

    assert evidence_entries.get_latest_attempt([*proofs, ("GREEN", "all cases pass", "")]) == proofs


@pytest.mark.parametrize(("header", "expected"), [
    ("Mon Nov 16 11:18:55 -03 2026", "2026-11-16T14:18:55+00:00"),
    ("Mon Nov 16 14:18:55 UTC 2026", "2026-11-16T14:18:55+00:00"),
    ("Mon Nov  9 19:48:11 +05:30 2026", "2026-11-09T14:18:11+00:00"),
    ("2026-11-16T14:18:55.250Z", "2026-11-16T14:18:55.250+00:00"),
    ("2026-11-16T14:18:55.250+0530", "2026-11-16T08:48:55.250+00:00"),
])
def test_entry_header_time_preserves_the_instant_across_formats(header, expected):
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")

    stamp = evidence_entries.get_entry_time(header)

    assert stamp is not None
    assert stamp.astimezone(timezone.utc) == datetime.fromisoformat(expected)


@pytest.mark.parametrize("header", [
    "Mon Nov 16 14:18:55 unknown 2026",
    "Mon Nov 32 14:18:55 UTC 2026",
    "2026-13-16T14:18:55Z",
    "2026-11-16T14:18:55.250.9Z",
])
def test_unreadable_entry_header_has_no_time(header):
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")

    assert evidence_entries.get_entry_time(header) is None


def test_entry_header_without_an_offset_uses_local_time():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    local_stamp = datetime(2026, 11, 16, 14, 18, 55)

    assert evidence_entries.get_entry_time(f"RED {local_stamp.isoformat()}") == local_stamp.astimezone()


def test_transcript_start_uses_the_earliest_valid_timestamp():
    evidence_entries = import_module("lib.tdd_commit_evidence.evidence_entries")
    records = [
        {"timestamp": "2026-11-16T14:30:00Z"},
        {"timestamp": "partial"},
        {"timestamp": "2026-11-16T10:28:00-04:00"},
        {"timestamp": "2026-11-16T14:29:00Z"},
    ]

    assert evidence_entries.get_run_start(records) == datetime(2026, 11, 16, 14, 28, tzinfo=timezone.utc).timestamp()
    assert evidence_entries.get_run_start([{}, {"timestamp": "partial"}]) is None


def test_script_operand_detection_uses_command_positions():
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.get_scripts(["bash", "./verify.sh"]) == ["./verify.sh"]
    assert script_operands.get_scripts(["printf", "%s", "./verify.sh"]) == []


@pytest.mark.parametrize(("interpreter", "word", "is_inline"), [
    pytest.param("python", "-Im", True, id="python-module"),
    pytest.param("bash", "-xc", True, id="shell-inline-cluster"),
    pytest.param("node", "--eval=2+2", True, id="long-inline-option"),
    pytest.param("ruby", "--encoding=UTF-8", False, id="long-encoding-option"),
    pytest.param("python", "module.py", False, id="positional-filename"),
    pytest.param("python", "-I", False, id="short-non-inline-option"),
    pytest.param("busybox", "-c", False, id="busybox-has-no-inline-option"),
])
def test_inline_code_option_depends_on_the_interpreter_and_option_form(interpreter, word, is_inline):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.is_inline_code_option(word, interpreter) is is_inline


@pytest.mark.parametrize(("words", "expected_scripts"), [
    pytest.param(["python3", "-X", "dev", "./verify.py"], [("./verify.py", True)], id="option-takes-value"),
    pytest.param(
        ["/opt/tools/python3", "./verify.py"],
        [("/opt/tools/python3", False), ("./verify.py", False)],
        id="path-qualified-interpreter-could-be-a-wrapper",
    ),
    pytest.param(
        ["printf", "ready", "&&", "python3", "./verify.py"],
        [("./verify.py", False)],
        id="previous-command-could-change-interpreter-lookup",
    ),
    pytest.param(["python3", "-m", "tools.verify", "./verify.py"], [], id="module-takes-file-as-argument"),
    pytest.param(["bash", "source"], [("source", False)], id="sourcing-word-as-filename"),
    pytest.param(["source", "./verify.sh"], [("./verify.sh", False)], id="source-command"),
    pytest.param([".", "./verify.sh"], [("./verify.sh", False)], id="dot-sourcing-command"),
    pytest.param(["<", "input.txt", "./verify.sh"], [("./verify.sh", False)], id="redirect-before-command"),
    pytest.param(["bash", "+x", "-o", "pipefail", "./verify.sh"], [("./verify.sh", False)], id="mixed-shell-option-widths"),
    pytest.param(["bash", "-o", "pipefail", "+x", "./verify.sh"], [("./verify.sh", False)], id="flag-after-shell-option-value"),
    pytest.param(["bash"], [], id="interpreter-with-no-arguments"),
    pytest.param(["bash", ";", "printf", "done"], [], id="separator-immediately-after-interpreter"),
    pytest.param(["bash", "-", "<", "./verify.sh"], [("./verify.sh", False)], id="script-from-input-file"),
    pytest.param(["busybox", "sh", "./verify.sh"], [("./verify.sh", False)], id="nested-interpreter"),
    pytest.param(
        ["python3", "./summarize.py", "&&", "bash", "./publish.sh"],
        [("./summarize.py", True), ("./publish.sh", False)],
        id="mixed-interpreters-in-command-order",
    ),
    pytest.param(
        ["python3", "./summarize.py", "&&", "node", "./render.js"],
        [("./summarize.py", True), ("./render.js", True)],
        id="bare-non-shell-interpreters-in-command-order",
    ),
    pytest.param(
        ["python3", "./summarize.py", "&&", "node", "./render.js", "&&", "ruby", "./publish.rb"],
        [("./summarize.py", True), ("./render.js", True), ("./publish.rb", True)],
        id="three-bare-non-shell-interpreters-in-command-order",
    ),
    pytest.param(
        ["/opt/bin/python3", "./summarize.py", "&&", "node", "./render.js"],
        [("/opt/bin/python3", False), ("./summarize.py", False), ("./render.js", False)],
        id="earlier-path-qualified-interpreter-could-change-lookup",
    ),
    pytest.param(
        ["python3", "./summarize.py", "${functions[python3]::=sh}", "&&", "python3", "./publish.py"],
        [("./summarize.py", True), ("./publish.py", False)],
        id="earlier-dollar-expansion-could-change-lookup",
    ),
    pytest.param(
        ["python3", "./summarize.py", "`lookup`", "&&", "python3", "./publish.py"],
        [("./summarize.py", True), ("./publish.py", False)],
        id="earlier-backtick-expansion-could-change-lookup",
    ),
    pytest.param(
        ["/opt/bin/xargs", "--max-args", "2", "./verify.sh"],
        [("/opt/bin/xargs", False), ("./verify.sh", False)],
        id="qualified-xargs-with-separate-option-value",
    ),
    pytest.param(["xargs"], [], id="xargs-with-no-child"),
])
def test_command_screen_receives_script_paths_with_their_interpreter_kind(words, expected_scripts):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")
    scripts = script_operands.get_scripts(words)
    identified_scripts = [(script, isinstance(script, script_operands.NonShellScript)) for script in scripts]

    assert identified_scripts == expected_scripts


@pytest.mark.parametrize(("earlier_words", "is_non_shell"), [
    pytest.param(["REPORT_FORMAT=json"], True, id="ordinary-uppercase-assignment"),
    pytest.param(["REPORT_FORMAT="], True, id="empty-assignment"),
    pytest.param(["REPORT_FORMAT=GIT_DIR"], True, id="git-variable-name-as-assignment-value"),
    pytest.param(["PATH=/usr/bin:/bin"], False, id="command-lookup-assignment"),
    pytest.param(["FPATH=/opt/functions"], False, id="function-lookup-assignment"),
    pytest.param(["GIT_DIR=./metadata"], False, id="git-environment-assignment"),
    pytest.param(["report_format=json"], False, id="lowercase-assignment"),
    pytest.param(["REPORT_FORMAT=json", "true"], False, id="assignment-prefixes-another-command"),
])
def test_the_previous_shell_assignment_determines_how_to_screen_python(earlier_words, is_non_shell):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")
    words = [*earlier_words, ";", "python3", "./verify.py"]

    scripts = script_operands.get_scripts(words)

    assert scripts == ["./verify.py"]
    assert isinstance(scripts[0], script_operands.NonShellScript) is is_non_shell


def test_piped_script_input_is_recorded_even_before_another_command():
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")
    words = ["cat", "./verify.sh", "|", "bash", "-", "&&", "printf", "done"]

    assert script_operands.get_scripts(words) == [script_operands.SCRIPT_FROM_STDIN]


@pytest.mark.parametrize("words", [
    pytest.param(["bash", "<"], id="incomplete-input-redirect"),
    pytest.param(["bash", "<<<", "script-text"], id="here-string"),
])
def test_unresolved_script_input_is_recorded(words):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.get_scripts(words) == [script_operands.SCRIPT_FROM_STDIN]


@pytest.mark.parametrize("words", [
    pytest.param(["find", ".", "-exec", "./tools/check=local", "{}", ";"], id="find-current-directory"),
    pytest.param(["rg", "--pre=./tools/check=local", "invoice"], id="rg-attached-argument"),
    pytest.param(["rg", "--pre", "2", ">", "/dev/null", "./tools/check=local", "invoice"], id="rg-redirect"),
    pytest.param(["xargs", "--max-args=2", "--", "./tools/check=local"], id="xargs-attached-argument"),
    pytest.param(["xargs", "--max-a", "2", "--verbose", "./tools/check=local"], id="xargs-long-abbreviation"),
    pytest.param(["xargs", "-tn", "2", ">", "summary.txt", "./tools/check=local"], id="xargs-cluster-and-redirect"),
])
def test_wrapper_reports_the_program_path_for_screening(words):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.get_scripts(words) == ["./tools/check=local"]


def test_find_execdir_reports_an_absolute_program_path():
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")
    words = ["find", ".", "-execdir", "/opt/tools/check", "{}", ";"]

    assert script_operands.get_scripts(words) == ["/opt/tools/check"]


@pytest.mark.parametrize("words", [
    pytest.param(["find", ".", "-execdir", "./tools/check", "{}", ";"], id="find-relative-to-matched-directory"),
    pytest.param(["find", ".", "-exec"], id="find-missing-program"),
    pytest.param(["rg", "--pre", ";", "echo", "done"], id="rg-missing-program-before-next-command"),
    pytest.param(["xargs", "--max-", "./tools/check"], id="xargs-option-with-conflicting-widths"),
])
def test_wrapper_reports_a_program_it_cannot_resolve(words):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.get_scripts(words) == [script_operands.UNRESOLVED_PROGRAM]


@pytest.mark.parametrize(("arguments", "replace_strings", "command_offset"), [
    pytest.param(["--rep=ITEM=", "echo", "ITEM="], ["ITEM="], 1, id="attached-long-abbreviation"),
    pytest.param(["--replace", "echo", "{}"], ["{}"], 1, id="default-long-replacement"),
    pytest.param(["--verbose", "--", "echo"], [], 2, id="ordinary-long-options"),
    pytest.param(["-tI", "ITEM", "echo", "ITEM"], ["ITEM"], 2, id="cluster-with-separate-replacement"),
    pytest.param(
        ["-I", "ITEM", "-t", "printf", "%s\\n", "ITEM"],
        ["ITEM"],
        3,
        id="separate-replacement-followed-by-option-and-child",
    ),
    pytest.param(["-JITEM", "echo", "ITEM"], ["ITEM"], 1, id="attached-bsd-replacement"),
    pytest.param(["-iITEM", "echo", "ITEM"], ["ITEM"], 1, id="attached-gnu-replacement"),
    pytest.param(["-i", "echo", "{}"], ["{}"], 1, id="default-short-replacement"),
    pytest.param(["-EITEM", "echo", "ITEM"], [], 1, id="eof-marker-is-not-a-replacement"),
    pytest.param(["-I"], [], 2, id="incomplete-short-replacement"),
    pytest.param(["-I", "ITEM"], ["ITEM"], 2, id="replacement-without-child"),
    pytest.param(["-I", "$ITEM", "echo"], [""], 2, id="expanded-separate-replacement"),
    pytest.param([], [], 0, id="no-options-or-child"),
    pytest.param(["42"], [], 0, id="numeric-child-name"),
    pytest.param(["2", ">"], [], 3, id="incomplete-descriptor-redirect"),
    pytest.param(["-t", ">", "summary.txt", "-r", "echo"], [], 4, id="redirect-between-options"),
])
def test_xargs_splits_replace_options_from_the_child_command(arguments, replace_strings, command_offset):
    script_operands = import_module("lib.tdd_commit_evidence.script_operands")

    assert script_operands.split_xargs_options(arguments) == (replace_strings, command_offset)


@pytest.mark.parametrize(("placeholder", "has_unresolved_path"), [
    pytest.param("X", True, id="single-character"),
    pytest.param("in/out", True, id="contains-directory-separator"),
    pytest.param("@@", False, id="two-character-token"),
])
def test_xargs_replacement_length_and_separators_affect_path_screening(placeholder, has_unresolved_path):
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")
    words = ["xargs", "-I", placeholder, "echo", "ready"]

    assert command_screen.names_config_path(words) is has_unresolved_path


def test_the_shell_reader_preserves_quoted_words_across_chain_steps():
    shell_words = import_module("lib.tdd_commit_evidence.shell_words")

    assert shell_words.get_chain_segments("git add 'two words.py' && git status") == [
        ["git", "add", "two words.py"], ["git", "status"],
    ]
    assert shell_words.get_chain_segments("git add 'unterminated && git status") is None


@pytest.mark.parametrize(("git_status", "log_pin", "commit_call"), [
    pytest.param(0, ("red.txt", True), (True, True), id="history-found"),
    pytest.param(1, ("red.txt", True), (True, True), id="git-failed"),
    pytest.param(None, ("red.txt", True), (True, True), id="git-unavailable"),
    pytest.param(0, ("red.txt", False), (True, True), id="missing-trusted-pin"),
    pytest.param(0, ("repo/red.txt", True), (True, True), id="repo-local-log"),
    pytest.param(0, ("red.txt", True), (False, True), id="history-found-in-current-repository"),
    pytest.param(0, ("red.txt", True), (True, False), id="named-checkout-without-explicit-paths"),
])
def test_vouches_for_an_unstamped_red_entry_using_the_named_checkout(
    tmp_path, monkeypatch, git_status, log_pin, commit_call,
):
    log_location, is_pinned = log_pin
    names_repo, names_paths = commit_call
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    red_proof = captured_evidence.red_proof
    test_file = "tests/test_parser.py"
    test_path = tmp_path / "repo" / test_file
    test_path.parent.mkdir(parents=True)
    test_path.touch()
    digest = "1" * 64
    entry = (
        "=== RED 2026-11-16T11:18:55Z ===\n"
        f"pytest {test_file}\nlog-sha256: {digest}\nexit: 1\n"
    )
    evidence_path = tmp_path / "evidence.md"
    evidence_path.write_text(entry, encoding="utf-8")
    log_path = tmp_path / log_location
    pin_dir = tmp_path / "pins"
    pin_dir.mkdir(mode=0o700)
    pin_file = pin_dir / "red-pins.txt"
    pin_file.write_text(f"{digest}\t{log_path}\n" if is_pinned else "", encoding="utf-8")
    pin_file.chmod(0o600)
    monkeypatch.setenv("AGENT_CLI_TDD_RED_PIN_DIR", str(pin_dir))
    monkeypatch.setattr(red_proof, "RAW_LOG_ROOT", tmp_path)
    committed_at = datetime(2026, 11, 16, 11, 19, tzinfo=timezone.utc)
    history = (
        f"\x1e{int(committed_at.timestamp())}\ntest: pin parser proof\n\n"
        f"RED output: {log_path}\nRED sha256: {digest}\n\x00\n\n{test_file}\n"
    )

    def git_log(cwd, *args):
        assert cwd == str(tmp_path / "repo")
        assert args == ("log", "--first-parent", "--name-only", red_proof.RED_COMMIT_FORMAT, red_proof.RED_DIGEST_LINE_GREP, "HEAD")
        if git_status is None:
            return None
        return CompletedProcess(["git", "-C", cwd, *args], git_status, stdout=history)

    monkeypatch.setattr(captured_evidence, "run_git", git_log)
    git = "git -C repo" if names_repo else "git"
    cwd = tmp_path if names_repo else tmp_path / "repo"
    pathspec = f" -- {test_file}" if names_paths else ""
    command = f"{git} commit -m 'test: commit parser'{pathspec}"

    can_vouch = git_status == 0 and log_location == "red.txt" and is_pinned
    expected = {entry: red_proof.RedVouch(str(log_path), committed_at)} if can_vouch else {}
    assert captured_evidence.get_vouched_red_logs(evidence_path, [], command, str(cwd)) == expected


@pytest.mark.parametrize(("words", "names_git_config"), [
    pytest.param([".{g,x}it/config"], True, id="comma-separated-choices"),
    pytest.param([".{f..h}it/config"], True, id="character-range"),
    pytest.param([".{gx}it/config"], False, id="literal-braces"),
    pytest.param([".[{g}]it/config"], True, id="literal-braces-inside-glob"),
    pytest.param(["setopt", "BRACE_CCL", ";", ".{gx}it/config"], True, id="character-class-option"),
])
def test_git_config_path_expansion_depends_on_brace_syntax(words, names_git_config):
    command_screen = import_module("lib.tdd_commit_evidence.command_screen")

    assert command_screen.names_config_path(words) is names_git_config
