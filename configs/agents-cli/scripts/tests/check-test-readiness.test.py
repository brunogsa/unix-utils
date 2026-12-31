import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest


HARNESS = Path(__file__).resolve().parents[2]
CHECK = "scripts/check-test-readiness.py"
LIFECYCLE = "skills/git-worktrees/scripts/worktree-lifecycle.py"
METRICS = "scripts/quality_metrics/node_tools"
FORMATTER = "tools/doc-format"
METRICS_SUITE = "scripts/tests/quality-metrics-wire-hard-metrics.test.py"
SCANNER_SUITE = "tools/doc-format/comment-scanners.test.py"
REHEARSAL = "skills/implement/scripts/tests/rehearse-worktrees.test.py"
REHEARSAL_SUPPORT = "skills/implement/scripts/tests/check-worktree-rehearsal.test.py"
PREPARE = ("--prepare-owned", "billing", "invoice", "1" * 32)
EXECUTABLES = ("eslint", "knip", "pyright", "stryker", "tsc")
SCANNER = """
exports.ScriptTarget = { Latest: 99 };
exports.LanguageVariant = { Standard: 0 };
exports.SyntaxKind = { SingleLineCommentTrivia: 2, MultiLineCommentTrivia: 3, EndOfFileToken: 1 };
exports.createScanner = (target, skip, variant, text) => {
  let done = false;
  return {
    scan() {
      if (done || !text.startsWith('//')) return 1;
      done = true;
      return 2;
    },
    getTokenPos: () => 0,
    getTextPos: () => text.trimEnd().length
  };
};
"""
NPM = """#!/usr/bin/env python3
import os, shutil, sys
from pathlib import Path
home = Path.home()
args = sys.argv[1:]
prefix = Path(args[args.index('--prefix') + 1]) if '--prefix' in args else Path.cwd()
with (home / 'calls').open('a') as log:
    print(prefix.resolve(), *args, file=log)
if os.getenv('HOLD_FIRST') and len((home / 'calls').read_text().splitlines()) == 1:
    import time
    (home / 'installing').touch()
    until = time.monotonic() + 20
    while not (home / 'release').exists() and time.monotonic() < until:
        time.sleep(0.02)
if not os.getenv('EMPTY_INSTALL'):
    shutil.copytree(home / 'packages' / prefix.name, prefix / 'node_modules')
"""


def executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


def provide_packages(metrics, formatter):
    tools = metrics / ".bin"
    tools.mkdir(parents=True)
    for tool in EXECUTABLES:
        executable(tools / tool, "#!/bin/sh\nexit 0\n")
    (metrics / "typescript").mkdir()
    scanner = formatter / "typescript"
    scanner.mkdir(parents=True)
    (scanner / "index.js").write_text(SCANNER)


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    private = tmp_path / ".worktrees/billing-invoice/configs/agents-cli"
    files = [
        "conftest.py", "pytest.ini", "run-tests.py", "scripts/git_ignored.py",
        "scripts/tests/linux_capacity.py",
        "tests/support/child_process_env.py", "hooks/lib/installed_tool_paths.py",
        "tests/conftest-dotted-stem.test.py", "scripts/tests/runner-config.test.py",
        "scripts/tests/git-ignored.test.py", METRICS_SUITE, SCANNER_SUITE, REHEARSAL,
        REHEARSAL_SUPPORT, f"{METRICS}/package.json", f"{FORMATTER}/package.json",
    ]
    for folder in (
        "scripts", "scripts/plan_tasks", "scripts/quality_metrics", "tools/doc-format/comment_format",
        "skills/implement/scripts", "lib/machine", "lib/checkout",
    ):
        files.extend(str(path.relative_to(HARNESS)) for path in (HARNESS / folder).glob("*.py"))
    for name in files:
        target = private / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(HARNESS / name, target)
    for folder in (METRICS, FORMATTER):
        package = json.loads((private / folder / "package.json").read_text())
        lock = {"lockfileVersion": 3, "packages": {"": package}}
        (private / folder / "npm-shrinkwrap.json").write_text(json.dumps(lock))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("NODE_PATH", "")
    monkeypatch.setenv("NODE_OPTIONS", "--no-global-search-paths")
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), os.environ["PATH"]]))
    executable(tmp_path / "npm", NPM)
    executable(tmp_path / "git", "#!/bin/sh\nexit 1\n")
    return private


def check(root, *args, command=CHECK):
    return subprocess.run(
        [sys.executable, root / command, *args], cwd=root,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15,
    )


