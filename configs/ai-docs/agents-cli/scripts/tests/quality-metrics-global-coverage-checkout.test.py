"""The global coverage collector of a `--diff` range whose head
is the checked-out commit runs on the checkout itself, where the
repo's gitignored install-time files live, as long as the
checkout holds no uncommitted edit or untracked file. It leaves
the checkout as it found it.
"""

import json
import subprocess
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    COVERAGE_DECLARATION_TEXT,
    GIT_ENV,
    SCRIPTS_DIR,
    commit_all,
    coverage_run_for,
    head_of,
    install_global_collector,
    load_measure_script,
    make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

INVOICE_REPO_FILES = {
    "invoice.py": "def total(lines):\n    return sum(lines)\n",
    "test_invoice.py": "from invoice import total\n\n\ndef test_sums_lines():\n    assert total([12.5, 7.25]) == 19.75\n",
}

# `tool.py` imports a helper from `vendor/`, which the repo
# ignores, the way an install step fills a gitignored folder.
VENDORED_HELPER_REPO_FILES = {
    ".gitignore": "vendor/\n",
    "tool.py": "from vendor.helper import double\n\n\ndef quadruple(n):\n    return double(double(n))\n",
    "test_tool.py": "from tool import quadruple\n\n\ndef test_quadruples():\n    assert quadruple(3) == 12\n",
}
QUADRUPLE_RETURN_LINE = 5

PYPROJECT_TEXT = (
    '[project]\nname = "invoice-tools"\nversion = "0.1.0"\n'
    'requires-python = "{requires_python}"\ndependencies = []\n'
)


def global_collector_dirs(repo, tmp_path, monkeypatch):
    """The directories the global python collector was handed
    for a range whose head is the checked-out commit."""
    global_calls = []
    install_global_collector(monkeypatch, global_calls, {"invoice.py": {1: 1, 2: 1}})
    coverage_run = coverage_run_for(
        repo, tmp_path, changed_files={"invoice.py": "python"}, head_ref=head_of(repo),
    )
    coverage_run.result_for("python")
    return [Path(call) for call in global_calls]


def checkout_status(repo):
    return subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=repo, env=GIT_ENV, check=True, capture_output=True, text=True,
    ).stdout


class TestCleanCheckoutOfTheHeadRef:
    def test_should_hand_the_global_collector_the_checkout_when_it_holds_no_uncommitted_edit(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)

        assert global_collector_dirs(repo, tmp_path, monkeypatch) == [repo]

    def test_should_measure_a_repo_test_that_imports_a_gitignored_helper_installed_in_the_checkout(self, tmp_path):
        repo = make_repo(tmp_path, VENDORED_HELPER_REPO_FILES)
        (repo / "vendor").mkdir()
        (repo / "vendor" / "helper.py").write_text("def double(n):\n    return n * 2\n")
        coverage_run = coverage_run_for(
            repo, tmp_path, changed_files={"tool.py": "python"}, head_ref=head_of(repo),
        )

        result = coverage_run.result_for("python")

        assert result.hits_by_file["tool.py"][QUADRUPLE_RETURN_LINE] > 0


class TestHeadRefExportKept:
    def test_should_hand_the_global_collector_the_export_when_an_untracked_test_file_sits_outside_the_changed_files(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)
        (repo / "test_untracked_draft.py").write_text("def broken(:\n")

        (collector_dir,) = global_collector_dirs(repo, tmp_path, monkeypatch)

        assert collector_dir != repo

    def test_should_hand_the_global_collector_the_export_when_a_changed_file_has_an_uncommitted_edit(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)
        (repo / "invoice.py").write_text("def total(lines):\n    return round(sum(lines), 2)\n")

        (collector_dir,) = global_collector_dirs(repo, tmp_path, monkeypatch)

        assert collector_dir != repo

    def test_should_hand_the_global_collector_the_export_when_the_head_ref_is_an_older_commit_than_the_checkout(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)
        older_head = head_of(repo)
        (repo / "invoice.py").write_text("def total(lines):\n    return round(sum(lines), 2)\n")
        commit_all(repo, "round the invoice total")
        global_calls = []
        install_global_collector(monkeypatch, global_calls, {"invoice.py": {1: 1, 2: 1}})
        coverage_run = coverage_run_for(
            repo, tmp_path, changed_files={"invoice.py": "python"}, head_ref=older_head,
        )

        coverage_run.result_for("python")

        assert [Path(call) for call in global_calls] != [repo]


