#!/usr/bin/env python3
import argparse
import os
import re
import subprocess
import sys
from functools import partial
from pathlib import Path

from quality_metrics.jest_specs import is_test_file
from quality_metrics.related_e2e_specs import e2e_specs_importing, is_integration_or_e2e_spec
from quality_metrics.sourcing import _spec_scope, declared_ignore_patterns, jest_env, related_specs
from quality_metrics.tools import ToolError
from quality_metrics.touched import GitError, repo_root, touched_files_between


def _arguments(arguments):
    parser = argparse.ArgumentParser(description="List repo-relative affected Jest tests from a checked-out PR SHA.")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--workspace", type=Path, required=True, help="repo-relative workspace; use '.' for the root")
    parser.add_argument("--kind", choices=("unit", "integration"), default="unit")
    parser.add_argument("--jest-arg", action="append", default=[], help="repeat as --jest-arg=FLAG for discovery")
    options = parser.parse_args(arguments)
    if not all(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) for sha in (options.base, options.head)):
        parser.error("--base and --head must be full SHAs")
    if options.workspace.is_absolute() or ".." in options.workspace.parts:
        parser.error("--workspace must be repo-relative")
    return options


def _select_tests(repo, workspace, options):
    changed_paths = touched_files_between(options.base, options.head)
    if options.kind == "integration":
        candidates = [*(repo / path for path in changed_paths), *e2e_specs_importing(repo, workspace, changed_paths)]
    else:
        list_related = partial(related_specs, flags=options.jest_arg, cwd=workspace,
                               env=jest_env(repo, workspace), timeout=60)
        candidates = _spec_scope(repo, workspace, changed_paths, list_related, declared_ignore_patterns(workspace))
    return sorted({
        relative for path in candidates or ()
        if (relative := _eligible_test(repo, workspace, path, options.kind)) is not None
    })


def _eligible_test(repo, workspace, candidate, kind):
    file = Path(candidate).resolve()
    if not file.is_relative_to(workspace) or not file.is_file() or not is_test_file(file):
        return None
    relative = file.relative_to(repo)
    if is_integration_or_e2e_spec(relative) != (kind == "integration"):
        return None
    if "\n" in str(relative) or "\r" in str(relative):
        return None
    return relative.as_posix()


def main(arguments):
    options = _arguments(arguments)
    try:
        repo = options.repo.resolve()
        os.chdir(repo)
        workspace = (repo / options.workspace).resolve()
        if repo_root() != repo or not workspace.is_relative_to(repo) or not workspace.is_dir():
            raise ToolError("expected a repository root and an existing workspace within it")
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        if head != options.head:
            raise ToolError(f"workspace HEAD {head} must match the reviewed SHA {options.head}")
        for path in _select_tests(repo, workspace, options):
            print(path)
    except (GitError, OSError, subprocess.SubprocessError, ToolError) as error:
        print(f"select-pr-jest-tests: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
