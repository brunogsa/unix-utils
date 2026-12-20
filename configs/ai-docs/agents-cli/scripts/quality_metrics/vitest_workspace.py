import json
import os
import tempfile
from pathlib import Path

from quality_metrics.sourcing import ROOT_WORKSPACE, declares_jest_config
from quality_metrics.tools import ToolError, run_command

# Vitest reads a vitest.config.* file before a vite.config.*
# one, in any of these extensions (https://vitest.dev/config/).
VITE_CONFIG_EXTENSIONS = ("ts", "mts", "cts", "js", "mjs", "cjs")
VITEST_CONFIG_NAMES = tuple(f"vitest.config.{extension}" for extension in VITE_CONFIG_EXTENSIONS)
VITE_CONFIG_NAMES = tuple(f"vite.config.{extension}" for extension in VITE_CONFIG_EXTENSIONS)

PACKAGE_DEPENDENCY_KEYS = ("dependencies", "devDependencies")
REPO_VITEST = Path("node_modules") / ".bin" / "vitest"


def _package_dependencies(directory):
    try:
        package = json.loads((directory / "package.json").read_text())
    except (OSError, ValueError):
        return set()
    if not isinstance(package, dict):
        return set()
    listed = [package.get(key) for key in PACKAGE_DEPENDENCY_KEYS]
    return {name for dependencies in listed if isinstance(dependencies, dict) for name in dependencies}


def _declares_vitest(directory):
    has_vitest_config = any((directory / name).is_file() for name in VITEST_CONFIG_NAMES)
    return has_vitest_config or "vitest" in _package_dependencies(directory)


def is_vitest_workspace(directory):
    """Whether the workspace runs its tests with vitest: it
    declares vitest and neither a jest config nor a jest
    dependency."""
    declares_jest = declares_jest_config(directory) or "jest" in _package_dependencies(directory)
    return _declares_vitest(directory) and not declares_jest


def runner_workspace_of(repo, changed_path):
    """The repo-relative directory the file's test runner must
    run from: its nearest ancestor below the root declaring
    jest or vitest, else the root."""
    for ancestor in Path(changed_path).parents:
        if ancestor == Path(ROOT_WORKSPACE):
            break
        directory = Path(repo) / ancestor
        if declares_jest_config(directory) or _declares_vitest(directory):
            return str(ancestor)
    return ROOT_WORKSPACE


def vite_config_file(directory):
    """The config file the workspace's vitest reads, a
    vitest.config.* before a vite.config.*; None when it holds
    neither."""
    names = (*VITEST_CONFIG_NAMES, *VITE_CONFIG_NAMES)
    return next((name for name in names if (directory / name).is_file()), None)


def vitest_related_specs(sources, *, repo, cwd, env, timeout):
    """The specs the repo's vitest relates to `sources`, read
    from the JSON report `--outputFile` writes.

    Vitest 5 no longer prints the JSON report to stdout
    (https://vitest.dev/guide/migration). Without
    `--passWithNoTests`, a source no spec reaches exits 1
    (https://vitest.dev/guide/cli).
    """
    real_sources = [os.path.realpath(source) for source in sources]
    with tempfile.TemporaryDirectory() as report_dir:
        report_path = Path(report_dir) / "related-specs.json"
        command = [
            str(Path(repo) / REPO_VITEST), "related", "--run", "--passWithNoTests", "--reporter=json",
            f"--outputFile={report_path}", *real_sources,
        ]
        listing = run_command(command, cwd=cwd, env=env, timeout=timeout)
        if listing.returncode != 0:
            output = (listing.stderr or listing.stdout).strip()
            raise ToolError(f"vitest related exited {listing.returncode} for {real_sources}: {output}")
        if not report_path.is_file():
            raise ToolError(f"vitest related wrote no JSON report to --outputFile for {real_sources}")
        return _spec_names_in_vitest_report(report_path.read_text(), real_sources)


def _spec_names_in_vitest_report(report_text, sources):
    try:
        return [str(result["name"]) for result in json.loads(report_text)["testResults"]]
    except (ValueError, KeyError, TypeError) as error:
        raise ToolError(f"vitest related wrote an unreadable JSON report for {sources}: {error!r}") from error
