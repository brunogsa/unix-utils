import json
import os
import sys
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import install_stub_tool
from quality_metrics_crap_coverage_support import (
    SOURCE_FILE,
    FixedCoverageRun,
    ToolError,
    collection,
    crap,
    crap_coverage,
    function_measure,
    lcov_report,
    load_declaration,
    python_target,
)
from quality_metrics.coverage_result import read_produced_lcov, report_start_ns
from quality_metrics.javascript_coverage import find_node_test_files
from quality_metrics.sourcing import run_repo_jest

pytest_plugins = ["checkout_roots"]


class TestDeferredCoverage:
    def test_should_score_crap_and_coverage_as_pessimistic_when_the_coverage_tool_was_deferred(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(
            crap_coverage, "touched_functions",
            lambda target: [function_measure("split_payment", 1, 20, 8)],
        )

        records = crap_coverage.measure(
            python_target({1, 2, 3}, repo_path=SOURCE_FILE), ["crap", "coverage"],
            declaration=load_declaration(tmp_path),
            coverage_run=FixedCoverageRun(collection.DEFERRED_COVERAGE, tmp_path),
        )

        assert [(record["metric"], record["value"], record["pessimistic"]) for record in records] == [
            ("crap", crap.DEFERRED_CRAP_SCORE, True),
            ("coverage", 0, True),
        ]


class TestGoModulePathLcovNames:
    @pytest.mark.parametrize(
        "go_mod, source_name, expected",
        [
            pytest.param(
                "module example.com/foo\n\ngo 1.22\n",
                "example.com/foo/pkg/a.go",
                "pkg/a.go",
                id="under the module path",
            ),
            pytest.param(
                "module example.com/foo\n",
                "example.com/other/pkg/a.go",
                "example.com/other/pkg/a.go",
                id="outside the module path",
            ),
            pytest.param(
                None, "example.com/foo/pkg/a.go", "example.com/foo/pkg/a.go",
                id="no go.mod",
            ),
        ],
    )
    def test_should_strip_the_go_module_path_from_an_lcov_name_only_when_go_mod_declares_it(
        self, tmp_path, go_mod, source_name, expected
    ):
        if go_mod is not None:
            (tmp_path / "go.mod").write_text(go_mod)
        lcov_file = tmp_path / "report.lcov"
        started_ns = report_start_ns(lcov_file)
        lcov_file.write_text(lcov_report(source_name, {1: 1, 2: 0}))

        result = read_produced_lcov(lcov_file=lcov_file, repo_dir=tmp_path, started_ns=started_ns)

        assert result.hits_by_file == {expected: {1: 1, 2: 0}}


class TestLcovPathForms:
    def test_should_match_an_lcov_sf_path_written_absolute_to_its_repo_relative_changed_file(
        self, tmp_path
    ):
        # c8 writes absolute SF paths; git names the
        # changed file repo-relative.
        absolute_source = tmp_path / SOURCE_FILE
        lcov_file = tmp_path / "report.lcov"
        started_ns = report_start_ns(lcov_file)
        lcov_file.write_text(
            lcov_report(absolute_source, {1: 1, 2: 1, 3: 0, 4: 1})
        )
        result = read_produced_lcov(lcov_file=lcov_file, repo_dir=tmp_path, started_ns=started_ns)

        records = crap_coverage.measure(
            python_target({1, 2, 3, 4}, repo_path=SOURCE_FILE), ["coverage"],
            declaration=load_declaration(tmp_path),
            coverage_run=FixedCoverageRun(result, tmp_path),
        )

        (coverage_record,) = records
        assert coverage_record["value"] == 75

    @pytest.mark.parametrize("typed_form", ["dot_slash", "absolute"])
    def test_should_read_the_real_coverage_of_a_tested_file_passed_to_files_as_dot_slash_or_absolute(
        self, tmp_path, typed_form
    ):
        typed_path = (
            f"./{SOURCE_FILE}" if typed_form == "dot_slash"
            else str(tmp_path / SOURCE_FILE)
        )
        result = collection.CoverageResult(
            {SOURCE_FILE: {1: 1, 2: 1, 3: 0, 4: 1}}, has_failed_tests=False
        )

        records = crap_coverage.measure(
            python_target({1, 2, 3, 4}, repo_path=typed_path), ["coverage"],
            declaration=load_declaration(tmp_path),
            coverage_run=FixedCoverageRun(result, tmp_path),
        )

        (coverage_record,) = records
        assert coverage_record["value"] == 75


class TestDeclaredNpmTest:
    def test_should_fail_as_not_measured_naming_package_json_when_it_is_not_valid_json(
        self, tmp_path
    ):
        (tmp_path / "package.json").write_text("{ not json")

        with pytest.raises(ToolError, match="package.json"):
            collection.declares_npm_test(tmp_path)

    def test_should_treat_a_null_scripts_entry_as_declaring_no_test_script(
        self, tmp_path
    ):
        (tmp_path / "package.json").write_text('{"scripts": null}')

        assert collection.declares_npm_test(tmp_path) is False

    def test_should_declare_no_test_when_the_repo_has_no_package_json(
        self, tmp_path
    ):
        assert collection.declares_npm_test(tmp_path) is False

    def test_should_declare_no_test_when_the_test_script_is_the_npm_init_stub(
        self, tmp_path
    ):
        stub_script = 'echo "Error: no test specified" && exit 1'
        (tmp_path / "package.json").write_text(
            json.dumps({"scripts": {"test": stub_script}})
        )

        assert collection.declares_npm_test(tmp_path) is False


def put_fake_tools_on_path(tmp_path, monkeypatch, tool_bodies):
    """Put POSIX sh stand-ins for external tools first on
    PATH."""
    for name, body in tool_bodies.items():
        install_stub_tool(tmp_path, monkeypatch, name, f"#!/bin/sh\n{body}\n")


def write_lcov_shell(hits_by_line):
    """Shell lines that write an lcov report into the
    directory named by the `--reports-dir=` argument."""
    report = lcov_report(SOURCE_FILE, hits_by_line)
    return (
        'for arg in "$@"; do\n'
        '  case "$arg" in --reports-dir=*) reports_dir="${arg#--reports-dir=}";; esac\n'
        "done\n"
        'mkdir -p "$reports_dir"\n'
        f"cat > \"$reports_dir/lcov.info\" <<'LCOV'\n{report}\nLCOV"
    )


def make_javascript_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "package.json").write_text(
        json.dumps({"scripts": {"test": "jest"}})
    )
    return repo


