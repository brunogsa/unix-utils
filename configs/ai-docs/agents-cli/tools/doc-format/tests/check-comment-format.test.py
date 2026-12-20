import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from comment_checker_support import (
    AGGREGATOR,
    CommentChecker,
    SCRIPT,
    SHEBANG,
    checker as checker,
    commit_all,
    comment_words,
    lines,
    over_cap,
    read,
    without_headers,
)


def python_reflow(checker):
    return checker.put(
        "reflow.py",
        lines(
            SHEBANG,
            f"# {AGGREGATOR}",
            (
                "# The message id alone is not enough, because a synthetic "
                "record reuses it and the request id is absent on "
                "replayed records."
            ),
            "VALUE = 1",
        ),
    )


def shell_reflow(checker):
    return checker.put(
        "reflow.sh",
        lines(
            "#!/usr/bin/env bash",
            (
                "# Run the Stop hooks in series so the notification fires "
                "exactly once, on the real stop."
            ),
            (
                "# Claude Code runs every hook on one event in parallel "
                "with no short-circuit, so a blocked gate still lets a "
                "sibling fire."
            ),
            "value=1",
        ),
    )


def typescript_reflow(checker):
    return checker.put(
        "reflow.ts",
        lines(
            "/**",
            (
                " * Resolves the billing identity of a response so the "
                "aggregator can collapse the many records it emits into "
                "one billed unit."
            ),
            " */",
            "export const KEY = 'requestId';",
            "",
            (
                "// Prefer the request id, because it is the field the "
                "billing side keys on and it stays stable across "
                "iterations."
            ),
            "export const FALLBACK = 'id';",
        ),
    )


def literals(checker):
    return checker.put(
        "literals.py",
        lines(
            SHEBANG,
            "# Usage:",
            (
                "#   probe.py --since <DAY> --until <DAY> --format "
                "json|table|csv --verbose"
            ),
            "#",
            (
                "# See https://docs.langchain.com/oss/python/deepagents/"
                "context-engineering-patterns"
            ),
            "VALUE = 1",
        ),
    )


USAGE_LINE = (
    "#   probe.py --since <DAY> --until <DAY> --format json|table|csv --verbose"
)

LONG_TOKEN = (
    "https://docs.langchain.com/oss/python/deepagents/context-engineering-patterns"
)

BACKTICK_ATOMIC_SPAN = "`git log --oneline --since yesterday --until today --author me`"

BACKTICK_RESIDUE_SPAN = (
    "`git log --oneline --since yesterday --until today --author me --format json`"
)


def backtick_residue(checker):
    return checker.put(
        "backtick-residue.py",
        lines(SHEBANG, f"# See {BACKTICK_RESIDUE_SPAN} please.", "VALUE = 1"),
    )


def breaks(checker):
    return checker.put(
        "breaks.py",
        lines(
            SHEBANG,
            (
                "# A day is only immutable once it has ended, so a mid-day "
                "sample counts only the sessions that already ran."
            ),
            (
                "# It therefore reads low and poisons every comparison "
                "against a closed day, which is why the script refuses "
                "to snapshot today."
            ),
            "VALUE = 1",
        ),
    )


def ellipsis(checker):
    return checker.put(
        "ellipsis.py",
        lines(
            SHEBANG,
            "# Points FIXTURE at a fresh path under the work dir, so",
            "# each case gets its own file to write into.",
            '# The caller writes it via `"$(cat <<EOF ...)"`',
            "# rather than a plain heredoc, because bash mis-tracks",
            "# quote state once the heredoc body holds an apostrophe.",
            "VALUE = 1",
        ),
    )


