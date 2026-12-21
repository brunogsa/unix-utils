#!/usr/bin/env python3
"""Run the eval + improve loop until all pass or max iterations
reached.

Combines run_eval.py and improve_description.py in a loop,
tracking history and returning the best description found.
Supports train/test split to prevent overfitting.
"""

import argparse
import json
import random
import sys
import tempfile
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path

from scripts.generate_report import generate_html
from scripts.improve_description import ImproveRequest, improve_description
from scripts.run_eval import run_eval
from scripts.utils import parse_skill_md

PLACEHOLDER_REPORT_HTML = "<html><body><h1>Starting optimization loop...</h1><meta http-equiv='refresh' content='5'></body></html>"


def split_eval_set(eval_set: list[dict], holdout: float, seed: int = 42) -> tuple[list[dict], list[dict]]:
    """Split eval set into train and test sets, stratified by
    should_trigger."""
    random.seed(seed)

    # Separate by should_trigger
    trigger = [e for e in eval_set if e["should_trigger"]]
    no_trigger = [e for e in eval_set if not e["should_trigger"]]

    # Shuffle each group
    random.shuffle(trigger)
    random.shuffle(no_trigger)

    # Calculate split points
    n_trigger_test = max(1, int(len(trigger) * holdout))
    n_no_trigger_test = max(1, int(len(no_trigger) * holdout))

    # Split
    test_set = trigger[:n_trigger_test] + no_trigger[:n_no_trigger_test]
    train_set = trigger[n_trigger_test:] + no_trigger[n_no_trigger_test:]

    return train_set, test_set


@dataclass
class LoopConfig:
    """How run_loop evaluates, improves and reports."""

    description_override: str | None
    num_workers: int
    timeout: int
    max_iterations: int
    runs_per_query: int
    trigger_threshold: float
    holdout: float
    model: str
    verbose: bool
    live_report_path: Path | None = None
    log_dir: Path | None = None


@dataclass
class _LoopState:
    """What changes while the loop runs, plus the skill facts
    the steps read."""

    name: str
    content: str
    original_description: str
    current_description: str
    train_set: list[dict]
    test_set: list[dict]
    config: LoopConfig
    history: list[dict] = field(default_factory=list)


def _split_for_run(eval_set: list[dict], config: LoopConfig) -> tuple[list[dict], list[dict]]:
    if config.holdout <= 0:
        return eval_set, []
    train_set, test_set = split_eval_set(eval_set, config.holdout)
    if config.verbose:
        print(f"Split: {len(train_set)} train, {len(test_set)} test (holdout={config.holdout})", file=sys.stderr)
    return train_set, test_set


def _print_iteration_header(state: _LoopState, iteration: int) -> None:
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"Iteration {iteration}/{state.config.max_iterations}", file=sys.stderr)
    print(f"Description: {state.current_description}", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)


def _summarize(result_list: list[dict]) -> dict:
    passed = sum(1 for r in result_list if r["pass"])
    total = len(result_list)
    summary = {"passed": passed, "failed": total - passed, "total": total}
    return {"results": result_list, "summary": summary}


def _evaluate(state: _LoopState) -> tuple[dict, dict | None, float]:
    """Evaluate train + test together in one batch for
    parallelism, then split the results back by query."""
    config = state.config
    t0 = time.time()
    all_results = run_eval(
        eval_set=state.train_set + state.test_set,
        skill_name=state.name,
        description=state.current_description,
        num_workers=config.num_workers,
        timeout=config.timeout,
        runs_per_query=config.runs_per_query,
        trigger_threshold=config.trigger_threshold,
        model=config.model,
    )
    eval_elapsed = time.time() - t0

    train_queries = {q["query"] for q in state.train_set}
    train_result_list = [r for r in all_results["results"] if r["query"] in train_queries]
    test_result_list = [r for r in all_results["results"] if r["query"] not in train_queries]

    train_results = _summarize(train_result_list)
    test_results = _summarize(test_result_list) if state.test_set else None
    return train_results, test_results, eval_elapsed


def _history_entry(
    iteration: int,
    description: str,
    train_results: dict,
    test_results: dict | None,
) -> dict:
    train_summary = train_results["summary"]
    test_summary = test_results["summary"] if test_results else None
    return {
        "iteration": iteration,
        "description": description,
        "train_passed": train_summary["passed"],
        "train_failed": train_summary["failed"],
        "train_total": train_summary["total"],
        "train_results": train_results["results"],
        "test_passed": test_summary["passed"] if test_summary else None,
        "test_failed": test_summary["failed"] if test_summary else None,
        "test_total": test_summary["total"] if test_summary else None,
        "test_results": test_results["results"] if test_results else None,

        # For backward compat with report generator
        "passed": train_summary["passed"],
        "failed": train_summary["failed"],
        "total": train_summary["total"],
        "results": train_results["results"],
    }


