"""The repo jest in a monorepo: each changed file is measured by
the jest config of its own workspace, and a nested git worktree
inside the repo never runs.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    CART_LCOV,
    SCRIPTS_DIR,
    coverage_records_of,
    coverage_run_for,
    generous_policy,
    git,
    head_of,
    install_global_collector,
    install_stub_tool,
    make_repo,
    path_without_tool,
)

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics.sourcing import run_repo_jest
from quality_metrics.touched import Target

# The root file is only a base: the workspace config extends it
# and adds the alias its sources import through.
ROOT_BASE_CONFIG = json.dumps({"testRegex": ".*\\.test\\.js$", "coverageThreshold": {}}) + "\n"
WORKSPACE_CONFIG = (
    "const baseConfig = require('../jest.config.json');\n"
    "module.exports = {\n"
    "  ...baseConfig,\n"
    "  moduleNameMapper: { '^@shop/(.*)$': '<rootDir>/src/$1' },\n"
    "};\n"
)
MONOREPO_FILES = {
    "jest.config.json": ROOT_BASE_CONFIG,
    "pkg/jest.config.js": WORKSPACE_CONFIG,
    "pkg/src/cart.js": "module.exports = { total: () => 1 };\n",
    "pkg/test/cart.test.js": "const { total } = require('@shop/cart');\n",
}

# Loads the config jest would read - the --config one, else the
# run directory's own - and resolves the aliased import only
# when that config maps it, as ts-jest does.
#
# Without the alias the suite fails to load, in jest's words.
JEST_ALIAS_STUB = """#!/bin/bash
echo "$PWD" >> "$RUN_LOG"
config=""
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
  esac
  if [ "$previous" = "--config" ]; then config="$argument"; fi
  previous="$argument"
done
if [ -z "$config" ]; then
  for name in jest.config.js jest.config.json; do
    if [ -f "$PWD/$name" ]; then config="$PWD/$name"; break; fi
  done
fi
if ! node -e 'process.exit(require(process.argv[1]).moduleNameMapper ? 0 : 1)' "$config"; then
  echo "FAIL test/cart.test.js" >&2
  echo "    TS2307: Cannot find module '@shop/cart' or its corresponding type declarations." >&2
  echo "Test Suites: 1 failed, 1 total" >&2
  exit 1
fi
cp "$LCOV_FIXTURE" "$report_dir/lcov.info"
"""


def install_jest_resolving_aliases(tmp_path, monkeypatch):
    lcov_fixture = tmp_path / "cart.lcov"
    lcov_fixture.write_text(CART_LCOV)
    monkeypatch.setenv("LCOV_FIXTURE", str(lcov_fixture))
    run_log = tmp_path / "runs.log"
    monkeypatch.setenv("RUN_LOG", str(run_log))
    install_stub_tool(tmp_path, monkeypatch, "jest", JEST_ALIAS_STUB)
    return run_log


def workspace_cart(repo):
    return Target(repo / "pkg/src/cart.js", "js", None, repo_path="pkg/src/cart.js")


class TestWorkspaceConfig:
    def test_should_measure_a_changed_workspace_file_with_its_workspace_jest_config_run_from_the_workspace(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, MONOREPO_FILES)
        run_log = install_jest_resolving_aliases(tmp_path, monkeypatch)
        coverage_run = coverage_run_for(repo, tmp_path, changed_files={"pkg/src/cart.js": "js"})

        records = coverage_records_of(tmp_path, workspace_cart(repo), coverage_run)

        assert [record["value"] for record in records] == [92]
        assert coverage_run.sources[0]["source"] == {"kind": "repo", "tool": "jest"}
        assert run_log.read_text().splitlines() == [str(repo / "pkg")]

    def test_should_measure_a_changed_workspace_file_with_the_workspace_config_the_base_ref_committed(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, MONOREPO_FILES)
        base = head_of(repo)
        install_jest_resolving_aliases(tmp_path, monkeypatch)
        coverage_run = coverage_run_for(
            repo, tmp_path, base_ref=base, changed_files={"pkg/src/cart.js": "js"}
        )

        records = coverage_records_of(tmp_path, workspace_cart(repo), coverage_run)

        assert [record["value"] for record in records] == [92]
        assert sorted(path.name for path in (repo / "pkg").iterdir()) == ["jest.config.js", "src", "test"]


# A monorepo whose `serverless` workspace has its own jest
# config beside the `lib` workspace's.
TWO_WORKSPACE_FILES = {
    "jest.config.json": ROOT_BASE_CONFIG,
    "lib/jest.config.js": WORKSPACE_CONFIG,
    "lib/src/pricing.js": "module.exports = { price: () => 1 };\n",
    "serverless/jest.config.js": WORKSPACE_CONFIG,
    "serverless/src/handler.js": "module.exports = { handle: () => 1 };\n",
    "serverless/test/handler.test.js": "require('../src/handler');\n",
}

# Answers --showConfig and lists the workspace's spec, then
# fails the coverage run on an assertion, in jest's words.
JEST_FAILED_ASSERTION_STUB = """#!/bin/bash
if [[ " $* " == *" --showConfig "* ]]; then
  printf '{"configs":[{"testPathIgnorePatterns":["/node_modules/"]}],"globalConfig":{}}\\n'
  exit 0