# The checkout installs its node tools into a gitignored
# folder, the way `npm install` fills node_modules.
NODE_TOOLS_REPO_FILES = {
    **INVOICE_REPO_FILES,
    ".gitignore": "tools/node_modules/\n",
    "tools/package.json": '{"private": true, "devDependencies": {"pyright": "1.1.390"}}\n',
}
INSTALLED_NODE_TOOL = Path("tools/node_modules/pyright/index.js")
ROUNDED_TOTAL_SOURCE = "def total(lines):\n    return round(sum(lines), 2)\n"


def dirty_checkout_of_a_range(tmp_path, monkeypatch, node_tools_installed=True):
    """A repo whose last commit rounds the invoice total, with
    an untracked draft test left in the checkout; returns the
    repo and the range's base commit."""
    from quality_metrics import dependency_trees

    repo = make_repo(tmp_path, NODE_TOOLS_REPO_FILES)
    if node_tools_installed:
        (repo / INSTALLED_NODE_TOOL).parent.mkdir(parents=True)
        (repo / INSTALLED_NODE_TOOL).write_text("module.exports = {};\n")
    monkeypatch.setattr(
        dependency_trees, "NODE_MODULES_DIR", repo / "tools" / "node_modules", raising=False,
    )
    base = head_of(repo)
    (repo / "invoice.py").write_text(ROUNDED_TOTAL_SOURCE)
    commit_all(repo, "round the invoice total")
    (repo / "test_untracked_draft.py").write_text("def broken(:\n")
    return repo, base


def install_inspecting_collector(monkeypatch, seen, error=None):
    """Stand in for the global coverage collector of every
    language, recording what the directory it was handed holds
    at the moment it runs; raises `error` when given."""
    from quality_metrics import collection

    def collector(run_dir):
        run_dir = Path(run_dir)
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=all"],
            cwd=run_dir, env=GIT_ENV, capture_output=True, text=True,
        )
        seen.append({
            "dir": run_dir,
            "holds_node_tool": (run_dir / INSTALLED_NODE_TOOL).exists(),
            "status": (status.returncode, status.stdout),
        })
        if error is not None:
            raise error
        return collection.CoverageResult({}, has_failed_tests=False)

    for language in ("js", "ts", "python"):
        monkeypatch.setitem(collection.COLLECTORS, language, collector)


def measure_range(repo, base, tmp_path, monkeypatch):
    declaration_path = tmp_path / "coverage-declaration.yaml"
    declaration_path.write_text(COVERAGE_DECLARATION_TEXT)
    monkeypatch.chdir(repo)
    return load_measure_script().main([
        "--diff", f"{base}...HEAD", "--declaration", str(declaration_path),
    ])


def worktrees_of(repo):
    listing = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        cwd=repo, env=GIT_ENV, check=True, capture_output=True, text=True,
    ).stdout
    return [
        Path(line.removeprefix("worktree ")).resolve()
        for line in listing.splitlines() if line.startswith("worktree ")
    ]


CLEAN_CHECKOUT_STATUS = (0, "")


@pytest.mark.parametrize("range_option", ["--diff", "--base", "--files"])
def test_full_measurement_covers_source_changes_without_scoring_link_text(
    tmp_path, monkeypatch, capsys, range_option
):
    repo = make_repo(tmp_path, INVOICE_REPO_FILES)
    base = head_of(repo)
    (repo / "invoice.py").write_text(ROUNDED_TOTAL_SOURCE)
    (repo / "invoice_alias.py").symlink_to("invoice.py")
    commit_all(repo, "round total and add an import alias")
    install_global_collector(monkeypatch, [], {"invoice.py": {1: 1, 2: 1}, "invoice_alias.py": {1: 1, 2: 1}})

    declaration_path = tmp_path / "coverage-declaration.yaml"
    declaration_path.write_text(COVERAGE_DECLARATION_TEXT)
    targets = {
        "--diff": [f"{base}...HEAD"],
        "--base": [base],
        "--files": ["invoice.py", "invoice_alias.py"],
    }
    monkeypatch.chdir(repo)
    exit_code = load_measure_script().main([range_option, *targets[range_option], "--declaration", str(declaration_path)])

    payload = json.loads(capsys.readouterr().out)
    coverage = {row["file"]: row for row in payload["measurements"] if row["metric"] == "coverage"}
    if range_option == "--files":
        assert coverage["invoice_alias.py"]["value"] == 100
    else:
        assert coverage["invoice_alias.py"]["value"] is None
        assert coverage["invoice_alias.py"]["status"] == "not applicable: symbolic link has no source lines"
    assert coverage["invoice.py"]["value"] == 100
    assert exit_code == 0


