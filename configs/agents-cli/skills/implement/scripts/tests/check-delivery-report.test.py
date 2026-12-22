import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-delivery-report.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

GIT_IDENTITY = ["-c", "user.name=Test Runner", "-c", "user.email=test@example.com"]

REPORT_NAME = "delivery-report_demo.md"
SESSION = "1a2b3c4d"


def git(repo, *args):
    return subprocess.run(
        ["git", *GIT_IDENTITY, *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )


def commit_file(repo, relative_path, content="changed\n"):
    path = repo / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    git(repo, "add", relative_path)
    git(repo, "-c", "maintenance.auto=false", "commit", "--quiet", "-m", f"Touch {relative_path}")
    return git(repo, "rev-parse", "HEAD").stdout.strip()[:7]


@pytest.fixture(scope="module")
def seed_repo(tmp_path_factory):
    """A repo on `main` with one source file; returns the repo
    and the 7-char commit a proof would be stamped with."""
    repo = tmp_path_factory.mktemp("delivery-report-repo")
    git(repo, "init", "--quiet", "--template=", "--initial-branch", "main")
    stamp = commit_file(repo, "src/app.py", "print('v1')\n")
    return repo, stamp


@pytest.fixture
def repo_with_stamp(tmp_path, seed_repo):
    source, stamp = seed_repo
    return shutil.copytree(source, tmp_path / "repo"), stamp


def add_proof(repo, name, folder="proofs"):
    path = repo / folder / "demo" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}\n")
    return f"{folder}/demo/{name}"


def proof_name(stamp, what="api-call", dirty=False):
    return f"{stamp}{'-dirty' if dirty else ''}-{what}-{SESSION}.json"


def write_report(repo, *changelog_bullets, below=""):
    body = "# Delivery report\n\n## Changelog\n\n"
    body += "".join(f"- {bullet}\n" for bullet in changelog_bullets)
    body += f"\n## Evidence\n\n{below}"
    (repo / REPORT_NAME).write_text(body)
    return repo / REPORT_NAME


def script_env():
    child_env = os.environ.copy()
    if child_env.get("MUTANT_UNDER_TEST") == "stats":
        child_env.pop("MUTANT_UNDER_TEST")
    return child_env


def run_script(cwd, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=script_env(),
    )


@pytest.fixture
def delivery_checker():
    spec = importlib.util.spec_from_file_location("check-delivery-report", SCRIPT)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker


def test_checker_reports_missing_and_current_proof_in_process(repo_with_stamp, monkeypatch, capsys, delivery_checker):
    repo, stamp = repo_with_stamp
    monkeypatch.chdir(repo)
    proof = add_proof(repo, proof_name(stamp))
    write_report(repo, f"Added retry - proof: {proof}")
    assert delivery_checker.main([REPORT_NAME]) == 0
    assert capsys.readouterr().out == ""
    (repo / proof).unlink()
    assert delivery_checker.main([REPORT_NAME]) == 1
    captured = capsys.readouterr()
    assert "dead" in captured.out
    assert proof in captured.out
    assert captured.err == ""


def test_unproven_claim_lists_all_accepted_evidence_forms(repo_with_stamp, monkeypatch, capsys, delivery_checker):
    repo, _ = repo_with_stamp
    monkeypatch.chdir(repo)
    claim = "Raised the retry limit from 3 to 5 - proof:"
    write_report(repo, claim)

    assert delivery_checker.main([REPORT_NAME]) == 1
    captured = capsys.readouterr()
    assert captured.out == (
        f"unproven: {claim} - no proof - needs a proofs/ link, a NOT PROVEN or "
        "PENDING AFTER DEPLOY line, or a path:line citation\n"
    )
    assert captured.err == ""


def check_proof_after(repo, stamp, name=None):
    """Report whose one changelog bullet links a proof stamped
    with `stamp`, run against the repo's current HEAD."""
    link = add_proof(repo, name or proof_name(stamp))
    write_report(repo, f"Added retry to the sync - proof: {link}")
    return run_python_cli(SCRIPT, REPORT_NAME, cwd=repo, env=script_env())