def _write_live_report(state: _LoopState) -> None:
    live_report_path = state.config.live_report_path
    if not live_report_path:
        return
    partial_output = {
        "original_description": state.original_description,
        "best_description": state.current_description,
        "best_score": "in progress",
        "iterations_run": len(state.history),
        "holdout": state.config.holdout,
        "train_size": len(state.train_set),
        "test_size": len(state.test_set),
        "history": state.history,
    }
    live_report_path.write_text(generate_html(partial_output, auto_refresh=True, skill_name=state.name))


def _print_eval_stats(label: str, results: list[dict], elapsed: float) -> None:
    pos = [r for r in results if r["should_trigger"]]
    neg = [r for r in results if not r["should_trigger"]]
    tp = sum(r["triggers"] for r in pos)
    pos_runs = sum(r["runs"] for r in pos)
    fn = pos_runs - tp
    fp = sum(r["triggers"] for r in neg)
    neg_runs = sum(r["runs"] for r in neg)
    tn = neg_runs - fp
    total = tp + tn + fp + fn
    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    accuracy = (tp + tn) / total if total > 0 else 0.0
    print(f"{label}: {tp+tn}/{total} correct, precision={precision:.0%} recall={recall:.0%} accuracy={accuracy:.0%} ({elapsed:.1f}s)", file=sys.stderr)
    for r in results:
        status = "PASS" if r["pass"] else "FAIL"
        rate_str = f"{r['triggers']}/{r['runs']}"
        print(f"  [{status}] rate={rate_str} expected={r['should_trigger']}: {r['query'][:60]}", file=sys.stderr)


def _run_iteration(state: _LoopState, iteration: int) -> dict:
    """Evaluate the current description, record it in the
    history and the live report, and return the train
    results."""
    train_results, test_results, eval_elapsed = _evaluate(state)
    state.history.append(
        _history_entry(iteration, state.current_description, train_results, test_results)
    )
    _write_live_report(state)

    if state.config.verbose:
        _print_eval_stats("Train", train_results["results"], eval_elapsed)
        if test_results:
            _print_eval_stats("Test ", test_results["results"], 0)
    return train_results


def _exit_reason(iteration: int, train_results: dict, config: LoopConfig) -> str | None:
    """Return why the loop should stop after this iteration, or
    None to keep going."""
    if train_results["summary"]["failed"] == 0:
        if config.verbose:
            print(f"\nAll train queries passed on iteration {iteration}!", file=sys.stderr)
        return f"all_passed (iteration {iteration})"

    if iteration == config.max_iterations:
        if config.verbose:
            print(f"\nMax iterations reached ({config.max_iterations}).", file=sys.stderr)
        return f"max_iterations ({config.max_iterations})"

    return None


def _improve(state: _LoopState, train_results: dict, iteration: int) -> str:
    """Improve the description based on train results."""
    config = state.config
    if config.verbose:
        print("\nImproving description...", file=sys.stderr)

    t0 = time.time()

    # Strip test scores from history so improvement model
    # can't see them
    blinded_history = [
        {k: v for k, v in h.items() if not k.startswith("test_")}
        for h in state.history
    ]
    new_description = improve_description(
        ImproveRequest(
            skill_name=state.name,
            skill_content=state.content,
            current_description=state.current_description,
            eval_results=train_results,
            history=blinded_history,
        ),
        model=config.model,
        log_dir=config.log_dir,
        iteration=iteration,
    )
    improve_elapsed = time.time() - t0

    if config.verbose:
        print(f"Proposed ({improve_elapsed:.1f}s): {new_description}", file=sys.stderr)
    return new_description


def _best_iteration(state: _LoopState) -> tuple[dict, str]:
    """Find the best iteration by TEST score (or train if no
    test set)."""
    if state.test_set:
        best = max(state.history, key=lambda h: h["test_passed"] or 0)
        return best, f"{best['test_passed']}/{best['test_total']}"
    best = max(state.history, key=lambda h: h["train_passed"])
    return best, f"{best['train_passed']}/{best['train_total']}"


def _build_output(state: _LoopState, best: dict, best_score: str, exit_reason: str) -> dict:
    return {
        "exit_reason": exit_reason,
        "original_description": state.original_description,
        "best_description": best["description"],
        "best_score": best_score,
        "best_train_score": f"{best['train_passed']}/{best['train_total']}",
        "best_test_score": f"{best['test_passed']}/{best['test_total']}" if state.test_set else None,
        "final_description": state.current_description,
        "iterations_run": len(state.history),
        "holdout": state.config.holdout,
        "train_size": len(state.train_set),
        "test_size": len(state.test_set),
        "history": state.history,
    }


