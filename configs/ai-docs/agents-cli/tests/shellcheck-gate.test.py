"""Runs shellcheck over every tracked *.sh in this repo, and
over fixtures proving the gate still detects a violation.

A gate asserting only "the repo is clean" stays green once it
has stopped looking at all. The fixture cases are what tell
those two states apart.

Needs shellcheck on PATH. Without it every case fails, never
skips, the same gap run-tests.py closes for pytest.

Usage:
  ./run-tests.py <this file>
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]

# SC2016: a single-quoted literal $VAR is a deliberate idiom
# here, in fixtures and awk programs; install.sh marks it too.
SHELLCHECK_EXCLUDES = "SC2016"


def keep_existing_paths(nul_separated_paths):
    """Of the NUL-separated repo-relative paths, the ones still
    on disk. A concurrent session can have a deletion staged
    while git ls-files still reports the path, and shellcheck
    exits non-zero on a missing file."""
    paths = [path for path in nul_separated_paths.split("\0") if path]
    return [path for path in paths if (REPO_ROOT / path).is_file()]


def tracked_shell_files():
    listed = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", "*.sh"],
        capture_output=True,
        text=True,
        check=True,
    )
    return keep_existing_paths(listed.stdout)


@pytest.fixture
def run_shellcheck(tmp_path):
    """Every finding over the given paths, one gcc-format line
    each, stdout and stderr merged.

    -x -P SCRIPTDIR follows sourced files, so SC1091 is resolved
    rather than muted. No --severity floor: SC2094 ships as a
    note, so a warning floor would drop it silently."""
    if shutil.which("shellcheck") is None:
        pytest.fail("shellcheck: command not found (install.sh installs it)")
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "LC_ALL": "C"}

    def run(*paths):
        return subprocess.run(
            ["shellcheck", "-x", "-P", "SCRIPTDIR", "-f", "gcc", "-e", SHELLCHECK_EXCLUDES, *map(str, paths)],
            cwd=REPO_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    return run


@pytest.fixture
def write_fixture(tmp_path):
    fixtures_dir = tmp_path / "fixtures"
    fixtures_dir.mkdir()

    def write(name, content):
        path = fixtures_dir / name
        path.write_text(content)
        return path

    return write


class TestViolationDetectionHappy:
    def test_should_report_an_unquoted_variable_which_shellcheck_ranks_below_warning(
        self, run_shellcheck, write_fixture
    ):
        fixture = write_fixture("unquoted.sh", "#!/usr/bin/env bash\ngreet() {\n  echo $1\n}\n")

        result = run_shellcheck(fixture)

        assert "SC2086" in result.stdout

    def test_should_report_reading_and_writing_one_file_in_a_single_pipeline_dropped_by_a_warning_severity_floor(
        self, run_shellcheck, write_fixture
    ):
        fixture = write_fixture("same-file.sh", '#!/usr/bin/env bash\ndedupe() {\n  sort "$1" > "$1"\n}\n')

        result = run_shellcheck(fixture)

        assert "SC2094" in result.stdout

    def test_should_exit_non_zero_when_a_file_has_a_violation(self, run_shellcheck, write_fixture):
        fixture = write_fixture("exit-code.sh", "#!/usr/bin/env bash\necho $1\n")

        result = run_shellcheck(fixture)

        assert result.returncode == 1, result.stdout


class TestExcludedCodesHappy:
    def test_should_report_nothing_for_the_repos_intentional_single_quoted_var_idiom(
        self, run_shellcheck, write_fixture
    ):
        fixture = write_fixture(
            "single-quoted.sh",
            "#!/usr/bin/env bash\nprint_template() {\n  printf \"%s\\n\" 'literal $HOME stays unexpanded'\n}\n",
        )

        result = run_shellcheck(fixture)

        assert result.stdout.strip() == ""


class TestMissingPathHandlingCorner:
    def test_should_skip_a_listed_path_that_is_no_longer_on_disk(self):
        kept = keep_existing_paths("install.sh\0deleted-by-another-session.sh\0")

        assert kept == ["install.sh"]


class TestRepoWideGateHappy:
    def test_should_report_no_shellcheck_violation_across_every_tracked_shell_file(self, run_shellcheck):
        result = run_shellcheck(*tracked_shell_files())

        assert result.stdout.strip() == ""
