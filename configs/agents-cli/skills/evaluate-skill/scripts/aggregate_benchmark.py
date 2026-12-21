#!/usr/bin/env python3
"""
Aggregate individual run results into benchmark summary
statistics.

Reads grading.json files from run directories and produces:
- run_summary with mean, stddev, min, max for each metric
- delta between with_skill and without_skill configurations

Usage:
    python aggregate_benchmark.py <benchmark_dir>

Example:
    python aggregate_benchmark.py \
        benchmarks/2026-01-15T10-30-00/

The script supports two directory layouts:

    Workspace layout (from skill-creator iterations):
    <benchmark_dir>/
    └── eval-N/
        ├── with_skill/
        │   ├── run-1/grading.json
        │   └── run-2/grading.json
        └── without_skill/
            ├── run-1/grading.json
            └── run-2/grading.json

    Legacy layout (with runs/ subdirectory):
    <benchmark_dir>/
    └── runs/
        └── eval-N/
            ├── with_skill/
            │   └── run-1/grading.json
            └── without_skill/
                └── run-1/grading.json
"""

import argparse
from collections import Counter
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path


def checked_summary(grading: dict, path: Path) -> dict:
    expectations = grading.get("expectations")
    if not isinstance(expectations, list) or not expectations:
        raise ValueError(f"Missing expectations in {path}")
    for item in expectations:
        if not isinstance(item, dict) or not isinstance(item.get("passed"), bool):
            raise ValueError(f"Expected a boolean verdict in {path}")
        for key in ("text", "evidence"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f"Missing expectation {key} in {path}")

    total = len(expectations)
    passed = sum(item["passed"] for item in expectations)
    counts = {"passed": passed, "total": total, "failed": total - passed}
    summary = grading.get("summary")
    if not isinstance(summary, dict) or any(
        type(summary.get(key)) is not int or summary[key] != value
        for key, value in counts.items()
    ):
        raise ValueError(f"Counts disagree with expectations in {path}")
    rate = summary.get("pass_rate")
    if type(rate) not in (int, float) or not math.isclose(rate, passed / total):
        raise ValueError(f"Pass rate disagrees with expectations in {path}")
    return {**counts, "pass_rate": passed / total}


def calculate_stats(values: list[float]) -> dict | None:
    """Calculate mean, stddev, min, max for a list of values."""
    if not values:
        return None

    n = len(values)
    mean = sum(values) / n

    if n > 1:
        variance = sum((x - mean) ** 2 for x in values) / (n - 1)
        stddev = math.sqrt(variance)
    else:
        stddev = 0.0

    return {
        "mean": round(mean, 4),
        "stddev": round(stddev, 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4)
    }


