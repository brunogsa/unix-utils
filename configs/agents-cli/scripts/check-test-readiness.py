import argparse
import ast
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
CHECKOUT = HARNESS.parents[1]
METRICS = HARNESS / "scripts/quality_metrics/node_tools"
FORMATTER = HARNESS / "tools/doc-format"
LIFECYCLE = HARNESS / "skills/git-worktrees/scripts/worktree-lifecycle.py"
REHEARSAL = "skills/implement/scripts/tests/rehearse-worktrees.test.py"
REHEARSAL_SUPPORT = "skills/implement/scripts/tests/check-worktree-rehearsal.test.py"
CONFIG_SUITES = ("tests/conftest-dotted-stem.test.py", "scripts/tests/runner-config.test.py")
METRICS_SUITES = {
    "scripts/tests/quality-metrics-wire-hard-metrics.test.py",
    "scripts/tests/quality-metrics-checked-trees.test.py",
    "scripts/tests/quality-metrics-type-check.test.py",
    "scripts/tests/quality-metrics-unused-code.test.py",
    "scripts/tests/quality-metrics-executable-code.test.py",
    "hooks/tests/check-new-typescript-casts.test.py",
}
SCANNER_SUITES = {
    "tools/doc-format/comment-scanners.test.py",
    "tools/doc-format/tests/check-comment-format-dialects.test.py",
    "tools/doc-format/tests/check-comment-format.test.py",
}
INSTALL = ("npm", "ci", "--ignore-scripts", "--prefix")


def parse_arguments():
    parser = argparse.ArgumentParser(description="Check suite prerequisites before running pytest.")
    parser.add_argument("--prepare-owned", nargs=3, metavar=("RUN", "ITEM", "SLOT"),
                        help="Install absent packages in a trusted disposable checkout after lifecycle inspection.")
    parser.add_argument("suites", nargs="*", help="Suite files relative to configs/agents-cli. Defaults to all.")
    return parser.parse_args()