@pytest.fixture(scope="class")
def dirty_checkout_measurement(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("dirty-checkout-measurement")
    with pytest.MonkeyPatch.context() as monkeypatch:
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        seen = []
        install_inspecting_collector(monkeypatch, seen)
        status_before = checkout_status(repo)

        measure_range(repo, base, tmp_path, monkeypatch)

        (collector_run,) = seen
        return (
            repo,
            MappingProxyType(collector_run),
            collector_run["dir"].exists(),
            tuple(worktrees_of(repo)),
            status_before,
            checkout_status(repo),
        )


class TestDirtyCheckoutMeasuredInCleanWorktree:
    def test_should_hand_the_global_collector_a_clean_checkout_of_the_head_commit_holding_the_installed_node_tools(
        self, dirty_checkout_measurement
    ):
        repo, collector_run, _, _, _, _ = dirty_checkout_measurement
        assert collector_run["dir"] != repo
        assert collector_run["status"] == CLEAN_CHECKOUT_STATUS
        assert collector_run["holds_node_tool"] is True

    def test_should_measure_rather_than_refuse_when_a_changed_file_was_edited_after_the_head_commit(
        self, tmp_path, monkeypatch
    ):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        (repo / "invoice.py").write_text(ROUNDED_TOTAL_SOURCE + "\n\ndef later_edit():\n    return 1\n")
        seen = []
        install_inspecting_collector(monkeypatch, seen)

        exit_code = measure_range(repo, base, tmp_path, monkeypatch)

        assert exit_code != 2
        (collector_run,) = seen
        assert collector_run["status"] == CLEAN_CHECKOUT_STATUS

    def test_should_hand_the_clean_checkout_no_node_tools_when_the_user_checkout_has_none_installed(
        self, tmp_path, monkeypatch
    ):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch, node_tools_installed=False)
        seen = []
        install_inspecting_collector(monkeypatch, seen)

        measure_range(repo, base, tmp_path, monkeypatch)

        (collector_run,) = seen
        assert collector_run["status"] == CLEAN_CHECKOUT_STATUS
        assert collector_run["holds_node_tool"] is False

    def test_should_remove_the_clean_checkout_once_the_run_ends(self, dirty_checkout_measurement):
        repo, collector_run, checkout_exists, worktrees, _, _ = dirty_checkout_measurement
        assert collector_run["status"] == CLEAN_CHECKOUT_STATUS
        assert not checkout_exists
        assert worktrees == (repo.resolve(),)

    def test_should_remove_the_clean_checkout_when_the_run_raises(self, tmp_path, monkeypatch):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        seen = []
        install_inspecting_collector(monkeypatch, seen, error=RuntimeError("collector crashed mid-run"))

        with pytest.raises(RuntimeError, match="collector crashed mid-run"):
            measure_range(repo, base, tmp_path, monkeypatch)

        (collector_run,) = seen
        assert collector_run["status"] == CLEAN_CHECKOUT_STATUS
        assert not collector_run["dir"].exists()
        assert worktrees_of(repo) == [repo.resolve()]

    def test_should_leave_the_user_checkout_status_unchanged_by_a_run_in_a_clean_checkout(
        self, dirty_checkout_measurement
    ):
        _, collector_run, _, _, status_before, status_after = dirty_checkout_measurement
        assert collector_run["status"] == CLEAN_CHECKOUT_STATUS
        assert status_before == "?? test_untracked_draft.py\n"
        assert status_after == status_before


class TestCheckoutLeftAsFound:
    def test_should_leave_no_untracked_file_in_a_uv_project_checkout_without_a_lockfile_after_a_python_coverage_run(
        self, tmp_path
    ):
        from quality_metrics.collection import collect_python

        repo = make_repo(tmp_path, {
            **INVOICE_REPO_FILES, "pyproject.toml": PYPROJECT_TEXT.format(requires_python=">=3.9"),
        })

        collect_python(repo)

        assert checkout_status(repo) == ""

    def test_should_leave_a_stale_lockfile_unchanged_in_a_uv_project_checkout_after_a_python_coverage_run(
        self, tmp_path
    ):
        from quality_metrics.collection import collect_python

        repo = make_repo(tmp_path, {
            **INVOICE_REPO_FILES, "pyproject.toml": PYPROJECT_TEXT.format(requires_python=">=3.9"),
        })
        subprocess.run(["uv", "lock", "--quiet"], cwd=repo, check=True, capture_output=True)
        (repo / "pyproject.toml").write_text(PYPROJECT_TEXT.format(requires_python=">=3.10"))
        commit_all(repo, "require a newer python without relocking")

        collect_python(repo)

        assert checkout_status(repo) == ""