FILESYSTEM_TICK_NS = 1_750_000_000_000_000_000
WALL_CLOCK_NS = FILESYSTEM_TICK_NS + 513_827
CURRENT_REPORT_NS = FILESYSTEM_TICK_NS + 1_000_000_000
EXPECTED_HITS = {SOURCE_FILE: {1: 3, 2: 0}}


def simulate_report_clock(monkeypatch, reports_dir, report_ns):
    original_stat = Path.stat

    def filesystem_stat(path, *args, **kwargs):
        info = original_stat(path, *args, **kwargs)
        if path.parent != reports_dir:
            return info
        modified_ns = report_ns if path.name == "lcov.info" else FILESYSTEM_TICK_NS
        return os.stat_result(info, {"st_mtime": modified_ns / 1e9, "st_mtime_ns": modified_ns})

    monkeypatch.setattr(Path, "stat", filesystem_stat)
    monkeypatch.setattr(time, "time", lambda: WALL_CLOCK_NS / 1e9)
    monkeypatch.setattr(time, "time_ns", lambda: WALL_CLOCK_NS)


@pytest.fixture(
    params=[collection.collect_javascript, collection.collect_go, collection.collect_python],
    ids=["JavaScript", "Go", "Python"],
)
def collector(request):
    return request.param


def collect_report(tmp_path, monkeypatch, collector, *, report_ns, writer):
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir()
    simulate_report_clock(monkeypatch, reports_dir, report_ns)
    report = lcov_report(SOURCE_FILE, {1: 3, 2: 0})
    write_report = f"cat > \"$output\" <<'LCOV'\n{report}\nLCOV"
    produce = write_report if writer in ("producer", "producer through dangling link") else "exit 0"
    if writer == "producer through dangling link":
        (reports_dir / "lcov.info").symlink_to("current.lcov")
    seed = write_report if writer == "earlier step" else "exit 0"
    if collector == collection.collect_javascript and writer == "earlier step":
        (reports_dir / "lcov.info").write_text(report)
    combine = seed
    if writer == "empty combine":
        combine = f'{write_report}\necho "No data to combine"\nexit 1'
    put_fake_tools_on_path(tmp_path, monkeypatch, {
        "c8": 'output="${2#--reports-dir=}/lcov.info"\n' + produce,
        "go": (
            'profile="${3#-coverprofile=}"\necho "mode: set" > "$profile"\n'
            'output="${profile%/*}/lcov.info"\n' + seed
        ),
        "gcov2lcov": 'output="${2#-outfile=}"\n' + produce,
        "uv": (
            'case "$*" in\n'
            '  *" coverage combine") output="${COVERAGE_FILE%/*}/lcov.info"\n'
            f'{combine}\n;;\n'
            '  *" coverage lcov "*) for output in "$@"; do :; done\n'
            f'{produce}\n;;\n'
            'esac'
        ),
    })
    monkeypatch.setattr(tempfile, "TemporaryDirectory", lambda: nullcontext(str(reports_dir)))
    return collector(make_javascript_repo(tmp_path))


