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
PARSER_SUITE = "scripts/tests/quality-metrics-executable-code.test.py"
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
import json, os, shutil, sys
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
    manifest = json.loads((prefix / 'package.json').read_text())
    fixture = 'node_tools' if 'pyright' in manifest['dependencies'] else 'doc-format'
    shutil.copytree(home / 'packages' / fixture, prefix / 'node_modules')
"""


def executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


def provide_packages(metrics, formatter):
    tools = metrics / ".bin"
    tools.mkdir(parents=True)
    for tool in EXECUTABLES:
        executable(tools / tool, "#!/bin/sh\nexit 0\n")
    executable(tools / "eslint", """#!/bin/sh
echo '[{"messages":[{"ruleId":"@typescript-eslint/consistent-type-assertions","line":1}]}]'
""")
    parser = metrics / "typescript"
    parser.mkdir()
    (parser / "index.js").write_text("""
exports.ScriptTarget = { Latest: 99 };
exports.SyntaxKind = { 265: 'InterfaceDeclaration' };
exports.isExportDeclaration = () => false;
exports.createSourceFile = () => ({ parseDiagnostics: [], statements: [{ kind: 265 }] });
""")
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
        "hooks/check-new-typescript-casts.py", "hooks/lib/lib_modules.py", "hooks/lib/eslint_flat_config.py",
        "hooks/lib/codex_apply_patch.py",
        "tests/conftest-dotted-stem.test.py", "scripts/tests/runner-config.test.py",
        "scripts/tests/git-ignored.test.py", METRICS_SUITE, SCANNER_SUITE, PARSER_SUITE, REHEARSAL,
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
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("NODE_PATH", "")
    monkeypatch.setenv("NODE_OPTIONS", "--no-global-search-paths")
    monkeypatch.delenv("TYPE_CAST_GUARD_ESLINT", raising=False)
    monkeypatch.setenv("PATH", os.pathsep.join([str(tmp_path), os.environ["PATH"]]))
    executable(tmp_path / "npm", NPM)
    executable(tmp_path / "git", "#!/bin/sh\nexit 1\n")
    return private


def check(root, *args, command=CHECK):
    return subprocess.run(
        [sys.executable, "-B", root / command, *args], cwd=root,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15,
    )


def owned_checkout(root, *, during_inspect="", **overrides):
    checkout = root.parents[1]
    info = checkout.stat()
    record = dict(
        path=str(checkout), run="billing", item="invoice", slot=PREPARE[-1],
        status="ready", disposable=True, identity={"device": info.st_dev, "inode": info.st_ino},
    )
    record.update(overrides)
    script = root / LIFECYCLE
    script.parent.mkdir(parents=True, exist_ok=True)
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
    prefixes = [Path(line.split()[0]) for line in calls]
    assert all(tmp_path in prefix.parents and checkout.parents[1] not in prefix.parents for prefix in prefixes)

    def locked_inputs(package):
        return (package / "package.json").read_bytes(), (package / "npm-shrinkwrap.json").read_bytes()

    sources = [checkout / METRICS, checkout / FORMATTER]
    assert sorted(map(locked_inputs, prefixes)) == sorted(map(locked_inputs, sources))
    assert not list(checkout.rglob("node_modules"))
    for line in calls:
        assert {"ci", "--ignore-scripts"} <= set(line.split())


@pytest.mark.parametrize("field", ["device", "inode"])
def test_mismatched_checkout_identity_blocks_installation(checkout, tmp_path, field):
    info = checkout.parents[1].stat()
    identity = {"device": info.st_dev, "inode": info.st_ino}
    identity[field] += 1
    owned_checkout(checkout, identity=identity)
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    result = check(checkout, *PREPARE, METRICS_SUITE)
    assert not (tmp_path / "calls").exists(), result.stdout
    assert result.returncode != 0


@pytest.mark.parametrize("name", ["package.json", "npm-shrinkwrap.json"])
def test_changed_package_inputs_invalidate_prepared_tools(checkout, tmp_path, name):
    owned_checkout(checkout)
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    first = check(checkout, *PREPARE, METRICS_SUITE)
    assert first.returncode == 0, first.stdout
    source = checkout / METRICS / name
    source.write_text(json.dumps({**json.loads(source.read_text()), "version": "2.0.0"}))
    stale = check(checkout, METRICS_SUITE)
    assert stale.returncode != 0, stale.stdout
    assert "pyright" in stale.stdout
    assert len((tmp_path / "calls").read_text().splitlines()) == 1


def test_replacement_checkout_at_the_same_path_gets_its_own_installation(checkout, tmp_path):
    owned_checkout(checkout)
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    first = check(checkout, *PREPARE, METRICS_SUITE)
    assert first.returncode == 0, first.stdout
    root = checkout.parents[1]
    old = root.rename(tmp_path / "old")
    shutil.copytree(old, root, ignore=shutil.ignore_patterns("node_modules"))
    owned_checkout(checkout)
    again = check(checkout, *PREPARE, METRICS_SUITE)
    assert again.returncode == 0, again.stdout
    calls = (tmp_path / "calls").read_text().splitlines()
    assert len(calls) == 2
    assert calls[0].split()[0] != calls[1].split()[0]


def scan_external_file(root, tmp_path):
    sample = tmp_path / "invoice.ts"
    sample.write_text("// invoice")
    script = """
