"""Runs a repo's tests under a coverage tool and reads the lcov
report.

Each collector falls back to a global tool: uv with coverage for
Python (`python_coverage`), c8 for JavaScript and TypeScript
(`javascript_coverage`), gcov2lcov for Go (`go_coverage`).
`coverage_result` holds the result type and the lcov reading
they share, and says how a run with no data or red tests scores.
"""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Optional

from quality_metrics.coverage_result import (
    DEFERRED_COVERAGE,
    NO_COVERAGE_DATA,
    RED_BUILD,
    CoverageResult,
    NoFreshCoverageError,
    normalized_hits,
)
from quality_metrics.dependencies import head_tree
from quality_metrics.dependency_trees import is_clean_checkout_of
from quality_metrics.failures import TimeoutPolicy, add_ask_once, ask_unless_deferred
from quality_metrics.go_coverage import collect_go
from quality_metrics.incremental import IncrementalMetrics
from quality_metrics.javascript_coverage import collect_javascript, declares_npm_test
from quality_metrics.python_coverage import collect_python
from quality_metrics.related_e2e_specs import failed_specs_reason
from quality_metrics.repo_test_timeouts import TIMEOUTS_BEFORE_ASK, count_repo_test_timeout, repeated_timeout_reason
from quality_metrics.sourcing import (
    COVERAGE_PY,
    GCOV2LCOV,
    MEASURING_EXIT_CLASSES,
    FALL_THROUGH_REASONS,
    JEST,
    MUTATION_OPT_OUT_REASONS,
    NO_HEADROOM,
    RED_BUILD_EXIT_CLASSES,
    REPO_COVERAGE_RUNNERS,
    TIMEOUT,
    RepoToolFailure,
    global_tool_for,
    run_repo_coverage_under_policy,
    source_for,
)
from quality_metrics.tool_map import LazyToolMap
from quality_metrics.tools import ToolError

# Names other modules import from here, though the collectors
# and the result type now live in their own modules.
__all__ = [
    "COLLECTORS", "DEFERRED_COVERAGE", "NO_COVERAGE_DATA", "RED_BUILD",
    "CoverageResult", "CoverageRun", "NoFreshCoverageError",
    "collect_go", "collect_javascript", "collect_python",
    "declares_npm_test",
]

# `git status` given no path reports the whole tree.
EVERY_PATH = ()


@dataclass(frozen=True)
class _Measured:
    """A language's coverage and the tool that produced it,
    with the repo tool's own error line, and the workspace its
    failing run started from, when its tests went red."""

    result: CoverageResult
    exit_class: Optional[str]
    source: dict
    side_pr_candidate: Optional[str]
    error_line: Optional[str] = None
    workspace: Optional[str] = None


