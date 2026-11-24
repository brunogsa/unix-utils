"""The review backfill's baseline file and its report lines.

The baseline file sits beside the committed counts file, so a
fresh clone still knows the oldest transcript's date. It holds
numbers and dates only: that date, and per review skill the
90th-percentile developer and harness minutes of its direct
runs and their count.

The date is written once and kept by every later backfill. The
percentiles and counts are recomputed on every backfill.
"""

import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

review_runs = importlib.import_module("review_runs")
usage_report_core = importlib.import_module("usage_report_core")

sys.path.insert(0, str(review_runs.STORE_SCRIPTS))

skill_caps = importlib.import_module("skill_caps")

BASELINE_FILE_NAME = "review-baseline.json"
DATE_KEY = "oldest_transcript_date"
PERCENTILE = 90

# A skill with fewer direct runs than this shows its run count
# beside the 90th percentile.
RUN_COUNT_SHOWN_BELOW = 10

# (renderer field, baseline key, report label)
MINUTE_MEASURES = (
    ("developer_minutes", "p90_developer_minutes", "developer minutes"),
    ("harness_minutes", "p90_harness_minutes", "harness minutes"),
)


# Under a PR that predates the oldest transcript with no known
# run: a lost transcript may have held its runs.
UNKNOWN_RUN_VALUES_LINE = (
    "  developer minutes unavailable, harness minutes unavailable, "
    "money unavailable"
)


def baseline_path(counts_path):
    return Path(counts_path).parent / BASELINE_FILE_NAME


def direct_runs(runs):
    """The runs that count toward a cap. The saved run values
    carry no inner-leg mark, so every saved run is direct."""
    return list(runs)


def skill_baseline(runs, p90_of):
    """p90_of(field, values) is the percentile to store."""
    runs = direct_runs(runs)
    baseline = {"direct_runs": len(runs)}
    for field, key, _ in MINUTE_MEASURES:
        values = [run[field] for run in runs if run.get(field) is not None]
        baseline[key] = p90_of(field, values) if values else None
    return baseline


def skill_baselines(run_values, skills, p90_of):
    """The baseline of every skill in skills, one that has no
    saved run included."""
    saved_runs = [
        run for pr_runs in run_values.values() for run in pr_runs.values()
    ]
    return {
        skill: skill_baseline(
            [run for run in saved_runs if run.get("skill") == skill], p90_of
        )
        for skill in skills
    }


def first_timestamp(path):
    for record in usage_report_core.iter_records(path):
        moment = usage_report_core.parse_ts(record.get("timestamp"))
        if moment is not None:
            return moment
    return None


def oldest_transcript_date(paths):
    """The UTC date (YYYY-MM-DD) of the earliest first-record
    timestamp among paths; None when none carries one."""
    moments = [first_timestamp(path) for path in paths]
    moments = [moment for moment in moments if moment is not None]
    if not moments:
        return None
    oldest = datetime.fromtimestamp(min(moments), timezone.utc)
    return oldest.strftime("%Y-%m-%d")


def min_author_epoch(commit_pages):
    """The earliest commit author date among the PR's commit
    pages, as epoch seconds; None when no commit carries one."""
    epochs = [
        usage_report_core.parse_ts(commit["commit"]["author"]["date"])
        for page in commit_pages for commit in page]
    epochs = [epoch for epoch in epochs if epoch is not None]
    return min(epochs) if epochs else None


def read_baseline(path):
    """The baseline file's content; None when it is missing."""
    text = review_runs.learning_store().read_text_or_empty(path)
    return json.loads(text) if text else None


def write_baseline(path, *, oldest_date, skills):
    """Write the baseline, keeping the stored date once there
    is one, even after the oldest transcripts were pruned."""
    stored = read_baseline(path) or {}
    baseline = {DATE_KEY: stored.get(DATE_KEY) or oldest_date, "skills": skills}
    text = json.dumps(baseline, sort_keys=True, indent=2) + "\n"
    review_runs.learning_store().replace_whole_file(path, text)


def cap_run_counts(collected_caps, key_fields):
    """{skill: {renderer field: run count}} from the collected
    caps. key_fields maps a cap key to its renderer field.

    A run count is never a cap: it stays out of the caps the
    report compares runs with."""
    counts = {}
    for name, entry in collected_caps.items():
        declared = {
            key_fields[key.removesuffix(skill_caps.RUNS_SUFFIX)]: value
            for key, value in entry["caps"].items()
            if key.endswith(skill_caps.RUNS_SUFFIX)
        }
        if declared:
            counts[name] = declared
    return counts


def _plural_runs(count):
    return f"{count} run" + ("" if count == 1 else "s")


def _measure_text(label, p90, direct_runs_count, cap, cap_runs):
    if p90 is None:
        return f"{label} unavailable"
    text = f"{label} p90 {p90:g}"
    if direct_runs_count < RUN_COUNT_SHOWN_BELOW:
        text += f", {_plural_runs(direct_runs_count)}"
    if cap is None:
        return f"{text} (no cap)"
    cap_text = f"cap {cap:g}"
    if cap_runs is not None:
        cap_text += f", {_plural_runs(cap_runs)}"
    return f"{text} ({cap_text})"


def baseline_lines(baseline, caps, cap_runs):
    """One line per skill in the baseline, apart from the live
    per-period percentile lines. caps and cap_runs are keyed by
    skill, then by renderer field; None for baseline reads
    "unavailable"."""
    if baseline is None:
        return ["backfill baseline: unavailable"]
    lines = []
    for skill, entry in baseline["skills"].items():
        prefix = f"backfill baseline {skill}:"
        if entry["direct_runs"] == 0:
            lines.append(f"{prefix} no cap - 0 direct runs in the backfill")
            continue
        parts = [
            _measure_text(
                label,
                entry[key],
                entry["direct_runs"],
                caps.get(skill, {}).get(field),
                cap_runs.get(skill, {}).get(field),
            )
            for field, key, label in MINUTE_MEASURES
        ]
        lines.append(f"{prefix} " + ", ".join(parts))
    return lines