def owned_checkout(root, *, during_inspect="", **overrides):
    record = dict(
        path=str(root.parents[1]), run="billing", item="invoice", slot=PREPARE[-1],
        status="ready", disposable=True, identity={"device": 1, "inode": 42},
    )
    record.update(overrides)
    script = root / LIFECYCLE
    script.parent.mkdir(parents=True)
    executable(script, f"""#!/usr/bin/env python3
import argparse
parser = argparse.ArgumentParser()
parser.add_argument('action', choices=['inspect'])
parser.add_argument('--run', required=True, choices=['billing'])
parser.add_argument('--item', required=True, choices=['invoice'])
parser.add_argument('--slot', required=True, choices=['{PREPARE[-1]}'])
parser.parse_args()
{during_inspect}
print({json.dumps(record)!r})
""")


def test_full_check_reports_every_missing_tool_and_both_setup_commands_without_installing(checkout, tmp_path):
    result = check(checkout)
    for tool in (*EXECUTABLES, "TypeScript"):
        assert tool in result.stdout, result.stdout
    for package in (METRICS, FORMATTER):
        commands = [line.split() for line in result.stdout.splitlines() if package in line]
        assert any({"npm", "ci", "--ignore-scripts"} <= set(command) for command in commands), result.stdout
    assert result.returncode != 0
    assert not (tmp_path / "calls").exists()


def test_broken_scanner_is_refused_even_when_typescript_is_installed(checkout):
    scanner = checkout / FORMATTER / "node_modules/typescript"
    scanner.mkdir(parents=True)
    (scanner / "index.js").write_text("module.exports = {createScanner() {}, ScriptTarget: {}}")
    result = check(checkout, SCANNER_SUITE)
    assert "TypeScript" in result.stdout
    assert FORMATTER in result.stdout
    assert result.returncode != 0


