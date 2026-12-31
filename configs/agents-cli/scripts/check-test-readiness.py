import argparse
import ast
import fcntl
import json
import os
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

sys.dont_write_bytecode = True
HARNESS = Path(__file__).resolve().parents[1]
CHECKOUT = HARNESS.parents[1]
METRICS = HARNESS / "scripts/quality_metrics/node_tools"
FORMATTER = HARNESS / "tools/doc-format"
LIFECYCLE = HARNESS / "skills/git-worktrees/scripts/worktree-lifecycle.py"
REHEARSAL = "skills/implement/scripts/tests/rehearse-worktrees.test.py"
REHEARSAL_SUPPORT = "skills/implement/scripts/tests/check-worktree-rehearsal.test.py"
CONFIG_SUITES = {
    "tests/conftest-dotted-stem.test.py": "rootdir",
    "scripts/tests/runner-config.test.py": "copy_pytest_config",
}
CONFIG_FILES = ("conftest.py", "pytest.ini", "lib/machine/machine_capacity.py", "scripts/git_ignored.py")
METRICS_SUITES = {
    "scripts/tests/quality-metrics-wire-hard-metrics.test.py": ("pyright",),
    "scripts/tests/quality-metrics-checked-trees.test.py": ("tsc",),
    "scripts/tests/quality-metrics-type-check.test.py": ("pyright", "tsc"),
    "scripts/tests/quality-metrics-unused-code.test.py": ("eslint",),
    "scripts/tests/quality-metrics-executable-code.test.py": ("typescript",),
    "scripts/tests/quality-metrics-coverage-no-executable-code.test.py": ("typescript",),
    "scripts/tests/quality-metrics-mutation-run.test.py": ("typescript",),
    "scripts/tests/quality-metrics-jest-related-specs.test.py": ("typescript",),
    "scripts/tests/quality-metrics-dead-code.test.py": ("knip",),
    "scripts/tests/quality-metrics-type-casts.test.py": ("eslint",),
    "scripts/tests/quality-metrics-unused-code-gaps.test.py": ("eslint",),
    "scripts/tests/quality-metrics-mutation.test.py": ("stryker",),
    "hooks/tests/check-new-typescript-casts.test.py": ("eslint",),
}
SCANNER_SUITES = {
    "scripts/tests/check-comment-format-regressions.test.py",
    "tools/doc-format/comment-scanners.test.py",
    "tools/doc-format/tests/check-comment-format-dialects.test.py",
    "tools/doc-format/tests/check-comment-format.test.py",
}
INSTALL = ("npm", "ci", "--ignore-scripts", "--prefix")


def parse_arguments():
    parser = argparse.ArgumentParser(description="Check suite prerequisites before running pytest.")
    parser.add_argument("--prepare-owned", nargs=3, metavar=("RUN", "ITEM", "SLOT"),
                        help="Prepare missing tools outside a trusted disposable checkout after lifecycle inspection.")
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
    info = CHECKOUT.lstat()
    identity = record.get("identity")
    if not isinstance(identity, dict) or any(record.get(key) != value for key, value in expected.items()):
        raise ValueError(f"{CHECKOUT} requires a ready checkout with matching ownership")
    if identity.get("device") != info.st_dev or identity.get("inode") != info.st_ino:
        raise ValueError(f"{CHECKOUT} must match the inspected device and inode")


def has_typescript_parser(modules):
    from quality_metrics.executable_code import JS_TS_SYNTAX_PROBE

    if not (modules / "typescript").is_dir():
        return False
    with tempfile.TemporaryDirectory() as folder:
        sample = Path(folder) / "probe.ts"
        sample.write_text("interface Probe {}")
        command = ["node", "-e", JS_TS_SYNTAX_PROBE, "--", modules.parent / "package.json", sample]
        result = subprocess.run(command, capture_output=True, text=True)
        return result.returncode == 0 and result.stdout.strip() == '[{"kind":"InterfaceDeclaration"}]'


def metrics_failures(tools):
    from quality_metrics.node_tools_install import LOCAL_NODE_MODULES, tool_paths

    modules = tool_paths.installed_path(LOCAL_NODE_MODULES)
    failures = []
    if not shutil.which("node"):
        failures.append("node")
    elif "typescript" in tools and not has_typescript_parser(modules):
        failures.append(f"TypeScript parser unavailable in {modules}")
    for name in sorted(tools - {"typescript"}):
        tool = modules / ".bin" / name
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
            if typescript.scan_typescript_comments(sample, CHECKOUT / "probe.ts") == [(0, len(sample))]:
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


