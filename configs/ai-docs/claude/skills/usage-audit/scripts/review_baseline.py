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

BASELINE_FILE_NAME = "review-baseline.json"
DATE_KEY = "oldest_transcript_date"
PERCENTILE = 90

# (renderer field, baseline key, report label)
MINUTE_MEASURES = (
    ("developer_minutes", "p90_developer_minutes", "developer minutes"),
    ("harness_minutes", "p90_harness_minutes", "harness minutes"),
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
