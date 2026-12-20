"""Tests for defect_blame.py - an injected defect charged to the
skill run whose commits wrote the lines its fix changed.

Fixtures: throwaway git repos under tmp_path, never the real
repo's history.
"""

import importlib
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parent.parent
sys.path.insert(0, str(SCRIPTS))

code_writing_report = importlib.import_module("code_writing_report")
defect_blame = importlib.import_module("defect_blame")
review_runs = importlib.import_module("review_runs")
RunKey = defect_blame.RunKey

IMPLEMENT_RUN = RunKey("implement", "a1b2c3d4e5f6")
ADDRESS_RUN_B = RunKey("address-pr-comments", "b2c3d4e5f6a1")
ADDRESS_RUN_C = RunKey("address-pr-comments", "c3d4e5f6a1b2")
QUALITY_GATE_RUN = RunKey("quality-gate", "d4e5f6a1b2c3")
WATCH_PR_RUN = RunKey("watch-pr", "e5f6a1b2c3d4")


@pytest.fixture(autouse=True)
def isolated_git(monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Dev Example")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "dev@example.test")


def git(repo, *args):
    return subprocess.run(
        ["git", "-c", "maintenance.auto=false", *args], cwd=repo, check=True,
        capture_output=True, text=True).stdout.strip()


def make_repo(path):
    template = path.parent.parent / "defect-blame-empty-repo"
    if not template.exists():
        template.mkdir()
        git(template, "init", "-q", "--template=")
    shutil.copytree(template, path)
    return path


def trailer(run):
    return f"\n\nClaude-Run: {run.skill} {run.run_id}" if run else ""


def write_and_commit_file(repo, name, lines, subject, run=None):
    target = repo / name
    is_new_file = not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines) + "\n")
    if is_new_file:
        git(repo, "add", name)
    git(repo, "commit", "-q", "-m", subject + trailer(run), "--", name)


def commit_file(repo, name, lines, subject, run=None):
    write_and_commit_file(repo, name, lines, subject, run)
    return git(repo, "rev-parse", "HEAD")


def numbered(prefix, first, last):
    return [f"{prefix} line {number};" for number in range(first, last + 1)]