def load_run_results(benchmark_dir: Path) -> dict:
    """
    Load all run results from a benchmark directory.

    Returns dict keyed by config name (e.g.
    "with_skill"/"without_skill", or "new_skill"/"old_skill"),
    each containing a list of run results.
    """

    # Support both layouts: eval dirs directly under
    # benchmark_dir, or under runs/
    runs_dir = benchmark_dir / "runs"
    if runs_dir.exists():
        search_dir = runs_dir
    elif list(benchmark_dir.glob("eval-*")):
        search_dir = benchmark_dir
    else:
        print(f"No eval directories found in {benchmark_dir} or {benchmark_dir / 'runs'}")
        return {}

    results: dict[str, list] = {}

    for eval_idx, eval_dir in enumerate(sorted(search_dir.glob("eval-*"))):
        metadata_path = eval_dir / "eval_metadata.json"
        if metadata_path.exists():
            try:
                with open(metadata_path) as mf:
                    eval_id = json.load(mf).get("eval_id", eval_idx)
            except (json.JSONDecodeError, OSError):
                eval_id = eval_idx
        else:
            try:
                eval_id = int(eval_dir.name.split("-")[1])
            except ValueError:
                eval_id = eval_idx

        # Discover config directories dynamically rather than
        # hardcoding names
        for config_dir in sorted(eval_dir.iterdir()):
            if not config_dir.is_dir():
                continue

            # Skip non-config directories (inputs, outputs,
            # etc.)
            if not list(config_dir.glob("run-*")):
                continue
            config = config_dir.name
            if config not in results:
                results[config] = []

            for run_dir in sorted(config_dir.glob("run-*")):
                run_number = int(run_dir.name.split("-")[1])
                grading_file = run_dir / "grading.json"

                if not grading_file.exists():
                    raise ValueError(f"Missing {grading_file}")
                grading = json.loads(grading_file.read_text())
                summary = checked_summary(grading, grading_file)
                timing_file = run_dir / "timing.json"
                timing = json.loads(timing_file.read_text()) if timing_file.exists() else {}
                timing.update(grading.get("timing", {}))
                result = {
                    "eval_id": eval_id,
                    "run_number": run_number,
                    **summary,
                    "time_seconds": timing.get("total_duration_seconds"),
                    "tokens": timing.get("total_tokens"),
                    "expectations": grading["expectations"],
                }

                metrics = grading.get("execution_metrics", {})
                result["tool_calls"] = metrics.get("total_tool_calls")
                result["errors"] = metrics.get("errors_encountered")

                # Extract notes from user_notes_summary
                notes_summary = grading.get("user_notes_summary", {})
                notes = []
                notes.extend(notes_summary.get("uncertainties", []))
                notes.extend(notes_summary.get("needs_review", []))
                notes.extend(notes_summary.get("workarounds", []))
                result["notes"] = notes

                results[config].append(result)

    return results


def aggregate_results(results: dict) -> dict:
    """
    Aggregate run results into summary statistics.

    Returns run_summary with stats for each configuration and
    delta.
    """
    formats = {"pass_rate": "+.2f", "time_seconds": "+.1f", "tokens": "+.0f"}
    run_summary = {
        config: {
            metric: calculate_stats([run[metric] for run in runs if run.get(metric) is not None])
            for metric in formats
        }
        for config, runs in results.items()
    }
    summaries = list(run_summary.values())
    delta = dict.fromkeys(formats)
    if len(summaries) >= 2:
        primary, baseline = summaries[:2]
        for metric, spec in formats.items():
            if primary[metric] and baseline[metric]:
                difference = primary[metric]["mean"] - baseline[metric]["mean"]
                delta[metric] = format(difference, spec)
    return {**run_summary, "delta": delta}


def generate_benchmark(benchmark_dir: Path, skill_name: str = "", skill_path: str = "") -> dict:
    """
    Generate complete benchmark.json from run results.
    """
    results = load_run_results(benchmark_dir)
    if not any(results.values()):
        raise ValueError(f"No graded runs in {benchmark_dir}")
    run_summary = aggregate_results(results)

    # Build runs array for benchmark.json
    runs = []
    for config in results:
        for result in results[config]:
            runs.append({
                "eval_id": result["eval_id"],
                "configuration": config,
                "run_number": result["run_number"],
                "result": {
                    "pass_rate": result["pass_rate"],
                    "passed": result["passed"],
                    "failed": result["failed"],
                    "total": result["total"],
                    "time_seconds": result["time_seconds"],
                    "tokens": result["tokens"],
                    "tool_calls": result["tool_calls"],
                    "errors": result["errors"]
                },
                "expectations": result["expectations"],
                "notes": result["notes"]
            })

    # Determine eval IDs from results
    eval_ids = sorted(set(
        r["eval_id"]
        for config in results.values()
        for r in config
    ))

    counts = Counter((run["eval_id"], run["configuration"]) for run in runs)
    sizes = {counts[evaluation, config] for evaluation in eval_ids for config in results}
    benchmark = {
        "metadata": {
            "skill_name": skill_name or "<skill-name>",
            "skill_path": skill_path or "<path/to/skill>",
            "executor_model": "<model-name>",
            "analyzer_model": "<model-name>",
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": eval_ids,
            "runs_per_configuration": sizes.pop() if len(sizes) == 1 else None
        },
        "runs": runs,
        "run_summary": run_summary,
        "notes": []  # To be filled by analyzer
    }

    return benchmark


