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
    git,
    head_of,
    install_global_collector,
    load_measure_script,
    make_changed_repo,
    make_repo,
)
from worktree_test_support import CAPACITY, assert_slot_reusable, reserve, reserve_last_slot, track_instructions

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

    repo, base = make_changed_repo(
        tmp_path, NODE_TOOLS_REPO_FILES, {"invoice.py": ROUNDED_TOTAL_SOURCE},
        "round the invoice total",
    )
    if node_tools_installed:
        (repo / INSTALLED_NODE_TOOL).parent.mkdir(parents=True)
        (repo / INSTALLED_NODE_TOOL).write_text("module.exports = {};\n")
    monkeypatch.setattr(
        dependency_trees, "NODE_MODULES_DIR", repo / "tools" / "node_modules", raising=False,
    )
    (repo / "test_untracked_draft.py").write_text("def broken(:\n")
    return repo, base


def install_inspecting_collector(monkeypatch, seen, error=None, edit=None):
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
        if edit is not None:
            edit(run_dir)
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
    repo, base = make_changed_repo(
        tmp_path, INVOICE_REPO_FILES, {"invoice.py": ROUNDED_TOTAL_SOURCE},
        "round total and add an import alias", links=(("invoice_alias.py", "invoice.py"),),
    )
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


class TestInstalledToolLinks:
    command = Path("tools/node_modules/.bin/pyright")

    @pytest.fixture(params=["primary", "linked"])
    def dirty_source(self, tmp_path, monkeypatch, request):
        from quality_metrics import dependency_trees

        primary, base = dirty_checkout_of_a_range(tmp_path, monkeypatch, node_tools_installed=False)
        repo = primary
        if request.param == "linked":
            repo = primary / ".worktrees/orders"
            git(primary, "worktree", "add", "--detach", str(repo), "HEAD")
            (repo / "test_untracked_draft.py").write_text("def broken(:\n")
        monkeypatch.setattr(dependency_trees, "NODE_MODULES_DIR", repo / self.command.parent.parent)
        return repo, base, primary

    def test_collect_the_same_local_command_as_in_isolation_and_remove_the_copy(
        self, dirty_source, tmp_path, monkeypatch
    ):
        repo, base, primary = dirty_source
        (repo / INSTALLED_NODE_TOOL).parent.mkdir(parents=True)
        (repo / INSTALLED_NODE_TOOL).write_text("local")
        command = repo / self.command
        command.parent.mkdir()
        command.symlink_to("../pyright/index.js")
        readings = []
        seen = []

        def read_command(checkout):
            readings.append(((checkout / self.command).read_text(), (checkout / self.command).resolve()))

        install_inspecting_collector(monkeypatch, seen, edit=read_command)
        assert measure_range(repo, base, tmp_path, monkeypatch) != 2
        sibling = primary / ".worktrees/shipping"
        git(primary, "worktree", "add", "--detach", str(sibling), "HEAD")
        (sibling / INSTALLED_NODE_TOOL).parent.mkdir(parents=True)
        (sibling / INSTALLED_NODE_TOOL).write_text("shipping")

        assert measure_range(repo, base, tmp_path, monkeypatch) != 2

        assert len(seen) == 2
        assert readings == [("local", run["dir"] / INSTALLED_NODE_TOOL) for run in seen]
        assert all(not run["dir"].exists() for run in seen)
        assert command.read_text() == "local"
        assert (sibling / INSTALLED_NODE_TOOL).read_text() == "shipping"

    @pytest.mark.parametrize("redirect", ["installation", "nested-command"])
    def test_refuse_collection_before_exposing_an_installation_or_command_from_a_sibling_checkout(
        self, dirty_source, tmp_path, monkeypatch, redirect
    ):
        repo, base, primary = dirty_source
        sibling = primary / ".worktrees/shipping"
        git(primary, "worktree", "add", "--detach", str(sibling), "HEAD")
        marker = sibling / INSTALLED_NODE_TOOL
        marker.parent.mkdir(parents=True)
        marker.write_text("shipping")
        if redirect == "installation":
            link = repo / "tools/node_modules"
            link.symlink_to(marker.parent.parent)
        else:
            link = repo / self.command
            link.parent.mkdir(parents=True)
            link.symlink_to(marker)
        original = link.readlink()
        before = worktrees_of(repo)
        seen = []
        install_inspecting_collector(monkeypatch, seen)

        code = measure_range(repo, base, tmp_path, monkeypatch)

        assert seen == []
        assert code == 2
        assert worktrees_of(repo) == before
        assert marker.read_text() == "shipping"
        assert link.readlink() == original
        assert (repo / "test_untracked_draft.py").read_text() == "def broken(:\n"

    def test_refuse_measurement_when_copying_a_local_relative_command_would_redirect_it_to_a_sibling(
        self, tmp_path, monkeypatch
    ):
        from quality_metrics import dependency_trees
        from quality_metrics.tools import ToolError

        repo = make_repo(tmp_path, NODE_TOOLS_REPO_FILES)
        (repo / "shipping").symlink_to("../shipping")
        commit_all(repo, "link the shipping tools")
        (repo / "shipping").unlink()
        monkeypatch.setattr(
            dependency_trees, "NODE_MODULES_DIR", repo / "tools/node_modules",
        )
        sibling = repo / ".worktrees/shipping"
        git(repo, "worktree", "add", "--detach", str(sibling), "HEAD")
        marker = sibling / "compile.js"
        marker.write_text("shipping")
        local = repo / "shipping/compile.js"
        local.parent.mkdir()
        local.write_text("local")
        command = repo / self.command
        command.parent.mkdir(parents=True)
        command.symlink_to("../../../shipping/compile.js")
        assert command.read_text() == "local"
        readings = []
        try:
            with dependency_trees.clean_checkout_of(repo, head_of(repo)) as checkout:
                readings.append((checkout / self.command).resolve())
        except ToolError as error:
            assert str(error).strip()

        assert readings == []
        assert command.read_text() == "local"
        assert marker.read_text() == "shipping"
        assert worktrees_of(repo) == [repo.resolve(), sibling.resolve()]


