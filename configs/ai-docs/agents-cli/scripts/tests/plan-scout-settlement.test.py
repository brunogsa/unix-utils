"""Exercise the settlement planner against exported Scouts and a merged verdict."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "plan-scout-settlement.py"


def scout(number, description="Snapshot details."):
    return f"## #{number} [Scout][Recommended] Scout {number}\n\n{description}\n"


def run_settlement(tmp_path, *inputs):
    paths = []
    for number, content in enumerate(inputs):
        path = tmp_path / f"input-{number}.md"
        path.write_text(content, encoding="utf-8")
        paths.append(str(path))
    return subprocess.run(
        [sys.executable, str(SCRIPT), *paths],
        capture_output=True,
        text=True,
    )


def test_should_settle_only_unchanged_in_goal_scouts_with_retained_findings_or_fix_evidence(tmp_path):
    original = "\n".join(scout(number) for number in range(1, 7))
    current = "\n".join(
        scout(number, "New task details.") if number == 5 else scout(number)
        for number in range(1, 7)
    )
    classification = (
        "#1 - in-goal - Still reproduces\n"
        "#2 - in-goal - Dropped at confirmation\n"
        "#3 - in-goal - No retained finding\n"
        "#4 - in-goal, already fixed - app.py:42 shows the correction\n"
        "#5 - in-goal - Task changed after classification\n"
        "#6 - off-goal - Unrelated work\n"
    )
    verdict = (
        "## Findings\n"
        "### 1. 🟡 [Recommended][scout] Retained\n"
        "**Scout task**: #1\n"
        "```md\n**Scout task**: #3\n```\n"
        "### 2. 🟡 [Recommended][scout] Removed\n"
        "**Scout task**: #2\n"
        "### 3. 🟡 [Recommended][scout] Changed\n"
        "**Scout task**: #5\n"
        "## Dropped\n"
        "- Removed - app.py:1 - dropped by the confirmation pass\n"
    )

    completed = run_settlement(tmp_path, original, current, classification, verdict)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.splitlines() == [
        "#1 - deleted - retained finding carries the Scout task ID",
        "#2 - kept - no retained finding carries the Scout task ID",
        "#3 - kept - no retained finding carries the Scout task ID",
        "#4 - completed - app.py:42 shows the correction",
        "#5 - kept - live pending task differs from the snapshot",
        "#6 - off-goal - Unrelated work",
    ]


def test_should_abort_without_actions_when_classification_names_an_unknown_scout(tmp_path):
    completed = run_settlement(
        tmp_path,
        scout(1),
        scout(1),
        "#2 - in-goal, already fixed - app.py:42 shows the correction\n",
        "## Findings\n",
    )

    assert completed.returncode == 1
    assert "absent from the snapshot" in completed.stderr
    assert completed.stdout == ""