def generate_markdown(benchmark: dict) -> str:
    """Generate human-readable benchmark.md from benchmark
    data."""
    metadata = benchmark["metadata"]
    run_summary = benchmark["run_summary"]

    # Determine config names (excluding "delta")
    configs = [k for k in run_summary if k != "delta"]
    config_a = configs[0] if len(configs) >= 1 else "config_a"
    config_b = configs[1] if len(configs) >= 2 else "config_b"
    label_a = config_a.replace("_", " ").title()
    label_b = config_b.replace("_", " ").title()

    lines = [
        f"# Skill Benchmark: {metadata['skill_name']}",
        "",
        f"**Model**: {metadata['executor_model']}",
        f"**Date**: {metadata['timestamp']}",
        f"**Evals**: {', '.join(map(str, metadata['evals_run']))} ({metadata['runs_per_configuration'] or 'uneven'} runs per configuration)",
        "",
        "## Summary",
        "",
        f"| Metric | {label_a} | {label_b} | Delta |",
        "|--------|------------|---------------|-------|",
    ]

    a_summary = run_summary.get(config_a, {})
    b_summary = run_summary.get(config_b, {})
    delta = run_summary.get("delta", {})

    for label, metric, spec in (
        ("Pass Rate", "pass_rate", ".0%"),
        ("Time", "time_seconds", ".1f"),
        ("Tokens", "tokens", ".0f"),
    ):
        suffix = "s" if metric == "time_seconds" else ""
        cells = [label]
        for summary in (a_summary, b_summary):
            stat = summary.get(metric)
            cells.append(
                f"{stat['mean']:{spec}}{suffix} ± {stat['stddev']:{spec}}{suffix}" if stat else "-"
            )
        cells.append(delta[metric] + suffix if delta.get(metric) else "-")
        lines.append("| " + " | ".join(cells) + " |")

    # Notes section
    if benchmark.get("notes"):
        lines.extend([
            "",
            "## Notes",
            ""
        ])
        for note in benchmark["notes"]:
            lines.append(f"- {note}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Aggregate benchmark run results into summary statistics"
    )
    parser.add_argument(
        "benchmark_dir",
        type=Path,
        help="Path to the benchmark directory"
    )
    parser.add_argument(
        "--skill-name",
        default="",
        help="Name of the skill being benchmarked"
    )
    parser.add_argument(
        "--skill-path",
        default="",
        help="Path to the skill being benchmarked"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        help="Output path for benchmark.json (default: <benchmark_dir>/benchmark.json)"
    )

    args = parser.parse_args()

    if not args.benchmark_dir.exists():
        print(f"Directory not found: {args.benchmark_dir}")
        sys.exit(1)

    # Generate benchmark
    benchmark = generate_benchmark(args.benchmark_dir, args.skill_name, args.skill_path)

    # Determine output paths
    output_json = args.output or (args.benchmark_dir / "benchmark.json")
    output_md = output_json.with_suffix(".md")

    # Write benchmark.json
    with open(output_json, "w") as f:
        json.dump(benchmark, f, indent=2)
    print(f"Generated: {output_json}")

    # Write benchmark.md
    markdown = generate_markdown(benchmark)
    with open(output_md, "w") as f:
        f.write(markdown)
    print(f"Generated: {output_md}")

    # Print summary
    run_summary = benchmark["run_summary"]
    configs = [k for k in run_summary if k != "delta"]
    delta = run_summary.get("delta", {})

    print(f"\nSummary:")
    for config in configs:
        pr = run_summary[config]["pass_rate"]["mean"]
        label = config.replace("_", " ").title()
        print(f"  {label}: {pr*100:.1f}% pass rate")
    print(f"  Delta:         {delta.get('pass_rate') or '-'}")


if __name__ == "__main__":
    main()