class TestReservedMeasurement:
    def test_should_queue_without_running_collectors_or_changing_the_dirty_checkout_at_capacity(
        self, tmp_path, monkeypatch, capsys
    ):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        reserve(repo, "batch", CAPACITY)
        seen = []
        install_inspecting_collector(monkeypatch, seen)
        before = checkout_status(repo)

        code = measure_range(repo, base, tmp_path, monkeypatch)

        assert seen == []
        assert code == 2
        assert "queued" in capsys.readouterr().err
        assert checkout_status(repo) == before
        assert (repo / "test_untracked_draft.py").read_text() == "def broken(:\n"
        assert worktrees_of(repo) == [repo.resolve()]

    def test_should_measure_twice_in_the_last_delegated_slot_and_leave_the_installed_tools_in_place(
        self, tmp_path, monkeypatch
    ):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        track_instructions(repo)
        subprocess.run(["git", "add", "CLAUDE.md", "AGENTS.md"], cwd=repo, env=GIT_ENV, check=True)
        subprocess.run(["git", "commit", "-qm", "share instructions"], cwd=repo, env=GIT_ENV, check=True)
        delegation = reserve_last_slot(repo)
        for name, value in delegation.items():
            monkeypatch.setenv(name, value)
        seen = []
        install_inspecting_collector(monkeypatch, seen)

        for _ in range(2):
            assert measure_range(repo, base, tmp_path, monkeypatch) != 2
            assert_slot_reusable(repo, delegation)
            assert worktrees_of(repo) == [repo.resolve()]

        expected = repo.resolve() / ".worktrees/autumn-verification"
        assert [run["dir"] for run in seen] == [expected, expected]
        assert all(run["holds_node_tool"] for run in seen)
        assert (repo / INSTALLED_NODE_TOOL).read_text() == "module.exports = {};\n"
        assert (repo / "CLAUDE.md").readlink() == Path("AGENTS.md")
        assert (repo / "AGENTS.md").read_text() == "Keep the invoice totals precise.\n"

    def test_should_count_the_standalone_checkout_during_collection_and_release_it_afterwards(
        self, tmp_path, monkeypatch
    ):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        reserve(repo, "batch", CAPACITY - 1)
        seen = []
        requests = []

        def request_another_checkout(run_dir):
            requests.append(reserve(run_dir, "waiting")["status"])

        install_inspecting_collector(monkeypatch, seen, edit=request_another_checkout)
        code = measure_range(repo, base, tmp_path, monkeypatch)

        assert requests == ["queued"]
        assert code != 2
        assert seen[0]["dir"].parent == repo.resolve() / ".worktrees"
        assert reserve(repo, "waiting")["status"] == "reserved"
        assert reserve(repo, "overflow")["status"] == "queued"

    @pytest.mark.parametrize("output", ["draft.txt", "tools/node_modules/local.json", str(INSTALLED_NODE_TOOL)])
    def test_should_report_the_retained_checkout_and_keep_its_slot_when_the_collector_leaves_unknown_data(
        self, tmp_path, monkeypatch, capsys, output
    ):
        repo, base = dirty_checkout_of_a_range(tmp_path, monkeypatch)
        reserve(repo, "batch", CAPACITY - 1)
        seen = []

        def save_draft(run_dir):
            (run_dir / output).write_text("review this\n")

        install_inspecting_collector(monkeypatch, seen, edit=save_draft)
        code = measure_range(repo, base, tmp_path, monkeypatch)

        assert code == 2
        checkout = seen[0]["dir"]
        assert str(checkout) in capsys.readouterr().err
        assert checkout in worktrees_of(repo)
        assert (checkout / output).read_text() == "review this\n"
        assert (repo / INSTALLED_NODE_TOOL).read_text() == "module.exports = {};\n"
        assert reserve(repo, "waiting")["status"] == "queued"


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