class TestReportFreshness:
    def test_counts_hits_from_a_newly_created_report_in_the_same_filesystem_tick(
        self, tmp_path, monkeypatch, collector
    ):
        try:
            result = collect_report(tmp_path, monkeypatch, collector, report_ns=FILESYSTEM_TICK_NS, writer="producer")
        except collection.NoFreshCoverageError as error:
            result = error

        assert result == collection.CoverageResult(EXPECTED_HITS, has_failed_tests=False)

    def test_rejects_a_current_report_already_present_before_the_producer(self, tmp_path, monkeypatch, collector):
        with pytest.raises(collection.NoFreshCoverageError):
            collect_report(tmp_path, monkeypatch, collector, report_ns=CURRENT_REPORT_NS, writer="earlier step")

    def test_rejects_a_current_report_written_through_a_preexisting_dangling_link(
        self, tmp_path, monkeypatch, collector
    ):
        with pytest.raises(collection.NoFreshCoverageError):
            collect_report(
                tmp_path, monkeypatch, collector, report_ns=CURRENT_REPORT_NS, writer="producer through dangling link"
            )

    def test_rejects_a_current_report_when_python_has_no_data_to_combine(self, tmp_path, monkeypatch):
        with pytest.raises(collection.NoFreshCoverageError):
            collect_report(
                tmp_path, monkeypatch, collection.collect_python, report_ns=CURRENT_REPORT_NS, writer="empty combine"
            )


def test_counts_hits_from_a_report_written_after_the_filesystem_tick(tmp_path, monkeypatch, collector):
    result = collect_report(tmp_path, monkeypatch, collector, report_ns=CURRENT_REPORT_NS, writer="producer")

    assert result == collection.CoverageResult(EXPECTED_HITS, has_failed_tests=False)


@pytest.mark.parametrize("writer", ["missing", "producer"], ids=["missing", "backdated by one nanosecond"])
def test_rejects_a_missing_or_backdated_report_after_a_successful_command(tmp_path, monkeypatch, collector, writer):
    with pytest.raises(collection.NoFreshCoverageError):
        collect_report(tmp_path, monkeypatch, collector, report_ns=FILESYSTEM_TICK_NS - 1, writer=writer)


class TestJavascriptCollector:
    def test_should_score_a_javascript_red_build_pessimistic_when_the_test_run_fails(
        self, tmp_path, monkeypatch
    ):
        put_fake_tools_on_path(tmp_path, monkeypatch, {"c8": "exit 1"})
        repo = make_javascript_repo(tmp_path)

        assert collection.collect_javascript(repo) == collection.RED_BUILD

    def test_should_read_back_the_line_hits_c8_wrote_when_the_test_run_passes(
        self, tmp_path, monkeypatch
    ):
        put_fake_tools_on_path(tmp_path, monkeypatch, {
            "c8": write_lcov_shell({1: 3, 2: 0, 3: 1}),
        })
        repo = make_javascript_repo(tmp_path)

        result = collection.collect_javascript(repo)

        assert result == collection.CoverageResult(
            {SOURCE_FILE: {1: 3, 2: 0, 3: 1}}, has_failed_tests=False
        )

    def test_should_report_no_coverage_data_without_running_c8_when_the_repo_has_no_package_json(
        self, tmp_path, monkeypatch
    ):
        put_fake_tools_on_path(tmp_path, monkeypatch, {"c8": "exit 1"})

        result = collection.collect_javascript(tmp_path)

        assert result == collection.NO_COVERAGE_DATA


