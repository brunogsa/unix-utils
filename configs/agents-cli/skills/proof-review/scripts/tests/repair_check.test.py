import json
import subprocess
import sys
from pathlib import Path

import pytest

RUNNER = Path(__file__).resolve().parents[1] / "run-check-once.py"
EXCEPTION = "A permanent test would require keeping a retired database online."
GAP = {"unproved": "Migration ordering", "reason": "Only the full suite starts both databases."}


def select(tmp_path, **fields):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"id": "R1", "revision": "abc123", **fields}))
    return subprocess.run(
        [sys.executable, str(RUNNER), "--choose-repair", str(plan), "R1", "abc123"],
        capture_output=True, text=True, check=False,
    )


@pytest.mark.parametrize(
    "kind, candidates",
    [
        ("existing", {"focused": ["pytest", "-k", "migration"], "existing": ["pytest", "test_order.py"]}),
        ("focused", {"regression": ["pytest", "test_upgrade.py"], "focused": ["pytest", "-k", "migration"]}),
        ("regression", {"temporary": ["python3", "probe.py"], "regression": ["pytest", "test_upgrade.py"]}),
        ("temporary", {"temporary": ["python3", "probe.py"]}),
        ("expensive", {}),
    ],
)
def test_selects_the_first_available_repair_check(tmp_path, kind, candidates):
    plan = {"expensive": ["pytest"], "gap": GAP, "exception": EXCEPTION, **candidates}

    result = select(tmp_path, **plan)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip()
    assert json.loads(result.stdout) == {"kind": kind, "argv": plan[kind]}


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"temporary": ["python3", "probe.py"]}, id="missing-exception"),
        pytest.param({"temporary": ["python3", "probe.py"], "exception": " "}, id="blank-exception"),
        pytest.param({"expensive": ["pytest"]}, id="missing-gap"),
        pytest.param({"expensive": ["pytest"], "gap": {"reason": GAP["reason"]}}, id="missing-unproved"),
        pytest.param({"expensive": ["pytest"], "gap": {"unproved": GAP["unproved"]}}, id="missing-reason"),
        pytest.param({"expensive": ["pytest"], "gap": {**GAP, "unproved": " "}}, id="blank-unproved"),
        pytest.param({"expensive": ["pytest"], "gap": {**GAP, "reason": " "}}, id="blank-reason"),
        pytest.param({}, id="no-candidates"),
        pytest.param({"existing": []}, id="empty-command"),
        pytest.param({"existing": "pytest"}, id="shell-string"),
        pytest.param({"existing": ["pytest", 1]}, id="non-string-argument"),
        pytest.param({"existing": ["pytest"], "revision": "def456"}, id="stale-revision"),
        pytest.param({"existing": ["pytest"], "id": "R2"}, id="another-finding"),
    ],
)
def test_holds_incomplete_or_unrelated_repair_plans_with_a_diagnostic(tmp_path, fields):
    result = select(tmp_path, **fields)

    assert result.returncode == 125
    assert result.stderr.strip()