def readonly(checker):
    return checker.put("readonly.py", lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1"))


def unlexable(checker):
    return checker.put("notes.txt", lines("A plain note with no comment syntax."))


def unclaimed_shebang(checker):
    return checker.put("notes.rb", lines("#!/usr/bin/env ruby", "VALUE = 1"))


def width_scope(checker):
    return checker.committed(
        "widthscope",
        "scope.py",
        lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1"),
        lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1", f"# {AGGREGATOR}", "OTHER = 2"),
    )


def shift_scope(checker):
    return checker.committed(
        "shift",
        "shift.py",
        lines(SHEBANG, "VALUE = 1", "OTHER = 2"),
        lines(SHEBANG, "VALUE = 1", f"# {AGGREGATOR}", "OTHER = 2"),
    )


def paragraph_full(checker):
    return checker.committed(
        "paragraph-full",
        "full.py",
        lines(SHEBANG, "VALUE = 1"),
        lines(
            SHEBANG,
            "VALUE = 1",
            "# Line one of a wholly new paragraph past the line cap here.",
            "# Line two of a wholly new paragraph past the line cap here.",
            "# Line three of a wholly new paragraph past the line cap here.",
            "# Line four of a wholly new paragraph past the line cap here.",
            "# Line five of a wholly new paragraph past the line cap here.",
            "OTHER = 2",
        ),
    )


def paragraph_partial(checker):
    return checker.committed(
        "paragraph-partial",
        "partial.py",
        lines(
            SHEBANG,
            "# Line one of a paragraph that will grow past the cap.",
            "# Line two of a paragraph that will grow past the cap.",
            "# Line three of a paragraph that will grow past the cap.",
            "VALUE = 1",
        ),
        lines(
            SHEBANG,
            "# Line one of a paragraph that will grow past the cap.",
            "# Line two of a paragraph that will grow past the cap.",
            "# Line three of a paragraph that will grow past the cap.",
            "# Line four of a paragraph that will grow past the cap.",
            "# Line five of a paragraph that will grow past the cap.",
            "VALUE = 1",
        ),
    )


def unmodified(checker):
    return checker.committed(
        "unmodified", "clean.py", lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1")
    )


def outside_repository(checker):
    return checker.put("not-a-repo/orphan.py", lines(SHEBANG, "VALUE = 1"))


def multi_files(checker):
    repo = checker.new_repo("multi")
    a = repo / "a.py"
    b = repo / "b.py"
    a.write_bytes(lines(SHEBANG, "VALUE = 1").encode())
    b.write_bytes(lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1").encode())
    commit_all(repo)
    a.write_bytes(lines(SHEBANG, "VALUE = 1", f"# {AGGREGATOR}").encode())
    return SimpleNamespace(a=a, b=b)


def path_scope(checker):
    fixture = checker.committed(
        "pathscope", "sub/target.py", lines(SHEBANG, "VALUE = 1")
    )
    repo = fixture.repo
    file = fixture.file
    file.write_bytes(lines(SHEBANG, "VALUE = 1", f"# {AGGREGATOR}").encode())
    absolute = checker.run(["--changed-only", file])
    return SimpleNamespace(
        repo=repo,
        absolute=absolute,
        absolute_violations=without_headers(absolute.out),
    )


def reword_loss(checker):
    return checker.committed(
        "reword",
        "reword.py",
        lines(
            SHEBANG,
            "# The batch-end gate runs five steps: lint, unit, contract,",
            "# integration, and smoke.",
            "VALUE = 1",
        ),
        lines(SHEBANG, "# The batch-end gate runs several steps.", "VALUE = 1"),
    )


def deleted_loss(checker):
    return checker.committed(
        "deleted",
        "deleted.py",
        lines(
            SHEBANG,
            "# The retry budget exists because the upstream rate-limits a",
            "# burst of replays.",
            "VALUE = 1",
        ),
        lines(SHEBANG, "VALUE = 1"),
    )


def normalize_loss(checker):
    return checker.committed(
        "normalize",
        "normalize.py",
        lines(
            SHEBANG,
            "# The guard fires before the write; a partial batch never",
            "# reaches disk.",
            "VALUE = 1",
        ),
        lines(
            SHEBANG,
            "# The guard fires before the write. A partial batch never",
            "# reaches disk.",
            "VALUE = 1",
        ),
    )


def clean(checker):
    return checker.put(
        "clean.py",
        lines(
            SHEBANG,
            "",
            "# Naming both days is what makes a delta reproducible.",
            "VALUE = 1",
        ),
    )


def span_wrap(checker):
    return checker.committed(
        "spanwrap",
        "spanwrap.py",
        lines(
            SHEBANG,
            "# Only the lines `git diff -U0 HEAD` reports as added.",
            "VALUE = 1",
        ),
        lines(
            SHEBANG,
            "# Only the lines `git diff -U0",
            "#   HEAD` reports as added.",
            "VALUE = 1",
        ),
    )


def fresh_untracked(checker):
    repo = checker.new_repo("untracked-loss")
    return checker.put(
        (repo / "fresh.py").relative_to(checker.directory),
        lines(
            SHEBANG,
            "# A brand new comment with no committed version behind it.",
            "VALUE = 1",
        ),
    )


def orphan_loss(checker):
    return checker.put(
        "content-loss-not-a-repo/orphan.py",
        lines(SHEBANG, "# A comment in a file no git repo tracks.", "VALUE = 1"),
    )


class TypescriptReflowResult(NamedTuple):
    status: int
    words_before: str
    words_after: str
    contents: str


class ContentLossResult(NamedTuple):
    file: Path
    status: int
    out: str
    before: str
    after: str


@pytest.fixture(scope="module")
def reworded_content_loss(tmp_path_factory):
    checker = CommentChecker(tmp_path_factory.mktemp("reworded-content-loss"))
    file = reword_loss(checker).file
    before = read(file)
    result = checker.loss_of(file)
    return ContentLossResult(file, result.status, result.out, before, read(file))


@pytest.fixture(scope="module")
def repaired_typescript(tmp_path_factory):
    checker = CommentChecker(tmp_path_factory.mktemp("typescript-reflow"))
    file = typescript_reflow(checker)
    before = comment_words(file)
    result = checker.fix(file)
    return TypescriptReflowResult(result.status, before, comment_words(file), read(file))


def test_exit_0_once_every_python_violation_is_repaired(checker):
    file = python_reflow(checker)
    assert checker.fix(file).status == 0


def test_preserve_every_comment_word_through_a_python_re_flow(checker):
    file = python_reflow(checker)
    before = comment_words(file)
    checker.fix(file)
    assert comment_words(file) == before


def test_leave_the_repaired_python_file_parseable(checker):
    file = python_reflow(checker)
    checker.fix(file)
    parsed = subprocess.run(
        ["python3", "-c", "import ast,sys; ast.parse(open(sys.argv[1]).read())", file],
        capture_output=True,
        timeout=10,
    )
    assert parsed.returncode == 0


def test_hold_every_repaired_python_line_inside_the_width_cap(checker):
    file = python_reflow(checker)
    checker.fix(file)
    assert over_cap(file) == ""


def test_make_a_second_python_fix_a_byte_level_no_op(checker):
    file = python_reflow(checker)
    checker.fix(file)
    once = read(file)
    checker.fix(file)
    assert read(file) == once


def test_exit_0_once_every_shell_violation_is_repaired(checker):
    file = shell_reflow(checker)
    assert checker.fix(file).status == 0


def test_preserve_every_comment_word_through_a_shell_re_flow(checker):
    file = shell_reflow(checker)
    before = comment_words(file)
    checker.fix(file)
    assert comment_words(file) == before


def test_leave_the_repaired_shell_file_syntactically_valid(checker):
    file = shell_reflow(checker)
    checker.fix(file)
    parsed = subprocess.run(["bash", "-n", file], capture_output=True, timeout=10)
    assert parsed.returncode == 0


def test_exit_0_once_every_typescript_violation_is_repaired(repaired_typescript):
    assert repaired_typescript.status == 0


def test_preserve_every_comment_word_through_a_jsdoc_re_flow(repaired_typescript):
    assert repaired_typescript.words_after == repaired_typescript.words_before


def test_leave_the_jsdoc_opening_delimiter_intact(repaired_typescript):
    assert "/**" in repaired_typescript.contents


def test_leave_the_jsdoc_closing_delimiter_intact(repaired_typescript):
    assert " */" in repaired_typescript.contents


def test_never_place_a_paragraph_break_mid_sentence(checker):
    file = breaks(checker)
    checker.fix(file)
    assert "SENTENCE-BREAK" not in checker.check(file).out


def test_leave_no_paragraph_over_the_four_line_cap(checker):
    file = breaks(checker)
    checker.fix(file)
    assert "PARAGRAPH" not in checker.check(file).out


def test_break_a_paragraph_after_a_sentence_end_never_after_an_ellipsis(checker):
    file = ellipsis(checker)
    checker.fix(file)
    rows = read(file).removesuffix("\n").split("\n")
    last_separator = max(i for i, row in enumerate(rows) if row == "#")
    assert rows[last_separator + 1] == '# The caller writes it via `"$(cat <<EOF ...)"`'


def test_leave_no_ellipsis_split_paragraph_over_the_cap(checker):
    file = ellipsis(checker)
    checker.fix(file)
    assert "PARAGRAPH" not in checker.check(file).out


def test_insert_the_blank_line_a_code_gap_comment_needs(checker):
    file = checker.put(
        "gap.py",
        lines(
            SHEBANG,
            "VALUE = 1",
            ("# Naming the day explicitly is what makes the delta reproducible."),
            "OTHER = 2",
        ),
    )
    checker.fix(file)
    assert checker.check(file).status == 0


def test_exit_the_same_on_an_untracked_file_with_or_without_changed_only(checker):
    repo = checker.new_repo("untracked")
    file = repo / "untracked.py"
    file.write_bytes(lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1").encode())
    plain = checker.run([file])
    scoped = checker.run(["--changed-only", file])
    assert scoped.status == plain.status


def test_report_the_same_violations_on_an_untracked_file_with_or_without_changed_only(
    checker,
):
    repo = checker.new_repo("untracked")
    file = repo / "untracked.py"
    file.write_bytes(lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1").encode())
    plain = checker.run([file])
    scoped = checker.run(["--changed-only", file])
    assert scoped.out == plain.out


def test_hide_a_width_violation_on_a_line_that_predates_the_sessions_edit(checker):
    file = width_scope(checker).file
    assert "WIDTH 2:" not in checker.run(["--changed-only", file]).out


def test_report_a_width_violation_on_a_line_the_sessions_edit_added(checker):
    file = width_scope(checker).file
    assert "WIDTH 4:" in checker.run(["--changed-only", file]).out


def test_leave_a_pre_existing_violations_line_untouched_by_a_scoped_fix(checker):
    file = width_scope(checker).file
    baseline_line = read(file).split("\n")[1]
    checker.run(["--fix", "--changed-only", file])
    assert read(file).split("\n")[1] == baseline_line


def test_exit_0_in_scope_once_the_changed_line_violation_is_repaired(checker):
    file = width_scope(checker).file
    checker.run(["--fix", "--changed-only", file])
    assert checker.run(["--changed-only", file]).status == 0


def test_repair_a_width_violation_that_a_codegaps_insertion_shifted_to_a_new_line_number(
    checker,
):
    file = shift_scope(checker).file
    checker.run(["--fix", "--changed-only", file])
    assert checker.check(file).status == 0


def test_report_a_paragraph_range_every_one_of_whose_lines_is_new(checker):
    file = paragraph_full(checker).file
    assert "PARAGRAPH" in checker.run(["--changed-only", file]).out


def test_split_a_fully_covered_paragraph_range_under_a_scoped_fix(checker):
    file = paragraph_full(checker).file
    checker.run(["--fix", "--changed-only", file])
    assert checker.run(["--changed-only", file]).status == 0


def test_report_the_changed_files_own_in_scope_violation(checker):
    fixture = multi_files(checker)
    a = fixture.a
    b = fixture.b
    assert f"== {a}" in checker.run(["--changed-only", a, b]).out


def test_hide_the_unmodified_files_pre_existing_violation(checker):
    fixture = multi_files(checker)
    a = fixture.a
    b = fixture.b
    assert f"== {b}" not in checker.run(["--changed-only", a, b]).out


def test_report_each_content_word_a_reworded_comment_dropped(reworded_content_loss):
    assert "CONTENT-LOSS integration" in reworded_content_loss.out


def test_report_a_later_dropped_word_from_the_same_enumeration(reworded_content_loss):
    assert "CONTENT-LOSS smoke" in reworded_content_loss.out


def test_name_the_file_whose_comment_lost_content(reworded_content_loss):
    assert f"== {reworded_content_loss.file}" in reworded_content_loss.out


def test_keep_quiet_about_a_word_the_reword_kept(reworded_content_loss):
    assert "CONTENT-LOSS gate" not in reworded_content_loss.out


def test_exit_0_when_a_re_flow_preserved_every_comment_word(checker):
    file = checker.committed(
        "reflowed", "reflowed.py", lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1")
    ).file
    checker.run(["--fix", file])
    assert checker.loss_of(file).status == 0


def test_print_nothing_when_a_re_flow_preserved_every_comment_word(checker):
    file = checker.committed(
        "reflowed", "reflowed.py", lines(SHEBANG, f"# {AGGREGATOR}", "VALUE = 1")
    ).file
    checker.run(["--fix", file])
    assert checker.loss_of(file).out == ""


@pytest.mark.parametrize(
    ("stem", "before", "after", "lost_token"),
    [
        pytest.param(
            "codespan",
            "# Pass `--changed-only` to skip the untouched lines.",
            "# Skip the untouched lines.",
            "`--changed-only`",
            id="backtick-code-span-as-one-token",
        ),
        pytest.param(
            "negation",
            "# A blocked gate does not stop its sibling hooks.",
            "# A blocked gate stops its sibling hooks.",
            "not",
            id="three-letter-negation",
        ),
    ],
)
def test_report_a_dropped_comment_token(checker, stem, before, after, lost_token):
    file = checker.committed(
        stem, f"{stem}.py", lines(SHEBANG, before, "VALUE = 1"), lines(SHEBANG, after, "VALUE = 1"),
    ).file
    assert f"CONTENT-LOSS {lost_token}" in checker.loss_of(file).out


def test_print_nothing_when_a_re_wrap_split_a_backtick_span_across_lines(checker):
    file = span_wrap(checker).file
    assert checker.loss_of(file).out == ""


def test_exit_0_when_a_re_wrap_split_a_backtick_span_across_lines(checker):
    file = span_wrap(checker).file
    assert checker.loss_of(file).status == 0


def test_print_nothing_when_a_sentence_split_changed_only_punctuation_and_case(checker):
    file = normalize_loss(checker).file
    assert checker.loss_of(file).out == ""


def test_exit_0_when_a_sentence_split_changed_only_punctuation_and_case(checker):
    file = normalize_loss(checker).file
    assert checker.loss_of(file).status == 0


def test_leave_an_aligned_usage_line_byte_identical(checker):
    file = literals(checker)
    checker.fix(file)
    assert USAGE_LINE in read(file)


def test_leave_an_over_cap_single_token_unwrapped(checker):
    file = literals(checker)
    checker.fix(file)
    assert LONG_TOKEN in read(file)


def test_keep_a_multi_word_backtick_span_on_one_line_never_split_across_two(checker):
    file = checker.put(
        "backtick-atomic.py",
        lines(
            SHEBANG, f"# See {BACKTICK_ATOMIC_SPAN} for the full history.", "VALUE = 1"
        ),
    )
    checker.fix(file)
    assert BACKTICK_ATOMIC_SPAN in read(file)


def test_leave_the_over_cap_backtick_span_line_intact_rather_than_mangle_it(checker):
    file = backtick_residue(checker)
    checker.fix(file)
    assert BACKTICK_RESIDUE_SPAN in over_cap(file)


def test_exit_0_on_an_already_clean_file(checker):
    file = clean(checker)
    assert checker.fix(file).status == 0


def test_leave_an_already_clean_file_byte_identical(checker):
    file = clean(checker)
    before = read(file)
    checker.fix(file)
    assert read(file) == before


def test_never_mutate_the_file_when_fix_is_absent(checker):
    file = readonly(checker)
    before = read(file)
    checker.check(file)
    assert read(file) == before


def test_still_report_the_untouched_pre_existing_violation_whole_file(checker):
    file = width_scope(checker).file
    checker.run(["--fix", "--changed-only", file])
    assert "WIDTH 2:" in checker.check(file).out


def test_report_a_paragraph_range_whole_file_when_only_some_lines_are_new(checker):
    file = paragraph_partial(checker).file
    assert "PARAGRAPH" in checker.check(file).out


def test_exit_1_in_report_mode_when_the_diff_grew_an_existing_run_past_the_cap(checker):
    file = paragraph_partial(checker).file
    assert checker.run(["--changed-only", file]).status == 1


def test_print_the_whole_grown_run_in_report_mode_untouched_lines_included(checker):
    file = paragraph_partial(checker).file
    assert "PARAGRAPH 2-6:5" in checker.run(["--changed-only", file]).out


def test_never_fix_a_paragraph_range_only_partially_covered_by_the_diff(checker):
    file = paragraph_partial(checker).file
    before = read(file)
    checker.run(["--fix", "--changed-only", file])
    assert read(file) == before


def test_exit_0_under_a_scoped_fix_on_a_grown_run_so_a_loop_until_clean_caller_stops(
    checker,
):
    file = paragraph_partial(checker).file
    assert checker.run(["--fix", "--changed-only", file]).status == 0


def test_exit_0_on_an_unmodified_tracked_file_despite_a_pre_existing_violation(checker):
    file = unmodified(checker).file
    assert checker.run(["--changed-only", file]).status == 0


def test_print_nothing_for_an_unmodified_tracked_file_under_changed_only(checker):
    file = unmodified(checker).file
    assert checker.run(["--changed-only", file]).out == ""


def test_never_mutate_an_unmodified_tracked_file_under_a_scoped_fix(checker):
    file = unmodified(checker).file
    before = read(file)
    checker.run(["--fix", "--changed-only", file])
    assert read(file) == before


def test_detect_the_in_scope_width_violation_via_an_absolute_path(checker):
    absolute_violations = path_scope(checker).absolute_violations
    assert "WIDTH 3:" in absolute_violations


def test_exit_the_same_for_a_multi_segment_relative_path_as_for_an_absolute_path(
    checker,
):
    absolute = path_scope(checker).absolute
    multi = checker.run(["--changed-only", "pathscope/sub/target.py"])
    assert multi.status == absolute.status


def test_detect_the_same_in_scope_violation_via_a_multi_segment_relative_path_as_via_an_absolute_path(
    checker,
):
    absolute_violations = path_scope(checker).absolute_violations
    multi = checker.run(["--changed-only", "pathscope/sub/target.py"])
    assert without_headers(multi.out) == absolute_violations


def test_exit_the_same_for_a_single_segment_relative_path_as_for_an_absolute_path(
    checker,
):
    fixture = path_scope(checker)
    repo = fixture.repo
    absolute = fixture.absolute
    single = checker.run(["--changed-only", "target.py"], repo / "sub")
    assert single.status == absolute.status


def test_detect_the_same_in_scope_violation_via_a_single_segment_relative_path_as_via_an_absolute_path(
    checker,
):
    fixture = path_scope(checker)
    repo = fixture.repo
    absolute_violations = fixture.absolute_violations
    single = checker.run(["--changed-only", "target.py"], repo / "sub")
    assert without_headers(single.out) == absolute_violations


def test_exit_the_same_for_a_path_containing_a_segment_as_for_an_absolute_path(checker):
    absolute = path_scope(checker).absolute
    dotdot = checker.run(["--changed-only", "pathscope/sub/../sub/target.py"])
    assert dotdot.status == absolute.status


def test_detect_the_same_in_scope_violation_via_a_path_containing_a_segment_as_via_an_absolute_path(
    checker,
):
    absolute_violations = path_scope(checker).absolute_violations
    dotdot = checker.run(["--changed-only", "pathscope/sub/../sub/target.py"])
    assert without_headers(dotdot.out) == absolute_violations


def test_exit_0_on_a_file_with_no_head_version_to_compare_against(checker):
    assert checker.loss_of(fresh_untracked(checker)).status == 0


def test_print_nothing_for_a_file_with_no_head_version(checker):
    assert checker.loss_of(fresh_untracked(checker)).out == ""


def test_exit_0_outside_a_git_work_tree(checker):
    assert checker.loss_of(orphan_loss(checker)).status == 0


def test_print_nothing_outside_a_git_work_tree(checker):
    assert checker.loss_of(orphan_loss(checker)).out == ""


def test_exit_0_on_a_file_identical_to_its_head_version(checker):
    file = checker.committed(
        "unchanged-loss",
        "same.py",
        lines(
            SHEBANG, "# A comment committed and then left entirely alone.", "VALUE = 1"
        ),
    ).file
    assert checker.loss_of(file).status == 0


def test_exit_0_on_an_unlexable_file_with_skip_unknown(checker):
    file = unlexable(checker)
    assert checker.run(["--skip-unknown", file]).status == 0


def test_print_nothing_on_an_unlexable_file_with_skip_unknown(checker):
    file = unlexable(checker)
    assert checker.run(["--skip-unknown", file]).out == ""


def test_exit_1_when_a_violating_python_file_is_run_beside_a_skipped_unlexable_one(
    checker,
):
    violating = readonly(checker)
    unknown_file = unlexable(checker)
    assert checker.run(["--skip-unknown", violating, unknown_file]).status == 1


def test_report_the_python_violations_when_a_skipped_unlexable_file_is_in_the_same_run(
    checker,
):
    violating = readonly(checker)
    unknown_file = unlexable(checker)
    assert "WIDTH" in checker.run(["--skip-unknown", violating, unknown_file]).out


def test_skip_markdown_in_a_mixed_run_even_with_a_language_override(checker):
    prose = f"# {AGGREGATOR}\n"
    markdown = checker.put("notes.MD", prose)
    source = readonly(checker)
    result = checker.run(["--skip-unknown", "--lang", "python", markdown, source])
    assert result.status == 1
    assert str(source) in result.out
    assert str(markdown) not in result.out
    assert read(markdown) == prose


def test_exit_1_when_fix_leaves_residue_behind(checker):
    file = literals(checker)
    assert checker.fix(file).status == 1


def test_name_width_on_each_residue_row_fix_refused(checker):
    file = literals(checker)
    assert "WIDTH" in checker.fix(file).out


def test_still_report_the_literals_it_refused_to_re_wrap(checker):
    file = literals(checker)
    checker.fix(file)
    assert checker.check(file).status == 1


def test_exit_1_when_fix_leaves_an_over_cap_backtick_span_as_residue(checker):
    file = backtick_residue(checker)
    assert checker.fix(file).status == 1


def test_still_report_the_untouched_backtick_span_residue(checker):
    file = backtick_residue(checker)
    checker.fix(file)
    assert checker.check(file).status == 1


def test_name_width_on_the_backtick_span_residue_line(checker):
    file = backtick_residue(checker)
    checker.fix(file)
    assert "WIDTH" in checker.check(file).out


def test_report_violations_without_fix(checker):
    file = readonly(checker)
    assert checker.check(file).status == 1


def test_exit_2_when_given_an_unknown_flag(checker):
    file = readonly(checker)
    assert checker.run(["--nonsense", file]).status == 2


def test_exit_2_when_given_no_files(checker):
    assert checker.run([]).status == 2


def test_exit_2_on_a_file_whose_shebang_no_language_claims(checker):
    file = unclaimed_shebang(checker)
    assert checker.run([file]).status == 2


def test_exit_1_when_only_the_in_scope_width_violation_remains(checker):
    file = width_scope(checker).file
    assert checker.run(["--changed-only", file]).status == 1


def test_exit_2_in_check_mode_when_get_changed_lines_py_cannot_run(checker):
    file = outside_repository(checker)
    assert checker.run(["--changed-only", file]).status == 2


def test_name_the_file_in_the_exit_2_stderr_message(checker):
    file = outside_repository(checker)
    assert "orphan.py" in checker.run(["--changed-only", file]).out


def test_exit_2_in_fix_mode_when_get_changed_lines_py_cannot_run(checker):
    file = outside_repository(checker)
    assert checker.run(["--fix", "--changed-only", file]).status == 2


def test_exit_1_when_only_one_of_two_files_has_an_in_scope_violation(checker):
    fixture = multi_files(checker)
    a = fixture.a
    b = fixture.b
    assert checker.run(["--changed-only", a, b]).status == 1


def test_exit_1_when_a_reword_dropped_content_words(reworded_content_loss):
    assert reworded_content_loss.status == 1


def test_never_mutate_the_file_it_reports_content_loss_on(reworded_content_loss):
    assert reworded_content_loss.after == reworded_content_loss.before


def test_report_the_leading_word_of_a_comment_deleted_wholesale(checker):
    file = deleted_loss(checker).file
    assert "CONTENT-LOSS retry" in checker.loss_of(file).out


def test_report_the_closing_word_of_a_comment_deleted_wholesale(checker):
    file = deleted_loss(checker).file
    assert "CONTENT-LOSS replays" in checker.loss_of(file).out


def test_still_exit_2_on_an_unlexable_file_without_skip_unknown(checker):
    file = unlexable(checker)
    assert checker.run([file]).status == 2


def test_refuse_to_check_or_rewrite_markdown_as_python_comments(checker):
    prose = f"# {AGGREGATOR}\n"
    file = checker.put("notes.md", prose)
    assert checker.run(["--lang", "python", file]).status == 2
    assert checker.run(["--fix", "--lang", "python", file]).status == 2
    assert read(file) == prose


def test_still_name_the_language_it_cannot_tell_without_skip_unknown(checker):
    file = unlexable(checker)
    assert "cannot tell what language" in checker.run([file]).out


def test_exit_2_when_content_loss_is_combined_with_fix(checker):
    file = normalize_loss(checker).file
    assert checker.run(["--content-loss", "--fix", file]).status == 2


GATED_EXTENSIONS = [
    ".awk",
    ".bash",
    ".cjs",
    ".css",
    ".cts",
    ".go",
    ".htm",
    ".html",
    ".js",
    ".jsonc",
    ".jsx",
    ".ksh",
    ".lua",
    ".mjs",
    ".mts",
    ".py",
    ".pyi",
    ".sh",
    ".tf",
    ".tfvars",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
    ".zsh",
]


def test_print_every_gated_extension_sorted_one_per_line_and_exit_0(checker):
    result = checker.run(["--list-extensions"])
    assert result.status == 0
    assert result.out.split("\n") == sorted([*GATED_EXTENSIONS])


def test_not_list_the_deliberately_excluded_json_scss_and_less(checker):
    listed = checker.run(["--list-extensions"]).out.split("\n")
    for excluded in [".json", ".scss", ".less"]:
        assert excluded not in listed, f"{excluded} must stay ungated"


def test_exit_2_when_combined_with_a_file_argument(checker):
    file = checker.put("a.py", lines("# A comment.", "VALUE = 1"))
    assert checker.run(["--list-extensions", file]).status == 2


def test_exit_2_when_combined_with_another_mode_flag(checker):
    assert checker.run(["--list-extensions", "--fix"]).status == 2
    assert checker.run(["--content-loss", "--list-extensions"]).status == 2


def test_report_a_width_violation_under_a_lower_max_chars_limit(checker):
    file = checker.put(
        "source.py", lines("# The parser validates each option.", "VALUE = 1")
    )
    assert checker.check(file).status == 0
    result = checker.run(["--max-chars", "24", file])
    assert result.status == 1
    assert "WIDTH 1:35" in result.out


def test_report_a_paragraph_violation_under_a_lower_max_lines_limit(checker):
    file = checker.put(
        "source.py",
        lines(
            "# Preserve the input text.", "# Report a missing argument.", "VALUE = 1"
        ),
    )
    assert checker.check(file).status == 0
    result = checker.run(["--max-lines", "1", file])
    assert result.status == 1
    assert "PARAGRAPH 1-2:2" in result.out


def test_use_lang_to_scan_comments_using_a_different_language(checker):
    file = checker.put(
        "source.py",
        lines(
            "// The parser validates each option before it reads the file passed on the command line.",
        ),
    )
    assert checker.check(file).status == 0
    result = checker.run(["--lang", "typescript", file])
    assert result.status == 1
    assert "WIDTH 1:" in result.out


def test_exit_2_and_report_an_unknown_lang_value_on_stderr(checker):
    file = checker.put("source.py", lines("# A comment.", "VALUE = 1"))
    result = checker.run(["--lang", "not-a-language", file], combine_output=False)
    assert result.status == 2
    assert result.stdout == ""
    assert f"{Path(SCRIPT).name}: unknown --lang: not-a-language" in result.stderr
