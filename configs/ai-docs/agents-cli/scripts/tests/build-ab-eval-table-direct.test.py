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
        ([Fraction(3, 2)] * 2, [1, 1], True, "bottom-up"),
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
    lines = output.out.splitlines()
    assert lines[0].startswith("| fixture | run | top-down coverage |")
    assert lines[1] == "| " + " | ".join(["---"] * 18) + " |"
    assert "| fixture | measure | top-down mean | top-down spread | bottom-up mean | bottom-up spread | call |" in lines
    assert lines.count("") == 2
    assert output.out.splitlines()[-1].startswith(f"outcome: {outcome} -")
    if phase == "full":
        assert "mean cost per run: top-down $12.50, bottom-up $10.00" in lines[-1]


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

    outcome = table_builder.get_outcome("full", fixture_calls, mean_costs)
    assert outcome.startswith(f"outcome: {expected} -")
    if expected == "retire" or all(call == "tie" for call in calls) or calls[:2] == ["top-down"] * 2 and "bottom-up" not in calls:
        assert f"mean cost per run: top-down ${float(top_cost):.2f}, bottom-up $10.00" in outcome


@pytest.mark.parametrize(
    ("file_name", "contents", "diagnostic"),
    [
        ("key.json", "{broken", "key.json is not valid JSON"),
        ("scores.json", "{}", "lacks a field the table needs"),
        ("key.json", '{"labels":{"X":{"mode":"top-down"},"Y":{"mode":"top-down"}}}', "must map one label to each of top-down, bottom-up"),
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


@pytest.mark.parametrize(
    ("args", "diagnostic"),
    [
        ([], "Expected --phase pilot|full and at least one pack directory. See --help."),
        (["--phase", "preview", "widget-p1"], "--phase must be pilot or full; got 'preview'. See --help."),
        (["--phase", "pilot", "widget"], "widget: a pack directory must be named <fixture>-p<run>"),
    ],
)
def test_cli_refusal_reports_exact_diagnostic_to_stderr(table_builder, capsys, args, diagnostic):
    assert table_builder.main(args) == 1
    output = capsys.readouterr()
    assert not output.out
    assert output.err == diagnostic + "\n"


def test_cli_accepts_help_and_one_pack_argument_without_syntax_refusal(table_builder, capsys, tmp_path):
    assert table_builder.main(["--help"]) == 0
    assert "Usage:" in capsys.readouterr().out
    pack = tmp_path / "widget-p1"
    pack.mkdir()
    assert table_builder.main(["--phase", "pilot", str(pack)]) == 1
    output = capsys.readouterr()
    assert not output.out
    assert output.err == f"widget-p1: key.json is missing at {pack / 'key.json'}\n"


def test_quality_calls_prefer_fewer_findings_and_use_tokens_only_to_break_accuracy_ties(table_builder, tmp_path):
    first = write_scored_pack(tmp_path, "widget-p1", "X")
    second = write_scored_pack(tmp_path, "widget-p2", "X")
    for pack in (first, second):
        path = pack / "scores.json"
        scores = json.loads(path.read_text())
        scores["Y"]["important"] = 2
        scores["Y"]["comprehension_correct"] = 9
        scores["Y"]["loyalty"] = scores["X"]["loyalty"]
        path.write_text(json.dumps(scores))
    packs = [table_builder.read_pack(pack) for pack in (first, second)]

    assert table_builder.get_measure_call(packs, "important") == "top-down"
    assert table_builder.get_measure_call(packs, "accuracy") == "bottom-up"
    assert table_builder.get_measure_call(packs, "loyalty") == "tie"


def test_multi_fixture_diagnostics_name_each_fixture(table_builder):
    wins = dict.fromkeys(("coverage", "loyalty", "important", "accuracy"), "top-down")
    ties = dict.fromkeys(wins, "tie")
    costs = {"top-down": Fraction(10), "bottom-up": Fraction(10)}
    assert "in alpha, beta, so retire fails" in table_builder.get_outcome("pilot", {"alpha": wins, "beta": wins}, costs)
    assert "fails in alpha, beta" in table_builder.get_outcome("full", {"alpha": ties, "beta": ties, "gamma": wins}, costs)
    packs = [{"fixture": fixture, "run": run} for fixture in ("alpha", "beta") for run in (1, 2)]
    with pytest.raises(table_builder.RefusalError, match="phase full needs the contract-merge fixture; got alpha, beta"):
        table_builder.get_packs_by_fixture(packs, "full")
