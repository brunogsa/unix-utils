import runpy
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "pr-review-stamp.py"
STAMP = runpy.run_path(str(SCRIPT), run_name="pr-review-stamp")
SNAPSHOT = "1" * 40
REVIEWED = "2" * 40


def test_legacy_review_migrates_without_using_an_evidence_or_snapshot_commit():
    body = [
        f"Snapshot do PR: \x60{SNAPSHOT}\x60",
        f"- Claim · Commit: \x60{SNAPSHOT}\x60",
        "## Unreviewed commits",
        "",
        f"Reviewed commit: {REVIEWED}",
        "- follow-up",
        "<!-- linear-review-link -->",
        "<p><a href=\"https://example.org\">Review in Linear</a></p>",
    ]
    hidden, legacy = STAMP["review_metadata"](body)
    commit = STAMP["find_commit"](body, hidden, legacy)
    migrated = STAMP["render_body"](body, hidden, legacy, commit)

    assert commit == REVIEWED
    assert "Unreviewed commits" not in migrated
    assert "linear-review-link" in migrated
    assert f"<!-- quality-gate-reviewed-commit: {REVIEWED} -->" in migrated


def test_marker_inside_a_fenced_artifact_does_not_count_as_a_review():
    body = ["\x60\x60\x60text", f"<!-- quality-gate-reviewed-commit: {SNAPSHOT} -->", "\x60\x60\x60"]
    hidden, legacy = STAMP["review_metadata"](body)

    assert STAMP["find_commit"](body, hidden, legacy) is None