def require_owned_checkout(owner):
    run, item, slot = owner
    command = [sys.executable, "-B", LIFECYCLE, "inspect", "--run", run, "--item", item, "--slot", slot]
    result = subprocess.run(command, cwd=CHECKOUT, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Checkout inspection failed for {CHECKOUT}: {result.stdout or result.stderr}")
    record = json.loads(result.stdout)
    expected = {"run": run, "item": item, "slot": slot, "path": str(CHECKOUT), "status": "ready"}
    if not isinstance(record, dict) or record.get("disposable") is not True:
        raise ValueError(f"{CHECKOUT} requires disposable ownership")
    if any(record.get(key) != value for key, value in expected.items()) or not record.get("identity"):
        raise ValueError(f"{CHECKOUT} requires a ready checkout with matching ownership")


def metrics_failures():
    from quality_metrics.node_tools_install import LOCAL_NODE_MODULES
    sys.path.insert(0, str(HARNESS / "hooks/lib"))
    from installed_tool_paths import installed_path

    binaries = installed_path(LOCAL_NODE_MODULES) / ".bin"
    failures = []
    if not shutil.which("node"):
        failures.append("node")
    for name in ("eslint", "knip", "pyright", "stryker", "tsc"):
        tool = binaries / name
        if not tool.is_file() or not os.access(tool, os.X_OK):
            failures.append(name)
    return failures


def scanner_failures():
    sys.path.insert(0, str(FORMATTER))
    from comment_format import typescript

    modules = typescript.installed_node_modules()
    if (modules / "typescript").is_dir():
        sample = "// probe"
        try:
            if typescript.scan_typescript_comments(sample, modules.parent / "probe.ts") == [(0, len(sample))]:
                return []
        except typescript.TypeScriptScannerError as error:
            return [f"TypeScript scanner failed in {modules}: {error}"]
    return [f"TypeScript scanner unavailable in {modules}"]


def installation_allowed(package):
    modules = package / "node_modules"
    if package.resolve(strict=True) != package or os.path.lexists(modules):
        return False
    for name in ("package.json", "npm-shrinkwrap.json"):
        source = package / name
        if source.is_symlink() or not source.is_file():
            return False
    return True


def check_package(package, *, probe, owner):
    failures = probe()
    if not failures:
        return []
    command = [*INSTALL, str(package.relative_to(CHECKOUT))]
    if not installation_allowed(package):
        return [f"{package}: {', '.join(failures)}. Preserve existing installs and use a fresh private checkout."]
    if owner:
        require_owned_checkout(owner)
        subprocess.run(command, cwd=CHECKOUT, check=True)
        failures = probe()
    if failures:
        return [f"{package}: {', '.join(failures)}", shlex.join(command)]
    return []


def fixture_paths(source):
    tree = ast.parse((HARNESS / source).read_text(), filename=source)
    assignments = {
        statement.targets[0].id: statement.value
        for statement in tree.body
        if isinstance(statement, ast.Assign) and isinstance(statement.targets[0], ast.Name)
    }
    if source == REHEARSAL_SUPPORT:
        return ast.literal_eval(assignments["HELPERS"])
    for function in tree.body:
        if isinstance(function, ast.FunctionDef) and function.name in ("rootdir", "copy_pytest_config"):
            return list(config_files(function, assignments=assignments))
    raise ValueError(f"{source} requires a pytest fixture copy function")


def config_files(function, *, assignments):
    yield "conftest.py"
    yield "pytest.ini"
    for node in ast.walk(function):
        if isinstance(node, ast.Name) and node.id in ("MACHINE_CAPACITY", "GIT_IGNORED_HELPER"):
            yield ast.literal_eval(assignments[node.id])
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Path":
            yield ast.literal_eval(node.args[0])


def fixture_failures(suite, *, files, entrypoint, required):
    missing = [path for path in required if path not in files]
    if missing:
        return [f"{suite} must copy {path}" for path in missing]
    with tempfile.TemporaryDirectory() as folder:
        for path in set(files):
            source = HARNESS / path
            is_local_file = not Path(path).is_absolute() and source.resolve() == source and source.is_file()
            if not is_local_file:
                return [f"{suite} requires a regular file within the harness at {path}"]
            destination = Path(folder) / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        command = [sys.executable, "-I", "-B", "-c", entrypoint]
        result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        return [f"{suite}: {result.stderr}"] if result.returncode else []


def check_fixtures(suites):
    failures = []
    for suite in CONFIG_SUITES:
        if suite in suites:
            failures.extend(fixture_failures(
                suite, files=fixture_paths(suite),
                entrypoint="import sys; sys.path[:0] = ['lib', 'scripts']; import machine.machine_capacity, git_ignored",
                required=["lib/machine/machine_capacity.py", "scripts/git_ignored.py"],
            ))
    if REHEARSAL in suites or REHEARSAL_SUPPORT in suites:
        helpers = fixture_paths(REHEARSAL_SUPPORT)
        failures.extend(fixture_failures(
            REHEARSAL, files=helpers, required=["lib/machine/headroom.py"],
            entrypoint="import runpy; runpy.run_path('skills/implement/scripts/schedule-ready-work.py')",
        ))
    return failures


def selected_suites(paths):
    if not paths:
        return {*CONFIG_SUITES, REHEARSAL, *METRICS_SUITES, *SCANNER_SUITES}
    suites = set()
    for path in paths:
        suite = Path(path) if Path(path).is_file() else HARNESS / path
        if not suite.is_file():
            raise ValueError(f"Expected a suite file at {suite}")
        suites.add(os.path.relpath(suite, HARNESS))
    return suites


def main():
    args = parse_arguments()
    failures = []
    try:
        suites = selected_suites(args.suites)
        if suites & METRICS_SUITES:
            failures.extend(check_package(METRICS, probe=metrics_failures, owner=args.prepare_owned))
        if suites & SCANNER_SUITES:
            failures.extend(check_package(FORMATTER, probe=scanner_failures, owner=args.prepare_owned))
        failures.extend(check_fixtures(suites))
    except (ValueError, OSError, subprocess.CalledProcessError, ImportError) as error:
        failures.append(str(error))
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    print("Test prerequisites ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
