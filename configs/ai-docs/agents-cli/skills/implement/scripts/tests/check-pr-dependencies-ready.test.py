import importlib.util
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import implement_cli_support as support

GIT_IDENTITY = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]


class Repo:
    def __init__(self, tmp_path, slug):
        self.tmp_path = tmp_path
        self.path = tmp_path / f"{slug}-worktree"
        self.path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("root.txt", "root commit")

    def git(self, *args):
        subprocess.run(
            ["git", *GIT_IDENTITY, "-C", str(self.path), *args],
            check=True, capture_output=True, env=support.isolated_env(self.tmp_path),
        )

    def commit(self, file_name, message):
        (self.path / file_name).write_text(f"{file_name}\n", encoding="utf-8")
        self.git("add", file_name)
        self.git("commit", "-q", "-m", message)

    def branch(self, name, start_point=None):
        self.git("checkout", "-q", "-b", name, *([start_point] if start_point else []))


def repo_with_ancestor_branch(tmp_path, slug, parent_branch):
    repo = Repo(tmp_path, slug)
    repo.branch(parent_branch)
    repo.commit("parent.txt", "parent PR commit")
    repo.branch("current-pr-branch")
    return repo


def repo_with_sibling_branch(tmp_path, slug, parent_branch):
    repo = Repo(tmp_path, slug)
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
    return support.run_cli(tmp_path, "check-pr-dependencies-ready.py", plan, pr_label, worktree)


DONE_PR_1_BRANCH = "1. **[Done] PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none. Branch: `feat-foo/pr1`."
PR_2_ON_PR_1 = "2. **PR-2** - Core loop. Tasks: 3. Depends on: PR-1."


class TestReady:
    def test_should_pass_when_every_parent_pr_is_done_and_head_descends_from_each_parents_branch_tip(self, tmp_path):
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

    def test_should_pass_when_head_is_the_merge_of_every_parent_of_a_diamond_pr(self, tmp_path):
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
    def test_should_block_and_name_the_outstanding_task_when_a_parent_pr_has_a_task_not_done(self, tmp_path):
        repo = repo_with_ancestor_branch(tmp_path, "failure-outstanding-task", "feat-foo/pr1")
        plan = write_plan(tmp_path, "failure-outstanding-task", """\
### 1. [Done] Naming and validators
### 2. Core loop still in progress""", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Core loop. Tasks: 3. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-2", repo.path)

        assert result.returncode == 1
        assert "2" in result.stderr

    def test_should_block_and_name_the_branch_when_head_does_not_descend_from_a_done_parents_branch_tip(self, tmp_path):
        repo = repo_with_sibling_branch(tmp_path, "failure-ancestry-mismatch", "feat-foo/pr1")
        plan = write_plan(tmp_path, "failure-ancestry-mismatch", """\
### 1. [Done] Naming and validators
### 2. [Done] Core loop""", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none. Branch: `feat-foo/pr1`.
2. **PR-2** - Core loop. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan, "PR-2", repo.path)

        assert result.returncode == 1
        assert "feat-foo/pr1" in result.stderr

    def test_should_block_on_ancestry_alone_when_head_sits_behind_the_parents_branch_tip(self, tmp_path):
        repo = Repo(tmp_path, "failure-head-behind-parent")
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

    def test_should_block_naming_the_second_parent_when_only_the_second_of_two_parents_has_a_task_not_done(self, tmp_path):
        repo = Repo(tmp_path, "failure-multi-parent")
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

    def test_should_block_when_a_done_parent_pr_has_no_branch_clause_because_it_never_pushed(self, tmp_path):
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
    def test_should_block_when_head_carries_a_commit_from_a_pr_the_dependent_pr_does_not_depend_on(self, tmp_path):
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
    def test_should_read_real_task_statuses_around_a_fenced_sample(self, tmp_path):
        plan = write_plan(tmp_path, "sample-task-statuses", """\
### 1. [Done] Add the validators

```markdown
### 2. [Blocked] Example task quoted in the documentation
```

### 2. [Done] Wire the guard into the workflow
### 3. Review the resulting guard""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")
        scripts = Path(__file__).resolve().parents[1]
        source = scripts / "check-pr-dependencies-ready.py"
        spec = importlib.util.spec_from_file_location("check-pr-dependencies-ready", source)
        assert spec is not None and isinstance(spec.loader, SourceFileLoader)
        code = spec.loader.get_code(spec.name)
        assert code is not None
        guard = importlib.util.module_from_spec(spec)
        checkout_scripts = scripts.parent if scripts.name == "mutants" else scripts
        guard.__file__ = str(checkout_scripts / source.name)
        exec(code, vars(guard))

        read_task_statuses = vars(guard)["read_task_statuses"]
        assert read_task_statuses(plan) == {"1": "Done", "2": "Done", "3": ""}

    def test_should_read_a_task_heading_that_follows_a_fenced_line_starting_with_a_heading_marker(self, tmp_path):
        repo = repo_with_ancestor_branch(tmp_path, "fenced-task-heading", "feat-foo/pr1")
        plan = write_plan(tmp_path, "fenced-task-heading", """\
### 1. [Done] Naming and validators

Example shown as sample markup:
```
## Not a real heading, just sample doc text quoted in the fence
```

### 2. [Done] Core loop""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")

        assert run_script(tmp_path, plan, "PR-2", repo.path).returncode == 0

    def test_should_report_pr_ready_when_a_completed_parent_task_follows_nested_backtick_fences(self, tmp_path):
        repo = repo_with_ancestor_branch(tmp_path, "nested-longer-fence-heading", "feat-foo/pr1")
        plan = write_plan(tmp_path, "nested-longer-fence-heading", """\
### 1. [Done] Naming and validators

`````markdown
````mermaid
## Heading quoted as sample markup inside the nested block
````
`````

### 2. [Done] Core loop""", f"{DONE_PR_1_BRANCH}\n{PR_2_ON_PR_1}")

        result = run_script(tmp_path, plan, "PR-2", repo.path)

        assert result.returncode == 0, result.stderr
        assert result.stdout == (
            "OK: every parent of PR-2 is Done and an ancestor of HEAD,"
            " and HEAD carries no commit from outside them.\n"
        )
        assert result.stderr == ""

    def test_should_ignore_a_blocked_task_heading_quoted_inside_a_nested_fenced_sample(self, tmp_path):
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
