"""run_measure: a measure subprocess in a test never waits
on, or fails from, this machine's live load."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest

import quality_metrics_support as support

STRICT_MEMORY_FLOOR = {"HEADROOM_MIN_FREE_MEM_MB": "999999999"}
PRINT_HEADROOM_FLOORS = (
    "import json, os\n"
    "print(json.dumps({name: value for name, value in os.environ.items()"
    " if name.startswith('HEADROOM_MIN_FREE_')}))\n"
)


@pytest.mark.parametrize("passed_environment", [
    pytest.param(None, id="inherited from the shell"),
    pytest.param({**os.environ, **STRICT_MEMORY_FLOOR}, id="passed by the test"),
])
def test_measure_subprocess_gets_zero_headroom_floors_even_when_a_strict_floor_is_set(
    tmp_path, monkeypatch, passed_environment
):
    script = tmp_path / "print-headroom-floors.py"
    script.write_text(PRINT_HEADROOM_FLOORS)
    monkeypatch.setattr(support, "MEASURE_SCRIPT", script)
    for name, value in STRICT_MEMORY_FLOOR.items():
        monkeypatch.setitem(support.GIT_ENV, name, value)

    result = support.run_measure(tmp_path, tmp_path / "quality-metrics.yaml", env=passed_environment)

    assert json.loads(result.stdout) == {
        "HEADROOM_MIN_FREE_CPU_PCT": "0",
        "HEADROOM_MIN_FREE_MEM_MB": "0",
        "HEADROOM_MIN_FREE_DISK_MB": "0",
    }


@pytest.mark.parametrize("mode", ["stats", "pricing.x_total__mutmut_1"])
def test_measure_subprocess_drops_only_parent_mutation_statistics_mode(tmp_path, monkeypatch, mode):
    script = tmp_path / "print-mutation-mode.py"
    script.write_text("import os\nprint(os.environ.get('MUTANT_UNDER_TEST', ''))\n")
    monkeypatch.setattr(support, "MEASURE_SCRIPT", script)
    monkeypatch.setitem(support.GIT_ENV, "MUTANT_UNDER_TEST", mode)

    result = support.run_measure(tmp_path, tmp_path / "quality-metrics.yaml")

    assert result.returncode == 0
    assert result.stdout.strip() == ("" if mode == "stats" else mode)