fi
if [[ " $* " == *" --listTests "* ]]; then
  echo "$PWD/test/handler.test.js"
  exit 0
fi
echo "FAIL test/handler.test.js" >&2
echo "  ● handler › publishes the order to SQS" >&2
echo "" >&2
echo "    expect(received).toBe(expected) // Object.is equality" >&2
echo "Tests:       1 failed, 4 passed, 5 total" >&2
exit 1
"""


class TestRedBuildWorkspace:
    def test_should_name_the_workspace_whose_tests_failed_in_the_coverage_source(self, tmp_path, monkeypatch):
        repo = make_repo(tmp_path, TWO_WORKSPACE_FILES)
        install_stub_tool(tmp_path, monkeypatch, "jest", JEST_FAILED_ASSERTION_STUB)
        coverage_run = coverage_run_for(
            repo, tmp_path, policy=generous_policy(), changed_files={"serverless/src/handler.js": "js"}
        )
        target = Target(repo / "serverless/src/handler.js", "js", None, repo_path="serverless/src/handler.js")

        coverage_records_of(tmp_path, target, coverage_run)

        (source,) = coverage_run.sources
        assert (source["exit_class"], source.get("workspace")) == ("failed_tests", "serverless")


# Answers --showConfig with the repo config's own ignore list;
# otherwise lists the specs it would run. A CLI
# --testPathIgnorePatterns replaces the config's list, as jest's
# does (jestjs.io/docs/cli#--testpathignorepatternsregexarray).
JEST_SPEC_LISTING_STUB = """#!/bin/bash
config_patterns=("/node_modules/" "/fixtures/")
if [[ " $* " == *" --showConfig "* ]]; then
  printf '{"configs":[{"testPathIgnorePatterns":["/node_modules/","/fixtures/"]}],"globalConfig":{}}\\n'
  exit 0
fi
cli_patterns=()
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
    --testPathIgnorePatterns=*) cli_patterns+=("${argument#--testPathIgnorePatterns=}");;
  esac