@contextmanager
def package_lock(package):
    descriptor = os.open(package, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(f"Installation already in progress for {package}") from error
        yield
    finally:
        os.close(descriptor)


def install_private_tools(package):
    from quality_metrics.node_tools_install import tool_paths

    prefix, inputs = tool_paths.private_install(package)
    prefix.parent.mkdir(mode=0o700, exist_ok=True)
    tool_paths.require_private_directory(prefix.parent)
    prefix.mkdir(mode=0o700)
    tool_paths.require_private_directory(prefix)
    for name, contents in inputs.items():
        with (prefix / name).open("xb") as destination:
            destination.write(contents)
    subprocess.run([*INSTALL, str(prefix)], cwd=prefix, check=True)
    (prefix / ".ready").touch(exist_ok=False)


def check_package(package, *, probe, owner):
    failures = probe()
    if not failures:
        return []
    preserve = f"{package}: {', '.join(failures)}. Preserve existing installs and use a fresh private checkout."
    if not installation_allowed(package):
        return [preserve]
    if owner:
        with package_lock(package):
            require_owned_checkout(owner)
            if not installation_allowed(package):
                return [preserve]
            if not probe():
                return []
            install_private_tools(package)
            return [f"{package}: {failure}" for failure in probe()]
    if (CHECKOUT / ".git").is_file():
        return [preserve]
    command = [*INSTALL, str(package.relative_to(CHECKOUT))]
    return [f"{package}: {', '.join(failures)}", shlex.join(command)]


def rehearsal_helpers():
    tree = ast.parse((HARNESS / REHEARSAL_SUPPORT).read_text(), filename=REHEARSAL_SUPPORT)
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and getattr(statement.targets[0], "id", "") == "HELPERS":
            return ast.literal_eval(statement.value)
    raise ValueError(f"{REHEARSAL_SUPPORT} requires a HELPERS list")


def pytest_interpreter():
    launcher = shutil.which("pytest")
    if not launcher:
        raise ValueError("Fixture checks require pytest on PATH")
    runner = runpy.run_path(str(HARNESS / "run-tests.py"))
    return runner["guarded_pytest_entrypoint"](launcher)[:-1]


def config_failures(suite, *, setup):
    interpreter = pytest_interpreter()
    copy_config = """
import inspect, runpy, sys
from pathlib import Path
suite, setup = sys.argv[1:]
inspect.unwrap(runpy.run_path(suite)[setup])(Path.cwd())
"""
    with tempfile.TemporaryDirectory() as folder:
        command = [*interpreter, "-I", "-B", "-c", copy_config, HARNESS / suite, setup]
        result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        missing = [f"{suite} must copy {path}" for path in CONFIG_FILES if not (Path(folder) / path).is_file()]
        if result.returncode:
            return [*missing, f"{suite}: {result.stderr}"]
        if missing:
            return missing
        entrypoint = """
import runpy, sys
sys.path[:0] = ['lib', 'scripts']
runpy.run_path('conftest.py')
import machine.machine_capacity, git_ignored
"""
        return import_failures(suite, folder=folder, entrypoint=entrypoint, interpreter=interpreter)


def import_failures(suite, *, folder, entrypoint, interpreter):
    command = [*interpreter, "-I", "-B", "-c", entrypoint]
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    return [f"{suite}: {result.stderr}"] if result.returncode else []


def rehearsal_failures():
    files = rehearsal_helpers()
    if "lib/machine/headroom.py" not in files:
        return [f"{REHEARSAL} must copy lib/machine/headroom.py"]
    with tempfile.TemporaryDirectory() as folder:
        for path in set(files):
            source = HARNESS / path
            is_local_file = not Path(path).is_absolute() and source.resolve() == source and source.is_file()
            if not is_local_file:
                return [f"{REHEARSAL} requires a regular file within the harness at {path}"]
            destination = Path(folder) / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        entrypoint = "import runpy; runpy.run_path('skills/implement/scripts/schedule-ready-work.py')"
        return import_failures(REHEARSAL, folder=folder, entrypoint=entrypoint, interpreter=[sys.executable])


def check_fixtures(suites):
    failures = []
    for suite, setup in CONFIG_SUITES.items():
        if suite in suites:
            failures.extend(config_failures(suite, setup=setup))
    if REHEARSAL in suites or REHEARSAL_SUPPORT in suites:
        failures.extend(rehearsal_failures())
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
        tools = {name for suite in suites for name in METRICS_SUITES.get(suite, ())}
        if tools:
            failures.extend(check_package(METRICS, probe=lambda: metrics_failures(tools), owner=args.prepare_owned))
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
