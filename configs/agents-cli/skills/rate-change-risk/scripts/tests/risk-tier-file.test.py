"""Blackbox CLI tests for risk-tier-file.py.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).resolve().parent.parent / "risk-tier-file.py"

FULL_SHA = "0123456789abcdef0123456789abcdef01234567"

CONCERN = "touches invoice totals"


@pytest.mark.parametrize(
    ("likelihood", "consequence", "tier"),
    [
        (1, 1, "Low"),
        (1, 2, "Low"),
        (2, 1, "Low"),
        (1, 3, "Medium"),
        (2, 2, "Medium"),
        (3, 1, "Medium"),
        (2, 3, "High"),
        (3, 2, "High"),
        (3, 3, "High"),
    ],
)
def test_scores_failure_likelihood_and_recovery_consequence(likelihood, consequence, tier):
    run = _run_process if (likelihood, consequence) == (3, 3) else _run
    result = run("score", "--likelihood", str(likelihood), "--consequence", str(consequence))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == tier


def test_rating_expires_when_verified_proof_changes_with_same_head(tmp_path):
    path = tmp_path / "risk-tier.md"
    identity = ("--file", str(path), "--sha", FULL_SHA, "--concern", CONCERN)
    first_basis = "a" * 64
    updated_basis = "b" * 64
    written = _run_process("write", *identity, "--tier", "High", "--basis", first_basis, "--reason", REASONS[0])
    assert written.returncode == 0
    match = _run_process("check", *identity, "--basis", first_basis)
    stale = _run("check", *identity, "--basis", updated_basis)
    assert match.returncode == 0 and match.stdout.strip() == "High"
    assert stale.returncode == 1
    assert "evidence basis differs" in stale.stderr

RE_RATE_EXIT = 1

BAD_USAGE_EXIT = 2

REASONS = ["changes how invoice totals round", "no test covers the new rounding"]


def _run(*args):
    return run_python_cli(SCRIPT, *args)


def _run_process(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


def _write(path, concern=CONCERN, *, run=_run):
    return run(
        "write",
        "--file", str(path),
        "--tier", "Medium",
        "--sha", FULL_SHA,
        "--concern", concern,
        "--reason", REASONS[0],
        "--reason", REASONS[1],
    )


def _check(risk_file, sha=FULL_SHA, concern=CONCERN):
    return run_python_cli(SCRIPT, "check", "--file", str(risk_file), "--sha", sha, "--concern", concern)


def _read_back(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    fields = {}
    reasons = []
    for line in lines:
        if line.startswith("- "):
            reasons.append(line[2:])
        elif ": " in line and not reasons:
            key, value = line.split(": ", 1)
            fields[key] = value
    return {
        "tier": fields["tier"],
        "sha": fields["sha"],
        "concern": json.loads(fields["concern"]),
        "reasons": reasons,
    }


def test_should_write_the_tier_the_full_sha_the_trimmed_concern_text_and_the_reasons_and_read_each_back_unchanged(tmp_path):
    risk_file = tmp_path / "risk-tier.md"

    result = _write(risk_file, concern="  touches invoice totals  ")

    assert result.returncode == 0, result.stderr
    assert _read_back(risk_file) == {
        "tier": "Medium",
        "sha": FULL_SHA,
        "concern": CONCERN,
        "reasons": REASONS,
    }


def test_should_print_the_files_tier_and_exit_0_when_the_files_sha_and_trimmed_concern_text_both_match_the_callers(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    _write(risk_file)

    result = _run("check", "--file", str(risk_file), "--sha", FULL_SHA, "--concern", CONCERN)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Medium"


def test_should_match_concern_text_that_differs_from_the_files_only_in_leading_and_trailing_whitespace(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    _write(risk_file)

    result = _check(risk_file, concern=" touches invoice totals \n")

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Medium"


ACCENTED_CONCERN = "não mexer no cálculo"

UNACCENTED_CONCERN = "nao mexer no calculo"


def test_should_match_the_concern_text_nao_mexer_no_calculo_with_accents_with_no_character_dropped_or_replaced(tmp_path):
    risk_file = tmp_path / "risk-tier.md"

    written = _write(risk_file, concern=ACCENTED_CONCERN, run=_run_process)
    result = _run_process("check", "--file", str(risk_file), "--sha", FULL_SHA, "--concern", ACCENTED_CONCERN)

    assert written.returncode == 0, written.stderr
    assert _read_back(risk_file)["concern"] == ACCENTED_CONCERN
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Medium"


def test_should_ask_for_a_re_rating_when_the_file_holds_nao_mexer_no_calculo_with_accents_and_the_caller_passes_it_without(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    _write(risk_file, concern=ACCENTED_CONCERN)

    result = _check(risk_file, concern=UNACCENTED_CONCERN)

    assert result.returncode == RE_RATE_EXIT
    assert "re-rate" in result.stderr
    assert result.stdout == ""


def _assert_re_rate(result, reason):
    assert result.returncode == RE_RATE_EXIT
    assert "re-rate" in result.stderr
    assert reason in result.stderr
    assert "Traceback" not in result.stderr
    assert result.stdout == ""


def test_should_ask_for_a_re_rating_naming_why_when_no_file_is_passed():
    result = _run("check", "--sha", FULL_SHA, "--concern", CONCERN)

    _assert_re_rate(result, "no file")


def test_should_ask_for_a_re_rating_naming_why_when_the_file_is_missing(tmp_path):
    result = _check(tmp_path / "absent.md")

    _assert_re_rate(result, "missing")


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
def test_should_ask_for_a_re_rating_naming_why_when_the_file_is_unreadable(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    _write(risk_file)
    risk_file.chmod(0o000)

    result = _check(risk_file)

    _assert_re_rate(result, "unreadable")


def test_should_ask_for_a_re_rating_naming_why_when_the_file_is_not_utf8(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    risk_file.write_bytes(b"tier: M\xe9dio\n")

    _assert_re_rate(_check(risk_file), "unreadable")


def _hand_written(tmp_path, lines):
    risk_file = tmp_path / "risk-tier.md"
    risk_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return risk_file


@pytest.mark.parametrize("reasons", [[], ["-  \t "]], ids=["empty-section", "blank-bullet"])
def test_check_requests_a_new_rating_when_a_matching_file_lacks_a_nonblank_reason(tmp_path, reasons):
    risk_file = _hand_written(tmp_path, [
        "---",
        "tier: Medium",
        f"sha: {FULL_SHA}",
        f"concern: {json.dumps(CONCERN)}",
        "---",
        "",
        "## Reasons",
        "",
        *reasons,
    ])

    _assert_re_rate(_check(risk_file), "reason")


def test_should_ask_for_a_re_rating_naming_the_missing_line_when_the_file_has_no_sha_line(tmp_path):
    risk_file = _hand_written(tmp_path, ["tier: Medium", f"concern: {json.dumps(CONCERN)}"])

    _assert_re_rate(_check(risk_file), "the file has no sha line")


def test_should_ask_for_a_re_rating_naming_the_missing_line_when_the_file_has_no_tier_line(tmp_path):
    risk_file = _hand_written(tmp_path, [f"sha: {FULL_SHA}", f"concern: {json.dumps(CONCERN)}"])

    _assert_re_rate(_check(risk_file), "the file has no tier line")


def test_should_ask_for_a_re_rating_naming_the_missing_line_when_the_file_has_no_concern_line(tmp_path):
    risk_file = _hand_written(tmp_path, ["tier: Medium", f"sha: {FULL_SHA}"])

    _assert_re_rate(_check(risk_file), "the file has no concern line")


def test_should_ask_for_a_re_rating_saying_the_concern_line_is_not_json_when_the_concern_line_holds_plain_text(tmp_path):
    risk_file = _hand_written(
        tmp_path, ["tier: Medium", f"sha: {FULL_SHA}", f"concern: {CONCERN}"]
    )

    _assert_re_rate(_check(risk_file), "the file's concern line is not JSON")


@pytest.mark.parametrize("tier", ["Critical", "Médio"])
def test_should_ask_for_a_re_rating_naming_the_off_scale_tier_when_the_files_tier_word_is_critical_or_medio(tmp_path, tier):
    risk_file = _hand_written(
        tmp_path, [f"tier: {tier}", f"sha: {FULL_SHA}", f"concern: {json.dumps(CONCERN)}"]
    )

    _assert_re_rate(_check(risk_file), tier)


OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"


def test_should_ask_for_a_re_rating_naming_the_sha_when_the_file_names_another_commits_sha(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    _write(risk_file)

    result = _check(risk_file, sha=OTHER_SHA)

    _assert_re_rate(result, "sha")
    assert "concern" not in result.stderr


def test_should_ask_for_a_re_rating_naming_the_concern_when_the_caller_passes_touches_tax_totals_against_another_stored_concern(tmp_path):
    risk_file = tmp_path / "risk-tier.md"
    _write(risk_file)

    result = _check(risk_file, concern="touches tax totals")

    _assert_re_rate(result, "concern")
    assert "sha" not in result.stderr


CONCURRENT_WRITERS = [
    ("Low", "a" * 40),
    ("Medium", "b" * 40),
    ("High", "c" * 40),
    ("Medium", "d" * 40),
]

CONCURRENT_ROUNDS = 15

# Long enough that a non-atomic write spans several OS
# write calls.
REASONS_PER_WRITER = 4000


def _writer_args(path, index, tier, sha):
    reasons = []
    for number in range(REASONS_PER_WRITER):
        reasons += ["--reason", f"writer {index} reason {number}"]
    return [
        sys.executable, str(SCRIPT), "write",
        "--file", str(path),
        "--tier", tier,
        "--sha", sha,
        "--concern", f"concern of writer {index}",
        *reasons,
    ]


def test_should_leave_one_writers_whole_file_never_a_mix_of_two_when_two_writes_to_the_same_path_run_at_once(tmp_path):
    expected = {}
    for index, (tier, sha) in enumerate(CONCURRENT_WRITERS):
        alone = tmp_path / f"alone-{index}.md"
        subprocess.run(_writer_args(alone, index, tier, sha), check=True)
        expected[index] = alone.read_bytes()

    shared = tmp_path / "risk-tier.md"
    for _ in range(CONCURRENT_ROUNDS):
        shared.unlink(missing_ok=True)
        processes = [
            subprocess.Popen(_writer_args(shared, index, tier, sha))
            for index, (tier, sha) in enumerate(CONCURRENT_WRITERS)
        ]
        assert [process.wait() for process in processes] == [0] * len(processes)

        assert shared.read_bytes() in expected.values()


def test_should_print_a_description_for_the_script_when_asked_for_help():
    result = _run_process("--help")

    assert result.returncode == 0
    assert "Write and match-check a risk-tier file." in result.stdout


def test_should_leave_no_temp_file_behind_when_the_write_fails_midway(tmp_path):
    risk_file = tmp_path / "risk-tier.md"

    # A lone surrogate cannot be encoded, so the write fails
    # after the temp file exists.
    result = _write(risk_file, concern="\udcff", run=_run_process)

    assert result.returncode != 0
    assert not risk_file.exists()
    assert list(tmp_path.iterdir()) == []


def _assert_nothing_written(result, directory, target):
    assert result.returncode == BAD_USAGE_EXIT
    assert result.stderr.strip() != ""
    assert "Traceback" not in result.stderr
    assert result.stdout == ""
    assert not target.exists()
    assert list(directory.iterdir()) == []


@pytest.mark.parametrize("reason_args", [[], ["--reason", " \t "]], ids=["missing", "whitespace-only"])
def test_write_rejects_a_rating_without_a_nonblank_reason_and_leaves_no_file(tmp_path, reason_args):
    risk_file = tmp_path / "risk-tier.md"

    result = _run(
        "write", "--file", str(risk_file), "--tier", "Medium", "--sha", FULL_SHA, "--concern", CONCERN, *reason_args
    )

    _assert_nothing_written(result, tmp_path, risk_file)
    assert "reason" in result.stderr


@pytest.mark.parametrize("tier", ["Critical", "Médio"])
def test_should_write_no_file_and_exit_non_zero_when_asked_to_write_the_tier_word_critical_or_medio(tmp_path, tier):
    risk_file = tmp_path / "risk-tier.md"

    result = _run("write", "--file", str(risk_file), "--tier", tier, "--sha", FULL_SHA)

    _assert_nothing_written(result, tmp_path, risk_file)
    assert tier in result.stderr


@pytest.mark.parametrize(
    "sha",
    ["0123abc", FULL_SHA.upper(), "g" * 40],
    ids=["short", "uppercase", "non-hex"],
)
def test_should_write_no_file_and_exit_non_zero_when_asked_to_write_a_sha_that_is_short_uppercase_or_not_hex(tmp_path, sha):
    risk_file = tmp_path / "risk-tier.md"

    result = _run("write", "--file", str(risk_file), "--tier", "Medium", "--sha", sha)

    _assert_nothing_written(result, tmp_path, risk_file)
    assert "sha" in result.stderr


PROSE_HOOK = Path(__file__).parents[4] / "hooks/check-prose-after-edit.py"

# Each one runs past 80% of the bullet density cap, the length
# at which the prose checker wants a blank line between bullets.
LONG_REASONS = [
    "changes how invoice totals round when a customer pays in three instalments, so every split that leaves a remainder cent now lands on the last instalment instead of the first one",
    "no test covers the new rounding for an order whose discount is a percentage of a non-round price, which is the shape most of the billing incidents last quarter carried",
]


def test_should_draw_no_prose_format_finding_when_the_file_it_writes_lands_in_a_work_tree_with_long_reasons(tmp_path):
    # why: the hook skips a temp file outside every work tree,
    # so the file must sit in one for the hook to check it.
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    risk_file = tmp_path / "risk-tier_feature-invoice-rounding.md"
    reason_args = [arg for reason in LONG_REASONS for arg in ("--reason", reason)]
    written = _run("write", "--file", str(risk_file), "--tier", "High",
                   "--sha", FULL_SHA, "--concern", CONCERN, *reason_args)
    assert written.returncode == 0, written.stderr
    payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(risk_file)}})

    hook = subprocess.run([sys.executable, str(PROSE_HOOK)], input=payload,
                          capture_output=True, text=True)

    assert hook.returncode == 0, hook.stdout + hook.stderr
    assert hook.stdout + hook.stderr == ""