@dataclass(eq=False)
class CoverageRun:
    """Measures each language's coverage at most once per
    measuring run.

    The repo's own jest or pytest-cov runs first, once, for
    every language it measures; any other language, or a repo
    tool that crashed, timed out or wrote no coverage data, runs
    the global collector.

    A failing global collector asks, unless the batch already
    deferred it, and reads as deferred coverage.
    Failing tests are a red build.

    A repo jest run whose related e2e or integration specs
    failed or could not run always reads as deferred coverage,
    never as the figure the other specs measured; with a tool
    map, its ask names those specs.

    A repo test run that times out a second time for the same
    session, repo and base asks too, naming its budget and spec
    count; its coverage still comes from the global collector.

    `sources` gets one entry per language measured, naming the
    tool and the repo gap; `asks` gets one entry per ask raised.
    A repo test run that timed out or never started sets
    `mutation_opt_out_reason`, which opts mutation out.

    When headroom reads NO-GO before the repo test run,
    `reclaim_leaked_processes(repo_dir)` kills leaked test
    workers once; `leaked_processes` keeps what it killed, plus
    the busiest processes when the run still never started.

    With a `head_ref`, tests run on an export of that ref, so an
    uncommitted file cannot change the coverage of the range.
    A checkout of that ref with no uncommitted file runs them
    itself, where its gitignored installed files live.

    `changed_files` maps each changed repo-relative path to its
    language; the repo jest runs from the workspace of each.
    """

    repo_dir: Path
    tool_map: Optional[LazyToolMap] = None
    base_ref: Optional[str] = None
    head_ref: Optional[str] = None
    policy: Optional[TimeoutPolicy] = None
    changed_files: dict = field(default_factory=dict)
    reclaim_leaked_processes: Optional[Callable[[Path], dict]] = None
    leaked_processes: Optional[dict] = field(default=None, init=False)
    sources: list = field(default_factory=list, init=False)
    asks: list = field(default_factory=list, init=False)
    mutation_opt_out_reason: Optional[str] = field(default=None, init=False)
    _measured: dict = field(default_factory=dict, init=False)
    incremental: Optional[IncrementalMetrics] = field(default=None, init=False)

    def __post_init__(self):
        self.repo_dir = Path(self.repo_dir)
        self.policy = self.policy or TimeoutPolicy()

    def result_for(self, language):
        collector = COLLECTORS.get(language)
        if collector is None:
            return NO_COVERAGE_DATA
        if collector not in self._measured:
            self._measured[collector] = self._current_measurement(language, collector)
        measured = self._measured[collector]
        if not self._has_source_entry(language):
            self.sources.append(_source_entry(language, measured))
        return measured.result

    def _current_measurement(self, language, collector):
        metrics = self.incremental
        if not metrics or not metrics.inputs or not self.changed_files:
            return self._measure(language, collector)
        paths = sorted(path for path, lang in self.changed_files.items() if COLLECTORS.get(lang) is collector)
        choice = source_for("coverage", self.tool_map, language)
        tool = choice["source"]["tool"]
        module = "javascript" if language in ("js", "ts") else language
        engine = metrics.engine("collection", "sourcing", f"{module}_coverage")
        tools = _coverage_tools(metrics, tool, self.tool_map)
        key = [language, choice, tools, engine, paths]
        saved = _saved_coverage(metrics, paths, key) if tools else None
        if saved:
            measured = _Measured(*saved, choice["source"], choice["side_pr_candidate"])
            reason = None
        else:
            measured = self._measure(language, collector, choice)
            reason = "source, tests or configuration changed" if metrics.changes else metrics.reason
        result = measured.result
        clean = measured.exit_class in (None, *MEASURING_EXIT_CLASSES) and not result.has_failed_tests and not result.is_deferred
        for path in paths:
            lines = result.hits_by_file.get(path)
            evidence = {"hits": lines, "exit": measured.exit_class} if clean and lines and tools else None
            metrics.record(("coverage", path, key), evidence, reason)
        return measured

    def _has_source_entry(self, language):
        return language in {entry["language"] for entry in self.sources}

    def _measure(self, language, collector, choice=None):
        choice = choice or source_for("coverage", self.tool_map, language)
        with head_tree(self.repo_dir, self.head_ref) as tree:
            if choice["source"]["tool"] in REPO_COVERAGE_RUNNERS:
                return self._measure_with_repo_tool(language, choice["source"], tree)
            return self._measure_globally(language, choice["side_pr_candidate"], tree)

    def _measure_with_repo_tool(self, language, source, tree):
        tool = source["tool"]
        collector = COLLECTORS[language]
        changed_paths = sorted(
            path for path, changed_language in self.changed_files.items()
            if COLLECTORS.get(changed_language) is collector
        )
        run_dir = self._repo_tool_run_dir(tool, tree, changed_paths)

        # __post_init__ always fills the policy in.
        assert self.policy is not None
        try:
            policy = replace(self.policy, on_no_headroom=self._reclaimer())
            run = run_repo_coverage_under_policy(
                tool, run_dir, policy, self.base_ref, changed_paths,
            )
        except RepoToolFailure as failure:
            self._keep_only_killed_once_started(failure.exit_class)
            if failure.exit_class in RED_BUILD_EXIT_CLASSES:
                return _Measured(
                    RED_BUILD, failure.exit_class, source, None, failure.error_line, failure.workspace,
                )
            opt_out_reason = MUTATION_OPT_OUT_REASONS.get(failure.exit_class)
            self.mutation_opt_out_reason = (
                None if opt_out_reason is None else opt_out_reason.format(budget_seconds=failure.budget_seconds)
            )
            if failure.exit_class == TIMEOUT:
                self._ask_once_the_repo_test_run_timed_out_again(tool, failure)
            reason = FALL_THROUGH_REASONS[failure.exit_class].format(budget_seconds=failure.budget_seconds)
            return self._measure_globally(language, f"repo {tool} {reason}", tree, failure.exit_class)
        self._keep_only_killed_once_started(run["exit_class"])
        failed_specs = run.get("failed_related_specs", [])
        if failed_specs:
            self._ask_about_failed_related_specs(tool, failed_specs)
            return _Measured(DEFERRED_COVERAGE, run["exit_class"], source, None)
        result = CoverageResult(normalized_hits(run_dir, run["hits_by_file"], ""), False)
        return _Measured(result, run["exit_class"], source, None)

    def _ask_about_failed_related_specs(self, tool, failed_specs):
        """One tooling ask naming each e2e or integration spec
        that failed or could not run, so its lost hits never
        pass unseen.

        The caller scores deferred coverage however the ask
        ends. No ask is raised with no tool map to ask through,
        or once the ask is deferred earlier in the batch.
        """
        if self.tool_map is None:
            return
        reason = failed_specs_reason(failed_specs)
        ask = ask_unless_deferred(self.tool_map, tool, "coverage", reason)
        if ask is not None:
            add_ask_once(self, {**ask, "failed_specs": list(failed_specs)})

    def _ask_once_the_repo_test_run_timed_out_again(self, tool, failure):
        """One tooling ask naming the budget and the spec count,
        once the repo test run timed out TIMEOUTS_BEFORE_ASK
        times for this session, repo and base.

        The coverage still falls through to the global tool, so
        the ask changes no score. No ask is raised with no tool
        map to ask through, or once the ask is deferred.
        """
        if self.tool_map is None:
            return
        if count_repo_test_timeout(self.tool_map, tool) < TIMEOUTS_BEFORE_ASK:
            return
        reason = repeated_timeout_reason(tool, failure.budget_seconds, failure.spec_count)
        ask = ask_unless_deferred(self.tool_map, tool, "coverage", reason)
        if ask is not None:
            add_ask_once(self, {**ask, "budget_seconds": failure.budget_seconds, "spec_count": failure.spec_count})

    def _reclaimer(self):
        reclaim_leaked_processes = self.reclaim_leaked_processes
        if reclaim_leaked_processes is None:
            return None

        def reclaim():
            self.leaked_processes = reclaim_leaked_processes(self.repo_dir)

        return reclaim

    def _keep_only_killed_once_started(self, exit_class):
        """Drop the busiest lists once the run started: they
        explain only a run that never did."""
        if self.leaked_processes is not None and exit_class != NO_HEADROOM:
            self.leaked_processes = {"killed": self.leaked_processes["killed"]}

    def _repo_tool_run_dir(self, tool, tree, changed_paths):
        """Where the repo tool runs: the checkout itself for
        jest, when no changed file has an uncommitted edit; else
        the head ref's tree.

        An export of the head ref holds no installed
        node_modules, so jest cannot run there.
        """
        if tool != JEST:
            return tree
        return self._checkout_when_clean(tree, changed_paths)

    def _global_run_dir(self, tree):
        """Where the global collector runs: the checkout itself
        when it holds no uncommitted edit or untracked file at
        all; else the head ref's tree.

        The global collector runs the repo's whole suite, so an
        untracked test file anywhere would change its result.
        """
        return self._checkout_when_clean(tree, EVERY_PATH)

    def _checkout_when_clean(self, tree, paths):
        """The checkout when the head ref is the checked-out
        commit and none of `paths` differs from it; else
        `tree`.

        The checkout holds the gitignored files an install step
        writes, which an export of the head ref lacks.
        """
        if not self.head_ref:
            return tree
        if not is_clean_checkout_of(
            self.repo_dir, self.head_ref, paths, allow_provisioned_packages=paths == EVERY_PATH,
        ):
            return tree
        return self.repo_dir

    def _measure_globally(self, language, side_pr_candidate, tree, exit_class=None):
        tool = global_tool_for("coverage", language)
        source = {"kind": "global", "tool": tool}
        collector = COLLECTORS[language]
        result = self._collect_globally(collector, tool, self._global_run_dir(tree))
        return _Measured(result, result.failure_reason or exit_class, source, side_pr_candidate)

    def _collect_globally(self, collector, tool, tree):
        if self.tool_map is not None and tool in self.tool_map.entry()["deferred"]:
            return DEFERRED_COVERAGE
        try:
            return collector(tree)
        except ToolError as error:
            return self._defer_after_failure(tool, error)

    def _defer_after_failure(self, tool, error):
        if self.tool_map is None and isinstance(error, NoFreshCoverageError):
            return NO_COVERAGE_DATA
        if self.tool_map is None:
            raise error
        ask = ask_unless_deferred(self.tool_map, tool, "coverage", str(error))
        if ask is not None:
            self.asks.append(ask)
        return DEFERRED_COVERAGE


def _coverage_tools(metrics, tool, tool_map):
    if tool_map is not None and tool in tool_map.entry()["deferred"]:
        return []
    commands = {COVERAGE_PY: ["uv"], GCOV2LCOV: ["go", GCOV2LCOV]}
    identities = [metrics.tool(command) for command in commands.get(tool, [])]
    return identities if all(identities) else []


def _saved_coverage(metrics, paths, key):
    if not paths or metrics.changes:
        return None
    hits = {}
    code = None
    for path in paths:
        entry = metrics.lookup("coverage", path, key)
        if not isinstance(entry, dict):
            return None
        hits[path] = {int(line): count for line, count in entry["hits"].items()}
        code = entry["exit"]
    return CoverageResult(hits, False), code


def _source_entry(language, measured):
    entry = {
        "metric": "coverage",
        "language": language,
        "source": measured.source,
        "exit_class": measured.exit_class,
        "side_pr_candidate": measured.side_pr_candidate,
    }
    if measured.error_line is not None:
        entry["error"] = measured.error_line
    if measured.workspace is not None:
        entry["workspace"] = measured.workspace
    return entry


COLLECTORS = {
    "python": collect_python,
    "js": collect_javascript,
    "ts": collect_javascript,
    "go": collect_go,
}