def run_loop(eval_set: list[dict], skill_path: Path, config: LoopConfig) -> dict:
    """Run the eval + improvement loop."""
    name, original_description, content = parse_skill_md(skill_path)
    train_set, test_set = _split_for_run(eval_set, config)
    if not train_set:
        raise ValueError("No training queries remain. Add queries or disable holdout.")
    state = _LoopState(
        name=name,
        content=content,
        original_description=original_description,
        current_description=config.description_override or original_description,
        train_set=train_set,
        test_set=test_set,
        config=config,
    )

    exit_reason = "unknown"
    for iteration in range(1, config.max_iterations + 1):
        if config.verbose:
            _print_iteration_header(state, iteration)

        train_results = _run_iteration(state, iteration)
        reason = _exit_reason(iteration, train_results, config)
        if reason:
            exit_reason = reason
            break

        state.current_description = _improve(state, train_results, iteration)

    best, best_score = _best_iteration(state)

    if config.verbose:
        print(f"\nExit reason: {exit_reason}", file=sys.stderr)
        print(f"Best score: {best_score} (iteration {best['iteration']})", file=sys.stderr)

    return _build_output(state, best, best_score, exit_reason)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run eval + improve loop")
    parser.add_argument("--eval-set", required=True, help="Path to eval set JSON file")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--description", default=None, help="Override starting description")
    parser.add_argument("--num-workers", type=int, default=10, help="Number of parallel workers")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout per query in seconds")
    parser.add_argument("--max-iterations", type=int, default=5, help="Max improvement iterations")
    parser.add_argument("--runs-per-query", type=int, default=3, help="Number of runs per query")
    parser.add_argument("--trigger-threshold", type=float, default=0.5, help="Trigger rate threshold")
    parser.add_argument("--holdout", type=float, default=0.4, help="Fraction of eval set to hold out for testing (0 to disable)")
    parser.add_argument("--model", default="claude-sonnet-5", help="Model for eval + improvement (default: claude-sonnet-5, for reproducible evals)")
    parser.add_argument("--verbose", action="store_true", help="Print progress to stderr")
    parser.add_argument("--report", default="auto", help="Generate HTML report at this path (default: 'auto' for temp file, 'none' to disable)")
    parser.add_argument("--results-dir", default=None, help="Save all outputs (results.json, report.html, log.txt) to a timestamped subdirectory here")
    return parser.parse_args()


def _prepare_live_report(report_arg: str, skill_path: Path) -> Path | None:
    """Create the live report path and open it right away so the
    user can watch."""
    if report_arg == "none":
        return None

    if report_arg == "auto":
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        live_report_path = Path(tempfile.gettempdir()) / f"skill_description_report_{skill_path.name}_{timestamp}.html"
    else:
        live_report_path = Path(report_arg)

    live_report_path.write_text(PLACEHOLDER_REPORT_HTML)
    webbrowser.open(str(live_report_path))
    return live_report_path


def _prepare_results_dir(results_dir_arg: str | None) -> Path | None:
    """Create the timestamped results dir before run_loop so
    logs can be written."""
    if not results_dir_arg:
        return None
    timestamp = time.strftime("%Y-%m-%d_%H%M%S")
    results_dir = Path(results_dir_arg) / timestamp
    results_dir.mkdir(parents=True, exist_ok=True)
    return results_dir


def _write_outputs(
    output: dict,
    skill_name: str,
    live_report_path: Path | None,
    results_dir: Path | None,
) -> None:
    json_output = json.dumps(output, indent=2)
    print(json_output)
    if results_dir:
        (results_dir / "results.json").write_text(json_output)

    # Write final HTML report (without auto-refresh)
    if live_report_path:
        live_report_path.write_text(generate_html(output, auto_refresh=False, skill_name=skill_name))
        print(f"\nReport: {live_report_path}", file=sys.stderr)

    if results_dir and live_report_path:
        (results_dir / "report.html").write_text(generate_html(output, auto_refresh=False, skill_name=skill_name))

    if results_dir:
        print(f"Results saved to: {results_dir}", file=sys.stderr)


def main():
    args = _parse_args()

    eval_set = json.loads(Path(args.eval_set).read_text())
    skill_path = Path(args.skill_path)

    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    name, _, _ = parse_skill_md(skill_path)
    live_report_path = _prepare_live_report(args.report, skill_path)
    results_dir = _prepare_results_dir(args.results_dir)
    log_dir = results_dir / "logs" if results_dir else None

    output = run_loop(
        eval_set,
        skill_path,
        LoopConfig(
            description_override=args.description,
            num_workers=args.num_workers,
            timeout=args.timeout,
            max_iterations=args.max_iterations,
            runs_per_query=args.runs_per_query,
            trigger_threshold=args.trigger_threshold,
            holdout=args.holdout,
            model=args.model,
            verbose=args.verbose,
            live_report_path=live_report_path,
            log_dir=log_dir,
        ),
    )
    _write_outputs(output, name, live_report_path, results_dir)


if __name__ == "__main__":
    main()
