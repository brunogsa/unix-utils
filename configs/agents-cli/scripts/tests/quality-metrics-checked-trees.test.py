"""The temp tree every new tool runs in: the branch's code with
the base ref's tool configs, so a branch cannot loosen its own
gate.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR, commit_all, git, head_of, make_repo, measure_report
from worktree_test_support import lifecycle, reserve

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics import checked_trees, collection, dependency_trees, touched
from quality_metrics.checked_trees import checked_tree
from quality_metrics.dependency_trees import is_clean_checkout_of
from quality_metrics.python_test_selection import MUTANTS_FOLDER, checkout_scripts_dir, copy_into_mutants
from quality_metrics.static_run import StaticRun
from quality_metrics.tools import ToolError
from quality_metrics.touched import GitError, file_text_at, symbolic_links_at
from quality_metrics.type_check import NODE_TOOLS_BIN

pytest_plugins = ["checkout_roots"]

TSC = NODE_TOOLS_BIN / "tsc"
CHECKOUT_SCRIPTS = checkout_scripts_dir()


def linked_paths(tree):
    return {path.relative_to(tree).as_posix(): path.resolve() for path in tree.rglob("*") if path.is_symlink()}


@pytest.mark.parametrize("revision", ["HEAD", None], ids=["committed", "working"])
def test_metrics_read_the_tasks_provisioned_dependency_and_preserve_the_primary_installation(tmp_path, revision):
    primary, checkout = provisioned_task(tmp_path)
    installed = primary / "node_modules"
    link = checkout / "node_modules"
    assert link.readlink() == installed.resolve()

    with checked_tree(checkout, revision, "HEAD", []) as tree:
        marker = tree / "node_modules/invoices/version"
        assert marker.is_file()
        assert marker.read_text() == "primary"
        assert (tree / "node_modules").samefile(installed)

    assert link.readlink() == installed.resolve()
    assert (installed / "invoices/version").read_text() == "primary"


@pytest.mark.parametrize("revision", ["HEAD", None], ids=["committed", "working"])
@pytest.mark.parametrize("change", ["unregistered", "replaced-link", "replaced-source", "retargeted", "nested-sibling"])
def test_metrics_omit_an_unverified_provisioned_dependency(tmp_path, revision, change):
    primary, checkout = provisioned_task(tmp_path)
    installed = primary / "node_modules"
    link = checkout / "node_modules"
    if change == "unregistered":
        checkout = primary / ".worktrees/manual"
        git(primary, "worktree", "add", "--quiet", "--detach", str(checkout))
        (checkout / "node_modules").symlink_to(installed)
    elif change == "replaced-link":
        link.rename(checkout / "original")
        link.symlink_to(installed)
    elif change == "replaced-source":
        installed.rename(primary / "original")
        installed.mkdir()
        (installed / "version").write_text("replacement")
    elif change == "retargeted":
        other = primary / "other"
        other.mkdir()
        link.unlink()
        link.symlink_to(other)
    else:
        sibling = primary / ".worktrees/shipping"
        git(primary, "worktree", "add", "--quiet", "--detach", str(sibling))
        (sibling / "version").write_text("shipping")
        (installed / "invoices/redirect").symlink_to(sibling / "version")

    with checked_tree(checkout, revision, "HEAD", []) as tree:
        dependency = tree / "node_modules"
        assert not dependency.is_symlink()
        assert not dependency.exists()
        with pytest.raises(FileNotFoundError):
            dependency.lstat()


def provisioned_task(tmp_path, *, files=None):
    primary = make_repo(tmp_path, {".gitignore": "node_modules/\n", **(files or {})})
    package = primary / "node_modules/invoices"
    package.mkdir(parents=True)
    (package / "version").write_text("primary")
    slot, = reserve(primary, "invoice")["slots"]
    task = lifecycle(
        primary, "create", "invoice", "--slot", slot, "--base", head_of(primary), "--branch", "invoice",
        "--require", "node_modules",
    )
    return primary, Path(task["path"])


@pytest.fixture
def invoice_batch(tmp_path):
    primary, checkout = provisioned_task(tmp_path, files={
        "tools/package.json": '{"private":true}\n',
        "tsconfig.json": '{"compilerOptions": {"strict": true, "noEmit": true, "lib": ["ES5"]}}\n',
    })
    package = primary / "node_modules/invoices"
    (package / "index.d.ts").write_text("export declare const label: string;\n")
    base = head_of(checkout)
    (checkout / "total.ts").write_text('import { label } from "invoices";\nexport const total: number = label;\n')
    git(checkout, "add", "--", "total.ts")
    git(checkout, "commit", "-m", "Read invoice label")
    return primary, checkout, base


def batch_report(*, tmp_path, invoice_batch, metric):
    primary, checkout, base = invoice_batch
    declaration = tmp_path / "metrics.yaml"
    declaration.write_text(
        "excluded_paths: []\nignored_extensions: [.json]\nper_unit: []\nlanguages:\n"
        f"  ts:\n    extensions: [.ts]\n    metrics: [{metric}]\n"
    )
    before = set((primary / ".worktrees").iterdir())
    source = (checkout / "node_modules").readlink()
    report = measure_report(checkout, declaration, "--diff", f"{base}...HEAD")
    assert set((primary / ".worktrees").iterdir()) == before
    assert (checkout / "node_modules").readlink() == source
    assert (primary / "node_modules/invoices/version").read_text() == "primary"
    return report


class TestCheckoutIsolation:
    def test_batch_metrics_resolve_a_tasks_provisioned_package_in_the_clean_helper_checkout(
        self, tmp_path, invoice_batch
    ):
        report = batch_report(tmp_path=tmp_path, invoice_batch=invoice_batch, metric="type_errors")

        record, = [item for item in report["measurements"] if item["metric"] == "type_errors"]
        assert [(error["line"], error["rule"]) for error in record["errors"]] == [(2, "TS2322")]

    def test_batch_coverage_reads_the_provisioned_package_in_the_helper_and_preserves_installed_tools(
        self, tmp_path, invoice_batch, monkeypatch
    ):
        primary, checkout, _ = invoice_batch
        draft = checkout / "draft.ts"
        draft.write_text("export const draft = true;\n")
        tool = Path("tools/node_modules/compiler/index.js")
        (checkout / tool).parent.mkdir(parents=True)
        (checkout / tool).write_text("module.exports = 42;\n")
        monkeypatch.setattr(dependency_trees, "NODE_MODULES_DIR", checkout / "tools/node_modules")
        calls = []

        def collect(run_dir):
            root = Path(run_dir)
            marker = root / "node_modules/invoices/version"
            calls.append((
                root, marker.read_text() if marker.is_file() else None,
                (root / tool).is_file(), (root / draft.name).exists(),
            ))
            return collection.CoverageResult({"total.ts": {2: 1}}, has_failed_tests=False)

        monkeypatch.setitem(collection.COLLECTORS, "ts", collect)
        batch_report(tmp_path=tmp_path, invoice_batch=invoice_batch, metric="coverage")

        (helper, package, tool_present, draft_present), = calls
        assert helper not in (primary, checkout)
        assert not helper.exists()
        assert not draft_present
        assert draft.read_text() == "export const draft = true;\n"
        assert (checkout / tool).read_text() == "module.exports = 42;\n"
        assert (package, tool_present) == ("primary", True)

    def test_static_checks_skip_a_virtual_environment_redirected_to_another_checkout(self, selected_checkouts):
        selected, _, roots = selected_checkouts
        repo = roots[selected]
        sibling = roots["shipping" if selected == "invoice" else "invoice"]
        (repo / "invoice.py").write_text("total = 42\n")
        git(repo, "add", "--", "invoice.py")
        git(repo, "commit", "-m", "Track the invoice total")
        (sibling / ".venv").mkdir()
        (repo / ".venv").symlink_to(sibling / ".venv")

        run = StaticRun(repo, "HEAD", "HEAD", {})
        try:
            assert ".venv" not in {path.name for path in run.tree().iterdir()}
        finally:
            run.close()


@pytest.mark.parametrize("change", ["replaced-link", "sibling"])
def test_batch_metrics_omit_a_replaced_or_redirected_package_link(tmp_path, invoice_batch, change):
    primary, checkout, _ = invoice_batch
    link = checkout / "node_modules"
    link.rename(checkout / "original")
    source = primary / "node_modules"
    if change == "sibling":
        sibling = primary / ".worktrees/shipping"
        git(primary, "worktree", "add", "--quiet", "--detach", str(sibling))
        source = sibling / "node_modules"
        shutil.copytree(primary / "node_modules", source)
    link.symlink_to(source)

    report = batch_report(tmp_path=tmp_path, invoice_batch=invoice_batch, metric="type_errors")

    record, = [item for item in report["measurements"] if item["metric"] == "type_errors"]
    assert [error["rule"] for error in record["errors"]] == ["TS2307"]


@pytest.fixture
def static_checkouts(selected_checkouts):
    selected, _, roots = selected_checkouts
    repo = roots[selected]
    (repo / "invoice.py").write_text("total = 42\n")
    git(repo, "add", "--", "invoice.py")
    git(repo, "commit", "-m", "Track the invoice total")
    sibling = {"primary": "invoice", "invoice": "shipping", "shipping": "primary"}
    return repo, roots[sibling[selected]]


@pytest.mark.parametrize("linked_item", ["interpreter", "interpreter-alias", "package"])
def test_static_checks_omit_virtual_environments_using_another_checkout(static_checkouts, linked_item):
    repo, sibling = static_checkouts
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    if linked_item in ("interpreter", "interpreter-alias"):
        sibling_python = sibling / ".venv/bin/python"
        sibling_python.parent.mkdir(parents=True)
        if linked_item == "interpreter-alias":
            sibling_python.symlink_to(sys.executable)
        else:
            sibling_python.write_text("#!/bin/sh\nexit 0\n")
            sibling_python.chmod(0o755)
        interpreter.symlink_to(sibling_python)
    else:
        interpreter.symlink_to(sys.executable)
        package = Path(".venv/lib/python3.12/site-packages/billing")
        (sibling / package).mkdir(parents=True)
        (sibling / package / "__init__.py").touch()
        (repo / package).parent.mkdir(parents=True)
        (repo / package).symlink_to(sibling / package)

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert ".venv" not in {path.name for path in run.tree().iterdir()}
    finally:
        run.close()


@pytest.fixture
def external_python_bin(tmp_path):
    directory = tmp_path / "python-install/bin"
    directory.mkdir(parents=True)
    (directory / "python").symlink_to(sys.executable)
    return directory


@pytest.mark.parametrize("route", ["direct", "external-alias"])
def test_static_checks_omit_interpreters_reached_through_another_checkouts_directory(
    static_checkouts, external_python_bin, route,
):
    repo, sibling = static_checkouts
    sibling_bin = sibling / ".venv/bin"
    sibling_bin.parent.mkdir()
    sibling_bin.symlink_to(external_python_bin)
    target = sibling_bin
    if route == "external-alias":
        target = external_python_bin.parent / "current"
        target.symlink_to(sibling_bin)
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to(target / "python")
    assert interpreter.samefile(sys.executable)

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert ".venv" not in {path.name for path in run.tree().iterdir()}
    finally:
        run.close()


def test_static_checks_keep_an_interpreter_reached_through_an_external_directory_alias(
    static_checkouts, external_python_bin,
):
    repo, _ = static_checkouts
    alias = external_python_bin.parent / "current"
    alias.symlink_to(external_python_bin)
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to(alias / "python")

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert (run.tree() / ".venv/bin/python").samefile(sys.executable)
    finally:
        run.close()


def assert_environment_omitted(repo):
    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert ".venv" not in {path.name for path in run.tree().iterdir()}
    finally:
        run.close()


@pytest.fixture(params=["executable", "linked-bin"])
def sibling_interpreter(request, external_python_bin):
    def install(sibling):
        directory = sibling / ".venv/bin"
        directory.parent.mkdir()
        interpreter = directory / "python"
        if request.param == "linked-bin":
            directory.symlink_to(external_python_bin)
            return interpreter, sys.executable
        directory.mkdir()
        shutil.copy2(sys.executable, interpreter)
        return interpreter, interpreter

    return install


def assert_sibling_interpreter_omitted(repo, *, target, executable):
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to(target)
    assert os.readlink(interpreter) == target
    assert interpreter.samefile(executable)
    assert_environment_omitted(repo)


@pytest.mark.parametrize("spelling", ["double-slash", "uppercase-primary"])
def test_static_checks_omit_environments_via_sibling_interpreter_paths(
    static_checkouts, sibling_interpreter, spelling,
):
    repo, sibling = static_checkouts
    interpreter, executable = sibling_interpreter(sibling)
    if spelling == "double-slash":
        target = "//" + str(interpreter).lstrip("/")
    else:
        primary = sibling if sibling.name == "primary" else sibling.parent.parent
        alias = primary.with_name("PRIMARY")
        if not alias.exists():
            pytest.skip("The temporary volume treats PRIMARY and primary as distinct directories")
        assert alias.samefile(primary)
        target = str(alias / interpreter.relative_to(primary))
    assert_sibling_interpreter_omitted(repo, target=target, executable=executable)


def check_uppercase_worktrees_path(selected_checkouts, *, repo, sibling_interpreter):
    selected, _, roots = selected_checkouts
    sibling = roots["shipping" if selected == "invoice" else "invoice"]
    interpreter, executable = sibling_interpreter(sibling)
    alias = roots["primary"] / ".WORKTREES"
    if not alias.exists():
        pytest.skip("The temporary volume treats .WORKTREES and .worktrees as distinct directories")
    assert alias.samefile(sibling.parent)
    target = str(alias / interpreter.relative_to(sibling.parent))
    assert_sibling_interpreter_omitted(repo, target=target, executable=executable)


@pytest.mark.parametrize("selected_checkouts", ["primary"], indirect=True)
def test_static_checks_omit_environments_via_sibling_under_uppercase_worktrees(
    static_checkouts, selected_checkouts, sibling_interpreter,
):
    repo, _ = static_checkouts
    check_uppercase_worktrees_path(selected_checkouts, repo=repo, sibling_interpreter=sibling_interpreter)


@pytest.mark.parametrize("selected_checkouts", ["invoice", "shipping"], indirect=True)
def test_linked_static_checks_omit_interpreters_under_uppercase_worktrees(
    static_checkouts, selected_checkouts, sibling_interpreter,
):
    repo, _ = static_checkouts
    check_uppercase_worktrees_path(selected_checkouts, repo=repo, sibling_interpreter=sibling_interpreter)


@pytest.fixture(params=[".venv", ".venv/bin"])
def environment_alias(static_checkouts, request):
    repo, sibling = static_checkouts
    alias = repo / request.param
    alias.parent.mkdir(exist_ok=True)
    local = alias.with_name("local-" + alias.name)
    local.mkdir()
    return repo, alias, local, sibling / request.param


def test_static_checks_omit_environments_via_sibling_directory_aliases(environment_alias):
    repo, alias, local, sibling_alias = environment_alias
    sibling_alias.parent.mkdir(exist_ok=True)
    sibling_alias.symlink_to(local)
    alias.symlink_to(sibling_alias)
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(exist_ok=True)
    interpreter.symlink_to(sys.executable)
    assert interpreter.samefile(sys.executable)
    assert_environment_omitted(repo)


def test_static_checks_keep_environments_with_local_directory_aliases(environment_alias):
    repo, alias, local, _ = environment_alias
    alias.symlink_to(local)
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(exist_ok=True)
    interpreter.symlink_to(sys.executable)
    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert (run.tree() / ".venv/bin/python").samefile(sys.executable)
    finally:
        run.close()


def test_static_checks_omit_environments_with_directory_alias_loops(environment_alias):
    repo, alias, _, sibling_alias = environment_alias
    sibling_alias.parent.mkdir(exist_ok=True)
    sibling_alias.symlink_to(alias)
    alias.symlink_to(sibling_alias)
    assert_environment_omitted(repo)


def link_external_python_via(repo, *, directory, external_python_bin):
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    directory.mkdir(exist_ok=True)
    interpreter.symlink_to(directory / os.path.relpath(external_python_bin, directory) / "python")
    assert ".." in interpreter.readlink().parts
    assert interpreter.samefile(sys.executable)


def test_static_checks_omit_interpreters_backtracking_out_of_another_checkout(static_checkouts, external_python_bin):
    repo, sibling = static_checkouts
    link_external_python_via(repo, directory=sibling / ".venv", external_python_bin=external_python_bin)

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert ".venv" not in {path.name for path in run.tree().iterdir()}
    finally:
        run.close()


def test_static_checks_keep_interpreters_backtracking_out_of_their_own_checkout(static_checkouts, external_python_bin):
    repo, _ = static_checkouts
    link_external_python_via(repo, directory=repo / ".venv/bin", external_python_bin=external_python_bin)

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert (run.tree() / ".venv/bin/python").samefile(sys.executable)
    finally:
        run.close()


def test_static_checks_keep_a_local_virtual_environment_with_interpreter_aliases(static_checkouts):
    repo, _ = static_checkouts
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to("python3")
    interpreter.with_name("python3").symlink_to(sys.executable)

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert (run.tree() / ".venv/bin/python").samefile(sys.executable)
    finally:
        run.close()


def test_static_checks_keep_a_local_virtual_environment_with_a_linked_interpreter(tmp_path):
    repo = make_repo(tmp_path, {".gitignore": ".venv/\n"})
    interpreter = repo / ".venv/bin/python"
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to(sys.executable)

    run = StaticRun(repo, "HEAD", "HEAD", {})
    try:
        assert (run.tree() / ".venv/bin/python").samefile(sys.executable)
    finally:
        run.close()


@pytest.mark.parametrize("exclusion", ["/.worktrees/", "/.worktrees/*\n!/.worktrees/keep"])
def test_link_eligible_ignored_files_from_each_selected_root_without_linking_the_worktree_directory_or_its_contents(
    selected_checkouts, tmp_path, exclusion
):
    selected, isolated, roots = selected_checkouts
    (roots["primary"] / ".git/info/exclude").write_text(f"{exclusion}\n*.local\nnode_modules/\n")
    (roots["primary"] / ".worktrees/keep").write_text("visible")
    for name, root in [*roots.items(), (selected, isolated)]:
        (root / f"{name}.local").write_text(name)
        (root / "config.local").write_text("untrusted")
        (root / "cache").mkdir()
        (root / "cache/keep").write_text("visible")
        (root / "cache/token.local").write_text(name)

    tree = tmp_path / "measurement"
    tree.mkdir()
    for repo in (isolated, roots[selected]):
        with checked_trees.gitignored_files_linked(repo, tree, ["config.local"]):
            assert linked_paths(tree) == {
                f"{selected}.local": repo / f"{selected}.local",
                "cache/token.local": repo / "cache/token.local",
            }
            assert not (tree / ".worktrees").exists()
        assert linked_paths(tree) == {}


def test_omit_node_dependencies_using_a_case_alias_for_a_sibling_checkout(tmp_path):
    repo = tmp_path / "primary"
    package = repo / ".worktrees/shipping/packages/labels"
    package.mkdir(parents=True)
    (package / "version").write_text("shipping")
    alias = repo / ".WORKTREES"
    if not alias.exists():
        pytest.skip("The temporary volume treats .WORKTREES and .worktrees as distinct directories")
    assert alias.samefile(repo / ".worktrees")
    modules = repo / "node_modules"
    modules.mkdir()
    (modules / "labels").symlink_to(alias / "shipping/packages/labels")
    assert (modules / "labels").samefile(package)
    tree = tmp_path / "measurement"
    tree.mkdir()

    assert checked_trees.link_dependencies(repo=repo, tree=tree) == []
    assert not (tree / "node_modules/labels/version").exists()


@pytest.mark.parametrize("mutation", [False, True], ids=["ordinary", "mutants"])
@pytest.mark.parametrize("module", ["reserved_checkout", "worktree_test_support"])
def test_find_the_worktree_lifecycle_in_both_regular_and_mutation_layouts(tmp_path, mutation, module):
    harness = tmp_path / "agents-cli"
    scripts = harness / "scripts"
    library = harness / "lib"
    (library / "checkout").mkdir(parents=True)
    (scripts / "tests").mkdir(parents=True)
    reservation = "checkout/reserved_checkout.py"
    support = "tests/worktree_test_support.py"
    shutil.copy2(CHECKOUT_SCRIPTS.parent / "lib" / reservation, library / reservation)
    shutil.copy2(CHECKOUT_SCRIPTS / support, scripts / support)
    if mutation:
        copy_into_mutants(library, [reservation])
        copy_into_mutants(scripts, [support])
        library = library / MUTANTS_FOLDER
        scripts = scripts / MUTANTS_FOLDER
    if module == "reserved_checkout":
        module = "checkout.reserved_checkout"
    result = subprocess.run(
        [sys.executable, "-c", f"from {module} import LIFECYCLE; print(LIFECYCLE)"],
        cwd=library, env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, [scripts / "tests", CHECKOUT_SCRIPTS]))},
        capture_output=True, text=True, check=True, timeout=10,
    )
    assert Path(result.stdout.strip()) == harness / "skills/git-worktrees/scripts/worktree-lifecycle.py"


def test_link_the_selected_checkouts_dependencies_from_each_root_without_exposing_sibling_node_modules(
    selected_checkouts, tmp_path
):
    selected, isolated, roots = selected_checkouts
    for name, root in [*roots.items(), (selected, isolated)]:
        package = root / name / "node_modules/invoices"
        package.mkdir(parents=True)
        (package / "version").write_text(name)

    for repo in (isolated, roots[selected]):
        tree = tmp_path / f"measurement-{repo.name}"
        tree.mkdir()
        links = checked_trees.link_dependencies(repo=repo, tree=tree)
        dependency = f"{selected}/node_modules"
        assert links == [tree / dependency]
        assert linked_paths(tree) == {dependency: repo / dependency}
        assert (tree / dependency / "invoices/version").read_text() == selected


def test_ignored_links_to_other_worktrees_stay_out_of_the_selected_checkouts_measurement(
    selected_checkouts, tmp_path,
):
    selected, _, roots = selected_checkouts
    repo = roots[selected]
    sibling = roots["shipping" if selected == "invoice" else "invoice"]
    (sibling / "secret.local").write_text("private")
    (repo / "settings.local").write_text(selected)
    (repo / "alias.local").symlink_to(sibling / "secret.local")
    redirect = tmp_path / "redirect"
    redirect.symlink_to(sibling)
    (repo / "cache.local").symlink_to(redirect)
    tree = tmp_path / "measurement"
    tree.mkdir()

    with checked_trees.gitignored_files_linked(repo, tree, []):
        assert linked_paths(tree) == {"settings.local": repo / "settings.local"}
        assert (tree / "settings.local").read_text() == selected


@pytest.mark.parametrize("revision", ["HEAD", None], ids=["committed", "working"])
def test_metrics_keep_local_packages_and_sources_without_exposing_sibling_dependencies(selected_checkouts, revision):
    selected, _, roots = selected_checkouts
    repo = roots[selected]
    sibling = roots["shipping" if selected == "invoice" else "invoice"]
    package = repo / "packages/invoices"
    package.mkdir(parents=True)
    (package / "index.js").write_text("export const total = 100;")
    commit_all(repo, "Track the invoice source")
    (package / "orders.json").write_text("[100]")
    (package / "current.js").symlink_to("index.js")
    local = repo / "app/node_modules/@store/invoices"
    local.mkdir(parents=True)
    (local / "version").write_text(selected)
    foreign = sibling / "node_modules"
    foreign.mkdir()
    (foreign / "version").write_text("private")
    (repo / "node_modules").symlink_to(foreign)
    (repo / "web").mkdir()
    (repo / "web/node_modules").symlink_to(foreign)
    redirect = package / "redirect"
    redirect.symlink_to(foreign)
    (package / "node_modules").symlink_to(redirect)

    with checked_tree(repo, revision, "HEAD", []) as tree:
        assert (tree / "packages/invoices/index.js").read_text() == "export const total = 100;"
        if revision is None:
            assert (tree / "packages/invoices/orders.json").read_text() == "[100]"
            current = tree / "packages/invoices/current.js"
            assert current.is_symlink()
            assert current.read_text() == "export const total = 100;"
        assert (tree / "app/node_modules/@store/invoices/version").read_text() == selected
        excluded = ("node_modules", "web/node_modules", "packages/invoices/node_modules", "packages/invoices/redirect")
        exposed = {
            path for path in excluded if (tree / path).is_symlink() or (tree / path).exists()
        }
        assert exposed == set()


def test_dependencies_redirected_to_other_worktrees_stay_out_of_the_selected_checkouts_measurement(
    selected_checkouts, tmp_path,
):
    selected, _, roots = selected_checkouts
    repo = roots[selected]
    sibling = roots["shipping" if selected == "invoice" else "invoice"]
    foreign = sibling / "node_modules"
    foreign.mkdir()
    (foreign / "version").write_text("private")
    local = repo / "app/node_modules"
    local.mkdir(parents=True)
    (local / "version").write_text(selected)
    (repo / "node_modules").symlink_to(foreign)
    redirect = tmp_path / "redirect"
    redirect.symlink_to(sibling)
    (repo / "web").mkdir()
    (repo / "web/node_modules").symlink_to(redirect / "node_modules")
    tree = tmp_path / "measurement"
    tree.mkdir()

    links = checked_trees.link_dependencies(repo=repo, tree=tree)

    assert links == [tree / "app/node_modules"]
    assert linked_paths(tree) == {"app/node_modules": local}
    assert (tree / "app/node_modules/version").read_text() == selected


@pytest.fixture
def checkout_with_sibling_marker(selected_checkouts):
    selected, _, roots = selected_checkouts
    sibling = roots["shipping" if selected == "invoice" else "invoice"]
    marker = sibling / "private.local"
    marker.write_text(sibling.name)
    return roots[selected], marker


@pytest.mark.parametrize("target", ["file", "directory", "dangling", "cycle"])
def test_ignored_directories_only_share_resolvable_links_outside_sibling_worktrees(
    checkout_with_sibling_marker, tmp_path, target,
):
    repo, marker = checkout_with_sibling_marker
    cache = repo / "cache.local/compiled"
    cache.mkdir(parents=True)
    alias = cache / "latest"
    redirect = tmp_path / "redirect"
    redirect.mkdir()
    (redirect / "current").symlink_to(marker.parent)
    alias.symlink_to({
        "file": marker,
        "directory": redirect,
        "dangling": cache / "missing",
        "cycle": alias,
    }[target])
    safe = repo / "reports.local"
    safe.mkdir()
    (safe / "version").write_text(repo.name)
    (safe / "current").symlink_to("version")
    tree = tmp_path / "measurement"
    tree.mkdir()

    with checked_trees.gitignored_files_linked(repo, tree, []):
        assert linked_paths(tree) == {"reports.local": safe}
        assert (tree / "reports.local/current").read_text() == repo.name
        assert not (tree / "cache.local").exists()
    assert linked_paths(tree) == {}


@pytest.mark.parametrize("package", ["invoices", "@store/invoices"])
def test_dependencies_keep_local_commands_without_sharing_packages_from_sibling_worktrees(
    checkout_with_sibling_marker, tmp_path, package,
):
    repo, marker = checkout_with_sibling_marker
    alias = repo / "web/node_modules" / package
    alias.parent.mkdir(parents=True)
    alias.symlink_to(marker.parent)
    local = repo / "app/node_modules"
    (local / ".bin").mkdir(parents=True)
    (local / "compiler").mkdir()
    (local / "compiler/cli.js").write_text(repo.name)
    (local / ".bin/compile").symlink_to("../compiler/cli.js")
    tree = tmp_path / "measurement"
    tree.mkdir()

    links = checked_trees.link_dependencies(repo=repo, tree=tree)

    assert links == [tree / "app/node_modules"]
    assert (tree / "app/node_modules/.bin/compile").read_text() == repo.name
    assert not (tree / "web/node_modules").exists()


@pytest.mark.parametrize("source", ["installation", "command"])
def test_checked_tree_skips_primary_node_tools_that_expose_a_sibling_worktree(
    selected_checkouts, checkout_with_sibling_marker, monkeypatch, source,
):
    repo, marker = checkout_with_sibling_marker
    _, _, roots = selected_checkouts
    (repo / "package.json").write_text("{}\n")
    commit_all(repo, "Track the selected application manifest")
    relative = Path("tools/node_modules")
    foreign = marker.parent / relative
    (foreign / ".bin").mkdir(parents=True)
    (foreign / ".bin/tsc").write_text(marker.read_text())
    installed = roots["primary"] / relative
    installed.parent.mkdir()
    if source == "installation":
        installed.symlink_to(foreign)
    else:
        (installed / ".bin").mkdir(parents=True)
        (installed / ".bin/tsc").symlink_to(foreign / ".bin/tsc")
    monkeypatch.setattr(checked_trees, "NODE_TOOLS_BIN", installed / ".bin")

    with checked_tree(repo, "HEAD", "HEAD", []) as tree:
        with pytest.raises(FileNotFoundError):
            (tree / relative).lstat()


def test_clean_checkout_matches_the_pinned_commit_on_a_branch_or_detached_head(tmp_path):
    repo = make_repo(tmp_path, {"src/app.py": "base\n"})
    pinned = head_of(repo)
    assert is_clean_checkout_of(repo, pinned, [])
    assert is_clean_checkout_of(repo, "main", [])

    git(repo, "checkout", "--quiet", "--detach", pinned)
    assert is_clean_checkout_of(repo, pinned, [])


def test_clean_checkout_rejects_a_different_pinned_commit(tmp_path):
    repo = make_repo(tmp_path, {"src/app.py": "base\n"})
    base = head_of(repo)
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Next revision")

    assert not is_clean_checkout_of(repo, base, [])


def test_clean_checkout_rejects_unstaged_or_staged_tracked_changes(tmp_path):
    repo = make_repo(tmp_path, {"src/app.py": "base\n"})
    pinned = head_of(repo)
    (repo / "src/app.py").write_text("changed\n")
    assert not is_clean_checkout_of(repo, pinned, [])
    assert not is_clean_checkout_of(repo, pinned, ["src"])

    git(repo, "add", "src/app.py")
    assert not is_clean_checkout_of(repo, pinned, [])
    assert not is_clean_checkout_of(repo, pinned, ["src"])


@pytest.mark.parametrize("name", ["new.py", "# branch.oid header\n# branch.head main"])
def test_clean_checkout_rejects_untracked_files_even_with_header_like_names(tmp_path, name):
    repo = make_repo(tmp_path, {"src/app.py": "base\n"})
    (repo / "src" / name).write_text("untracked\n")

    assert not is_clean_checkout_of(repo, head_of(repo), [])
    assert not is_clean_checkout_of(repo, head_of(repo), ["src"])


def test_clean_checkout_of_restricted_paths_ignores_unrelated_changes(tmp_path):
    repo = make_repo(tmp_path, {"src/app.py": "base\n", "notes.txt": "base\n"})
    pinned = head_of(repo)
    (repo / "notes.txt").write_text("changed\n")
    git(repo, "add", "notes.txt")
    (repo / "notes.txt").write_text("further change\n")
    (repo / "untracked.txt").write_text("untracked\n")

    assert not is_clean_checkout_of(repo, pinned, [])
    assert is_clean_checkout_of(repo, pinned, ["src"])


def test_reads_the_committed_source_at_the_target_of_a_relative_link(tmp_path, monkeypatch):
    source = "def total():\n    return 42\n"
    repo = make_repo(tmp_path, {"src/value.py": source, "tools/readme": ""})
    alias = repo / "tools/value.py"
    alias.symlink_to("../src/value.py")
    commit_all(repo, "link shared Python source")
    (repo / "src/value.py").write_text("uncommitted\n")
    monkeypatch.chdir(repo)

    assert file_text_at("HEAD", "tools/value.py") == source


def test_refuses_a_committed_link_with_a_target_outside_the_checkout(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"known.py": "print(42)\n"})
    (repo / "external.py").symlink_to("../external.py")
    commit_all(repo, "link outside the source tree")
    monkeypatch.chdir(repo)

    with pytest.raises(GitError, match="external.py"):
        file_text_at("HEAD", "external.py")


def test_reads_committed_file_whose_name_contains_a_newline(tmp_path, monkeypatch):
    name = "two\nlines.py"
    source = "print('hello')\n"
    repo = make_repo(tmp_path, {name: source})
    monkeypatch.chdir(repo)

    assert file_text_at("HEAD", name) == source


def test_lists_all_committed_symbolic_links_with_their_full_names(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"value.py": "print(42)\n", "nested/readme": ""})
    links = {"part\tname": "value.py", "link with spaces": "value.py", "nested/link": "../value.py"}
    for name, target in links.items():
        (repo / name).symlink_to(target)
    commit_all(repo, "track source links")
    monkeypatch.chdir(repo)

    assert symbolic_links_at("HEAD") == frozenset(links)


def test_invokes_lowercase_git_to_read_committed_source(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"value.py": "print(42)\n"})
    monkeypatch.chdir(repo)
    run_git = Mock(wraps=touched.subprocess.run)
    monkeypatch.setattr(touched.subprocess, "run", run_git)

    assert file_text_at("HEAD", "value.py") == "print(42)\n"

    assert run_git.call_args.args[0][0] == "git"


def test_reuses_a_committed_file_only_within_one_measurement(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"value.py": "print(42)\n"})
    commit = head_of(repo)
    monkeypatch.chdir(repo)
    run_git = Mock(wraps=subprocess.run)
    monkeypatch.setattr(subprocess, "run", run_git)

    with touched.reuse_pinned_file_texts([commit]):
        assert file_text_at(commit, "value.py") == "print(42)\n"
        assert file_text_at(commit, "value.py") == "print(42)\n"
        assert run_git.call_count == 1

    assert file_text_at(commit, "value.py") == "print(42)\n"
    assert run_git.call_count == 2


def test_reads_the_current_directory_and_branch_tip_during_a_pinned_measurement(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"value.py": "print(42)\n", "nested/value.py": "print(21)\n"})
    commit = head_of(repo)
    monkeypatch.chdir(repo)

    with touched.reuse_pinned_file_texts([commit, "HEAD"]):
        assert file_text_at(commit, "value.py") == "print(42)\n"
        assert file_text_at("HEAD", "value.py") == "print(42)\n"
        (repo / "value.py").write_text("print(75)\n")
        commit_all(repo, "change the printed number")
        assert file_text_at("HEAD", "value.py") == "print(75)\n"
        monkeypatch.chdir(repo / "nested")
        assert file_text_at(commit, "value.py") == "print(21)\n"


def test_finds_the_installed_node_tools_from_a_mutation_checkout(tmp_path):
    scripts = tmp_path / "agents-cli" / "scripts"
    modules = scripts / "quality_metrics"
    node_modules = modules / "node_tools" / "node_modules"
    node_modules.mkdir(parents=True)
    for name in ("__init__.py", "node_tools_install.py", "declaration.py", "python_test_selection.py"):
        shutil.copy2(CHECKOUT_SCRIPTS / "quality_metrics" / name, modules / name)
    helper = Path("hooks/lib/installed_tool_paths.py")
    (scripts.parent / helper).parent.mkdir(parents=True)
    shutil.copy2(CHECKOUT_SCRIPTS.parent / helper, scripts.parent / helper)
    copy_into_mutants(scripts, ["quality_metrics/node_tools_install.py"])

    result = subprocess.run(
        [sys.executable, "-c", "from quality_metrics.node_tools_install import NODE_TOOLS_BIN; print(NODE_TOOLS_BIN)"],
        cwd=scripts / MUTANTS_FOLDER,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(node_modules.resolve() / ".bin")


def test_loads_the_shared_suppression_checker_from_a_mutation_checkout(tmp_path):
    scripts = tmp_path / "agents-cli" / "scripts"
    shutil.copytree(
        CHECKOUT_SCRIPTS / "quality_metrics", scripts / "quality_metrics",
        ignore=shutil.ignore_patterns("node_tools", "__pycache__"),
    )
    helper = Path("hooks/lib/suppression_patterns.py")
    (scripts.parent / helper).parent.mkdir(parents=True)
    shutil.copy2(CHECKOUT_SCRIPTS.parent / helper, scripts.parent / helper)
    copy_into_mutants(scripts, ["quality_metrics/gate_inputs.py"])

    print_helper_path = (
        "from quality_metrics.gate_inputs import SUPPRESSION_PATTERNS_PATH; "
        "print(SUPPRESSION_PATTERNS_PATH)"
    )
    result = subprocess.run(
        [sys.executable, "-c", print_helper_path],
        cwd=scripts / MUTANTS_FOLDER, capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert Path(result.stdout.strip()).samefile(scripts.parent / helper)


def test_runs_the_checkout_headroom_probe_from_a_mutation_checkout(tmp_path, monkeypatch):
    scripts = tmp_path / "agents-cli" / "scripts"
    shutil.copytree(
        CHECKOUT_SCRIPTS / "quality_metrics", scripts / "quality_metrics",
        ignore=shutil.ignore_patterns("node_tools", "__pycache__"),
    )
    helper = Path("hooks/lib/installed_tool_paths.py")
    (scripts.parent / helper).parent.mkdir(parents=True)
    shutil.copy2(CHECKOUT_SCRIPTS.parent / helper, scripts.parent / helper)
    probe_name = "check-machine-headroom.py"
    shutil.copy2(CHECKOUT_SCRIPTS / probe_name, scripts / probe_name)
    capacity = Path("lib/machine/machine_capacity.py")
    (scripts.parent / capacity).parent.mkdir(parents=True)
    shutil.copy2(CHECKOUT_SCRIPTS.parent / capacity, scripts.parent / capacity)
    copy_into_mutants(scripts, ["quality_metrics/failures.py", probe_name])
    mirror = scripts / MUTANTS_FOLDER
    (mirror / probe_name).write_text("#!/usr/bin/env python3\nraise SystemExit(1)\n")
    for resource in ("DISK_MB", "MEM_MB", "CPU_PCT"):
        monkeypatch.setenv(f"HEADROOM_MIN_FREE_{resource}", "0")

    read_headroom = "from quality_metrics.failures import machine_has_headroom; print(machine_has_headroom())"
    result = subprocess.run(
        [sys.executable, "-c", read_headroom], cwd=mirror, capture_output=True, text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


@pytest.mark.parametrize("use_primary_collector", [False, True], ids=["linked-collector", "primary-collector"])
def test_checked_tree_from_linked_worktree_can_run_the_primary_checkouts_pinned_compiler(
    tmp_path, use_primary_collector,
):
    scripts = Path("configs/agents-cli/scripts")
    modules = scripts / "quality_metrics"
    tools = modules / "node_tools"
    repo = make_repo(tmp_path, {
        ".gitignore": "node_modules/\n",
        tools / "package.json": '{"devDependencies":{"typescript":"6.0.3"}}\n',
    })
    for module in (CHECKOUT_SCRIPTS / "quality_metrics").glob("*.py"):
        shutil.copy2(module, repo / modules / module.name)
    library = scripts.parent / "lib/checkout"
    (repo / library).mkdir(parents=True)
    for module in (CHECKOUT_SCRIPTS.parent / "lib/checkout").glob("*.py"):
        shutil.copy2(module, repo / library / module.name)
    helper = Path("hooks/lib/installed_tool_paths.py")
    destination = repo / scripts.parent / helper
    destination.parent.mkdir(parents=True)
    shutil.copy2(CHECKOUT_SCRIPTS.parent / helper, destination)
    commit_all(repo, "Add the metrics tool modules")

    tsc = tools / "node_modules/.bin/tsc"
    installed_tsc = repo / tsc
    installed_tsc.parent.mkdir(parents=True)
    compiler_output = "Version 6.0.3"
    installed_tsc.write_text(f"#!/usr/bin/env python3\nprint({compiler_output!r})\n")
    installed_tsc.chmod(0o755)
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "--quiet", "--detach", str(linked))
    assert not (linked / tsc).exists()

    collector_checkout = repo if use_primary_collector else linked
    result = subprocess.run([
        sys.executable, "-B", "-c",
        "from pathlib import Path\n"
        "import subprocess\n"
        "import sys\n"
        "sys.path.insert(0, sys.argv[3])\n"
        "from quality_metrics.checked_trees import checked_tree\n"
        "with checked_tree(Path(sys.argv[1]), 'HEAD', 'HEAD', []) as tree:\n"
        "    compiler = tree / sys.argv[2]\n"
        "    if compiler.is_file():\n"
        "        subprocess.run([str(compiler), '--version'], check=True)\n",
        str(linked), str(tsc), str(collector_checkout / scripts),
    ], cwd=linked, capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == compiler_output


@pytest.fixture
def linked_checkout_with_node_tool_paths(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {".gitignore": "node_modules/\n", "shared/package.json": "{}\n"})
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "--quiet", "--detach", str(linked))

    relative = Path("tools/pinned/node_modules")
    installed = repo / relative
    monkeypatch.setattr(checked_trees, "NODE_TOOLS_BIN", installed / ".bin")
    monkeypatch.setattr(checked_trees, "LOCAL_NODE_MODULES", linked.resolve() / relative)
    return linked, relative, installed


@pytest.mark.parametrize("parent_exists", [False, True], ids=["missing-ancestors", "existing-parent"])
def test_checked_tree_links_the_primary_node_installation_when_the_linked_checkout_has_none(
    linked_checkout_with_node_tool_paths, parent_exists,
):
    linked, relative, installed = linked_checkout_with_node_tool_paths
    (installed / ".bin").mkdir(parents=True)
    if parent_exists:
        parent = linked / relative.parent
        parent.mkdir(parents=True)
        (parent / "package.json").write_text("{}\n")
        commit_all(linked, "Track pinned compiler configuration")

    with checked_tree(linked, "HEAD", "HEAD", []) as tree:
        assert (tree / relative / ".bin").samefile(installed / ".bin")


def test_checked_tree_keeps_the_linked_checkouts_local_node_installation(linked_checkout_with_node_tool_paths):
    linked, relative, installed = linked_checkout_with_node_tool_paths
    (installed / ".bin").mkdir(parents=True)
    local = linked / relative
    (local / ".bin").mkdir(parents=True)

    with checked_tree(linked, "HEAD", "HEAD", []) as tree:
        assert (tree / relative / ".bin").samefile(local / ".bin")


def test_checked_tree_keeps_a_tracked_file_at_the_pinned_installation_path(linked_checkout_with_node_tool_paths):
    linked, relative, installed = linked_checkout_with_node_tool_paths
    installed.mkdir(parents=True)
    destination = linked / relative
    destination.parent.mkdir(parents=True)
    content = "reserved installation path\n"
    destination.write_text(content)
    git(linked, "add", "--force", str(relative))
    commit_all(linked, "Reserve the installation path")

    with checked_tree(linked, "HEAD", "HEAD", []) as tree:
        assert (tree / relative).read_text() == content


def test_checked_tree_leaves_the_node_installation_absent_when_neither_checkout_has_it(
    linked_checkout_with_node_tool_paths,
):
    linked, relative, _ = linked_checkout_with_node_tool_paths

    with checked_tree(linked, "HEAD", "HEAD", []) as tree:
        with pytest.raises(FileNotFoundError):
            (tree / relative).lstat()


def test_checked_tree_preserves_an_in_tree_alias_without_adding_node_modules_through_it(
    linked_checkout_with_node_tool_paths,
):
    linked, relative, installed = linked_checkout_with_node_tool_paths
    (installed / ".bin").mkdir(parents=True)
    (linked / "tools").symlink_to("shared")
    commit_all(linked, "Link tools to the shared directory")

    with checked_tree(linked, "HEAD", "HEAD", []) as tree:
        assert (tree / "tools").is_symlink()
        with pytest.raises(FileNotFoundError):
            (tree / "shared" / relative.relative_to("tools")).lstat()


def assert_primary_node_installation_is_linked(primary, linked, monkeypatch):
    relative = Path("tools/node_modules")
    installed = primary / relative
    installed.mkdir(parents=True)
    monkeypatch.setattr(checked_trees, "NODE_TOOLS_BIN", installed / ".bin")
    monkeypatch.setattr(checked_trees, "LOCAL_NODE_MODULES", linked.resolve() / relative)

    with checked_tree(linked, "HEAD", "HEAD", []) as tree:
        assert (tree / relative).samefile(installed)


def test_checked_tree_links_the_primary_installation_when_the_primary_checkout_is_nested_in_the_linked_checkout(
    tmp_path, monkeypatch,
):
    primary = make_repo(tmp_path, {".gitignore": "node_modules/\n"})
    linked = tmp_path / "linked"
    git(primary, "worktree", "add", "--quiet", "--detach", str(linked))
    nested_primary = linked / "primary"
    primary.rename(nested_primary)
    git(nested_primary, "worktree", "repair", str(linked))

    assert_primary_node_installation_is_linked(nested_primary, linked, monkeypatch)


def test_pinned_installation_lookup_invokes_the_lowercase_git_executable_for_both_checkouts(
    linked_checkout_with_node_tool_paths, monkeypatch,
):
    linked, relative, installed = linked_checkout_with_node_tool_paths
    installed.mkdir(parents=True)
    run_git = Mock(wraps=checked_trees.run_command)
    monkeypatch.setattr(checked_trees, "run_command", run_git)

    checked_trees._node_tools_path_in_checkout(linked, installed)

    assert [args[0][0] for args, _ in run_git.call_args_list] == ["git", "git"]


@pytest.mark.parametrize("common_directory_name", ["metadata ", "metadataX"], ids=["trailing-space", "trailing-X"])
def test_checked_tree_links_the_primary_installation_with_a_significant_git_directory_suffix(
    tmp_path, monkeypatch, common_directory_name,
):
    primary = make_repo(tmp_path, {".gitignore": "node_modules/\n"})
    git(primary, "init", "--quiet", "--separate-git-dir", str(tmp_path / common_directory_name))
    linked = tmp_path / "linked"
    git(primary, "worktree", "add", "--quiet", "--detach", str(linked))

    assert_primary_node_installation_is_linked(primary, linked, monkeypatch)


@pytest.mark.parametrize("invalid_lookup", ["incomplete-source-output", "failed-target-with-valid-output"])
def test_pinned_installation_lookup_refuses_an_unusable_git_result(tmp_path, monkeypatch, invalid_lookup):
    primary = tmp_path / "primary"
    common_directory = primary / ".git"
    linked = tmp_path / "linked"
    installed = primary / "tools/node_modules"
    source_output = f"{primary}\n{common_directory}\n{common_directory}\n"
    target_status = 0
    if invalid_lookup == "incomplete-source-output":
        source_output = f"{primary}\n{common_directory}\n"
    else:
        target_status = 128
    run_git = Mock(side_effect=[
        subprocess.CompletedProcess([], 0, source_output),
        subprocess.CompletedProcess([], target_status, f"{common_directory}\n"),
    ])
    monkeypatch.setattr(checked_trees, "run_command", run_git)

    assert checked_trees._node_tools_path_in_checkout(linked, installed) is None


def test_checked_tree_omits_pinned_node_tools_installed_outside_git(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"tools/package.json": "{}\n"})
    relative = Path("tools/node_modules")
    installed_bin = tmp_path / "standalone" / relative / ".bin"
    installed_bin.mkdir(parents=True)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve()))
    monkeypatch.setattr(checked_trees, "NODE_TOOLS_BIN", installed_bin)

    with checked_tree(repo, "HEAD", "HEAD", []) as tree:
        with pytest.raises(FileNotFoundError):
            (tree / relative).lstat()


def test_checked_tree_omits_pinned_node_tools_installed_in_a_sibling_worktree(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {"tools/package.json": "{}\n"})
    sibling = tmp_path / "sibling"
    git(repo, "worktree", "add", "--quiet", "--detach", str(sibling))
    relative = Path("tools/node_modules")
    installed_bin = sibling / relative / ".bin"
    installed_bin.mkdir(parents=True)
    monkeypatch.setattr(checked_trees, "NODE_TOOLS_BIN", installed_bin)

    with checked_tree(repo, "HEAD", "HEAD", []) as tree:
        with pytest.raises(FileNotFoundError):
            (tree / relative).lstat()


def test_diff_tree_holds_head_code_base_configs_and_no_added_config(tmp_path):
    repo = make_repo(tmp_path, {
        "pyrightconfig.json": "strict-at-base\n",
        "src/app.py": "base\n",
    })
    base = head_of(repo)
    (repo / "pyrightconfig.json").write_text("loosened-by-branch\n")
    (repo / "src/app.py").write_text("head\n")
    (repo / "pkg").mkdir()
    (repo / "pkg/pyrightconfig.json").write_text("added-by-branch\n")
    commit_all(repo, "branch")
    head = head_of(repo)
    (repo / "src/app.py").write_text("uncommitted\n")

    with checked_tree(repo, head, base, ["pyrightconfig.json"]) as tree:
        assert (tree / "src/app.py").read_text() == "head\n"
        assert (tree / "pyrightconfig.json").read_text() == "strict-at-base\n"
        assert not (tree / "pkg/pyrightconfig.json").exists()

    assert not tree.exists()


def test_batch_end_tree_holds_tracked_and_untracked_but_no_ignored_file(tmp_path):
    repo = make_repo(tmp_path, {
        ".gitignore": "pyrightconfig.json\n",
        "tracked.py": "tracked\n",
    })
    (repo / "untracked.py").write_text("untracked\n")
    (repo / "pyrightconfig.json").write_text("ignored\n")

    with checked_tree(repo, None, "HEAD", ["pyrightconfig.json"]) as tree:
        assert (tree / "tracked.py").read_text() == "tracked\n"
        assert (tree / "untracked.py").read_text() == "untracked\n"
        assert not (tree / "pyrightconfig.json").exists()


def test_head_symlinked_config_is_replaced_without_writing_through_it(tmp_path):
    # Extraction already refuses a link leaving the tree, so
    # the threat left is a link to another file of the tree.
    repo = make_repo(tmp_path, {"tsconfig.json": "base-text\n", "notes.txt": "victim\n"})
    base = head_of(repo)
    (repo / "tsconfig.json").unlink()
    (repo / "tsconfig.json").symlink_to("notes.txt")
    commit_all(repo, "branch")

    with checked_tree(repo, head_of(repo), base, ["tsconfig*.json"]) as tree:
        assert not (tree / "tsconfig.json").is_symlink()
        assert (tree / "tsconfig.json").read_text() == "base-text\n"
        assert (tree / "notes.txt").read_text() == "victim\n"


def test_head_link_leaving_the_tree_is_refused_naming_the_path(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("victim\n")
    repo = make_repo(tmp_path, {"tsconfig.json": "base-text\n"})
    base = head_of(repo)
    (repo / "tsconfig.json").unlink()
    (repo / "tsconfig.json").symlink_to(outside)
    commit_all(repo, "branch")

    with pytest.raises(ToolError, match="tsconfig.json"):
        with checked_tree(repo, head_of(repo), base, ["tsconfig*.json"]):
            pass

    assert outside.read_text() == "victim\n"


def test_batch_end_symlinked_config_is_replaced_without_writing_through_it(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("victim\n")
    repo = make_repo(tmp_path, {"tsconfig.json": "base-text\n"})
    (repo / "tsconfig.json").unlink()
    (repo / "tsconfig.json").symlink_to(outside)

    with checked_tree(repo, None, "HEAD", ["tsconfig*.json"]) as tree:
        assert not (tree / "tsconfig.json").is_symlink()
        assert (tree / "tsconfig.json").read_text() == "base-text\n"

    assert outside.read_text() == "victim\n"


def test_config_under_a_symlinked_directory_is_refused_naming_the_path(tmp_path):
    repo = make_repo(tmp_path, {"web/tsconfig.json": "base-text\n", "shared/keep.txt": "keep\n"})
    base = head_of(repo)
    git(repo, "rm", "--quiet", "-r", "web")
    (repo / "web").symlink_to("shared")
    commit_all(repo, "branch")

    with pytest.raises(ToolError, match="web/tsconfig.json"):
        with checked_tree(repo, head_of(repo), base, ["tsconfig*.json"]):
            pass


def test_batch_end_config_under_a_directory_linked_outside_is_refused(tmp_path):
    outside = tmp_path / "outside_dir"
    outside.mkdir()
    repo = make_repo(tmp_path, {"web/tsconfig.json": "base-text\n"})
    (repo / "web/tsconfig.json").unlink()
    (repo / "web").rmdir()
    (repo / "web").symlink_to(outside)

    with pytest.raises(ToolError, match="web/tsconfig.json"):
        with checked_tree(repo, None, "HEAD", ["tsconfig*.json"]):
            pass

    assert list(outside.iterdir()) == []


def test_linked_node_modules_lets_real_tsc_resolve_a_package_type(tmp_path):
    repo = make_repo(tmp_path, {
        ".gitignore": "node_modules\n",
        "tsconfig.json": '{"compilerOptions": {"noEmit": true, "strict": true, "lib": ["ES5"]}, "include": ["src"]}\n',
        "src/use.ts": 'import { label } from "dep";\nexport const count: number = label;\n',
    })
    package = repo / "node_modules/dep"
    package.mkdir(parents=True)
    (package / "package.json").write_text('{"name": "dep", "types": "index.d.ts"}\n')
    (package / "index.d.ts").write_text("export declare const label: string;\n")
    nested = repo / "web/node_modules/other"
    nested.mkdir(parents=True)
    (nested / "index.js").write_text("")

    with checked_tree(repo, None, "HEAD", ["tsconfig*.json"]) as tree:
        assert (tree / "node_modules").is_symlink()
        assert (tree / "web/node_modules").is_symlink()
        assert not (tree / "node_modules/dep/node_modules").exists()
        result = subprocess.run(
            [str(TSC), "--project", str(tree / "tsconfig.json")],
            capture_output=True, text=True,
        )

    # TS2322 means `dep` resolved to its string type; a missing
    # link would give TS2307 (cannot find module) instead.
    assert "TS2322" in result.stdout
    assert "TS2307" not in result.stdout