import sys
from pathlib import Path
sys.path.insert(0, "tools/doc-format")
from comment_format.typescript import scan_typescript_comments
sample = Path(sys.argv[1])
print(scan_typescript_comments(sample.read_text(), sample))
"""
    return subprocess.run([sys.executable, "-B", "-c", script, sample], cwd=root, capture_output=True, text=True)


def test_redirected_private_modules_are_preserved_and_refused(checkout, tmp_path):
    owned_checkout(checkout)
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    first = check(checkout, *PREPARE, METRICS_SUITE)
    assert first.returncode == 0, first.stdout
    calls = tmp_path / "calls"
    modules = Path(calls.read_text().split()[0]) / "node_modules"
    target = modules.rename(tmp_path / "elsewhere")
    modules.symlink_to(target)
    result = check(checkout, *PREPARE, METRICS_SUITE)
    assert modules.readlink() == target
    assert (target / ".bin/pyright").is_file()
    assert len(calls.read_text().splitlines()) == 1
    assert result.returncode != 0, result.stdout


def test_shared_scanner_reads_unrelated_files_without_global_node_search(checkout, tmp_path):
    shared = tmp_path / "configs/agents-cli"
    provide_packages(shared / METRICS / "node_modules", shared / FORMATTER / "node_modules")
    executable(tmp_path / "git", f"#!/bin/sh\necho '{checkout.parents[1]}'\necho '{tmp_path}/.git'\n")
    result = check(checkout, SCANNER_SUITE)
    assert result.returncode == 0, result.stdout
    scan = scan_external_file(checkout, tmp_path)
    assert scan.stdout.strip() == "[(0, 10)]", scan.stderr
    assert not (tmp_path / "calls").exists()


def detached_checkout(checkout, tmp_path, monkeypatch):
    (tmp_path / "git").unlink()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = tmp_path / "project"
    primary = repo / "configs/agents-cli"
    primary.parent.mkdir(parents=True)
    checkout.rename(primary)
    (primary / LIFECYCLE).parent.mkdir(parents=True)
    shutil.copy2(HARNESS / LIFECYCLE, primary / LIFECYCLE)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    def lifecycle(action, *args):
        result = check(primary, action, "--run", "billing", "--item", "invoice", *args, command=LIFECYCLE)
        return json.loads(result.stdout)

    git("init", "-q", "--template=", "-b", "main")
    git("add", "configs")
    git("-c", "user.name=Alice", "-c", "user.email=alice@example.org", "commit", "-qm", "initial")
    tip = git("rev-parse", "HEAD")
    _, slot = lifecycle("reserve", "--helpers", "1")["slots"]
    owner = ("--slot", slot)
    created = lifecycle("create", *owner, "--detach", "--base", tip)
    assert created["status"] == "ready", created
    assert lifecycle("inspect", *owner)["disposable"]
    return Path(created["path"]), slot, lambda: lifecycle("cleanup", *owner, "--accepted-tip", tip, "--stopped")


def test_prepared_tools_work_in_fresh_processes_and_cleanup_preserves_unknown_files(checkout, tmp_path, monkeypatch):
    path, slot, cleanup = detached_checkout(checkout, tmp_path, monkeypatch)
    root = path / "configs/agents-cli"
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    suites = (METRICS_SUITE, PARSER_SUITE, SCANNER_SUITE)
    prepared = check(root, *PREPARE[:-1], slot, *suites)
    assert prepared.returncode == 0, prepared.stdout
    ready = check(root, *suites)
    assert ready.returncode == 0, ready.stdout
    sample = tmp_path / "input.ts"
    sample.write_text("interface Invoice {}")
    consumers = """