def make_node_test_repo(tmp_path, test_names=("a.test.js",)):
    """A repo with no package.json and the named test files."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in test_names:
        test_file = repo / name
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text("// node:test suite\n")
    return repo


class TestCheckoutIsolation:
    def test_node_coverage_lists_only_tests_in_the_selected_checkout(self, selected_checkouts):
        selected, _, roots = selected_checkouts
        repo = roots[selected]
        sibling = roots["shipping" if selected == "invoice" else "invoice"]
        (repo / "local.test.js").write_text("require('node:test')('local', () => {});\n")
        (repo / "suite.js").write_text("require('node:test')('alias', () => {});\n")
        (repo / "alias.test.js").symlink_to("suite.js")
        (sibling / "other.test.js").write_text("require('node:test')('other', () => {});\n")
        (repo / "foreign.test.js").symlink_to(sibling / "other.test.js")

        assert find_node_test_files(repo) == ["alias.test.js", "local.test.js"]


def test_collect_the_same_javascript_tests_and_coverage_from_each_root_with_and_without_sibling_worktrees(
    selected_checkouts
):
    selected, isolated, roots = selected_checkouts
    for name, root in [*roots.items(), (selected, isolated)]:
        (root / f"{name}.js").write_text("module.exports = 42;\n")
        (root / f"{name}.test.js").write_text(f"require('./{name}.js');\n")

    baseline = collection.collect_javascript(isolated)
    measured = collection.collect_javascript(roots[selected])

    assert baseline == collection.CoverageResult({f"{selected}.js": {1: 1}}, has_failed_tests=False)
    assert find_node_test_files(isolated) == [f"{selected}.test.js"]
    assert (find_node_test_files(roots[selected]), measured) == ([f"{selected}.test.js"], baseline)


def test_jest_selects_only_the_current_roots_specs_and_line_hits_even_during_worktree_cleanup(
    selected_checkouts, tmp_path, monkeypatch
):
    selected, isolated, roots = selected_checkouts
    leftover = roots["primary"] / ".worktrees/interrupted"
    leftover.mkdir()
    for name, root in [*roots.items(), (selected, isolated), ("interrupted", leftover)]:
        (root / "cart.js").write_text("module.exports = 42;\n")
        (root / f"{name}").mkdir()
        (root / f"{name}/cart.test.js").write_text("require('../cart');\n")

    scope = tmp_path / "scope"
    report = tmp_path / "report"
    monkeypatch.setenv("SCOPE_LOG", str(scope))
    monkeypatch.setenv("LCOV_FIXTURE", str(report))
    install_stub_tool(tmp_path, monkeypatch, "jest", """#!/bin/bash
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
    */cart.test.js) echo "$argument" >> "$SCOPE_LOG";;
  esac