done
if [ ${#cli_patterns[@]} -gt 0 ]; then patterns=("${cli_patterns[@]}"); else patterns=("${config_patterns[@]}"); fi
: > "$SPECS_LOG"
while IFS= read -r spec; do
  ignored=no
  for pattern in "${patterns[@]}"; do
    if [[ "$spec" =~ $pattern ]]; then ignored=yes; fi
  done
  if [ "$ignored" = no ]; then echo "$spec" >> "$SPECS_LOG"; fi
done < <(find "$PWD" -name '*.test.js')
: > "$report_dir/lcov.info"
"""


class TestNestedWorktree:
    def test_should_never_run_the_specs_of_a_git_worktree_nested_inside_the_repo_while_keeping_the_configs_own_ignores(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": "module.exports = { testPathIgnorePatterns: ['/node_modules/', '/fixtures/'] };\n",
            "src/cart.js": "module.exports = 1;\n",
            "src/cart.test.js": "require('./cart');\n",
            "fixtures/legacy.test.js": "require('../src/cart');\n",
        })
        git(repo, "worktree", "add", "--quiet", "-b", "nested", ".claude/worktrees/x")
        specs_log = tmp_path / "specs.log"
        monkeypatch.setenv("SPECS_LOG", str(specs_log))
        install_stub_tool(tmp_path, monkeypatch, "jest", JEST_SPEC_LISTING_STUB)
        coverage_run = coverage_run_for(repo, tmp_path, changed_files={"src/cart.js": "js"})

        coverage_records_of(
            tmp_path, Target(repo / "src/cart.js", "js", None, repo_path="src/cart.js"), coverage_run
        )

        assert specs_log.read_text().splitlines() == [str(repo / "src/cart.test.js")]

    def test_should_measure_a_workspace_file_with_the_jest_installed_only_at_the_repo_root_when_a_worktree_is_nested_in_the_workspace(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, MONOREPO_FILES)
        git(repo, "worktree", "add", "--quiet", "-b", "nested", "pkg/wt")
        install_jest_resolving_aliases(tmp_path, monkeypatch)
        move_stub_jest_to_repo_root_node_modules(tmp_path, repo, monkeypatch)
        install_global_collector(monkeypatch, [], {})
        coverage_run = coverage_run_for(repo, tmp_path, changed_files={"pkg/src/cart.js": "js"})

        records = coverage_records_of(tmp_path, workspace_cart(repo), coverage_run)

        assert coverage_run.sources[0]["source"] == {"kind": "repo", "tool": "jest"}
        assert [record["value"] for record in records] == [92]

    def test_should_leave_the_files_of_a_git_worktree_nested_inside_the_repo_out_of_the_coverage(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": "module.exports = {};\n",
            "src/cart.js": "module.exports = 1;\n",
        })
        git(repo, "worktree", "add", "--quiet", "-b", "nested", ".claude/worktrees/x")
        lcov_fixture = tmp_path / "with-worktree.lcov"
        lcov_fixture.write_text(CART_LCOV + CART_LCOV.replace("SF:src/", "SF:.claude/worktrees/x/src/"))
        monkeypatch.setenv("LCOV_FIXTURE", str(lcov_fixture))
        monkeypatch.setenv("RUN_LOG", str(tmp_path / "runs.log"))
        install_stub_tool(tmp_path, monkeypatch, "jest", JEST_LCOV_COPY_STUB)

        run = run_repo_jest(repo, changed_paths=["src/cart.js"])

        assert sorted(run["hits_by_file"]) == ["src/cart.js"]


# Copies the lcov fixture where it is told to, and answers
# --showConfig with no readable config, so the default ignore
# list applies. Logs its arguments one per line when ARGS_LOG
# names a file, and its TZ and NODE_OPTIONS when ENV_LOG does.
JEST_LCOV_COPY_STUB = """#!/bin/bash
if [ -n "$ARGS_LOG" ]; then printf '%s\\n' "$@" > "$ARGS_LOG"; fi
if [ -n "$ENV_LOG" ]; then echo "TZ=${TZ-unset} NODE_OPTIONS=${NODE_OPTIONS-unset}" > "$ENV_LOG"; fi
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
  esac
done
if [ -n "$report_dir" ]; then cp "$LCOV_FIXTURE" "$report_dir/lcov.info"; fi
"""


def move_stub_jest_to_repo_root_node_modules(tmp_path, repo, monkeypatch):
    """jest hoisted to the repo root's node_modules, as yarn
    workspaces install it, and nowhere on PATH."""
    local_bin = repo / "node_modules" / ".bin"
    local_bin.mkdir(parents=True)
    for name in ("jest", "jest.fixture"):
        (tmp_path / "bin" / name).rename(local_bin / name)
    monkeypatch.setenv("PATH", path_without_tool("jest"))


SCOPED_WORKSPACE_FILES = {
    "pkg/jest.config.js": "module.exports = {};\n",
    "pkg/src/cart.js": "module.exports = { total: () => 1 };\n",
    "pkg/src/shipping.js": "module.exports = { fee: () => 5 };\n",
    "pkg/test/cart.test.js": "require('../src/cart');\n",
    "pkg/test/shipping.test.js": "require('../src/shipping');\n",
}
SCOPED_CHANGED_PATHS = ["pkg/src/cart.js", "pkg/test/cart.test.js"]


def jest_arguments_for_scoped_run(tmp_path, monkeypatch, extra_files):
    """The repo, and the arguments jest got when the cart and
    its spec changed in a workspace that also holds an
    unchanged shipping spec."""
    repo = make_repo(tmp_path, {**SCOPED_WORKSPACE_FILES, **extra_files})
    lcov_fixture = tmp_path / "cart.lcov"
    lcov_fixture.write_text(CART_LCOV)
    monkeypatch.setenv("LCOV_FIXTURE", str(lcov_fixture))
    args_log = tmp_path / "args.log"
    monkeypatch.setenv("ARGS_LOG", str(args_log))
    install_stub_tool(tmp_path, monkeypatch, "jest", JEST_LCOV_COPY_STUB)
    run_repo_jest(repo, changed_paths=SCOPED_CHANGED_PATHS)
    return repo, args_log.read_text().splitlines()


class TestChangedFileScope:
    def test_should_run_only_the_changed_files_of_the_workspace_so_an_unchanged_spec_never_runs(
        self, tmp_path, monkeypatch
    ):
        repo, arguments = jest_arguments_for_scoped_run(tmp_path, monkeypatch, {})

        assert "--runTestsByPath" in arguments
        scope_start = arguments.index("--runTestsByPath") + 1
        assert arguments[scope_start:scope_start + 2] == [str(repo / path) for path in SCOPED_CHANGED_PATHS]
        assert str(repo / "pkg/test/shipping.test.js") not in arguments

    def test_should_cap_the_jest_workers_at_the_count_the_workspace_test_script_declares(
        self, tmp_path, monkeypatch
    ):
        test_script = "TZ=UTC jest --testPathIgnorePatterns='.*\\.e2e\\.' --maxWorkers=3"
        package_json = json.dumps({"scripts": {"test": test_script}}) + "\n"

        _, arguments = jest_arguments_for_scoped_run(tmp_path, monkeypatch, {"pkg/package.json": package_json})

        assert "--maxWorkers=3" in arguments

    def test_should_cap_the_jest_workers_at_two_when_the_workspace_test_script_declares_no_cap(
        self, tmp_path, monkeypatch
    ):
        package_json = json.dumps({"scripts": {"test": "jest"}}) + "\n"

        _, arguments = jest_arguments_for_scoped_run(tmp_path, monkeypatch, {"pkg/package.json": package_json})

        assert "--maxWorkers=2" in arguments


def jest_env_for_test_script(tmp_path, monkeypatch, test_script):
    """The TZ and NODE_OPTIONS jest saw, from a caller that sets
    neither, when the workspace test script is `test_script`."""
    monkeypatch.delenv("TZ", raising=False)
    monkeypatch.delenv("NODE_OPTIONS", raising=False)
    env_log = tmp_path / "env.log"
    monkeypatch.setenv("ENV_LOG", str(env_log))
    package_json = json.dumps({"scripts": {"test": test_script}}) + "\n"
    jest_arguments_for_scoped_run(tmp_path, monkeypatch, {"pkg/package.json": package_json})
    return env_log.read_text().strip()


class TestTestScriptEnvironment:
    def test_should_run_jest_with_the_variables_the_workspace_test_script_assigns_before_jest(
        self, tmp_path, monkeypatch
    ):
        test_script = "TZ=UTC NODE_OPTIONS='--experimental-vm-modules' jest --maxWorkers=2"

        env = jest_env_for_test_script(tmp_path, monkeypatch, test_script)

        assert env == "TZ=UTC NODE_OPTIONS=--experimental-vm-modules"

    def test_should_take_no_variable_from_a_test_script_that_runs_another_command_before_the_assignments(
        self, tmp_path, monkeypatch
    ):
        env = jest_env_for_test_script(tmp_path, monkeypatch, "yarn db:migrate && TZ=UTC jest")

        assert env == "TZ=unset NODE_OPTIONS=unset"
