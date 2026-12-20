"""Blackbox CLI tests for get-excluded-specs-for-range.py.

Fixtures: each test builds a throwaway git repo under tmp_path
that mirrors the shape of the incident this finder exists for -
a nested `core/tsconfig.json` mapping `@orders/*` to
`src/modules/orders/*`, a changed `create-x/index.ts` use case,
and an integration spec that builds it through the alias.
Nothing reads or writes the live repo.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).resolve().parent.parent / "get-excluded-specs-for-range.py"

CHANGED_USE_CASE = "core/src/modules/orders/create-x/index.ts"

UNCHANGED_USE_CASE = "core/src/modules/orders/cancel-y/index.ts"

GIT_IDENTITY_ENV = {
    "GIT_AUTHOR_NAME": "Fixture Author",
    "GIT_AUTHOR_EMAIL": "fixture@example.com",
    "GIT_COMMITTER_NAME": "Fixture Author",
    "GIT_COMMITTER_EMAIL": "fixture@example.com",
}


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "maintenance.auto=false", *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_IDENTITY_ENV},
    )


def _write(repo, relative_path, content):
    path = repo / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _run(repo, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=repo,
    )


def _run_in_process(repo, *args):
    return run_python_cli(SCRIPT, *args, cwd=repo)


def _init_incident_shaped_repo(repo):
    """Commit the baseline the range will diff against: the
    tsconfig with its alias, two use cases, and no specs yet."""
    _git(repo, "init", "-q", "--template=")
    _write(
        repo,
        "core/tsconfig.json",
        json.dumps(
            {
                "extends": "../tsconfig.json",
                "compilerOptions": {
                    "baseUrl": "./",
                    "paths": {"@orders/*": ["src/modules/orders/*"]},
                },
            }
        ),
    )
    _write(repo, CHANGED_USE_CASE, "export class CreateX {}\n")
    _write(repo, UNCHANGED_USE_CASE, "export class CancelY {}\n")


def _commit_all(repo, message):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def _change_use_case(repo, relative_path):
    _write(repo, relative_path, "export class Changed { constructor(dep: unknown) {} }\n")
    _git(repo, "commit", "-qam", "change a use case")


class TestFinderListsSpecsReferencingAChangedFile:
    def test_should_list_an_integration_spec_that_imports_the_changed_use_case_through_a_tsconfig_alias(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        spec = "core/test/modules/orders/consumers/x.consumer.integration.spec.ts"
        _write(tmp_path, spec, "import { CreateX } from '@orders/create-x';\n")
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [spec]

    def test_should_list_an_alias_importing_spec_when_the_tsconfig_carries_comments_and_trailing_commas(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        _write(
            tmp_path,
            "core/tsconfig.json",
            '{\n'
            '  // module aliases shared by src and test\n'
            '  "compilerOptions": {\n'
            '    "baseUrl": "./",\n'
            '    /* one alias per module */\n'
            '    "paths": { "@orders/*": ["src/modules/orders/*"], },\n'
            '  },\n'
            '}\n',
        )
        spec = "core/test/modules/orders/consumers/x.consumer.integration.spec.ts"
        _write(tmp_path, spec, "import { CreateX } from '@orders/create-x';\n")
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [spec]

    def test_should_list_an_e2e_spec_that_imports_the_changed_use_case_by_relative_path(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        spec = "core/src/modules/orders/create-x/create-x.e2e.spec.ts"
        _write(tmp_path, spec, "import { CreateX } from './index';\n")
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [spec]


ORDERS_DIR = "core/src/modules/orders"

SPEC_AT_CHAIN_HEAD = "core/test/modules/orders/chain.consumer.integration.spec.ts"


def _write_import_chain(repo, module_count):
    """Write spec -> chain/m1 -> ... -> chain/m<module_count>
    -> create-x (the changed use case), so the spec reaches it
    in module_count + 1 hops."""
    _write(repo, SPEC_AT_CHAIN_HEAD, "import { M } from '../../../src/modules/orders/chain/m1';\n")
    for index in range(1, module_count + 1):
        is_last = index == module_count
        target = "../create-x" if is_last else f"./m{index + 1}"
        _write(repo, f"{ORDERS_DIR}/chain/m{index}.ts", f"import {{ X }} from '{target}';\nexport const M = X;\n")


class TestFinderListsSpecsReachingAChangedFileThroughImportChains:
    def test_should_list_a_spec_that_reaches_the_changed_provider_through_one_module(self, tmp_path):
        _init_incident_shaped_repo(tmp_path)
        _write_import_chain(tmp_path, 1)
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [SPEC_AT_CHAIN_HEAD]

    def test_should_list_a_spec_that_reaches_the_changed_file_in_exactly_three_hops(self, tmp_path):
        _init_incident_shaped_repo(tmp_path)
        _write_import_chain(tmp_path, 2)
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [SPEC_AT_CHAIN_HEAD]

    def test_should_not_list_a_spec_that_reaches_the_changed_file_only_in_four_hops(self, tmp_path):
        _init_incident_shaped_repo(tmp_path)
        _write_import_chain(tmp_path, 3)
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == []

    def test_should_finish_and_still_list_the_spec_when_modules_on_the_path_import_each_other_in_a_cycle(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        _write(tmp_path, SPEC_AT_CHAIN_HEAD, "import { A } from '../../../src/modules/orders/cycle/a';\n")
        _write(tmp_path, f"{ORDERS_DIR}/cycle/a.ts", "import { B } from './b';\nexport const A = B;\n")
        _write(
            tmp_path,
            f"{ORDERS_DIR}/cycle/b.ts",
            "import { A } from './a';\nimport { X } from '../create-x';\nexport const B = A + X;\n",
        )
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == [SPEC_AT_CHAIN_HEAD]

    def test_should_finish_and_list_nothing_when_an_import_cycle_never_reaches_the_changed_file(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        _write(tmp_path, SPEC_AT_CHAIN_HEAD, "import { A } from '../../../src/modules/orders/cycle/a';\n")
        _write(tmp_path, f"{ORDERS_DIR}/cycle/a.ts", "import { B } from './b';\nexport const A = B;\n")
        _write(tmp_path, f"{ORDERS_DIR}/cycle/b.ts", "import { A } from './a';\nexport const B = A;\n")
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == []


class TestFinderListsNothingUnrelated:
    def test_should_print_nothing_when_no_integration_spec_references_a_changed_file(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        _write(
            tmp_path,
            "core/test/modules/orders/consumers/y.consumer.integration.spec.ts",
            "import { CancelY } from '@orders/cancel-y';\n",
        )
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout == ""

    def test_should_never_list_an_ordinary_unit_spec_even_when_it_imports_the_changed_use_case(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        _write(
            tmp_path,
            "core/test/modules/orders/create-x/index.spec.ts",
            "import { CreateX } from '@orders/create-x';\n",
        )
        _commit_all(tmp_path, "baseline")
        _change_use_case(tmp_path, CHANGED_USE_CASE)

        result = _run_in_process(tmp_path, "HEAD~1..HEAD")

        assert result.returncode == 0, result.stderr
        assert result.stdout == ""


class TestFinderFailureScenarios:
    def test_should_exit_non_zero_naming_the_range_when_git_cannot_resolve_it(
        self, tmp_path
    ):
        _init_incident_shaped_repo(tmp_path)
        _commit_all(tmp_path, "baseline")

        result = _run(tmp_path, "no-such-ref..HEAD")

        assert result.returncode != 0
        assert result.stdout == ""
        assert "no-such-ref..HEAD" in result.stderr
