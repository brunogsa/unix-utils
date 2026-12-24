import importlib
import shutil
import subprocess
import sys
from functools import cache
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import implement_cli_support as support

sys.path.insert(0, str(support.SCRIPTS_DIR.parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
SCRIPT = support.SCRIPTS_DIR / "check-pr-dependencies-ready.py"

GIT_IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]


class Repo:
    def __init__(self, tmp_path, slug, *, seed=None):
        self.tmp_path = tmp_path
        self.path = tmp_path / f"{slug}-worktree"
        if seed is not None:
            shutil.copytree(seed, self.path)
            return
        self.path.mkdir()
        self.git("init", "-q", "--template=", "-b", "main")
        self.commit("root.txt", "root commit")

    def git(self, *args):
        subprocess.run(
            ["git", *GIT_IDENTITY, "-c", "maintenance.auto=false", "-C", str(self.path), *args],
            check=True, capture_output=True, env=support.isolated_env(self.tmp_path),
        )

    def commit(self, file_name, message):
        (self.path / file_name).write_text(f"{file_name}\n", encoding="utf-8")
        self.git("add", file_name)
        self.git("commit", "-q", "-m", message)

    def branch(self, name, start_point=None):
        self.git("checkout", "-q", "-b", name, *([start_point] if start_point else []))


@pytest.fixture(scope="module")
def seed_repo(tmp_path_factory):
    return Repo(tmp_path_factory.mktemp("pr-dependencies"), "root").path


@pytest.fixture(scope="module")
def repo_with_ancestor_branch(tmp_path_factory, seed_repo):
    @cache
    def ancestor_template(parent_branch):
        repo = Repo(tmp_path_factory.mktemp("pr-ancestor"), "ancestor", seed=seed_repo)
        repo.branch(parent_branch)
        repo.commit("parent.txt", "parent PR commit")
        repo.branch("current-pr-branch")
        return repo.path

    def build(tmp_path, slug, parent_branch):
        return Repo(tmp_path, slug, seed=ancestor_template(parent_branch))

    return build


def repo_with_sibling_branch(tmp_path, slug, parent_branch, *, seed):
    repo = Repo(tmp_path, slug, seed=seed)
    repo.branch(parent_branch)
    repo.commit("parent.txt", "parent PR commit")
    repo.git("checkout", "-q", "main")
    repo.branch("current-pr-branch")
    repo.commit("dependent.txt", "dependent PR commit, never merged parent")
    return repo


def write_plan(tmp_path, slug, task_body, pr_body):
    path = tmp_path / f"plan_{slug}.md"
    path.write_text(f"## Task Breakdown\n\n{task_body}\n\n## PR Breakdown\n\n{pr_body}\n", encoding="utf-8")
    return path


def run_script(tmp_path, plan, pr_label, worktree):
    return run_python_cli(SCRIPT, plan, pr_label, worktree, env=support.isolated_env(tmp_path))


DONE_PR_1_BRANCH = "1. **[Done] PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none. Branch: `feat-foo/pr1`."
PR_2_ON_PR_1 = "2. **PR-2** - Core loop. Tasks: 3. Depends on: PR-1."


class TestReady:
    @pytest.mark.parametrize("status, expected", [("[Done]", 0), ("", 1)])
    def test_should_recheck_gates_without_rejecting_child_commits_on_resume(
        self, tmp_path, repo_with_ancestor_branch, status, expected,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "resume", "feat-parent")
        repo.commit("child.txt", "resume child work")
        plan = write_plan(tmp_path, "resume", f"""### 1. [Done] Prepare
### 4. {status}[Gate] Approve
### 8. Resume""", """### PR-1. Prepare

**Tasks**: 1
**Depends on**: none
**Branch**: `feat-parent`

### PR-2. Resume

**Tasks**:

- [Task 8. Resume](#task-8)

**Dependencies**:

- [PR-1. Prepare](#pr-1)
- [Task 4. Approve](#task-4)
""")
        result = run_python_cli(SCRIPT, "--tasks", plan, "8")
        assert result.returncode == expected, result.stderr
        if expected:
            assert "Task 4" in result.stderr
        else:
            base = run_script(tmp_path, plan, "PR-2", repo.path)
            assert base.returncode == 1
            assert "resume child work" in base.stderr

    @pytest.mark.parametrize("status, expected", [("[Done]", 0), ("[Blocked]", 1), ("", 1)])
    def test_should_check_outside_dependencies_for_direct_ids(self, tmp_path, status, expected):
        plan = write_plan(tmp_path, "direct", f"""### 1. {status}[Clarify] Confirm scope
### 4. {status}[Gate] Approve
### 8. Submit

**Dependencies**:

- [Task 1. Confirm scope](#task-1)
- [Task 9. Prepare](#task-9)

### 9. Prepare""", """### PR-2. Submit

**Tasks**:

- [Task 8. Submit](#task-8)
- [Task 9. Prepare](#task-9)

**Dependencies**:

- [Task 4. Approve](#task-4)
""")
        result = run_python_cli(SCRIPT, "--tasks", plan, "8, 9")
        assert result.returncode == expected, result.stderr
        if expected:
            assert "Task 1" in result.stderr
            assert "Task 4" in result.stderr
        assert "Task 9" not in result.stderr

    def test_should_require_a_completed_prerequisite_even_without_pr_entries(self, tmp_path):
        plan = write_plan(tmp_path, "outside", """### 3. Only an example of [Done]
### 5. Deliver

**Depends on**:
- Task 3
""", "Single PR.")
        result = run_python_cli(SCRIPT, "--tasks", plan, "5")
        assert result.returncode == 1
        assert "Task 3" in result.stderr

    @pytest.mark.parametrize("status, expected", [("[Done]", 0), ("[Blocked]", 1), ("", 1)])
    def test_should_check_gate_tasks_even_without_parent_pr(self, tmp_path, seed_repo, status, expected):
        plan = write_plan(tmp_path, "gate", f"### 19. {status}[Gate] Verify the rollout", """### PR-12. Release

<details>
<summary>Release</summary>

**Tasks**:

- [Task 31. Roll out](#task-31)

**Dependencies**:

- [Task 19. Verify the rollout](#task-19)

</details>""")
        result = run_script(tmp_path, plan, "PR-12", seed_repo)
        assert result.returncode == expected, result.stderr
        if expected:
            assert "Task 19" in result.stderr

    def test_should_pass_when_every_parent_pr_is_done_and_head_descends_from_each_parents_branch_tip(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "happy-ready", "feat-foo/pr1")
        plan = write_plan(tmp_path, "happy-ready", """\
### 1. [Done] Naming and validators
### 2. [Done] Core loop""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")

        assert run_script(tmp_path, plan, "PR-2", repo.path).returncode == 0

    def test_should_pass_at_once_for_a_pr_with_no_declared_dependencies(self, tmp_path):
        worktree = tmp_path / "corner-no-parents-worktree"
        worktree.mkdir()
        plan = write_plan(
            tmp_path, "corner-no-parents",
            "### 1. [Done] Naming and validators",
            "1. **PR-1** - Naming and validators. Tasks: 1. Depends on: none.",
        )

        assert run_script(tmp_path, plan, "PR-1", worktree).returncode == 0

    def test_should_pass_when_head_is_the_merge_of_every_parent_of_a_diamond_pr(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "happy-diamond-merge", "feat-foo-pr1")
        repo.branch("feat-foo-pr2", "main")
        repo.commit("parent2.txt", "parent PR-2 commit")
        repo.branch("feat-foo-pr3", "feat-foo-pr1")
        repo.git("merge", "-q", "--no-edit", "feat-foo-pr2", "-m", "Merge PR-2 into PR-3")
        plan = write_plan(tmp_path, "happy-diamond-merge", """\
### 1. [Done] First slice
### 2. [Done] Second slice
### 3. [Done] Third slice""", """\
1. **[Done] PR-1** - First slice. Tasks: 1. Depends on: none. Branch: `feat-foo-pr1`.
2. **[Done] PR-2** - Second slice. Tasks: 2. Depends on: none. Branch: `feat-foo-pr2`.
3. **PR-3** - Diamond merge. Tasks: 3. Depends on: PR-1, PR-2.""")

        assert run_script(tmp_path, plan, "PR-3", repo.path).returncode == 0


class TestBlocked:
    def test_should_block_and_name_the_outstanding_task_when_a_parent_pr_has_a_task_not_done(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "failure-outstanding-task", "feat-foo/pr1")
        plan = write_plan(tmp_path, "failure-outstanding-task", """\
### 1. [Done] Naming and validators
### 2. Core loop still in progress""", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Core loop. Tasks: 3. Depends on: PR-1.""")

        result = support.run_cli(tmp_path, SCRIPT.name, plan, "PR-2", repo.path)

        assert result.returncode == 1
        assert "2" in result.stderr

    def test_should_block_and_name_the_branch_when_head_does_not_descend_from_a_done_parents_branch_tip(
        self, tmp_path, seed_repo,
    ):
        repo = repo_with_sibling_branch(tmp_path, "failure-ancestry-mismatch", "feat-foo/pr1", seed=seed_repo)
        plan = write_plan(tmp_path, "failure-ancestry-mismatch", """\
### 1. [Done] Naming and validators
### 2. [Done] Core loop""", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Core loop. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-2", repo.path)

        assert result.returncode == 1
        assert "feat-foo/pr1" in result.stderr

    def test_should_block_on_ancestry_alone_when_head_sits_behind_the_parents_branch_tip(self, tmp_path, seed_repo):
        repo = Repo(tmp_path, "failure-head-behind-parent", seed=seed_repo)
        repo.branch("feat-foo/pr1")
        repo.commit("parent.txt", "parent PR commit")
        repo.branch("current-pr-branch", "main")
        plan = write_plan(tmp_path, "failure-head-behind-parent", """\
### 1. [Done] Naming and validators
### 2. [Done] Core loop""", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Core loop. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-2", repo.path)

        assert result.returncode == 1
        assert "does not descend from PR-1's recorded branch: feat-foo/pr1" in result.stderr

    def test_should_block_naming_the_second_parent_when_only_the_second_of_two_parents_has_a_task_not_done(
        self, tmp_path, seed_repo,
    ):
        repo = Repo(tmp_path, "failure-multi-parent", seed=seed_repo)
        repo.branch("feat-foo/pr1")
        repo.commit("parent1.txt", "parent PR-1 commit")
        repo.branch("feat-foo/pr2", "main")
        repo.commit("parent2.txt", "parent PR-2 commit")
        repo.branch("feat-foo/pr3", "feat-foo/pr1")
        repo.git("merge", "-q", "feat-foo/pr2", "-m", "merge PR-2 into PR-3")
        plan = write_plan(tmp_path, "failure-multi-parent", """\
### 1. [Done] First slice
### 2. Second slice still in progress
### 3. [Done] Third slice""", """\
1. **[Done] PR-1** - First slice. Tasks: 1. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Second slice. Tasks: 2. Depends on: none. Branch: `feat-foo/pr2`.
3. **PR-3** - Diamond merge. Tasks: 3. Depends on: PR-1, PR-2.""")

        result = run_script(tmp_path, plan, "PR-3", repo.path)

        assert result.returncode == 1
        assert "PR-2" in result.stderr

    def test_should_block_when_a_done_parent_pr_has_no_branch_clause_because_it_never_pushed(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "failure-parent-never-pushed", "feat-foo/pr1")
        plan = write_plan(tmp_path, "failure-parent-never-pushed", """\
### 1. [Done] Naming and validators
### 2. [Done] Core loop""", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none.
2. **PR-2** - Core loop. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-2", repo.path)

        assert result.returncode == 1
        assert "no Branch: clause" in result.stderr


class TestStrayCommits:
    def test_should_block_when_head_carries_a_commit_from_a_pr_the_dependent_pr_does_not_depend_on(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "failure-stray-sibling-commit", "feat-foo-pr1")
        repo.branch("feat-foo-pr2", "feat-foo-pr1")
        repo.commit("sibling.txt", "add PR-2 order export")
        plan = write_plan(tmp_path, "failure-stray-sibling-commit", """\
### 1. [Done] Naming and validators
### 2. [Done] Order export
### 3. [Done] Account hierarchy""", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none. Branch: `feat-foo-pr1`.
2. **[Done] PR-2** - Order export. Tasks: 2. Depends on: PR-1. Branch: `feat-foo-pr2`.
3. **PR-3** - Account hierarchy. Tasks: 3. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-3", repo.path)

        assert result.returncode == 1
        assert "add PR-2 order export" in result.stderr
        assert "git checkout -b <pr_branch> feat-foo-pr1" in result.stderr


class TestFences:
    def test_should_read_a_task_heading_that_follows_a_fenced_line_starting_with_a_heading_marker(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "fenced-task-heading", "feat-foo/pr1")
        plan = write_plan(tmp_path, "fenced-task-heading", """\
### 1. [Done] Naming and validators

Example shown as sample markup:
```
## Not a real heading, just sample doc text quoted in the fence
```

### 2. [Done] Core loop""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")

        assert run_script(tmp_path, plan, "PR-2", repo.path).returncode == 0

    def test_should_report_pr_ready_when_a_completed_parent_task_follows_nested_backtick_fences(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "nested-longer-fence-heading", "feat-foo/pr1")
        plan = write_plan(tmp_path, "nested-longer-fence-heading", """\
### 1. [Done] Naming and validators

`````markdown
````mermaid
## Heading quoted as sample markup inside the nested block
````
`````

### 2. [Done] Core loop""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")

        result = support.run_cli(tmp_path, SCRIPT.name, plan, "PR-2", repo.path)

        assert result.returncode == 0, result.stderr
        assert result.stdout == (
            "OK: every parent of PR-2 is Done and an ancestor of HEAD,"
            " and HEAD carries no commit from outside them.\n"
        )
        assert result.stderr == ""

    def test_should_ignore_a_blocked_task_heading_quoted_inside_a_nested_fenced_sample(
        self, tmp_path, repo_with_ancestor_branch,
    ):
        repo = repo_with_ancestor_branch(tmp_path, "nested-longer-fence-phantom", "feat-foo/pr1")
        plan = write_plan(tmp_path, "nested-longer-fence-phantom", """\
### 1. [Done] Naming and validators

`````markdown
````mermaid
### 2. [Blocked] Phantom task quoted as sample markup
````
`````

### 2. [Done] Core loop""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")

        assert run_script(tmp_path, plan, "PR-2", repo.path).returncode == 0

    def test_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof(self, tmp_path):
        worktree = tmp_path / "unclosed-backtick-worktree"
        worktree.mkdir()
        plan = tmp_path / "plan_unclosed-backtick.md"
        plan.write_text(
            "## Task Breakdown\n\n### 1. [Done] Naming and validators\n\n## PR Breakdown\n\n"
            "1. **PR-1** - Naming and validators. Tasks: 1.\n\n```\nunclosed fence\n",
            encoding="utf-8",
        )

        assert run_script(tmp_path, plan, "PR-1", worktree).returncode == 2

    def test_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof(self, tmp_path):
        worktree = tmp_path / "unclosed-tilde-worktree"
        worktree.mkdir()
        plan = tmp_path / "plan_unclosed-tilde.md"
        plan.write_text(
            "## Task Breakdown\n\n### 1. [Done] Naming and validators\n\n## PR Breakdown\n\n"
            "1. **PR-1** - Naming and validators. Tasks: 1.\n\n~~~\nunclosed fence\n",
            encoding="utf-8",
        )

        assert run_script(tmp_path, plan, "PR-1", worktree).returncode == 2
