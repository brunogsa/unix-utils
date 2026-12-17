import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics.mutmut_readback import main


@pytest.fixture
def mutmut_results(monkeypatch):
    data = SimpleNamespace(exit_code_by_key={})

    def load():
        data.exit_code_by_key = {
            "shop.checkout.x_total__mutmut_1": 0,
            "shop.checkout.x_total__mutmut_2": None,
            "shop.checkout.x_tax__mutmut_1": 0,
        }

    data.load = load
    source_data = Mock(return_value=data)
    diff = "@@ -1,2 +1,2 @@\n def total():\n-    return 100\n+    return 101\n"
    diff_reader = Mock(return_value=diff)
    monkeypatch.setitem(sys.modules, "mutmut.mutation.data", SimpleNamespace(SourceFileMutationData=source_data))
    statuses = {0: "survived", None: "not checked"}
    monkeypatch.setitem(sys.modules, "mutmut.stats", SimpleNamespace(status_by_exit_code=statuses))
    monkeypatch.setitem(sys.modules, "mutmut.mutation.diff_apply", SimpleNamespace(get_diff_for_mutant=diff_reader))
    return source_data, diff_reader


def test_reads_only_outcomes_for_requested_functions(mutmut_results, capsys):
    source_data, _ = mutmut_results

    main("shop/checkout.py", ["x_total"], [])

    source_data.assert_called_once_with(path=Path("shop/checkout.py"))
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        ["x_total", "survived", None],
        ["x_total", "not checked", None],
        ["x_total", None, None],
    ]


def test_reads_diffs_only_for_the_requested_statuses(mutmut_results, capsys):
    _, diff_reader = mutmut_results

    main("shop/checkout.py", ["x_total"], ["survived"])

    diff_reader.assert_called_once_with("shop.checkout.x_total__mutmut_1", path="shop/checkout.py")
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()][:2] == [
        ["x_total", "survived", "@@ -1,2 +1,2 @@\n def total():\n-    return 100\n+    return 101\n"],
        ["x_total", "not checked", None],
    ]


def test_marks_a_requested_function_complete_when_it_has_no_mutants(mutmut_results, capsys):
    main("shop/checkout.py", ["x_discount"], ["survived"])

    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [["x_discount", None, None]]