def test_unrelated_focused_suites_need_no_node_setup(checkout, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    result = check(checkout, "scripts/tests/git-ignored.test.py")
    assert "ready" in result.stdout.lower()
    assert result.returncode == 0, result.stdout
    assert not (tmp_path / "calls").exists()


@pytest.mark.parametrize("suite,source,dependency", [
    ("tests/conftest-dotted-stem.test.py", "tests/conftest-dotted-stem.test.py", "lib/machine/machine_capacity.py"),
    ("scripts/tests/runner-config.test.py", "scripts/tests/runner-config.test.py", "lib/machine/machine_capacity.py"),
    (REHEARSAL, REHEARSAL_SUPPORT, "lib/machine/headroom.py"),
])
def test_missing_fixture_dependencies_identify_the_suite_and_file(checkout, suite, source, dependency):
    manifest = checkout / source
    content = manifest.read_text()
    assert dependency in content
    manifest.write_text(content.replace(dependency, "omitted.py"))
    result = check(checkout, suite)
    assert Path(suite).name in result.stdout
    assert dependency in result.stdout
    assert result.returncode != 0


def test_owned_checkout_installs_missing_locked_packages_once_and_reuses_them(checkout, tmp_path):
    owned_checkout(checkout)
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    first = check(checkout, *PREPARE, METRICS_SUITE, SCANNER_SUITE)
    assert "ready" in first.stdout.lower()
    assert first.returncode == 0, first.stdout
    again = check(checkout, *PREPARE, METRICS_SUITE, SCANNER_SUITE)
    assert again.returncode == 0, again.stdout
    calls = (tmp_path / "calls").read_text().splitlines()
    assert len(calls) == 2
    assert {line.split()[0] for line in calls} == {str(checkout / METRICS), str(checkout / FORMATTER)}
    for line in calls:
        assert {"ci", "--ignore-scripts"} <= set(line.split())


@pytest.mark.parametrize("kind", ["missing", "symlink"])
def test_owned_checkout_refuses_installation_without_a_regular_local_shrinkwrap(checkout, tmp_path, kind):
    owned_checkout(checkout)
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    shrinkwrap = checkout / METRICS / "npm-shrinkwrap.json"
    target = shrinkwrap.rename(tmp_path / "npm-shrinkwrap.json")
    if kind == "symlink":
        shrinkwrap.symlink_to(target)

    result = check(checkout, *PREPARE, METRICS_SUITE)

    assert not (tmp_path / "calls").exists()
    assert result.returncode != 0, result.stdout
    assert str(checkout / METRICS) in result.stdout


def test_successful_installer_still_requires_working_tools(checkout, tmp_path, monkeypatch):
    owned_checkout(checkout)
    monkeypatch.setenv("EMPTY_INSTALL", "1")
    result = check(checkout, *PREPARE, METRICS_SUITE)
    assert "pyright" in result.stdout
    assert result.returncode != 0
    assert len((tmp_path / "calls").read_text().splitlines()) == 1


@pytest.mark.parametrize("override", [{"status": "refused"}, {"path": "/elsewhere"}, {"slot": "2"}])
def test_unverified_worktree_ownership_prevents_installation(checkout, tmp_path, override):
    owned_checkout(checkout, **override)
    result = check(checkout, *PREPARE, METRICS_SUITE)
    assert result.returncode != 0
    assert result.stdout.strip()
    assert not (tmp_path / "calls").exists()


@pytest.mark.parametrize("kind", ["existing", "symlink", "dangling"])
def test_preserve_existing_or_linked_installations(checkout, tmp_path, kind):
    owned_checkout(checkout)
    modules = checkout / METRICS / "node_modules"
    target = tmp_path / "shared"
    if kind != "existing":
        modules.symlink_to(target)
    if kind != "dangling":
        (modules if kind == "existing" else target).mkdir()
        (modules / "keep").write_text("existing files")
    result = check(checkout, *PREPARE, METRICS_SUITE)
    assert METRICS in result.stdout
    assert result.returncode != 0
    assert not (tmp_path / "calls").exists()
    if kind != "existing":
        assert modules.readlink() == target
    if kind != "dangling":
        assert (modules / "keep").read_text() == "existing files"


def test_shared_installation_is_reused_without_local_writes(checkout, tmp_path):
    shared = tmp_path / "configs/agents-cli"
    provide_packages(shared / METRICS / "node_modules", shared / FORMATTER / "node_modules")
    executable(tmp_path / "git", f"#!/bin/sh\necho '{checkout.parents[1]}'\necho '{tmp_path}/.git'\n")
    result = check(checkout, METRICS_SUITE, SCANNER_SUITE)
    assert "ready" in result.stdout.lower()
    assert result.returncode == 0, result.stdout
    assert not (tmp_path / "calls").exists()
    for package in (METRICS, FORMATTER):
        assert not (checkout / package / "node_modules").exists()


def test_comment_regression_gate_requires_local_or_shared_scanner(checkout, tmp_path):
    suite = "scripts/tests/check-comment-format-regressions.test.py"
    shutil.copy2(HARNESS / suite, checkout / suite)
    missing = check(checkout, suite)
    assert missing.returncode != 0, missing.stdout
    assert "TypeScript" in missing.stdout
    assert FORMATTER in missing.stdout
    assert METRICS not in missing.stdout
    assert all(tool not in missing.stdout for tool in EXECUTABLES), missing.stdout

    shared = tmp_path / "configs/agents-cli"
    provide_packages(shared / METRICS / "node_modules", shared / FORMATTER / "node_modules")
    executable(tmp_path / "git", f"#!/bin/sh\necho '{checkout.parents[1]}'\necho '{tmp_path}/.git'\n")
    ready = check(checkout, suite)
    assert ready.returncode == 0, ready.stdout
    assert not (tmp_path / "calls").exists()
    assert not (checkout / FORMATTER / "node_modules").exists()


def run_with_pytest_marker(checkout, tmp_path):
    executable(checkout / "scripts/check-machine-headroom.py", "#!/bin/sh\necho HEADROOM=GO\n")
    executable(tmp_path / "pytest", "#!/usr/bin/env python3\n")
    (checkout / "lib/machine/admitted_pytest.py").write_text("from pathlib import Path\nPath('started').touch()\n")
    return check(checkout, METRICS_SUITE, "--", "-n0", command="run-tests.py")


def test_runner_reports_missing_metrics_before_launching_pytest(checkout, tmp_path):
    result = run_with_pytest_marker(checkout, tmp_path)
    assert "pyright" in result.stdout
    assert result.returncode != 0
    assert not (checkout / "started").exists()


class TestParserReadiness:
    @pytest.mark.parametrize("name", [
        "coverage-no-executable-code", "mutation-run", "jest-related-specs", "executable-code",
    ])
    def test_focused_parser_suites_require_a_working_typescript_parser(self, checkout, name):
        suite = f"scripts/tests/quality-metrics-{name}.test.py"
        shutil.copy2(HARNESS / suite, checkout / suite)
        modules = checkout / METRICS / "node_modules"
        compiler = modules / ".bin/tsc"
        compiler.parent.mkdir(parents=True)
        executable(compiler, "#!/bin/sh\nexit 0\n")
        parser = modules / "typescript/index.js"
        parser.parent.mkdir()
        parser.write_text("exports.ScriptTarget = { Latest: 99 }; exports.createSourceFile = () => undefined;")

        broken = check(checkout, suite)
        assert broken.returncode != 0, broken.stdout
        assert "TypeScript" in broken.stdout
        assert METRICS in broken.stdout
        assert all(tool not in broken.stdout for tool in EXECUTABLES), broken.stdout

        compiler.unlink()
        parser.write_text("""
exports.ScriptTarget = { Latest: 99 };
exports.SyntaxKind = { 265: 'InterfaceDeclaration' };
exports.isExportDeclaration = () => false;
exports.createSourceFile = () => ({ parseDiagnostics: [], statements: [{ kind: 265 }] });
""")
        ready = check(checkout, suite)
        assert ready.returncode == 0, ready.stdout


class TestReadinessRepairs:
    @pytest.mark.parametrize("name,required", [
        ("dead-code", ("knip",)),
        ("type-casts", ("eslint",)),
        ("unused-code-gaps", ("eslint",)),
        ("mutation", ("stryker",)),
        ("type-check", ("pyright", "tsc")),
    ])
    def test_focused_suites_report_only_needed_missing_tools(self, checkout, name, required):
        suite = f"scripts/tests/quality-metrics-{name}.test.py"
        shutil.copy2(HARNESS / suite, checkout / suite)
        result = check(checkout, suite)
        assert result.returncode != 0, result.stdout
        assert {tool for tool in EXECUTABLES if tool in result.stdout} == set(required), result.stdout
        tools = checkout / METRICS / "node_modules/.bin"
        tools.mkdir(parents=True)
        for tool in required:
            executable(tools / tool, "#!/bin/sh\nexit 0\n")
        ready = check(checkout, suite)
        assert ready.returncode == 0, ready.stdout

    def test_concurrent_owned_preparations_install_absent_tools_only_once(self, checkout, tmp_path, monkeypatch):
        owned_checkout(checkout)
        provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
        monkeypatch.setenv("HOLD_FIRST", "1")
        command = [sys.executable, checkout / CHECK, *PREPARE, METRICS_SUITE]

        def run_second_preparation():
            with subprocess.Popen(command, cwd=checkout, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as second:
                try:
                    second.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
                finally:
                    (tmp_path / "release").touch()
                    second_output, _ = second.communicate(timeout=10)
            return second_output

        with subprocess.Popen(command, cwd=checkout, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as first:
            try:
                deadline = time.monotonic() + 10
                while not (tmp_path / "installing").exists():
                    assert first.poll() is None and time.monotonic() < deadline, "npm never started"
                    time.sleep(0.02)
                second_output = run_second_preparation()
                assert len((tmp_path / "calls").read_text().splitlines()) == 1, second_output
            finally:
                (tmp_path / "release").touch()
                output, _ = first.communicate(timeout=10)
        assert first.returncode == 0, output
        again = check(checkout, *PREPARE, METRICS_SUITE)
        assert again.returncode == 0, again.stdout
        assert len((tmp_path / "calls").read_text().splitlines()) == 1

    @pytest.mark.parametrize("kind", ["directory", "symlink"])
    def test_paths_populated_or_linked_during_inspection_are_preserved(self, checkout, tmp_path, kind):
        modules = checkout / METRICS / "node_modules"
        target = tmp_path / "shared"
        target.mkdir()
        create = f"modules.symlink_to({str(target)!r})" if kind == "symlink" else "modules.mkdir()"
        owned_checkout(checkout, during_inspect=f"""from pathlib import Path
modules = Path({str(modules)!r})
{create}
(modules / 'keep').write_text('protected')
""")
        result = check(checkout, *PREPARE, METRICS_SUITE)
        assert (modules / "keep").read_text() == "protected"
        if kind == "symlink":
            assert modules.readlink() == target
        assert not (tmp_path / "calls").exists(), result.stdout
        assert result.returncode != 0

    @staticmethod
    @pytest.mark.parametrize("suite,original,replacement,missing", [
        ("tests/conftest-dotted-stem.test.py", '("conftest.py", "pytest.ini",', '("pytest.ini",', "conftest.py"),
        ("scripts/tests/runner-config.test.py", '(helper, Path("lib/machine/machine_capacity.py"))',
         '(Path("lib/machine/machine_capacity.py"),)', "scripts/git_ignored.py"),
    ])
    def test_only_files_actually_copied_into_isolated_fixtures_count(checkout, suite, original, replacement, missing):
        source = checkout / suite
        text = source.read_text()
        assert original in text
        source.write_text(text.replace(original, replacement))
        result = check(checkout, suite)
        assert result.returncode != 0, result.stdout
        assert Path(suite).name in result.stdout
        assert missing in result.stdout

    def test_missing_readiness_script_blocks_pytest(self, checkout, tmp_path):
        (checkout / CHECK).unlink()
        result = run_with_pytest_marker(checkout, tmp_path)
        assert result.returncode != 0, result.stdout
        assert Path(CHECK).name in result.stdout
        assert not (checkout / "started").exists()