done
if [ -n "$report_dir" ]; then cp "$LCOV_FIXTURE" "$report_dir/lcov.info"; fi
""")

    for repo in (isolated, roots[selected]):
        scope.write_text("")
        report.write_text("".join(
            f"SF:{source.relative_to(repo)}\nDA:1,1\nend_of_record\n" for source in repo.rglob("cart.js")
        ))
        result = run_repo_jest(repo, changed_paths=["cart.js"])
        assert result["hits_by_file"] == {"cart.js": {1: 1}}
        assert scope.read_text().splitlines() == [str(repo / selected / "cart.test.js")]


class TestNodeTestFallback:
    def test_should_run_c8_over_node_test_with_each_test_file_and_read_back_the_lcov(
        self, tmp_path, monkeypatch
    ):
        argv_log = tmp_path / "c8-argv.txt"
        put_fake_tools_on_path(tmp_path, monkeypatch, {
            "c8": f'echo "$@" > {argv_log}\n{write_lcov_shell({1: 3, 2: 0})}',
        })
        repo = make_node_test_repo(tmp_path, ("a.test.js", "sub/b.test.js"))
        node_modules_test = repo / "node_modules" / "dep" / "c.test.js"
        node_modules_test.parent.mkdir(parents=True)
        node_modules_test.write_text("")

        result = collection.collect_javascript(repo)

        assert result == collection.CoverageResult(
            {SOURCE_FILE: {1: 3, 2: 0}}, has_failed_tests=False
        )
        argv = argv_log.read_text().split()
        assert argv[0] == "--reporter=lcov"
        assert argv[1].startswith("--reports-dir=")
        assert argv[2:] == ["node", "--test", "a.test.js", "sub/b.test.js"]

    def test_should_add_no_coverage_directory_to_the_repo_after_a_c8_run(
        self, tmp_path, monkeypatch
    ):
        put_fake_tools_on_path(tmp_path, monkeypatch, {
            "c8": write_lcov_shell({1: 3, 2: 0}),
        })
        repo = make_node_test_repo(tmp_path)

        collection.collect_javascript(repo)

        assert not (repo / "coverage").exists()

    def test_should_score_a_red_build_when_the_node_tests_fail(
        self, tmp_path, monkeypatch
    ):
        put_fake_tools_on_path(tmp_path, monkeypatch, {"c8": "exit 1"})
        repo = make_node_test_repo(tmp_path)

        assert collection.collect_javascript(repo) == collection.RED_BUILD

    def test_should_report_no_coverage_data_without_running_c8_when_there_is_no_node_test_file(
        self, tmp_path, monkeypatch
    ):
        put_fake_tools_on_path(tmp_path, monkeypatch, {"c8": "exit 1"})
        repo = make_node_test_repo(tmp_path, ())

        assert collection.collect_javascript(repo) == collection.NO_COVERAGE_DATA

    def test_should_prefer_the_npm_test_script_over_node_test_files(
        self, tmp_path, monkeypatch
    ):
        argv_log = tmp_path / "c8-argv.txt"
        put_fake_tools_on_path(tmp_path, monkeypatch, {
            "c8": f'echo "$@" > {argv_log}\nexit 1',
        })
        repo = make_javascript_repo(tmp_path)
        (repo / "a.test.js").write_text("")

        collection.collect_javascript(repo)

        assert argv_log.read_text().split()[-2:] == ["npm", "test"]

    def test_should_raise_a_tool_error_when_c8_is_not_installed(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("PATH", str(tmp_path / "empty"))
        repo = make_node_test_repo(tmp_path)

        with pytest.raises(ToolError, match="c8"):
            collection.collect_javascript(repo)


class TestGoCollector:
    def test_should_score_a_go_red_build_pessimistic_without_converting_coverage_when_go_test_fails(
        self, tmp_path, monkeypatch
    ):
        converter_log = tmp_path / "gcov2lcov.log"
        put_fake_tools_on_path(tmp_path, monkeypatch, {
            "go": "exit 1",
            "gcov2lcov": f"echo ran > {converter_log}",
        })
        repo = tmp_path / "repo"
        repo.mkdir()

        assert collection.collect_go(repo) == collection.RED_BUILD
        assert not converter_log.exists()

    def test_should_convert_the_go_coverage_profile_and_read_back_the_line_hits_when_go_test_passes(
        self, tmp_path, monkeypatch
    ):
        # The fake converter fails unless go test wrote
        # the profile it reads, then writes lcov to the
        # path it is given.
        put_fake_tools_on_path(tmp_path, monkeypatch, {
            "go": 'profile="${3#-coverprofile=}"\necho "mode: set" > "$profile"',
            "gcov2lcov": (
                'infile="${1#-infile=}"\n'
                'outfile="${2#-outfile=}"\n'
                '[ -s "$infile" ] || exit 1\n'
                f"cat > \"$outfile\" <<'LCOV'\n"
                f"{lcov_report(SOURCE_FILE, {1: 2, 2: 0, 3: 4})}\nLCOV"
            ),
        })
        repo = tmp_path / "repo"
        repo.mkdir()

        result = collection.collect_go(repo)

        assert result == collection.CoverageResult(
            {SOURCE_FILE: {1: 2, 2: 0, 3: 4}}, has_failed_tests=False
        )
        assert not (repo / "coverage").exists()