import runpy, sys
from pathlib import Path
sys.path[:0] = ["hooks", "scripts"]
from quality_metrics.executable_code import has_no_executable_code
casts = runpy.run_path("hooks/check-new-typescript-casts.py")
sample = Path(sys.argv[1])
print(has_no_executable_code(sample))
print(casts["eslint_cast_lines"]("const x = value as number", sample))
"""
    result = subprocess.run([sys.executable, "-B", "-c", consumers, sample], cwd=root, capture_output=True, text=True)
    assert result.stdout.splitlines() == ["True", "[1]"], result.stderr
    scan = scan_external_file(root, tmp_path)
    assert len((tmp_path / "calls").read_text().splitlines()) == 2
    unknown = path / "notes.txt"
    unknown.write_text("keep")
    assert cleanup()["status"] == "refused"
    assert unknown.read_text() == "keep"
    unknown.unlink()
    released = cleanup()
    assert released["status"] == "released", released
    assert not path.exists()
    assert scan.stdout.strip() == "[(0, 10)]", scan.stderr


@pytest.mark.parametrize("package,missing", [
    pytest.param(METRICS, ".bin/pyright", id="metrics"),
    pytest.param(FORMATTER, "typescript", id="scanner"),
])
def test_prepared_package_wins_over_an_incomplete_shared_install(checkout, tmp_path, monkeypatch, package, missing):
    path, slot, cleanup = detached_checkout(checkout, tmp_path, monkeypatch)
    root = path / "configs/agents-cli"
    shared = tmp_path / "project/configs/agents-cli"
    provide_packages(shared / METRICS / "node_modules", shared / FORMATTER / "node_modules")
    provide_packages(tmp_path / "packages/node_tools", tmp_path / "packages/doc-format")
    modules = shared / package / "node_modules"
    absent = modules / missing
    absent.rename(tmp_path / absent.name)
    (modules / "notes.txt").write_text("keep")

    def shared_files():
        return {file: file.read_bytes() for file in shared.rglob("node_modules/**/*") if file.is_file()}

    original = shared_files()
    suites = (METRICS_SUITE, SCANNER_SUITE)
    prepare = (*PREPARE[:-1], slot, *suites)
    first = check(root, *prepare)
    ready = check(root, *suites)
    retry = check(root, *prepare)
    results = (first, ready, retry)
    assert [result.returncode for result in results] == [0, 0, 0], [result.stdout for result in results]
    if package == METRICS:
        script = """
import sys
sys.path.insert(0, "scripts")
from quality_metrics.node_tools_install import NODE_TOOLS_BIN
print(NODE_TOOLS_BIN / "pyright")
"""
        binary = subprocess.run([sys.executable, "-B", "-c", script], cwd=root, capture_output=True, text=True)
        assert binary.returncode == 0, binary.stderr
        tool = Path(binary.stdout.strip())
        assert tool.is_file(), tool
        assert subprocess.run([tool], cwd=root).returncode == 0
    else:
        scan = scan_external_file(root, tmp_path)
        assert scan.stdout.strip() == "[(0, 10)]", scan.stderr

    assert len((tmp_path / "calls").read_text().splitlines()) == 1
    assert shared_files() == original
    assert not absent.exists()
    assert not list(path.rglob("node_modules"))
    assert cleanup()["status"] == "released"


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