def test_should_count_one_injected_defect_against_that_implement_run_when_a_quality_gate_run_nested_in_an_implement_run_raises_a_valid_behavior_changing_finding_on_lines_that_implement_run_wrote(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    seed = numbered("seed", 1, 211)
    written_by_implement = numbered("sync", 212, 219)
    write_and_commit_file(repo, "src/invoice-sync.ts", seed, "seed file")
    write_and_commit_file(repo, "src/invoice-sync.ts", seed + written_by_implement,
                          "sync invoices", IMPLEMENT_RUN)
    fixed = seed + written_by_implement
    fixed[213] = "sync line 214 fixed;"
    fix = commit_file(repo, "src/invoice-sync.ts", fixed,
                      "fix the invoice total", QUALITY_GATE_RUN)

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {IMPLEMENT_RUN: 1}


def function_lines(first_line, last_line):
    """A TypeScript function spanning `first_line` to
    `last_line`, the closing brace, in its file."""
    body = numbered("  discount", first_line + 1, last_line - 1)
    return ["export function applyDiscount(price) {", *body, "}"]


def add_line_after(lines, number, text):
    return lines[:number] + [text] + lines[number:]


def test_should_charge_in_order_the_run_that_wrote_the_enclosing_function_then_the_run_that_wrote_the_adjacent_hunk_and_record_a_fix_in_a_new_file_unattributed_if_a_fix_only_adds_lines(
        tmp_path):
    """Four cases: a function one run wrote, top-level
    constants, a function two runs wrote, a new-file fix."""
    one_run = make_repo(tmp_path / "one-run")
    pricing = numbered("seed", 1, 39) + function_lines(40, 61)
    write_and_commit_file(one_run, "src/pricing.ts", pricing, "pricing",
                          IMPLEMENT_RUN)
    null_check = commit_file(
        one_run, "src/pricing.ts",
        add_line_after(pricing, 41, "  if (price == null) return 0;"),
        "guard null price", QUALITY_GATE_RUN)

    top_level = make_repo(tmp_path / "top-level")
    constants = ["export const MIN = 1;", "export const MAX = 9;",
                 "export const STEP = 2;"]
    write_and_commit_file(top_level, "src/pricing.ts",
                          numbered("seed", 1, 2) + constants,
                          "constants", ADDRESS_RUN_B)
    missing_constant = commit_file(
        top_level, "src/pricing.ts",
        numbered("seed", 1, 2) + constants + ["export const CAP = 5;"],
        "add the missing constant")

    two_runs = make_repo(tmp_path / "two-runs")
    write_and_commit_file(two_runs, "src/pricing.ts",
                          numbered("seed", 1, 39) + function_lines(40, 61),
                          "pricing", IMPLEMENT_RUN)
    rewritten = numbered("seed", 1, 39) + function_lines(40, 61)
    rewritten[50:60] = numbered("  rewritten", 51, 60)
    write_and_commit_file(two_runs, "src/pricing.ts", rewritten,
                          "rewrite the tail", ADDRESS_RUN_C)
    two_run_fix = commit_file(
        two_runs, "src/pricing.ts",
        add_line_after(rewritten, 41, "  if (price == null) return 0;"),
        "guard null price", QUALITY_GATE_RUN)

    new_file = make_repo(tmp_path / "new-file")
    write_and_commit_file(new_file, "src/pricing.ts", pricing, "pricing",
                          IMPLEMENT_RUN)
    guard_file = commit_file(new_file, "src/pricing-guard.ts",
                             ["export const GUARD = true;"], "guard file")

    assert defect_blame.charge_fix(one_run, null_check) == {
        IMPLEMENT_RUN: 1}
    assert defect_blame.charge_fix(top_level, missing_constant) == {
        ADDRESS_RUN_B: 1}
    assert defect_blame.charge_fix(two_runs, two_run_fix) == {
        IMPLEMENT_RUN: 1, ADDRESS_RUN_C: 1}
    assert defect_blame.charge_fix(new_file, guard_file) == {
        defect_blame.UNATTRIBUTED: 1}


WRAPPED_SIGNATURE_FUNCTIONS = {
    "python": ("src/totals.py", [
        "def total(", "    items,", "    discount,", ") -> int:",
        "    count = 0", "    subtotal = count + 1",
        "    return subtotal"]),
    "typescript": ("src/totals.ts", [
        "export function total(", "  items,", "  discount,", ") {",
        "  let count = 0;", "  const subtotal = count + 1;",
        "  return subtotal;", "}"]),
}


@pytest.mark.parametrize("language", sorted(WRAPPED_SIGNATURE_FUNCTIONS))
def test_should_charge_every_run_that_wrote_the_function_when_a_fix_only_adds_a_line_inside_a_function_whose_signature_spans_several_lines(
        tmp_path, language):
    path, function = WRAPPED_SIGNATURE_FUNCTIONS[language]
    repo = make_repo(tmp_path / "repo")
    write_and_commit_file(repo, path, function, "totals", IMPLEMENT_RUN)
    line_above_fix = function.copy()
    line_above_fix[5] = line_above_fix[5] + " + 1"
    write_and_commit_file(repo, path, line_above_fix, "adjust the subtotal",
                          ADDRESS_RUN_C)
    fix = commit_file(
        repo, path,
        add_line_after(line_above_fix, 6, "    if not items: return 0"),
        "guard an empty list")

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {IMPLEMENT_RUN: 1, ADDRESS_RUN_C: 1}


def test_should_count_the_defect_in_the_no_skill_run_bucket_never_against_a_skill_if_the_blamed_commit_was_made_outside_any_skill_run_by_hand_or_by_claude(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    by_hand = numbered("hand", 1, 20)
    write_and_commit_file(repo, "src/cli-args.ts", by_hand, "parse args by hand")
    by_claude = by_hand + numbered("claude", 21, 30)
    write_and_commit_file(repo, "src/cli-args.ts", by_claude,
                          "add flags\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    first_fix = by_claude.copy()
    first_fix[17] = "hand line 18 fixed;"
    first = commit_file(repo, "src/cli-args.ts", first_fix, "fix flag")
    second_fix = first_fix.copy()
    second_fix[24] = "claude line 25 fixed;"
    second = commit_file(repo, "src/cli-args.ts", second_fix, "fix value")

    charges = defect_blame.charge_fixes(repo, [first, second])

    assert charges == {defect_blame.NO_SKILL_RUN: 2}


def test_should_charge_that_nested_run_in_its_own_mode_not_the_outer_skill_when_a_catch_hits_lines_a_nested_code_writing_run_wrote(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    outer_wrote = numbered("consumer", 1, 100)
    write_and_commit_file(repo, "src/queue-consumer.ts", outer_wrote,
                          "queue consumer", IMPLEMENT_RUN)
    nested_edit = outer_wrote.copy()
    nested_edit[76] = "consumer line 77 by the nested run;"
    write_and_commit_file(repo, "src/queue-consumer.ts", nested_edit,
                          "auto-solve a finding", ADDRESS_RUN_B)
    fixed = nested_edit.copy()
    fixed[76] = "consumer line 77 fixed;"
    fix = commit_file(repo, "src/queue-consumer.ts", fixed,
                      "fix the behavior from a teammate comment")

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {ADDRESS_RUN_B: 1}
    assert IMPLEMENT_RUN not in charges


def indented(lines):
    return ["    " + line for line in lines]


def test_should_still_charge_the_run_that_last_changed_it_ignoring_moves_and_re_indents_when_code_a_run_wrote_was_later_moved_or_re_indented_by_another_run(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    parse_header = ["export function parseHeader(raw) {",
                    *numbered("  header", 1, 12), "}"]
    other_code = numbered("other", 1, 15)
    write_and_commit_file(repo, "src/http.ts", other_code + parse_header,
                          "http parsing", IMPLEMENT_RUN)
    (repo / "src" / "http.ts").write_text("\n".join(other_code) + "\n")
    (repo / "src" / "http-header.ts").write_text(
        "\n".join(indented(parse_header)) + "\n")
    git(repo, "add", "src/http.ts", "src/http-header.ts")
    git(repo, "commit", "-q", "-m",
        "move parseHeader" + trailer(ADDRESS_RUN_B))
    reindented = indented(parse_header)
    reindented[6] = "      header line 6 fixed;"
    fix = commit_file(repo, "src/http-header.ts", reindented,
                      "fix the header value")

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {IMPLEMENT_RUN: 1}


def test_should_charge_each_run_one_injected_defect_if_one_fix_changes_lines_that_two_runs_wrote(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    rules = numbered("tax", 1, 29)
    write_and_commit_file(repo, "src/tax-rules.ts", rules + ["tax line 30;"],
                          "tax rules", IMPLEMENT_RUN)
    two_runs = rules + ["tax line 30;", "tax line 31;"]
    write_and_commit_file(repo, "src/tax-rules.ts", two_runs, "tax rate",
                          ADDRESS_RUN_B)
    fixed = rules + ["tax line 30 fixed;", "tax line 31 fixed;"]
    fix = commit_file(repo, "src/tax-rules.ts", fixed, "fix both lines")

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {IMPLEMENT_RUN: 1, ADDRESS_RUN_B: 1}


def delete_commit_object(repo, sha):
    """Make a commit unreadable, as when a force-push dropped it
    from the repo."""
    loose_object = repo / ".git" / "objects" / sha[:2] / sha[2:]
    loose_object.chmod(0o644)
    loose_object.unlink()


def test_should_record_the_defect_as_unattributed_apart_from_the_no_skill_run_bucket_if_a_fix_s_lines_can_t_be_blamed_to_any_run(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    seed = numbered("seed", 1, 30)
    export_lines = numbered("export", 31, 40)
    write_and_commit_file(repo, "src/report-export.ts", seed, "seed file")
    dropped = commit_file(repo, "src/report-export.ts", seed + export_lines,
                          "export the report", IMPLEMENT_RUN)
    touched = ["seed line 1 touched;", *seed[1:]] + export_lines
    write_and_commit_file(repo, "src/report-export.ts", touched, "touch the header")
    fixed = touched.copy()
    fixed[34] = "export line 35 fixed;"
    fix = commit_file(repo, "src/report-export.ts", fixed,
                      "fix the exported value")
    delete_commit_object(repo, dropped)

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {defect_blame.UNATTRIBUTED: 1}
    assert defect_blame.NO_SKILL_RUN not in charges


def test_should_charge_the_innermost_run_that_wrote_them_and_check_each_run_against_its_own_caps_when_a_defect_lands_in_lines_written_three_runs_deep(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    outer = numbered("refund", 1, 60)
    write_and_commit_file(repo, "src/refund-handler.ts", outer, "refund handler",
                          IMPLEMENT_RUN)
    middle = outer.copy()
    middle[19] = "refund line 20 by the watch run;"
    write_and_commit_file(repo, "src/refund-handler.ts", middle, "fix a CI failure",
                          WATCH_PR_RUN)
    innermost = middle.copy()
    innermost[44] = "refund line 45 by the nested address run;"
    write_and_commit_file(repo, "src/refund-handler.ts", innermost,
                          "address a teammate comment", ADDRESS_RUN_C)
    fixed = innermost.copy()
    fixed[44] = "refund line 45 fixed;"
    fix = commit_file(repo, "src/refund-handler.ts", fixed,
                      "fix the refund amount")

    charges = defect_blame.charge_fix(repo, fix)
    runs = [
        code_writing_report.CodeRun(
            run_id=IMPLEMENT_RUN.run_id, skill="implement", mode=None,
            developer_minutes=10, harness_minutes=20, money_usd=3.0,
            changed_lines=60),
        code_writing_report.CodeRun(
            run_id=WATCH_PR_RUN.run_id, skill="watch-pr", mode=None,
            developer_minutes=20, harness_minutes=20, money_usd=1.0,
            changed_lines=5),
        code_writing_report.CodeRun(
            run_id=ADDRESS_RUN_C.run_id, skill="address-pr-comments",
            mode="attended", developer_minutes=40, harness_minutes=50,
            money_usd=2.0, changed_lines=5)]
    caps = {
        "implement": {"developer_minutes": 30, "harness_minutes": 60,
                      "money_usd": 5},
        "watch-pr": {"developer_minutes": 15, "harness_minutes": 30,
                     "money_usd": 3},
        "address-pr-comments": {"developer_minutes": 30,
                                "harness_minutes": 60, "money_usd": 5}}
    report = code_writing_report.render_report(
        runs, {run.run_id: count for run, count in charges.items()}, caps)

    assert charges == {ADDRESS_RUN_C: 1}
    assert IMPLEMENT_RUN not in charges
    assert WATCH_PR_RUN not in charges
    assert report.splitlines() == [
        "  implement: 0 defects, 0.0 per 100 lines, developer minutes 10"
        " of 30, harness minutes 20 of 60, money $3.00 of $5",
        "  watch-pr: 0 defects, 0.0 per 100 lines, developer minutes 20"
        " of 15, harness minutes 20 of 30, money $1.00 of $3",
        "  address-pr-comments attended: 1 defect, 20.0 per 100 lines,"
        " developer minutes 40 of 30, harness minutes 50 of 60,"
        " money $2.00 of $5",
        f"BREACH {WATCH_PR_RUN.run_id}: watch-pr developer minutes 20"
        " exceeds cap 15",
        f"BREACH {ADDRESS_RUN_C.run_id}: address-pr-comments developer"
        " minutes 40 exceeds cap 30"]


def test_should_still_map_its_rebased_commits_to_that_run_or_record_the_defect_unattributed_if_a_run_s_branch_was_rebased(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    seed = numbered("seed", 1, 30)
    write_and_commit_file(repo, "src/report-export.ts", seed, "seed file")
    default_branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    git(repo, "checkout", "-q", "-b", "implement-branch")
    export_lines = numbered("export", 31, 40)
    original = commit_file(repo, "src/report-export.ts", seed + export_lines,
                           "export the report", IMPLEMENT_RUN)
    git(repo, "checkout", "-q", default_branch)
    moved_base = commit_file(repo, "docs/notes.txt", ["unrelated note"],
                             "add an unrelated note")
    git(repo, "checkout", "-q", "implement-branch")
    git(repo, "rebase", "-q", moved_base)
    rebased = git(repo, "rev-parse", "HEAD")
    fixed = seed + export_lines
    fixed[34] = "export line 35 fixed;"
    fix = commit_file(repo, "src/report-export.ts", fixed,
                      "fix the exported value")

    charges = defect_blame.charge_fix(repo, fix)

    assert rebased != original
    assert charges == {IMPLEMENT_RUN: 1}


def test_should_charge_the_nested_run_when_an_outer_skill_s_check_catches_a_defect_in_lines_a_nested_run_wrote(
        tmp_path):
    repo = make_repo(tmp_path / "repo")
    seed = numbered("seed", 1, 30)
    write_and_commit_file(repo, "src/order-total.ts", seed, "seed file")
    nested_lines = numbered("total", 31, 38)
    write_and_commit_file(repo, "src/order-total.ts", seed + nested_lines,
                          "address a finding", ADDRESS_RUN_B)
    fixed = seed + nested_lines
    fixed[33] = "total line 34 fixed;"
    fix = commit_file(repo, "src/order-total.ts", fixed,
                      "fix the total the outer run's check caught",
                      IMPLEMENT_RUN)

    charges = defect_blame.charge_fix(repo, fix)

    assert charges == {ADDRESS_RUN_B: 1}
    assert IMPLEMENT_RUN not in charges


EXISTING_COUNTS = {"f6a1b2c3d4e5": {"escapes": 2}}


def write_counts_file(tmp_path):
    counts_path = tmp_path / "review-counts.json"
    counts_path.write_text(json.dumps(EXISTING_COUNTS, sort_keys=True) + "\n")
    return counts_path


def test_should_fail_and_leave_the_counts_file_unchanged_if_the_s4_capture_would_write_a_work_repo_commit_file_path_or_line_or_any_key_missing_from_s1_s_key_allowlist_into_the_committed_counts_file(
        tmp_path):
    counts_path = write_counts_file(tmp_path)
    before = counts_path.read_text()
    store_error = review_runs.learning_store().StoreError
    run_id = IMPLEMENT_RUN.run_id
    rejected_rows = {
        "blamed commit under an unknown key":
            {run_id: {"blamed_commit": "4e1c9a7b2d10"}},
        "line number under an unknown key":
            {run_id: {"blamed_line": 214}},
        "file path under an allowed key":
            {run_id: {"injected_defects": "src/invoice-sync.ts"}},
        "allowed count beside an unknown path key":
            {run_id: {"injected_defects": 1,
                      "path": "src/invoice-sync.ts"}},
        "row keyed by a path, not an opaque id":
            {"src/invoice-sync.ts": {"injected_defects": 1}},
    }

    for name, rows in rejected_rows.items():
        with pytest.raises(store_error):
            defect_blame.write_defect_rows(counts_path, rows)
        assert counts_path.read_text() == before, name

    defect_blame.write_defect_rows(counts_path,
                                   {run_id: {"injected_defects": 1}})
    assert json.loads(counts_path.read_text()) == {
        **EXISTING_COUNTS, run_id: {"injected_defects": 1}}


def test_should_record_its_count_unavailable_never_0_if_a_run_s_commit_can_t_be_reached(
        tmp_path):
    counts_path = write_counts_file(tmp_path)
    charges = Counter({ADDRESS_RUN_B: 2, IMPLEMENT_RUN: 1})

    defect_blame.record_defects(counts_path, charges,
                                unreachable_runs=[IMPLEMENT_RUN])

    assert json.loads(counts_path.read_text()) == {
        **EXISTING_COUNTS,
        ADDRESS_RUN_B.run_id: {"injected_defects": 2},
        IMPLEMENT_RUN.run_id: {"injected_defects_unavailable": 1}}
