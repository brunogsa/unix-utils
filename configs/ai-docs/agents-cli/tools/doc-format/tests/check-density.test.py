"""Blackbox CLI tests for check-density.py.

Each case asserts one thing the command prints or exits
with, so a failure names the half that broke. Fixtures live
under pytest's tmp_path; the scoped (--changed-only) cases
build their own throwaway git repo.

Usage:
  ./run-tests.py <this file>
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-density.py"
PROGRAM = "check-density.py"

# The 3-byte UTF-8 character the multibyte fixtures use.
EM_DASH = chr(0x2014)


def repeat_char(char, count):
    return char * count


# 600 chars, 1 word: trips only the prose char cap (512).
LONG_A_LINE = repeat_char("a", 600)
LONG_B_LINE = repeat_char("b", 600)

# 60 chars, 1 word: under both default caps.
SIXTY_X_LINE = repeat_char("x", 60)

# 350 chars, 70 words: trips only the prose word cap (64).
LONG_WORDCOUNT_LINE = "word " * 70

# 360 chars, 40 words: over the bullet cap (256/32), under the
# prose cap (512/64), so it flags as a bullet and not as prose.
BETWEEN_CAPS_LINE = "abcdefgh " * 40

# 359 chars, 40 words: the text of one inline code span over the
# bullet cap on both dimensions.
CODE_SPAN_TEXT = BETWEEN_CAPS_LINE.rstrip(" ")

# 179 chars, 20 words: two of these on one bullet pass the cap.
HALF_CODE_SPAN_TEXT = ("abcdefgh " * 20).rstrip(" ")

# 720 chars, 80 words: over the prose cap on both dimensions.
OVER_PROSE_CAP_LINE = "abcdefgh " * 80

# 240 characters but 270 bytes, 27 words: under the bullet cap
# in characters, over it in bytes.
MULTIBYTE_BULLET_LINE = (
    f"- Após a migração{EM_DASH}concluída na sexta{EM_DASH}a equipe revisou cada"
    f" contrato publicado{EM_DASH}sem exceção{EM_DASH}e confirmou a conciliação"
    f" dos pedidos{EM_DASH}inclusive devoluções, cobranças, reembolsos{EM_DASH}"
    f"conforme a política vigente{EM_DASH}já validada pela coordenação pedagógica."
)


def record_keys(count):
    """The comma-separated code spans the metrics judge writes
    after "**Record**: "."""
    return ", ".join(
        f"`crap configs/ai-docs/agents-cli/hooks/check-codex-session-policy.py:{index} read_session_id`"
        for index in range(1, count + 1)
    )


def run_density(*args, cwd=None, locale=None, path=None):
    """check-density.py as a subprocess;
    DOC_STANDARDS_EDITED_LINES is dropped so the ambient shell
    never changes a scope."""
    env = {k: v for k, v in os.environ.items() if k != "DOC_STANDARDS_EDITED_LINES"}
    if locale is not None:
        env["LC_ALL"] = locale
    if path is not None:
        env["PATH"] = path
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )


def plain_dir(tmp_path):
    directory = tmp_path / "plain"
    directory.mkdir(exist_ok=True)
    return directory


def check_text(tmp_path, name, content, *flags, locale=None):
    """Writes `content` to a fixture in a plain (non-git)
    directory and checks it. The trailing newlines are stripped,
    the way the shell driver's command substitution stripped
    them."""
    fixture = plain_dir(tmp_path) / name
    fixture.write_text(content.rstrip("\n"), encoding="utf-8")
    return run_density(*flags, str(fixture), locale=locale)


def fixture_of(result):
    """The fixture path a plain run was given, always the last
    argument of the command."""
    return result.args[-1]


def flagged(result, rows):
    """The stdout of a one-file run with hits: a header, then
    one <line>:<chars>:<words> row per violation."""
    return "".join([f"== {fixture_of(result)}\n", *(f"{row}\n" for row in rows)])


def new_repo(tmp_path, name):
    """An empty repo with a local identity, so the fixture
    commit never depends on the machine's global git config.
    resolve() matches the physical path git reports: on macOS
    /var links to /private/var."""
    repo = (tmp_path / name).resolve()
    repo.mkdir()
    git(repo, "init", "-q", ".")
    git(repo, "config", "user.email", "test@example.com")
    git(repo, "config", "user.name", "test")
    return repo


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def commit_all(repo, *names):
    git(repo, "add", *names)
    git(repo, "commit", "-q", "-m", "base")


class TestCleanFile:
    @pytest.fixture
    def result(self, tmp_path):
        return check_text(tmp_path, "clean.md", "A short line.\nAnother short line.\n")

    def test_should_report_nothing_for_a_clean_file(self, result):
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_for_a_clean_file(self, result):
        assert result.returncode == 0


class TestMultibyteCharacterAcrossReadBoundary:
    """macOS iconv failed when its stdout was /dev/null and a
    multibyte character straddled its 1024-byte read boundary.
    Here the em dash starts at byte offset 1022 (3 x 256 + 254
    bytes before it), and every line stays under the bullet
    cap."""

    @pytest.fixture
    def result(self, tmp_path):
        full_line = repeat_char("a", 255)
        short_line = repeat_char("a", 253)
        content = f"{full_line}\n{full_line}\n{full_line}\n{short_line}\n{EM_DASH} end\n"
        return check_text(tmp_path, "utf8-boundary.md", content)

    def test_should_exit_0_for_valid_utf8_with_a_character_across_the_1024_byte_boundary(
        self, result
    ):
        assert result.returncode == 0

    def test_should_print_nothing_to_stdout_for_that_file(self, result):
        assert result.stdout == ""

    def test_should_print_nothing_to_stderr_for_that_file(self, result):
        assert result.stderr == ""


class TestPlainCaps:
    def test_should_flag_a_line_over_the_char_cap(self, tmp_path):
        result = check_text(tmp_path, "long-chars.md", LONG_A_LINE + "\n")
        assert (result.stdout, result.stderr) == (flagged(result, ["1:600:1"]), "")

    def test_should_exit_1_for_a_line_over_the_char_cap(self, tmp_path):
        result = check_text(tmp_path, "long-chars.md", LONG_A_LINE + "\n")
        assert result.returncode == 1

    def test_should_flag_a_line_over_the_word_cap(self, tmp_path):
        result = check_text(tmp_path, "long-words.md", LONG_WORDCOUNT_LINE + "\n")
        assert (result.stdout, result.stderr) == (flagged(result, ["1:350:70"]), "")

    def test_should_exit_1_for_a_line_over_the_word_cap(self, tmp_path):
        result = check_text(tmp_path, "long-words.md", LONG_WORDCOUNT_LINE + "\n")
        assert result.returncode == 1


class TestNonUtf8File:
    @pytest.fixture
    def result(self, tmp_path):
        latin1 = plain_dir(tmp_path) / "latin1.md"
        latin1.write_bytes(b"- caf\xe9 item\n- next\n")
        return run_density(str(latin1), locale="C")

    def test_should_exit_2_for_a_non_utf8_file(self, result):
        assert result.returncode == 2

    def test_should_print_nothing_to_stdout_for_a_non_utf8_file(self, result):
        assert result.stdout == ""

    def test_should_name_the_file_and_the_utf8_problem_on_stderr(self, result):
        assert result.stderr == (
            f"{PROGRAM}: cannot read {fixture_of(result)}: not valid UTF-8\n"
        )


class TestDirectoryArgument:
    @pytest.fixture
    def result(self, tmp_path):
        directory = tmp_path / "a-directory"
        directory.mkdir()
        return run_density(str(directory), locale="C")

    def test_should_exit_2_for_a_directory(self, result):
        assert result.returncode == 2

    def test_should_print_nothing_to_stdout_for_a_directory(self, result):
        assert result.stdout == ""

    def test_should_say_a_directory_is_not_a_readable_file(self, result):
        assert result.stderr == (
            f"{PROGRAM}: cannot read {fixture_of(result)}: not a readable file\n"
        )


class TestIconvUnavailable:
    """A PATH holding only the tools the command may still use,
    never iconv."""

    @pytest.fixture
    def result(self, tmp_path):
        bin_dir = tmp_path / "no-iconv-bin"
        bin_dir.mkdir()
        for tool in ("awk", "dirname", "mktemp", "rm", "cat", "git"):
            target = shutil.which(tool)
            if target:
                (bin_dir / tool).symlink_to(target)
        fixture = plain_dir(tmp_path) / "plain-for-iconv.md"
        fixture.write_text("A short line.", encoding="utf-8")
        return run_density(str(fixture), path=str(bin_dir))

    def test_should_exit_2_when_iconv_is_unavailable(self, result):
        assert result.returncode == 2

    def test_should_print_nothing_to_stdout_when_iconv_is_unavailable(self, result):
        assert result.stdout == ""

    def test_should_explain_that_iconv_is_required(self, result):
        assert result.stderr == (
            f"{PROGRAM}: iconv is required to check that input is UTF-8\n"
        )


class TestMaxCharsFlag:
    def test_should_stay_clean_under_the_default_512_char_prose_cap(self, tmp_path):
        result = check_text(tmp_path, "sixty-chars.md", SIXTY_X_LINE + "\n")
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_under_the_default_512_char_prose_cap(self, tmp_path):
        result = check_text(tmp_path, "sixty-chars.md", SIXTY_X_LINE + "\n")
        assert result.returncode == 0

    def test_should_flag_a_60_char_line_once_max_chars_drops_below_its_length(
        self, tmp_path
    ):
        result = check_text(
            tmp_path, "sixty-chars.md", SIXTY_X_LINE + "\n", "--max-chars", "50"
        )
        assert (result.stdout, result.stderr) == (flagged(result, ["1:60:1"]), "")

    def test_should_exit_1_once_max_chars_drops_below_the_line_length(self, tmp_path):
        result = check_text(
            tmp_path, "sixty-chars.md", SIXTY_X_LINE + "\n", "--max-chars", "50"
        )
        assert result.returncode == 1


class TestSkippedShapes:
    @pytest.fixture(
        params=[
            pytest.param(
                f"---\ndescription: {LONG_A_LINE}\n---\nBody line.\n",
                id="yaml frontmatter content",
            ),
            pytest.param(
                f"Intro line.\n```\n{LONG_A_LINE}\n```\n",
                id="fenced code block content",
            ),
            pytest.param(f"| {LONG_A_LINE} |\n", id="table rows"),
            pytest.param(
                f"- `{CODE_SPAN_TEXT}`  \n",
                id="a bullet whose whole text is one inline code span",
            ),
            pytest.param(
                f"**Record**: {record_keys(40)}\n",
                id="a record line of only comma-separated code spans at any length",
            ),
        ]
    )
    def result(self, request, tmp_path):
        return check_text(tmp_path, "skipped.md", request.param)

    def test_should_report_nothing_for_a_skipped_shape(self, result):
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_for_a_skipped_shape(self, result):
        assert result.returncode == 0


class TestInlineCodeSpanBullets:
    def test_should_still_flag_a_bullet_with_prose_beside_its_inline_code_span(
        self, tmp_path
    ):
        result = check_text(
            tmp_path, "code-span-with-prose.md", f"- `{CODE_SPAN_TEXT}` does X\n"
        )
        assert (result.stdout, result.stderr) == (flagged(result, ["1:370:43"]), "")

    def test_should_exit_1_for_a_bullet_with_prose_beside_its_inline_code_span(
        self, tmp_path
    ):
        result = check_text(
            tmp_path, "code-span-with-prose.md", f"- `{CODE_SPAN_TEXT}` does X\n"
        )
        assert result.returncode == 1

    def test_should_still_flag_a_bullet_holding_two_inline_code_spans(self, tmp_path):
        result = check_text(
            tmp_path,
            "two-code-spans.md",
            f"- `{HALF_CODE_SPAN_TEXT}` `{HALF_CODE_SPAN_TEXT}`\n",
        )
        assert (result.stdout, result.stderr) == (flagged(result, ["1:365:41"]), "")

    def test_should_exit_1_for_a_bullet_holding_two_inline_code_spans(self, tmp_path):
        result = check_text(
            tmp_path,
            "two-code-spans.md",
            f"- `{HALF_CODE_SPAN_TEXT}` `{HALF_CODE_SPAN_TEXT}`\n",
        )
        assert result.returncode == 1


class TestRecordLineWithProse:
    @pytest.fixture
    def result(self, tmp_path):
        content = f"**Record**: {record_keys(40)}, all deferred because the tool crashed\n"
        return check_text(tmp_path, "record-keys-with-prose.md", content)

    def test_should_still_flag_the_record_line_with_prose_outside_its_code_spans(
        self, result
    ):
        first_fields = [line.split(":")[0] for line in result.stdout.splitlines()]
        assert first_fields == [f"== {fixture_of(result)}", "1"]

    def test_should_exit_1_for_a_record_line_with_prose_outside_its_code_spans(
        self, result
    ):
        assert result.returncode == 1


class TestMultipleHitFiles:
    @pytest.fixture
    def result(self, tmp_path):
        directory = plain_dir(tmp_path)
        fixture_a = directory / "multi-a.md"
        fixture_b = directory / "multi-b.md"
        fixture_a.write_text(LONG_A_LINE + "\n", encoding="utf-8")
        fixture_b.write_text(LONG_B_LINE + "\n", encoding="utf-8")
        return run_density(str(fixture_a), str(fixture_b))

    def test_should_print_a_header_and_blank_line_separator_across_hit_files(
        self, result
    ):
        fixture_a, fixture_b = result.args[-2:]
        assert (result.stdout, result.stderr) == (
            f"== {fixture_a}\n1:600:1\n\n== {fixture_b}\n1:600:1\n",
            "",
        )

    def test_should_exit_1_when_hit_files_are_printed(self, result):
        assert result.returncode == 1


class TestNoFilesGiven:
    @pytest.fixture
    def result(self):
        return run_density()

    def test_should_exit_2_when_no_files_are_given(self, result):
        assert result.returncode == 2

    def test_should_print_a_usage_message_when_no_files_are_given(self, result):
        assert "usage:" in result.stderr


class TestProseBetweenTheTwoCaps:
    @pytest.fixture
    def result(self, tmp_path):
        return check_text(tmp_path, "between-caps-prose.md", BETWEEN_CAPS_LINE + "\n")

    def test_should_not_flag_a_prose_line_between_the_bullet_and_prose_caps(
        self, result
    ):
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_for_a_prose_line_between_the_bullet_and_prose_caps(
        self, result
    ):
        assert result.returncode == 0


BULLET_SHAPES = [
    pytest.param("- ", "1:362:41", id="plain bullet"),
    pytest.param("  - ", "1:364:41", id="indented sub-bullet"),
    pytest.param("1. ", "1:363:41", id="ordered bullet"),
]


class TestBulletLineBetweenTheTwoCaps:
    @pytest.mark.parametrize(("marker", "row"), BULLET_SHAPES)
    def test_should_flag_a_bullet_shaped_line_between_the_two_caps(
        self, tmp_path, marker, row
    ):
        result = check_text(tmp_path, "between-caps.md", f"{marker}{BETWEEN_CAPS_LINE}\n")
        assert (result.stdout, result.stderr) == (flagged(result, [row]), "")

    @pytest.mark.parametrize(("marker", "row"), BULLET_SHAPES)
    def test_should_exit_1_for_a_bullet_shaped_line_between_the_two_caps(
        self, tmp_path, marker, row
    ):
        result = check_text(tmp_path, "between-caps.md", f"{marker}{BETWEEN_CAPS_LINE}\n")
        assert result.returncode == 1


class TestProseLineOverTheProseCap:
    @pytest.fixture
    def result(self, tmp_path):
        return check_text(tmp_path, "over-prose-cap.md", OVER_PROSE_CAP_LINE + "\n")

    def test_should_flag_a_prose_line_over_the_prose_cap(self, result):
        assert (result.stdout, result.stderr) == (flagged(result, ["1:720:80"]), "")

    def test_should_exit_1_for_a_prose_line_over_the_prose_cap(self, result):
        assert result.returncode == 1


# A bullet line obeys only the bullet flags, a prose line only
# the prose flags: loosening the other pair must change nothing.
# Each run: content, flags, the one row still flagged (None:
# clean).
INDEPENDENT_FLAG_RUNS = [
    pytest.param(
        f"- {BETWEEN_CAPS_LINE}\n",
        ("--max-chars", "2000", "--max-words", "2000"),
        "1:362:41",
        id="a bullet line with only the prose flags loosened keeps flagging",
    ),
    pytest.param(
        f"- {BETWEEN_CAPS_LINE}\n",
        ("--bullet-chars", "2000", "--bullet-words", "2000"),
        None,
        id="a bullet line with the bullet flags loosened clears",
    ),
    pytest.param(
        OVER_PROSE_CAP_LINE + "\n",
        ("--bullet-chars", "2000", "--bullet-words", "2000"),
        "1:720:80",
        id="a prose line with only the bullet flags loosened keeps flagging",
    ),
    pytest.param(
        OVER_PROSE_CAP_LINE + "\n",
        ("--max-chars", "2000", "--max-words", "2000"),
        None,
        id="a prose line with the prose flags loosened clears",
    ),
]


class TestBulletAndProseFlagsIndependently:
    @pytest.mark.parametrize(("content", "flags", "row"), INDEPENDENT_FLAG_RUNS)
    def test_should_print_only_what_the_governing_flags_leave_flagged(
        self, tmp_path, content, flags, row
    ):
        result = check_text(tmp_path, "independent.md", content, *flags)
        expected = "" if row is None else flagged(result, [row])
        assert (result.stdout, result.stderr) == (expected, "")

    @pytest.mark.parametrize(("content", "flags", "row"), INDEPENDENT_FLAG_RUNS)
    def test_should_exit_per_what_the_governing_flags_leave_flagged(
        self, tmp_path, content, flags, row
    ):
        result = check_text(tmp_path, "independent.md", content, *flags)
        assert result.returncode == (0 if row is None else 1)


class TestChangedOnlyUntrackedFile:
    @pytest.fixture
    def result(self, tmp_path):
        repo = new_repo(tmp_path, "repo-untracked")
        (repo / "new.md").write_text(LONG_A_LINE + "\n", encoding="utf-8")
        return run_density("--changed-only", "new.md", cwd=repo)

    def test_should_report_every_line_as_changed_for_an_untracked_file(self, result):
        assert (result.stdout, result.stderr) == ("== new.md\n1:600:1\n", "")

    def test_should_exit_1_for_a_violation_in_an_untracked_file(self, result):
        assert result.returncode == 1


class TestChangedOnlyModifiedFile:
    @pytest.fixture
    def repo(self, tmp_path):
        repo = new_repo(tmp_path, "repo-modified")
        (repo / "mod.md").write_text(f"{LONG_A_LINE}\nok\n", encoding="utf-8")
        commit_all(repo, "mod.md")
        (repo / "mod.md").write_text(
            f"{LONG_A_LINE}\nok\n{LONG_B_LINE}\n", encoding="utf-8"
        )
        return repo

    def test_should_still_report_both_violations_without_the_flag(self, repo):
        result = run_density("mod.md", cwd=repo)
        assert (result.stdout, result.stderr) == (
            "== mod.md\n1:600:1\n3:600:1\n",
            "",
        )

    def test_should_hide_the_pre_existing_violation_and_report_only_the_added_one(
        self, repo
    ):
        result = run_density("--changed-only", "mod.md", cwd=repo)
        assert (result.stdout, result.stderr) == ("== mod.md\n3:600:1\n", "")

    def test_should_exit_1_for_the_added_violation_only(self, repo):
        result = run_density("--changed-only", "mod.md", cwd=repo)
        assert result.returncode == 1


class TestChangedOnlyUnmodifiedTrackedFile:
    @pytest.fixture
    def repo(self, tmp_path):
        repo = new_repo(tmp_path, "repo-unmodified")
        (repo / "base.md").write_text(LONG_A_LINE + "\n", encoding="utf-8")
        commit_all(repo, "base.md")
        return repo

    def test_should_still_report_the_violation_without_the_flag(self, repo):
        result = run_density("base.md", cwd=repo)
        assert (result.stdout, result.stderr) == ("== base.md\n1:600:1\n", "")

    def test_should_report_nothing_for_an_unmodified_tracked_file(self, repo):
        result = run_density("--changed-only", "base.md", cwd=repo)
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_for_an_unmodified_tracked_file(self, repo):
        result = run_density("--changed-only", "base.md", cwd=repo)
        assert result.returncode == 0


class TestChangedOnlyOutsideAGitWorkTree:
    @pytest.fixture
    def result(self, tmp_path):
        directory = tmp_path / "no-repo-tree"
        directory.mkdir()
        (directory / "only.md").write_text(LONG_A_LINE + "\n", encoding="utf-8")
        return run_density("--changed-only", "only.md", cwd=directory)

    def test_should_exit_2_when_the_file_sits_outside_a_git_work_tree(self, result):
        assert result.returncode == 2

    def test_should_name_the_file_in_the_exit_2_stderr_message(self, result):
        assert f"{PROGRAM}: cannot scope only.md:" in result.stderr


class TestChangedOnlyMultipleFiles:
    @pytest.fixture
    def result(self, tmp_path):
        repo = new_repo(tmp_path, "repo-multi")
        (repo / "a.md").write_text("ok\n", encoding="utf-8")
        (repo / "b.md").write_text(LONG_B_LINE + "\n", encoding="utf-8")
        commit_all(repo, "a.md", "b.md")
        (repo / "a.md").write_text(f"ok\n{LONG_A_LINE}\n", encoding="utf-8")
        return run_density("--changed-only", "a.md", "b.md", cwd=repo)

    def test_should_scope_multiple_files_independently(self, result):
        assert (result.stdout, result.stderr) == ("== a.md\n2:600:1\n", "")

    def test_should_exit_1_when_only_one_of_the_files_has_a_changed_violation(
        self, result
    ):
        assert result.returncode == 1


class TestChangedOnlyScopeIsRecomputed:
    @pytest.fixture
    def repo(self, tmp_path):
        repo = new_repo(tmp_path, "repo-fresh")
        (repo / "fresh.md").write_text("ok\n", encoding="utf-8")
        commit_all(repo, "fresh.md")
        return repo

    def test_should_report_nothing_before_any_modification(self, repo):
        result = run_density("--changed-only", "fresh.md", cwd=repo)
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_before_any_modification(self, repo):
        result = run_density("--changed-only", "fresh.md", cwd=repo)
        assert result.returncode == 0

    def test_should_pick_up_the_new_violation_on_the_very_next_invocation(self, repo):
        run_density("--changed-only", "fresh.md", cwd=repo)
        (repo / "fresh.md").write_text(f"ok\n{LONG_A_LINE}\n", encoding="utf-8")
        result = run_density("--changed-only", "fresh.md", cwd=repo)
        assert (result.stdout, result.stderr) == ("== fresh.md\n2:600:1\n", "")

    def test_should_exit_1_on_the_very_next_invocation_after_the_new_violation(
        self, repo
    ):
        run_density("--changed-only", "fresh.md", cwd=repo)
        (repo / "fresh.md").write_text(f"ok\n{LONG_A_LINE}\n", encoding="utf-8")
        result = run_density("--changed-only", "fresh.md", cwd=repo)
        assert result.returncode == 1


class TestMultibyteBulletUnderTheCLocale:
    """LC_ALL=C is the locale where awk counts bytes, so the
    command must still measure characters there."""

    def test_should_not_flag_a_multibyte_bullet_line_under_the_char_cap_in_characters(
        self, tmp_path
    ):
        result = check_text(
            tmp_path, "multibyte-under-cap.md", MULTIBYTE_BULLET_LINE + "\n", locale="C"
        )
        assert (result.stdout, result.stderr) == ("", "")

    def test_should_exit_0_for_a_multibyte_bullet_line_under_the_char_cap_in_characters(
        self, tmp_path
    ):
        result = check_text(
            tmp_path, "multibyte-under-cap.md", MULTIBYTE_BULLET_LINE + "\n", locale="C"
        )
        assert result.returncode == 0

    def test_should_report_the_character_count_for_a_multibyte_bullet_line_over_the_cap(
        self, tmp_path
    ):
        result = check_text(
            tmp_path,
            "multibyte-over-cap.md",
            MULTIBYTE_BULLET_LINE + "\n",
            "--bullet-chars",
            "200",
            locale="C",
        )
        assert (result.stdout, result.stderr) == (flagged(result, ["1:240:27"]), "")

    def test_should_exit_1_for_a_multibyte_bullet_line_over_the_char_cap(self, tmp_path):
        result = check_text(
            tmp_path,
            "multibyte-over-cap.md",
            MULTIBYTE_BULLET_LINE + "\n",
            "--bullet-chars",
            "200",
            locale="C",
        )
        assert result.returncode == 1
