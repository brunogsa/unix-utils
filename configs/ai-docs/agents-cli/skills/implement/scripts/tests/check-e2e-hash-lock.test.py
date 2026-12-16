import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).resolve().parent.parent / "check-e2e-hash-lock.py"

GIT_IDENTITY = ["-c", "user.name=Test Runner", "-c", "user.email=test@example.com"]
GIT_ENV = with_coverage_collector_variables({
    "PATH": os.environ["PATH"],
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
})

E2E_PATH = "e2e/checkout-flow.e2e.test.ts"
E2E_FROZEN = (
    "test('a customer pays for a two-item cart by card', async () => {\n"
    "  await expect(page.getByText('Order #10482 confirmed')).toBeVisible();\n"
    "});\n"
)
E2E_REVISED = E2E_FROZEN.replace("Order #10482 confirmed", "Order #10482 paid")
SERVICE_PATH = "src/checkout/charge-card.ts"


def git(repo, *args):
    return subprocess.run(
        ["git", *GIT_IDENTITY, *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
        env=GIT_ENV,
    )


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def write(repo, relative_path, content):
    path = repo / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def commit_change(repo, message, files=None, delete=None):
    for relative_path, content in (files or {}).items():
        write(repo, relative_path, content)
    if delete:
        git(repo, "rm", "--quiet", delete)
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", message)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def make_repo(tmp_path):
    """A repo whose base commit holds only a README, so every
    commit after `base` belongs to the range under check."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet", "--initial-branch", "main")
    write(repo, "README.md", "# Shop\n")
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "-m", "Base")
    git(repo, "tag", "base")
    return repo


def freeze_e2e(repo, recorded_digest=None):
    message = (
        "test(e2e): pin card checkout end to end\n\n"
        f"e2e-sha256: {recorded_digest or digest(E2E_FROZEN)}"
    )
    return commit_change(repo, message, {E2E_PATH: E2E_FROZEN})


def run_script(repo, *args, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=env or {**GIT_ENV, "HOME": str(repo.parent)},
    )


def check_range(repo):
    return run_script(repo, "base..HEAD", "--repo", str(repo))


class TestUnfreezeCommits:
    def test_accepts_a_contract_change_made_in_an_unfreeze_commit_with_a_reason_and_lists_that_commit(self, tmp_path):
        repo = make_repo(tmp_path)
        freeze_e2e(repo)
        commit_change(repo, "feat(checkout): charge the card", {SERVICE_PATH: "export const charge = 1;\n"})
        subject = "unfreeze(e2e): the bank now reports the order as paid"
        unfreeze_sha = commit_change(
            repo,
            f"{subject}\n\ne2e-sha256: {digest(E2E_REVISED)}",
            {E2E_PATH: E2E_REVISED},
        )

        result = check_range(repo)

        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == {
            "violations": [],
            "unfreeze_commits": [{"commit": unfreeze_sha, "subject": subject}],
        }

    def test_flags_an_unfreeze_commit_whose_subject_gives_no_reason(self, tmp_path):
        repo = make_repo(tmp_path)
        freeze_e2e(repo)
        sha = commit_change(
            repo,
            f"unfreeze(e2e):   \n\ne2e-sha256: {digest(E2E_REVISED)}",
            {E2E_PATH: E2E_REVISED},
        )

        result = check_range(repo)

        assert result.returncode == 1
        violations = json.loads(result.stdout)["violations"]
        assert [(v["file"], v["commit"]) for v in violations] == [(E2E_PATH, sha)]

    def test_flags_an_unfreeze_commit_that_records_no_digest_for_the_new_contract(self, tmp_path):
        repo = make_repo(tmp_path)
        freeze_e2e(repo)
        sha = commit_change(
            repo,
            "unfreeze(e2e): the bank now reports the order as paid",
            {E2E_PATH: E2E_REVISED},
        )

        result = check_range(repo)

        assert result.returncode == 1
        violations = json.loads(result.stdout)["violations"]
        assert [(v["file"], v["commit"]) for v in violations] == [(E2E_PATH, sha)]


class TestViolations:
    def test_flags_a_later_ordinary_commit_that_edits_the_frozen_e2e_file_naming_file_commit_and_subject(self, tmp_path):
        repo = make_repo(tmp_path)
        freeze_e2e(repo)
        subject = "feat(checkout): charge the card"
        sha = commit_change(repo, subject, {SERVICE_PATH: "export const charge = 1;\n", E2E_PATH: E2E_REVISED})

        result = check_range(repo)

        assert result.returncode == 1
        output = json.loads(result.stdout)
        assert [(v["file"], v["commit"], v["subject"]) for v in output["violations"]] == [(E2E_PATH, sha, subject)]
        assert output["unfreeze_commits"] == []

    def test_flags_a_later_ordinary_commit_that_deletes_the_frozen_e2e_file(self, tmp_path):
        repo = make_repo(tmp_path)
        freeze_e2e(repo)
        sha = commit_change(repo, "chore: drop flaky checkout test", delete=E2E_PATH)

        result = check_range(repo)

        assert result.returncode == 1
        violations = json.loads(result.stdout)["violations"]
        assert [(v["file"], v["commit"]) for v in violations] == [(E2E_PATH, sha)]

    def test_flags_a_red_commit_whose_recorded_digest_matches_none_of_its_files(self, tmp_path):
        repo = make_repo(tmp_path)
        red_sha = freeze_e2e(repo, recorded_digest=digest("an earlier draft of the checkout test\n"))

        result = check_range(repo)

        assert result.returncode == 1
        violations = json.loads(result.stdout)["violations"]
        assert [v["commit"] for v in violations] == [red_sha]


class TestFailures:
    def test_fails_when_the_range_names_a_ref_the_repo_lacks(self, tmp_path):
        repo = make_repo(tmp_path)
        freeze_e2e(repo)

        result = run_script(repo, "no-such-ref..HEAD", "--repo", str(repo))

        assert result.returncode == 1
        assert "no-such-ref" in result.stderr

    def test_fails_when_the_repo_directory_is_not_a_git_repo(self, tmp_path):
        result = run_script(tmp_path, "base..HEAD", "--repo", str(tmp_path))

        assert result.returncode == 1
        assert result.stderr

    def test_fails_when_git_is_not_installed(self, tmp_path):
        repo = make_repo(tmp_path)
        empty_bin = tmp_path / "empty-bin"
        empty_bin.mkdir()

        result = run_script(repo, "base..HEAD", "--repo", str(repo), env={"PATH": str(empty_bin)})

        assert result.returncode == 1
        assert "git" in result.stderr

    def test_rejects_a_range_without_two_dots_as_a_usage_error(self, tmp_path):
        repo = make_repo(tmp_path)

        result = run_script(repo, "base", "--repo", str(repo))

        assert result.returncode == 2
