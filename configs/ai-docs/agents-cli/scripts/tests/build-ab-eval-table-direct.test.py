import importlib.util
import json
from fractions import Fraction
from pathlib import Path

import pytest


@pytest.fixture
def table_builder():
    script = Path(__file__).resolve().parents[1] / "build-ab-eval-table.py"
    spec = importlib.util.spec_from_file_location("build-ab-eval-table", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_scored_pack(root, name, top_down_label):
    pack = root / name
    pack.mkdir()
    top_down = {
        "coverage": 0.9, "loyalty": 0.8, "important": 1, "nit": 3,
        "comprehension_correct": 8, "comprehension_total": 10,
        "readers": [{"tokens": 800, "tool_calls": 4}, {"tokens": 1000, "tool_calls": 6}],
    }
    bottom_up = {
        **top_down, "coverage": 0.7, "loyalty": 0.6,
        "readers": [{"tokens": 1000, "tool_calls": 7}, {"tokens": 1200, "tool_calls": 9}],
    }
    bottom_up_label = "Y" if top_down_label == "X" else "X"
    key = {
        "labels": {
            top_down_label: {"mode": "top-down"}, bottom_up_label: {"mode": "bottom-up"},
        },
        "cost": {"top-down": {"total": 12.5}, "bottom-up": {"total": 10}},
    }
    (pack / "key.json").write_text(json.dumps(key))
    (pack / "scores.json").write_text(json.dumps({top_down_label: top_down, bottom_up_label: bottom_up}))
    return pack


@pytest.mark.parametrize(
    ("top_down", "bottom_up", "lower_wins", "expected"),
    [
        ([2, 2], [2, 2], False, "tie"),
        ([1, 3], [3, 3], False, "tie"),
        ([1, 3], [4, 4], False, "bottom-up"),
        ([1, 3], [4, 4], True, "top-down"),
        ([5, 5], [2, 4], False, "top-down"),
    ],
)
def test_cell_call_uses_the_wider_spread_and_correct_direction(table_builder, top_down, bottom_up, lower_wins, expected):
    assert table_builder.get_call(top_down, bottom_up, lower_wins) == expected


@pytest.mark.parametrize(("phase", "outcome"), [("pilot", "opt-in"), ("full", "promote")])
def test_report_unblinds_swapped_labels_and_applies_phase_rule(table_builder, tmp_path, capsys, phase, outcome):
    packs = [
        write_scored_pack(tmp_path, "contract-merge-p2", "Y"),
        write_scored_pack(tmp_path, "contract-merge-p1", "X"),
    ]

    assert table_builder.main(["--phase", phase, *(str(pack) for pack in packs)]) == 0

    output = capsys.readouterr()
    assert not output.err
    assert output.out.index("| contract-merge | 1 |") < output.out.index("| contract-merge | 2 |")
    assert "| contract-merge | 2 | 0.9 | 0.8 | 1 | 3 | 8/10 | 900 | 5 | $12.50 |" in output.out
    assert "| contract-merge | coverage | 0.9 | 0 | 0.7 | 0 | top-down |" in output.out
    assert "| contract-merge | accuracy | 0.8 | 0 | 0.8 | 0 | top-down |" in output.out
    assert output.out.splitlines()[-1].startswith(f"outcome: {outcome} -")


@pytest.mark.parametrize(
    ("calls", "top_cost", "expected"),
    [
        (["tie"] * 4, Fraction(15, 2), "opt-in"),
        (["tie"] * 4, Fraction(751, 100), "retire"),
        (["top-down", "top-down", "tie", "tie"], Fraction(25, 2), "promote"),
        (["top-down", "top-down", "tie", "tie"], Fraction(1251, 100), "opt-in"),
        (["top-down", "top-down", "bottom-up", "tie"], Fraction(10), "opt-in"),
        (["top-down", "tie", "tie", "tie"], Fraction(10), "opt-in"),
    ],
)
def test_full_phase_outcome_enforces_exact_cost_and_quality_boundaries(table_builder, calls, top_cost, expected):
    fixture_calls = {"contract-merge": dict(zip(("coverage", "loyalty", "important", "accuracy"), calls))}
    mean_costs = {"top-down": top_cost, "bottom-up": Fraction(10)}

    assert table_builder.get_outcome("full", fixture_calls, mean_costs).startswith(f"outcome: {expected} -")


@pytest.mark.parametrize(
    ("file_name", "contents", "diagnostic"),
    [
        ("key.json", "{broken", "key.json is not valid JSON"),
        ("scores.json", "{}", "lacks a field the table needs"),
        ("key.json", '{"labels":{"X":{"mode":"top-down"},"Y":{"mode":"top-down"}}}', "must map one label to each"),
        ("key.json", '{"labels":{"X":{"mode":"top-down"},"Y":{"mode":"bottom-up"}},"cost":{"top-down":null}}',
         "has no cost for top-down"),
    ],
)
def test_report_refuses_malformed_pack_data(table_builder, tmp_path, file_name, contents, diagnostic):
    pack = write_scored_pack(tmp_path, "widget-p1", "X")
    (pack / file_name).write_text(contents)

    with pytest.raises(table_builder.RefusalError, match=diagnostic):
        table_builder.read_pack(pack)


def test_report_requires_two_runs_per_fixture_and_the_full_fixture(table_builder, tmp_path):
    first = write_scored_pack(tmp_path, "widget-p1", "X")
    with pytest.raises(table_builder.RefusalError, match="at least 2 runs; got 1"):
        table_builder.build_report("pilot", [first])
    second = write_scored_pack(tmp_path, "widget-p2", "Y")
    with pytest.raises(table_builder.RefusalError, match="phase full needs the contract-merge fixture"):
        table_builder.build_report("full", [first, second])