class TestStalenessPathRule:
    def test_should_keep_a_proof_current_when_no_commit_landed_after_its_stamped_commit(self, repo_with_stamp):
        repo, stamp = repo_with_stamp

        result = check_proof_after(repo, stamp)

        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == ""

    def test_should_keep_a_proof_current_when_later_commits_touch_only_tests_or_docs(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        commit_file(repo, "configs/tool/tests/check-sync.test.py")
        commit_file(repo, "docs/guide.md")
        commit_file(repo, "NOTES.md")
        commit_file(repo, "README.md")
        commit_file(repo, "scripts/tests/test-sync.sh")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 0, result.stdout + result.stderr

    @pytest.mark.parametrize(
        "code_path",
        ["agents/reviewer.md", "skills/foo/references/guide.md", "CLAUDE.md"],
    )
    def test_should_count_a_skill_agent_reference_agents_md_or_claude_md_edit_as_a_non_doc_commit(
        self, repo_with_stamp, code_path
    ):
        repo, stamp = repo_with_stamp
        commit_file(repo, code_path)

        result = check_proof_after(repo, stamp)

        assert result.returncode == 1
        assert "stale" in result.stdout

    def test_should_count_a_commit_touching_the_repo_root_agents_md_as_code(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        commit_file(repo, "AGENTS.md")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 1
        assert "stale" in result.stdout

    def test_should_count_a_commit_touching_only_a_test_py_file_as_test_only(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        commit_file(repo, "scripts/test_parser.py")
        commit_file(repo, "scripts/parser_test.py")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 0, result.stdout + result.stderr

    def test_should_not_count_a_nested_skill_md_as_a_repo_root_doc(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        commit_file(repo, "skills/implement/SKILL.md")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 1
        assert "stale" in result.stdout

    def test_should_flag_a_proof_as_stale_once_a_later_commit_touches_a_non_test_non_doc_file(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        commit_file(repo, "tests/test_app.py")
        commit_file(repo, "src/app.py", "print('v2')\n")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 1
        assert "stale" in result.stdout
        assert proof_name(stamp) in result.stdout

    def test_should_keep_a_proof_current_after_a_doc_edit_with_a_tab_in_its_filename(
        self, repo_with_stamp
    ):
        repo, stamp = repo_with_stamp
        commit_file(repo, "docs/retry\tguide.md")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 0, result.stdout + result.stderr

    def test_should_flag_a_proof_as_stale_when_a_merge_introduces_a_source_change(
        self, repo_with_stamp
    ):
        repo, stamp = repo_with_stamp
        git(repo, "switch", "-c", "retry-docs")
        commit_file(repo, "docs/retry.md")
        git(repo, "switch", "main")
        git(repo, "merge", "--no-ff", "--no-commit", "retry-docs")
        commit_file(repo, "src/app.py", "print('v2')\n")

        result = check_proof_after(repo, stamp)

        assert result.returncode == 1
        assert "src/app.py changed after commit" in result.stdout


class TestFlags:
    def test_should_flag_a_proof_as_stale_when_its_file_name_marks_a_capture_taken_on_uncommitted_changes(
        self, repo_with_stamp
    ):
        repo, stamp = repo_with_stamp

        result = check_proof_after(repo, stamp, proof_name(stamp, dirty=True))

        assert result.returncode == 1
        assert "stale" in result.stdout
        assert "dirty" in result.stdout

    def test_should_flag_a_proof_as_stale_when_its_stamped_commit_is_not_an_ancestor_of_head(self, repo_with_stamp):
        repo, _ = repo_with_stamp
        git(repo, "checkout", "--quiet", "-b", "side")
        side_stamp = commit_file(repo, "src/side.py")
        git(repo, "checkout", "--quiet", "main")

        result = check_proof_after(repo, side_stamp)

        assert result.returncode == 1
        assert "stale" in result.stdout
        assert "not an ancestor" in result.stdout

    def test_should_report_a_proof_whose_stamped_commit_git_cannot_find_as_unknown(self, repo_with_stamp):
        repo, _ = repo_with_stamp

        result = check_proof_after(repo, "deadbee")

        assert result.returncode == 1
        assert "unknown" in result.stdout
        assert "stale" not in result.stdout

    def test_should_flag_an_evidence_link_whose_file_is_missing_as_dead(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        link = f"proofs/demo/{proof_name(stamp)}"
        write_report(repo, f"Added retry to the sync - proof: {link}")

        result = run_script(repo, REPORT_NAME)

        assert result.returncode == 1
        assert "dead" in result.stdout
        assert link in result.stdout

    def test_should_flag_an_evidence_link_whose_file_name_carries_no_commit_stamp(self, repo_with_stamp):
        repo, _ = repo_with_stamp

        result = check_proof_after(repo, "unused", "api-call.json")

        assert result.returncode == 1
        assert "unstamped" in result.stdout
        assert "proofs/demo/api-call.json" in result.stdout

    def test_should_flag_a_delivery_report_claim_that_carries_no_proof_link(self, repo_with_stamp):
        repo, _ = repo_with_stamp
        write_report(repo, "Raised the retry limit from 3 to 5 - proof:")

        result = run_script(repo, REPORT_NAME)

        assert result.returncode == 1
        assert "no proof - needs a proofs/ link" in result.stdout
        assert "Raised the retry limit from 3 to 5" in result.stdout

    @pytest.mark.parametrize(
        "claim",
        [
            pytest.param("src/app.py:1 - Raised retry limit - proof:", id="empty-proof"),
            pytest.param("src/app.py:1 - Raised retry limit - proof: done", id="invalid-proof"),
            pytest.param("src/app.py:1 - Raised retry limit", id="omitted-proof"),
        ],
    )
    def test_should_flag_a_change_whose_only_citation_is_its_leading_location(self, repo_with_stamp, claim):
        repo, _ = repo_with_stamp
        write_report(repo, claim)

        result = run_script(repo, REPORT_NAME)

        assert result.returncode == 1
        assert f"unproven: {claim}" in result.stdout

    def test_should_pass_a_prose_change_claim_that_carries_a_path_line_citation_and_no_evidence_link(
        self, repo_with_stamp
    ):
        repo, _ = repo_with_stamp
        write_report(
            repo,
            "Reworded the retry rule - proof: skills/implement/SKILL.md:42",
            "skills/implement/SKILL.md:42 - Reworded the retry rule - proof: skills/implement/SKILL.md:42",
            "Dropped a stale step - NOT PROVEN: no flow to run",
            "Deploy-only toggle - PENDING AFTER DEPLOY: needs the live flag",
        )

        result = run_script(repo, REPORT_NAME)

        assert result.returncode == 0, result.stdout + result.stderr

    def test_should_pass_a_report_whose_every_evidence_link_resolves(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        commit_file(repo, "docs/guide.md")
        first = add_proof(repo, proof_name(stamp, "api-call"))
        second = add_proof(repo, proof_name(stamp, "screen-capture"))
        write_report(
            repo,
            f"Added retry to the sync - proof: {first}",
            f"Added a retry banner - proof: {second}",
            below=f"[api]({first})\n[screen]({second})\n",
        )

        result = run_script(repo, REPORT_NAME)

        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == ""

    def test_should_pass_a_legacy_evidences_link_from_a_checkout_made_before_the_proofs_rename(self, repo_with_stamp):
        repo, stamp = repo_with_stamp
        legacy = add_proof(repo, proof_name(stamp), folder="evidences")
        write_report(repo, f"Added retry to the sync - proof: {legacy}")

        result = run_script(repo, REPORT_NAME)

        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == ""


class TestExitCodes:
    def test_should_exit_with_a_usage_error_when_the_delivery_report_does_not_exist(self, repo_with_stamp):
        repo, _ = repo_with_stamp

        result = run_script(repo, "delivery-report_missing.md")

        assert result.returncode == 2
        assert "delivery-report_missing.md" in result.stderr

    def test_should_exit_with_a_git_error_when_run_outside_a_git_repository(self, tmp_path):
        outside = tmp_path / "plain"
        outside.mkdir()
        (outside / REPORT_NAME).write_text("# Delivery report\n\n## Changelog\n")

        result = run_script(outside, REPORT_NAME)

        assert result.returncode == 2
        assert "git repository" in result.stderr
