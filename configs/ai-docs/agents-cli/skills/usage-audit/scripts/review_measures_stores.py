"""Store reader for the review-skill measures report.

read_stores is the one function of the report that reads
files: it builds the renderer's inputs (PrRecord, SkillRun and
Gaps values) from the stores. The value types live here, beside
the reader that builds them, and review_measures_report
re-exports them for its callers.
"""

import importlib
import importlib.util
import sys
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path

# A caller that loads this file by path has no sibling folder on
# sys.path, so add it before the sibling imports.
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

review_runs = importlib.import_module("review_runs")

sys.path.insert(0, str(review_runs.STORE_SCRIPTS))

learning_store = importlib.import_module("learning_store")
skill_caps = importlib.import_module("skill_caps")
review_baseline = importlib.import_module("review_baseline")
review_stage_keep_rule = importlib.import_module("review_stage_keep_rule")
review_verdict_counts = importlib.import_module("review_verdict_counts")
review_store_invalid = importlib.import_module("review_store_invalid")

CAPTURE_SCRIPT_NAME = "capture-review-measures.py"

# Frontmatter cap key -> the renderer's caps key.
CAP_KEY_FIELDS = {
    skill_caps.USD_CAP_KEY: "money_usd",
    "cap-developer-minutes": "developer_minutes",
    "cap-harness-minutes": "harness_minutes",
}

PrRecord = namedtuple(
    "PrRecord",
    [
        "pr_id",
        "merged_at",
        "escapes",
        "style_suggestions",
        "invalid_suggestions",
        "unreviewed_code_bugs",
        "runs",
        "skill_escapes",
        "no_review_run",
        "session_escapes",
        "min_author_date",
        "first_handled_date",
        "lost",
        "skill_findings",
        "classifier_version",
        "invalid_by_skill",
        "important_findings",
        "recommended_findings",
    ],
    defaults=[None] * 11,
)

SkillRun = namedtuple(
    "SkillRun",
    [
        "skill",
        "developer_minutes",
        "harness_minutes",
        "money_usd",
        "ended_at",
        "submitted_at",
        "extra_run_yield",
    ],
    defaults=[None, None, None],
)

Gaps = namedtuple(
    "Gaps",
    [
        "unlinked_runs",
        "oldest_transcript",
        "invalid_ship_date",
        "last_success",
        "baseline",
        "cap_runs",
        "stages",
        "as_of",
    ],
    defaults=[None, None, None, None, None, None, None, None],
)

StoreInputs = namedtuple("StoreInputs", ["records", "caps", "pointers", "gaps"])


def _capture_module():
    spec = importlib.util.spec_from_file_location(
        "capture_review_measures", SCRIPTS_DIR / CAPTURE_SCRIPT_NAME
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_report_caps(collected_caps):
    """Caps by renderer key; a skill with none is left out."""
    caps = {}
    for name, entry in collected_caps.items():
        declared = {
            CAP_KEY_FIELDS[key]: value
            for key, value in entry["caps"].items()
            if key in CAP_KEY_FIELDS
        }
        if declared:
            caps[name] = declared
    return caps


def _saved_runs(run_values, pr_url):
    """The PR's saved runs; a run without money has None."""
    return [
        SkillRun(
            skill=saved["skill"],
            developer_minutes=saved.get("developer_minutes"),
            harness_minutes=saved.get("harness_minutes"),
            money_usd=saved.get("money_usd"),
            ended_at=(
                None
                if saved.get("end") is None
                else datetime.fromtimestamp(saved["end"], timezone.utc)
            ),
            extra_run_yield=saved.get("extra_run_yield"),
        )
        for saved in run_values.get(pr_url, {}).values()
    ]


def _read_pointers_or_none(pointers_folder):
    """None for a missing pointers file, so ids show opaque."""
    path = Path(pointers_folder) / learning_store.POINTERS_FILE_NAME
    return learning_store.read_pointers(path) if path.exists() else None


def _stored_pr_record(pr_id, stored, runs, invalid_by_skill):
    """The PR's record from its counts entry, its saved runs,
    and its {skill: invalid suggestions} (None when
    unavailable)."""
    return PrRecord(
        pr_id=pr_id,
        merged_at=stored.get("merged_at"),
        escapes=stored.get("escapes"),
        style_suggestions=stored.get("style_suggestions"),
        invalid_suggestions=(
            None if invalid_by_skill is None
            else sum(invalid_by_skill.values())),
        unreviewed_code_bugs=stored.get("unreviewed_code_bugs"),
        skill_escapes=stored.get("skill_escapes"),
        no_review_run=stored.get("no_review_run"),
        runs=runs,
        lost=stored.get("lost"),
        min_author_date=stored.get("min_author_at"),
        skill_findings=review_verdict_counts.read_skill_findings(stored),
        classifier_version=stored.get("classifier_version"),
        invalid_by_skill=invalid_by_skill,
        important_findings=stored.get("important_findings"),
        recommended_findings=stored.get("recommended_findings"),
    )


def read_stores(stores, caps_roots):
    """Read the stores into the renderer's inputs.

    stores is a capture-review-measures Stores value. Only what
    the stores hold is read, so a deleted transcript changes
    nothing. A PR's invalid suggestions, per review skill, are
    counted from the INVALID outcome records of the learning
    folder stores.learning_folder; with no folder, or no record
    of the PR, they stay None. A measure the counts file does
    not carry (in-session-correction escapes, and the style
    suggestions and unreviewed-code bugs of a PR saved before
    those were stored) stays None and renders
    "unavailable". Per-skill escapes are read from the counts
    value skill_escapes, and a run's money from the saved run
    value money_usd, each only when the store holds it; without
    it, escapes and money stay None and render "unavailable".

    Each record's min_author_date is its counts value
    min_author_at, and the oldest transcript date is the
    baseline file's. No store holds the unlinked runs or the
    INVALID ship date, so they stay None: unlinked runs render
    "unavailable" and the INVALID date rule does not apply.

    The shipped stages come from the stages file beside the
    counts file (none when it is missing), and as_of is the
    time of this read.
    """
    counts = learning_store.read_counts(stores.counts_path)
    pointers = _read_pointers_or_none(stores.pointers_folder)
    run_values = review_runs.read_run_values(
        Path(stores.run_values_folder) / review_runs.RUN_VALUES_FILE_NAME
    )
    invalid_by_pr = review_store_invalid.read_invalid_by_pr(
        stores.learning_folder)
    records = []
    for pr_id, stored in counts.items():
        pr_url = (pointers or {}).get(pr_id, {}).get("pr_url")
        records.append(_stored_pr_record(
            pr_id, stored, _saved_runs(run_values, pr_url),
            review_store_invalid.invalid_for_pr(invalid_by_pr, pr_url)))
    last_success = _capture_module().read_last_success(stores.pointers_folder)
    collected_caps = skill_caps.collect_caps(caps_roots)
    baseline = review_baseline.read_baseline(
        review_baseline.baseline_path(stores.counts_path)
    )
    return StoreInputs(
        records,
        _read_report_caps(collected_caps),
        pointers,
        Gaps(
            stages=review_stage_keep_rule.read_stages(
                review_stage_keep_rule.stages_path(stores.counts_path)
            ),
            as_of=datetime.now(timezone.utc),
            oldest_transcript=(baseline or {}).get(review_baseline.DATE_KEY),
            last_success=last_success,
            baseline=baseline,
            cap_runs=review_baseline.cap_run_counts(
                collected_caps, CAP_KEY_FIELDS
            ),
        ),
    )
