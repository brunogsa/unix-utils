"""Tests for check-commit-subject-length.py, the git guard's
check that a commit subject fits
commit-standards' 64-character cap.

The checker computes the subject git would record from the raw
Bash command, before the shell runs it.

Every form it claims to check is replayed against real git, so a
mis-modelled message rule shows up as a mismatch here instead of
as a false deny on someone's commit.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LIB_DIR = Path(__file__).resolve().parent.parent
CHECKER = LIB_DIR / "check-commit-subject-length.py"


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_commit_subject_length", CHECKER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load_checker()

SUBJECT_AT_CAP = "fix(git-guard): stop a commit whose subject is longer than a cap"
SUBJECT_OVER_CAP = SUBJECT_AT_CAP + "."
SHORT_SUBJECT = "fix(git-guard): tidy the subject cap"
QUOTED_SUBJECT = 'fix(git-guard): stop a "quoted" commit subject longer than a cap'
TWO_LINE_FIRST = "fix(git-guard): stop a commit whose subject is"
TWO_LINE_SECOND = "longer than a cap."
NO_BREAK_SPACE_SUBJECT = SUBJECT_AT_CAP + " "
LINE_SEPARATOR_SUBJECT = "fix(git-guard): stop a commit whose subject is longer than a cap."
ATTRIBUTION = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
COMMIT_CWD_ENV = "CLAUDE_GIT_COMMIT_CWD"

# Commit 1ac7104f landed this 66-character subject through the
# guard, because the $D in its pathspec made the checker unsure.
LANDED_SUBJECT = "test(capture-script-behavior): resolve REPO_ROOT before walking up"
LANDED_COMMAND = (
    "cd /Users/brunoagostini/unix-utils; D=configs/ai-docs/agents-cli/skills/test-standards/scripts;"
    " F=($D/capture-script-behavior.py $D/tests/capture-script-behavior.test.py);"
    ' node configs/ai-docs/agents-cli/skills/doc-standards/scripts/check-comment-format.js "${F[@]}";'
    ' echo gate=$?; ruff check "${F[@]}" | tail -1; pyright "${F[@]}" | tail -1\n'
    f"printf '%s' '{LANDED_SUBJECT}' | wc -m\n"
    "git commit -m \"$(cat <<'EOF'\n"
    f"{LANDED_SUBJECT}\n"
    "\n"
    "Reached through the ~/.claude/skills symlink, pytest keeps the\n"
    "unresolved path in __file__ under --import-mode=importlib, so the\n"
    "parent walk ended at / and the leak test's rglob scanned the whole\n"
    "filesystem. Resolving first matches tests/run-tests.test.py and\n"
    "leaves the normal path unchanged.\n"
    "\n"
    f"{ATTRIBUTION}\n"
    "EOF\n"
    ")\" -- $D/tests/capture-script-behavior.test.py 2>&1 | tail -3; git log -n 5 --format='%h %s'"
)

# Rows marked False cannot run against real git as written.
#
# A -m after -- names a missing path, and the landed 1ac7104f
# command starts with a cd into this repo.
#
# macOS /bin/bash 3.2 rejects an apostrophe inside the HEREDOC
# form's body, which zsh and newer bash accept.
CHECKED_FORMS = [
    (
        "a multi-line double-quoted message",
        f'git add notes.txt && git commit -m "{SUBJECT_OVER_CAP}\n\nWhy the cap exists.\n\n{ATTRIBUTION}"',
        [SUBJECT_OVER_CAP],
        True,
    ),
    ("a single-quoted message", f"git commit -m '{SUBJECT_OVER_CAP}' notes.txt", [SUBJECT_OVER_CAP], True),
    (
        "an escaped double quote inside a double-quoted message",
        'git commit -m "fix(git-guard): stop a \\"quoted\\" commit subject longer than a cap" notes.txt',
        [QUOTED_SUBJECT],
        True,
    ),
    (
        "a short first -m followed by a long second -m",
        f'git commit -m "{SHORT_SUBJECT}" -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SHORT_SUBJECT],
        True,
    ),
    (
        "an empty first -m followed by a long second -m",
        f'git commit -m "" -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "a first paragraph spread over two lines",
        f'git commit -m "{TWO_LINE_FIRST}\n{TWO_LINE_SECOND}\n\nBody." notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    ("--message=<msg>", f'git commit --message="{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    ("--message <msg>", f"git commit --message '{SUBJECT_OVER_CAP}' notes.txt", [SUBJECT_OVER_CAP], True),
    ("-m with its value attached", f'git commit -m"{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    ("an -am cluster with the value as the next word", f'git commit -am "{SUBJECT_OVER_CAP}"', [SUBJECT_OVER_CAP], True),
    ("a -qm cluster with the value attached", f'git commit -qm"{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    (
        "-F - reading a single-quoted heredoc",
        f"git add notes.txt && git commit -F - <<'EOF'\n{SUBJECT_OVER_CAP}\n\nBody line.\nEOF",
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "-F- reading a double-quoted heredoc",
        f'git commit -F- notes.txt <<"EOF"\n{SUBJECT_OVER_CAP}\nEOF',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "--file=- reading a tab-stripped heredoc",
        f"git commit --file=- notes.txt <<-'EOF'\n\t{SUBJECT_OVER_CAP}\n\n\tTabbed body.\n\tEOF",
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "--file - reading a heredoc with another delimiter",
        f"git commit --file - notes.txt <<'MSG'\n{SUBJECT_OVER_CAP}\nMSG",
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "the commit-standards HEREDOC form",
        "git add notes.txt && git commit -m \"$(cat <<'EOF'\n"
        f"{SUBJECT_OVER_CAP}\n\nBody with a `backtick` in it.\n\n{ATTRIBUTION}\nEOF\n)\"",
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "the commit-standards HEREDOC form with an apostrophe in the body",
        "git add notes.txt && git commit -m \"$(cat <<'EOF'\n"
        f"{SUBJECT_OVER_CAP}\n\nThe checker's body text.\n\n{ATTRIBUTION}\nEOF\n)\"",
        [SUBJECT_OVER_CAP],
        False,
    ),
    (
        "the HEREDOC form with a tab-stripped double-quoted delimiter",
        f'git commit -m "$(cat <<-"EOF"\n\t{SUBJECT_OVER_CAP}\n\n\tBody.\n\tEOF\n)" notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "the HEREDOC form followed by pathspecs after --",
        "git add notes.txt other.txt && git commit -m \"$(cat <<'EOF'\n"
        f"{SUBJECT_AT_CAP}\n\nBody.\n\n{ATTRIBUTION}\nEOF\n)\" -- notes.txt other.txt",
        [SUBJECT_AT_CAP],
        True,
    ),
    (
        "git -C and -c global options before commit",
        f'git -C . -c user.name=Someone commit -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    ("a git --no-pager flag before commit", f'git --no-pager commit -m "{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    ("a git -P flag before commit", f'git -P commit -m "{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    (
        "a git --git-dir=<path> option before commit",
        f'git --git-dir=.git commit -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "git --git-dir and --work-tree options with their values as separate words",
        f'git --git-dir .git --work-tree . commit -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    ("an option after a pathspec", f'git commit notes.txt -m "{SUBJECT_OVER_CAP}"', [SUBJECT_OVER_CAP], True),
    ("-- ending option parsing", f'git commit -m "{SUBJECT_OVER_CAP}" -- notes.txt', [SUBJECT_OVER_CAP], True),
    ("the landed 1ac7104f command", LANDED_COMMAND, [LANDED_SUBJECT], False),
    (
        "a variable pathspec after --",
        f'D=.; git commit -m "{SUBJECT_OVER_CAP}" -- $D/notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "an array pathspec after --",
        f'F=(notes.txt other.txt); git commit -m "{SUBJECT_OVER_CAP}" -- "${{F[@]}}"',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "a command substitution pathspec after --",
        f'git add notes.txt && git commit -m "{SUBJECT_OVER_CAP}" -- $(git diff --cached --name-only)',
        [SUBJECT_OVER_CAP],
        True,
    ),
    (
        "an -m after -- read as a pathspec",
        f'git commit -m "{SUBJECT_AT_CAP}" -- notes.txt -m "{SUBJECT_OVER_CAP}"',
        [SUBJECT_AT_CAP],
        False,
    ),
    (
        "commits chained with &&, ;, || and newlines",
        f'git commit -m "{SUBJECT_AT_CAP}" notes.txt && echo again >> notes.txt; '
        f'false || git commit -m "{SHORT_SUBJECT}" notes.txt\n'
        f'echo final >> notes.txt\ngit commit -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SUBJECT_AT_CAP, SHORT_SUBJECT, SUBJECT_OVER_CAP],
        True,
    ),
    ("the command wrapper", f'command git commit -m "{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    (
        "the env wrapper with an assignment",
        f'env GIT_AUTHOR_NAME=Someone git commit -m "{SUBJECT_OVER_CAP}" notes.txt',
        [SUBJECT_OVER_CAP],
        True,
    ),
    ("a leading assignment", f'LC_ALL=C git commit -m "{SUBJECT_OVER_CAP}" notes.txt', [SUBJECT_OVER_CAP], True),
    (
        "the main session's guarded commit chain",
        'staged=$(git diff --cached --name-only) && [ -z "$staged" ] && git add notes.txt other.txt'
        f" && git commit -F - -- notes.txt other.txt <<'EOF'\n{SUBJECT_OVER_CAP}\n\nBody.\n\n{ATTRIBUTION}\nEOF",
        [SUBJECT_OVER_CAP],
        True,
    ),
    ("trailing spaces after the subject", f'git commit -m "{SUBJECT_AT_CAP}   " notes.txt', [SUBJECT_AT_CAP], True),
    (
        "a no-break space ending the subject",
        f'git commit -m "{NO_BREAK_SPACE_SUBJECT}" notes.txt',
        [NO_BREAK_SPACE_SUBJECT],
        True,
    ),
    (
        "a line separator inside the subject",
        f'git commit -m "{LINE_SEPARATOR_SUBJECT}" notes.txt',
        [LINE_SEPARATOR_SUBJECT],
        True,
    ),
    (
        "output redirections on the commit",
        f'git commit -m "{SUBJECT_OVER_CAP}" notes.txt >/dev/null 2>&1 && '
        f'echo again >> notes.txt && git commit -m "{SUBJECT_OVER_CAP}" notes.txt &>commit.log'
        f' && echo last >> notes.txt && git commit -m "{SUBJECT_OVER_CAP}" notes.txt >>commit.log',
        [SUBJECT_OVER_CAP, SUBJECT_OVER_CAP, SUBJECT_OVER_CAP],
        True,
    ),
]

# Each subject here would deny if the checker could be sure.
FAIL_OPEN_FORMS = [
    ("no message, so git opens the editor", "git commit notes.txt"),
    ("-F naming a file", "git commit -F msg.txt notes.txt"),
    ("-m together with -F", f"git commit -m \"{SUBJECT_OVER_CAP}\" -F - <<'EOF'\n{SUBJECT_OVER_CAP}\nEOF"),
    ("ANSI-C $'...' quoting", f"git commit -m $'{SUBJECT_OVER_CAP}' notes.txt"),
    ("a variable expansion", f'git commit -m "{SUBJECT_OVER_CAP} $SUFFIX" notes.txt'),
    ("a command substitution outside the HEREDOC form", f'git commit -m "$(echo {SUBJECT_OVER_CAP})" notes.txt'),
    ("a backtick", f'git commit -m "{SUBJECT_OVER_CAP} `date`" notes.txt'),
    ("a backslash-newline", f'git commit -m "{SUBJECT_OVER_CAP}\\\nmore" notes.txt'),
    ("a here-string", f"git commit -F - notes.txt <<< '{SUBJECT_OVER_CAP}'"),
    ("an unquoted heredoc delimiter", f"git commit -F - notes.txt <<EOF\n{SUBJECT_OVER_CAP}\nEOF"),
    ("-F - fed by a pipe", f"cat <<'EOF' | git commit -F - notes.txt\n{SUBJECT_OVER_CAP}\nEOF"),
    ("-F - fed by an input redirection", "git commit -F - notes.txt < msg.txt"),
    ("a heredoc with no terminator", f"git commit -F - notes.txt <<'EOF'\n{SUBJECT_OVER_CAP}"),
    ("two heredocs on the commit", f"git commit -F - notes.txt <<'A' <<'B'\n{SUBJECT_OVER_CAP}\nA\n{SUBJECT_OVER_CAP}\nB"),
    ("a glob pathspec", f'git commit -m "{SUBJECT_OVER_CAP}" *.txt'),
    ("a tilde pathspec", f'git commit -m "{SUBJECT_OVER_CAP}" ~/notes.txt'),
    ("a brace pathspec", f'git commit -m "{SUBJECT_OVER_CAP}" {{notes,other}}.txt'),
    ("a variable that may expand to options", f'git commit $OPTS -m "{SUBJECT_OVER_CAP}"'),
    ("a variable pathspec with no --", f'git commit -m "{SUBJECT_OVER_CAP}" $FILE'),
    ("a variable inside the message when a -- follows", f'git commit -m "$SUBJ{SUBJECT_OVER_CAP}" -- notes.txt'),
    ("a -- taken as the value of -m", f'git commit -m "{SUBJECT_OVER_CAP}" -m -- $D'),
    ("an input redirection tainting the whole stage past --", f'git commit -m "{SUBJECT_OVER_CAP}" -- $D <"$MSG_FILE"'),
    ("a subshell", f'(git commit -m "{SUBJECT_OVER_CAP}" notes.txt)'),
    ("a commit inside a comment", f'echo ready # then; git commit -m "{SUBJECT_OVER_CAP}" notes.txt'),
    ("-C reusing a message", f'git commit -C HEAD -m "{SUBJECT_OVER_CAP}"'),
    ("-c reusing a message", f'git commit -c HEAD -m "{SUBJECT_OVER_CAP}"'),
    ("--fixup", f'git commit --fixup=HEAD -m "{SUBJECT_OVER_CAP}"'),
    ("--squash", f'git commit --squash=HEAD -m "{SUBJECT_OVER_CAP}"'),
    ("-e opening the editor", f'git commit -e -m "{SUBJECT_OVER_CAP}"'),
    ("--edit opening the editor", f'git commit --edit -m "{SUBJECT_OVER_CAP}"'),
    ("-t naming a template", f'git commit -t tpl.txt -m "{SUBJECT_OVER_CAP}"'),
    ("--template naming a template", f'git commit --template=tpl.txt -m "{SUBJECT_OVER_CAP}"'),
    ("--cleanup choosing a mode", f'git commit --cleanup=verbatim -m "{SUBJECT_OVER_CAP}"'),
    ("an unknown short option", f'git commit -s -m "{SUBJECT_OVER_CAP}" notes.txt'),
    ("an abbreviated long option", f'git commit --mess="{SUBJECT_OVER_CAP}" notes.txt'),
    ("an unknown long option", f'git commit --dry-run -m "{SUBJECT_OVER_CAP}" notes.txt'),
    ("a git --config-env=<name>=<var> option", f'git --config-env=commit.cleanup=CLEANUP commit -m "{SUBJECT_OVER_CAP}" notes.txt'),
    ("a git --config-env option with its value as a separate word", f'git --config-env commit.cleanup=CLEANUP commit -m "{SUBJECT_OVER_CAP}" notes.txt'),
    ("an unknown git global option", f'git --exec-path=/x commit -m "{SUBJECT_OVER_CAP}" notes.txt'),
    ("a git -c commit.* setting", f'git -c commit.cleanup=verbatim commit -m "{SUBJECT_OVER_CAP}"'),
    ("a git -c core.commentChar setting in any case", f'git -c Core.CommentChar=";" commit -m "{SUBJECT_OVER_CAP}"'),
    ("a git -c core.commentString setting", f'git -c core.commentString=// commit -m "{SUBJECT_OVER_CAP}"'),
    ("env with an option", f'env -i git commit -m "{SUBJECT_OVER_CAP}" notes.txt'),
    (
        "git config passed through the environment",
        "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=commit.cleanup GIT_CONFIG_VALUE_0=verbatim"
        f' git commit -m "{SUBJECT_OVER_CAP}" notes.txt',
    ),
]


def _run_checker(command, checker_path=CHECKER, cwd=None):
    env = {key: value for key, value in os.environ.items() if key != COMMIT_CWD_ENV}
    if cwd is not None:
        env[COMMIT_CWD_ENV] = str(cwd)
    return subprocess.run(
        [sys.executable, str(checker_path), command],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


@pytest.fixture
def run_checker(capsys, monkeypatch):
    def run(command, cwd=None):
        monkeypatch.delenv(COMMIT_CWD_ENV, raising=False)
        if cwd is not None:
            monkeypatch.setenv(COMMIT_CWD_ENV, str(cwd))
        argv = [str(CHECKER), command]
        returncode = checker.main(argv)
        output = capsys.readouterr()
        return subprocess.CompletedProcess(argv, returncode, output.out, output.err)

    return run


def test_subject_constants_sit_on_either_side_of_the_cap():
    assert len(SUBJECT_AT_CAP) == 64
    assert len(SUBJECT_OVER_CAP) == 65
    assert len(TWO_LINE_FIRST) + 1 + len(TWO_LINE_SECOND) == 65


class TestSubjectCap:
    def test_should_allow_a_subject_of_exactly_64_characters(self):
        result = _run_checker(f'git commit -m "{SUBJECT_AT_CAP}"')

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_deny_a_subject_of_65_characters(self):
        result = _run_checker(f'git commit -m "{SUBJECT_OVER_CAP}"')

        assert result.returncode == 0
        assert result.stdout != ""

    def test_should_deny_a_two_line_first_paragraph_joined_past_the_cap(self, run_checker):
        result = run_checker(f'git commit -m "{TWO_LINE_FIRST}\n{TWO_LINE_SECOND}"')

        assert result.returncode == 0
        assert result.stdout != ""

    def test_should_allow_a_short_first_message_followed_by_a_long_one(self, run_checker):
        result = run_checker(f'git commit -m "{SHORT_SUBJECT}" -m "{SUBJECT_OVER_CAP}"')

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_deny_an_empty_first_message_followed_by_a_long_one(self, run_checker):
        result = run_checker(f'git commit -m "" -m "{SUBJECT_OVER_CAP}"')

        assert result.returncode == 0
        assert result.stdout != ""

    def test_should_name_the_length_the_cap_and_the_subject_in_the_reason(self, run_checker):
        result = run_checker(f'git commit -m "{SUBJECT_OVER_CAP}"')

        assert "65" in result.stdout
        assert "64" in result.stdout
        assert SUBJECT_OVER_CAP in result.stdout
        assert "body" in result.stdout


class TestCheckedForms:
    @pytest.mark.parametrize(
        "command,expected_subjects",
        [(command, subjects) for _name, command, subjects, _oracle in CHECKED_FORMS],
        ids=[name for name, _command, _subjects, _oracle in CHECKED_FORMS],
    )
    def test_should_compute_the_subjects_git_records(self, command, expected_subjects):
        assert checker.compute_subjects(command) == expected_subjects

    @pytest.mark.parametrize(
        "command,expected_subjects",
        [(command, subjects) for _name, command, subjects, _oracle in CHECKED_FORMS],
        ids=[name for name, _command, _subjects, _oracle in CHECKED_FORMS],
    )
    def test_should_deny_from_the_cli_exactly_when_a_subject_runs_past_the_cap(self, command, expected_subjects, run_checker):
        over_cap = [subject for subject in expected_subjects if len(subject) > 64]

        result = run_checker(command)

        assert result.returncode == 0
        assert (result.stdout != "") == bool(over_cap)
        if over_cap:
            assert f"subject is {len(over_cap[0])} characters" in result.stdout


class TestFailOpen:
    @pytest.mark.parametrize(
        "command",
        [command for _name, command in FAIL_OPEN_FORMS],
        ids=[name for name, _command in FAIL_OPEN_FORMS],
    )
    def test_should_allow_with_no_output_when_it_cannot_be_sure(self, command, run_checker):
        result = run_checker(command)

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_allow_when_the_parse_lib_is_missing(self, tmp_path):
        lonely_checker = tmp_path / CHECKER.name
        shutil.copy(CHECKER, lonely_checker)

        # Only the parse lib stays missing: the checker's own
        # sibling modules must load for it to run at all.
        for sibling in ("shell-stage-lexer.py", "commit-stage-reader.py"):
            shutil.copy(LIB_DIR / sibling, tmp_path / sibling)

        result = _run_checker(f'git commit -m "{SUBJECT_OVER_CAP}"', checker_path=lonely_checker)

        assert (result.returncode, result.stdout) == (0, "")


def _write_message_file(directory, subject, name="msg.txt"):
    path = directory / name
    path.write_text(f"{subject}\n\nWhy the change exists.\n\n{ATTRIBUTION}\n")
    return path


def _assert_denied(result, subject):
    assert result.returncode == 0
    assert f"subject is {len(subject)} characters" in result.stdout


class TestMessageFile:
    @pytest.mark.parametrize(
        "template",
        [
            "git commit -F {path}",
            "git commit -F{path}",
            "git commit --file {path}",
            "git commit --file={path}",
            "git commit -q -F {path} --no-verify",
            "git commit -qF {path}",
            "git commit -F {path} --trailer 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'",
            "git add notes.txt && git commit -q -F '{path}'",
        ],
        ids=[
            "-F with a separate path",
            "-F with the path attached",
            "--file with a separate path",
            "--file=path",
            "-q and --no-verify around -F",
            "a -qF cluster",
            "a --trailer after -F",
            "a quoted path after an add",
        ],
    )
    def test_should_deny_a_message_file_whose_subject_runs_past_the_cap(self, tmp_path, template, run_checker):
        path = _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = run_checker(template.format(path=path))

        _assert_denied(result, SUBJECT_OVER_CAP)

    def test_should_resolve_a_relative_path_against_the_hook_cwd(self, tmp_path):
        _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = _run_checker("git commit -F msg.txt", cwd=tmp_path)

        _assert_denied(result, SUBJECT_OVER_CAP)

    def test_should_allow_a_message_file_whose_subject_is_exactly_64_characters(self, tmp_path, run_checker):
        path = _write_message_file(tmp_path, SUBJECT_AT_CAP)

        result = run_checker(f"git commit -F {path}")

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_join_a_two_line_first_paragraph_of_the_file_past_the_cap(self, tmp_path, run_checker):
        path = tmp_path / "msg.txt"
        path.write_text(f"{TWO_LINE_FIRST}\n{TWO_LINE_SECOND}\n\nBody.\n")

        result = run_checker(f"git commit -F {path}")

        _assert_denied(result, SUBJECT_OVER_CAP)

    def test_should_allow_when_the_message_file_does_not_exist(self, tmp_path, run_checker):
        result = run_checker(f"git commit -F {tmp_path / 'missing.txt'}")

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_allow_when_the_message_path_is_a_directory(self, tmp_path, run_checker):
        result = run_checker(f"git commit -F {tmp_path}")

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_allow_a_relative_path_after_a_cd_since_the_directory_moved(self, tmp_path):
        _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = _run_checker("cd /tmp && git commit -F msg.txt", cwd=tmp_path)

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_allow_a_relative_path_under_git_dash_c_since_git_moves_first(self, tmp_path):
        _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = _run_checker("git -C /tmp commit -F msg.txt", cwd=tmp_path)

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_allow_when_a_message_and_a_file_are_both_given_since_git_rejects_it(self, tmp_path, run_checker):
        path = _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = run_checker(f'git commit -m "{SHORT_SUBJECT}" -F {path}')

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_allow_when_the_editor_can_rewrite_the_file_message(self, tmp_path, run_checker):
        path = _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = run_checker(f"git commit -e -F {path}")

        assert (result.returncode, result.stdout) == (0, "")


class TestMessageFileInAssignedVariable:
    @pytest.mark.parametrize(
        "template",
        [
            'S={dir} && git commit -q -F "$S/msg.txt"',
            'S={dir}; git commit -F "$S/msg.txt"',
            "S={dir}\ngit commit -F $S/msg.txt",
            'S={dir} && git commit --file="${{S}}/msg.txt"',
            "S='{dir}' && git commit -F $S/msg.txt",
            'OLD=/nowhere; S={dir}; git commit -F "$S/msg.txt"',
            'S=/nowhere; S={dir}; git commit -F "$S/msg.txt"',
            'S={dir} && staged=$(git diff --cached --name-only) && [ -z "$staged" ]'
            ' && git add a.ts && git commit -q -F "$S/msg.txt"'
            " --trailer 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'",
        ],
        ids=[
            "an && chain and a quoted reference",
            "a semicolon before the commit",
            "a newline before an unquoted reference",
            "a braced reference after --file=",
            "a single-quoted assignment value",
            "an unrelated variable assigned first",
            "a reassignment that replaces an earlier value",
            "the staged-check chain with a trailer",
        ],
    )
    def test_should_deny_when_the_path_comes_from_a_literal_assignment(self, tmp_path, template, run_checker):
        _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = run_checker(template.format(dir=tmp_path))

        _assert_denied(result, SUBJECT_OVER_CAP)

    def test_should_allow_a_short_subject_read_through_an_assigned_variable(self, tmp_path, run_checker):
        _write_message_file(tmp_path, SUBJECT_AT_CAP)

        result = run_checker(f'S={tmp_path} && git commit -F "$S/msg.txt"')

        assert (result.returncode, result.stdout) == (0, "")

    @pytest.mark.parametrize(
        "template",
        [
            'git commit -F "$S/msg.txt"',
            'S=$(pwd) && git commit -F "$S/msg.txt"',
            'S={dir}; S=$(pwd); git commit -F "$S/msg.txt"',
            'S="$HOME" && git commit -F "$S/msg.txt"',
            'S={dir} | cat; git commit -F "$S/msg.txt"',
            '( S={dir} ); git commit -F "$S/msg.txt"',
            'true || S={dir}; git commit -F "$S/msg.txt"',
            'S={dir} & git commit -F "$S/msg.txt"',
            'S={dir}; read S; git commit -F "$S/msg.txt"',
            'S={dir}; export S=/elsewhere; git commit -F "$S/msg.txt"',
            'S={dir}; git commit -F "$S/$NAME.txt"',
            'S={dir}; git commit -F "$(echo $S)/msg.txt"',
            'S={dir}; git commit -F "$S"/*.txt',
            "S={dir}; git commit -F \"`echo $S`/msg.txt\"",
            'S="{dir}/with space" && git commit -F $S/msg.txt',
            'S={dir} git commit -F "$S/msg.txt"',
        ],
        ids=[
            "a variable never assigned",
            "a variable assigned from a command substitution",
            "a literal later replaced by a command substitution",
            "a variable assigned from another variable",
            "an assignment piped to another command",
            "an assignment inside a subshell",
            "an assignment that only runs when an earlier command fails",
            "an assignment in a background job",
            "a variable overwritten by read",
            "a variable overwritten by export",
            "a second unassigned variable in the path",
            "a command substitution around the variable",
            "a glob after the variable",
            "a backtick substitution around the variable",
            "an unquoted value that word splitting would break",
            "an assignment prefixing the commit itself",
        ],
    )
    def test_should_allow_when_the_path_cannot_be_resolved_for_sure(self, tmp_path, template, run_checker):
        _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = run_checker(template.format(dir=tmp_path), cwd=tmp_path)

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_still_bail_on_an_expansion_in_any_other_word_before_the_options_end(self, tmp_path, run_checker):
        _write_message_file(tmp_path, SUBJECT_OVER_CAP)

        result = run_checker(f'S={tmp_path}; git commit -F "$S/msg.txt" "$(echo notes.txt)"')

        assert (result.returncode, result.stdout) == (0, "")


VENDOR_ENV = "CLAUDE_GIT_COMMIT_VENDOR"
OPENAI_ATTRIBUTION = "Co-Authored-By: Codex Sol 6.2 <noreply@openai.com>"


def _run_attribution_check(command, vendor=None):
    env = {**os.environ, VENDOR_ENV: vendor} if vendor else None
    return subprocess.run(
        [sys.executable, str(CHECKER), checker.ATTRIBUTED_FLAG, command],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )


ATTRIBUTED_COMMIT = f'git commit --allow-empty -m "{SHORT_SUBJECT}" -m "{ATTRIBUTION}"'
OPENAI_COMMIT = f'git commit --allow-empty -m "{SHORT_SUBJECT}" -m "{OPENAI_ATTRIBUTION}"'


class TestAttributionByVendor:
    def test_should_attribute_the_openai_noreply_trailer_on_a_codex_commit(self):
        result = _run_attribution_check(OPENAI_COMMIT, vendor="codex")

        assert (result.returncode, result.stdout) == (0, checker.ATTRIBUTED_VERDICT)

    def test_should_withhold_the_verdict_for_the_openai_trailer_on_a_claude_code_commit(self):
        result = _run_attribution_check(OPENAI_COMMIT, vendor="claude")

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_withhold_the_verdict_for_the_anthropic_trailer_on_a_codex_commit(self):
        result = _run_attribution_check(ATTRIBUTED_COMMIT, vendor="codex")

        assert (result.returncode, result.stdout) == (0, "")

    def test_should_withhold_the_verdict_for_any_trailer_when_the_vendor_is_unknown(self):
        result = _run_attribution_check(ATTRIBUTED_COMMIT, vendor="gemini")

        assert (result.returncode, result.stdout) == (0, "")


class TestAttributionAcrossSeveralCommits:
    """The attribution check must read every commit a command
    runs: one it cannot read may lack the trailer, so the whole
    command reads as unattributed."""

    @pytest.mark.parametrize(
        "unreadable_commit",
        [
            pytest.param(f'git commit --allow-empty -m "$SUBJECT" -m "{ATTRIBUTION}"', id="expanded-message"),
            pytest.param(f'git commit --allow-empty -s -m "{SHORT_SUBJECT}" -m "{ATTRIBUTION}"', id="unknown-option"),
            pytest.param("git commit --allow-empty -F - < msg.txt", id="message-from-stdin"),
            pytest.param("git commit --allow-empty -F missing-message.txt", id="missing-message-file"),
            pytest.param(f"eval 'git commit --allow-empty -m \"{SHORT_SUBJECT}\"'", id="commit-run-through-eval"),
            pytest.param(f'$GIT commit --allow-empty -m "{SHORT_SUBJECT}"', id="expanded-command-word"),
            pytest.param(f'"$G" commit --allow-empty -m "{SHORT_SUBJECT}"', id="quoted-expanded-command-word"),
            pytest.param(f'${{GIT}} commit --allow-empty -m "{SHORT_SUBJECT}"', id="braced-expanded-command-word"),
            pytest.param(f'alias g=git && g commit --allow-empty -m "{SHORT_SUBJECT}"', id="alias-command-word"),
            pytest.param(f'git ci --allow-empty -m "{SHORT_SUBJECT}"', id="unknown-git-subcommand"),
            pytest.param(f'git --config-env=alias.ci=GIT_ALIAS ci -m "{SHORT_SUBJECT}"', id="alias-from-config-env"),
        ],
    )
    def test_should_withhold_the_verdict_when_any_commit_cannot_be_read(self, unreadable_commit, capsys):
        returncode = checker.main([str(CHECKER), checker.ATTRIBUTED_FLAG, f"{unreadable_commit} && {ATTRIBUTED_COMMIT}"])
        output = capsys.readouterr()

        assert (returncode, output.out) == (0, "")

    def test_should_still_attribute_when_only_a_non_commit_stage_expands(self, capsys):
        returncode = checker.main([str(CHECKER), checker.ATTRIBUTED_FLAG, f'echo "$HOME" && {ATTRIBUTED_COMMIT}'])
        output = capsys.readouterr()

        assert (returncode, output.out) == (0, checker.ATTRIBUTED_VERDICT)

    def test_should_report_no_commit_for_a_command_that_runs_none(self):
        result = _run_attribution_check("git status && cat hooks/check-git-commands.py hooks/lib/check-commit-subject-length.py")

        assert (result.returncode, result.stdout) == (0, checker.NO_COMMIT_VERDICT)

    def test_should_attribute_two_commits_that_both_carry_the_trailer(self, capsys):
        returncode = checker.main([str(CHECKER), checker.ATTRIBUTED_FLAG, f"{ATTRIBUTED_COMMIT} && {ATTRIBUTED_COMMIT}"])
        output = capsys.readouterr()

        assert (returncode, output.out) == (0, checker.ATTRIBUTED_VERDICT)


def _git_env(home):
    inherited = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return {
        **inherited,
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Ana Souza",
        "GIT_AUTHOR_EMAIL": "ana.souza@example.com",
        "GIT_AUTHOR_DATE": "2026-03-14T09:30:00Z",
        "GIT_COMMITTER_NAME": "Ana Souza",
        "GIT_COMMITTER_EMAIL": "ana.souza@example.com",
        "GIT_COMMITTER_DATE": "2026-03-14T09:30:00Z",
    }


def _git(repo, env, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        env=env,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")


@pytest.fixture(scope="session")
def oracle_repo_template(tmp_path_factory):
    directory = tmp_path_factory.mktemp("subject-oracle")
    repo = directory / "repo"
    repo.mkdir()
    env = _git_env(directory)
    _git(repo, env, "init", "-q", "--template=", "-b", "main")
    (repo / "notes.txt").write_text("first draft\n")
    (repo / "other.txt").write_text("first draft\n")
    _git(repo, env, "add", "notes.txt", "other.txt")
    _git(repo, env, "-c", "maintenance.auto=false", "commit", "-q", "-m", "init")
    head = _git(repo, env, "rev-parse", "HEAD").removesuffix("\n")
    return repo, head


class TestRealGitOracle:
    @pytest.mark.parametrize(
        "command,expected_subjects",
        [(command, subjects) for _name, command, subjects, is_oracle in CHECKED_FORMS if is_oracle],
        ids=[name for name, _command, _subjects, is_oracle in CHECKED_FORMS if is_oracle],
    )
    def test_should_match_the_subject_real_git_records(self, tmp_path, command, expected_subjects, oracle_repo_template):
        repo = tmp_path / "repo"
        template, head_before = oracle_repo_template
        shutil.copytree(template, repo)
        env = _git_env(tmp_path)
        (repo / "notes.txt").write_text("second draft\n")
        (repo / "other.txt").write_text("second draft\n")
        run = subprocess.run(["bash", "-c", command], cwd=repo, env=env, capture_output=True, check=False)

        assert run.returncode == 0, run.stderr.decode("utf-8", "replace")
        recorded_commit = _git(repo, env, "log", "-1", "--format=%H%x00%s").removesuffix("\n")
        head_after, recorded_subject = recorded_commit.split("\x00", 1)
        assert head_after != head_before
        assert checker.compute_subjects(command)[-1:] == [recorded_subject]
