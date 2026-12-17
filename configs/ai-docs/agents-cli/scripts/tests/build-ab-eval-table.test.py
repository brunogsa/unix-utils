"""Tests for scripts/build-ab-eval-table.py, which unblinds a phase of
scored A/B eval packs, prints the per-pack and per-cell Markdown tables,
and applies the protocol's decision rule
(skills/implement/references/top-down-ab-eval.md, "Decision rule").

Each test writes pack folders named <fixture>-p<run> under tmp_path,
each holding a key.json in the shape build-ab-eval-pack.py writes and a
scores.json in the shape record-ab-eval-scores.py writes, then runs the
script in a subprocess with an explicit environment allowlist.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "build-ab-eval-table.py"
TOP_DOWN = "top-down"
BOTTOM_UP = "bottom-up"
PILOT_FIXTURES = ("widget", "one-pr-flow")
FULL_FIXTURES = ("widget", "one-pr-flow", "contract-merge")
PILOT_RUNS = 2
FULL_RUNS = 3
OUTCOME_PREFIX = "outcome:"


@pytest.fixture
def environment(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    environment = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(home)}
    if "COVERAGE_PROCESS_CONFIG" in os.environ:
        environment["COVERAGE_PROCESS_CONFIG"] = os.environ["COVERAGE_PROCESS_CONFIG"]
    return environment


def mode_run(review_scores, comprehension=(7, 9), tokens=(50000, 50000), cost=12.0, tool_calls=(30, 30)):
    correct, total = comprehension
    return {
        "coverage": review_scores["coverage"], "loyalty": review_scores["loyalty"],
        "important": review_scores["important"], "nit": review_scores.get("nit", 0),
        "comprehension_correct": correct, "comprehension_total": total,
        "tokens": tokens, "tool_calls": tool_calls, "cost": cost,
    }


def get_label_scores(run):
    return {
        "coverage": run["coverage"], "loyalty": run["loyalty"],
        "important": run["important"], "nit": run["nit"],
        "comprehension_correct": run["comprehension_correct"],
        "comprehension_total": run["comprehension_total"],
        "readers": [
            {"tokens": tokens, "tool_calls": tool_calls}
            for tokens, tool_calls in zip(run["tokens"], run["tool_calls"])
        ],
    }


def get_cost_fields(total):
    return {
        "total": total, "main_cost": round(total * 0.4, 2), "subagent_cost": round(total * 0.6, 2),
        "session_hours": 1.75, "compactions": 0,
    }


def write_pack(root, name, top_down_run, bottom_up_run, modes_by_label=None):
    pack = root / name
    pack.mkdir(parents=True)
    runs_by_mode = {TOP_DOWN: top_down_run, BOTTOM_UP: bottom_up_run}
    modes_by_label = modes_by_label or {"X": TOP_DOWN, "Y": BOTTOM_UP}
    key = {
        "seed": 7,
        "base": "3f9c2a1",
        "spec": "/home/ana/specs/spec_widget-export.md",
        "labels": {
            label: {"mode": mode, "branch": f"ab/{name}/{mode}"}
            for label, mode in modes_by_label.items()
        },
        "cost": {
            mode: None if run["cost"] is None else get_cost_fields(run["cost"])
            for mode, run in runs_by_mode.items()
        },
    }
    scores = {label: get_label_scores(runs_by_mode[mode]) for label, mode in modes_by_label.items()}
    (pack / "key.json").write_text(json.dumps(key, indent=2) + "\n")
    (pack / "scores.json").write_text(json.dumps(scores, indent=2) + "\n")
    return pack


def write_packs(root, runs_by_fixture):
    """Write one pack per (top-down run, bottom-up run) pair, alternating
    which label top-down gets so the key mapping is always exercised."""
    packs = []
    for fixture, run_pairs in runs_by_fixture.items():
        for run_number, (top_down_run, bottom_up_run) in enumerate(run_pairs, start=1):
            top_down_label, bottom_up_label = ("X", "Y") if run_number % 2 else ("Y", "X")
            packs.append(write_pack(
                root, f"{fixture}-p{run_number}", top_down_run, bottom_up_run,
                modes_by_label={top_down_label: TOP_DOWN, bottom_up_label: BOTTOM_UP},
            ))
    return packs


def repeat_runs(top_down_run, bottom_up_run, count):
    return [(top_down_run, bottom_up_run)] * count


def run_table(environment, phase, packs):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--phase", phase, *(str(pack) for pack in packs)],
        env=environment, capture_output=True, text=True,
    )


def get_cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def read_markdown_table(stdout, second_column):
    """Return the rows, as dicts keyed by header, of the table whose
    second header cell is second_column ("run" or "measure")."""
    lines = stdout.splitlines()
    header_indexes = [
        index for index, line in enumerate(lines)
        if line.startswith("|") and get_cells(line)[1:2] == [second_column]
    ]
    assert header_indexes, f"no table whose second column is '{second_column}' in stdout:\n{stdout}"
    header_index = header_indexes[0]
    headers = get_cells(lines[header_index])
    rows = []
    for line in lines[header_index + 2:]:
        if not line.startswith("|"):
            break
        rows.append(dict(zip(headers, get_cells(line))))
    return rows


def find_pack_row(stdout, fixture, run):
    rows = read_markdown_table(stdout, "run")
    matching_rows = [row for row in rows if row["fixture"] == fixture and row["run"] == run]
    assert len(matching_rows) == 1, f"expected one pack row for {fixture} run {run}, got {matching_rows}"
    return matching_rows[0]


def find_cell_row(stdout, fixture, measure):
    rows = read_markdown_table(stdout, "measure")
    matching_rows = [row for row in rows if row["fixture"] == fixture and row["measure"] == measure]
    assert len(matching_rows) == 1, f"expected one cell row for {fixture} {measure}, got {matching_rows}"
    return matching_rows[0]


def read_outcome(stdout):
    outcome_lines = [line for line in stdout.splitlines() if line.startswith(OUTCOME_PREFIX)]
    assert len(outcome_lines) == 1, f"expected exactly one outcome line, got {outcome_lines}"
    return outcome_lines[0]


def to_number(cell):
    return float(cell.removeprefix("$"))


EVEN_RUN = mode_run({"coverage": 2, "loyalty": 2, "important": 1})


class TestPackRows:
    def test_prints_each_labels_scores_and_cost_under_the_mode_the_key_maps_it_to(self, tmp_path, environment):
        top_down_run = mode_run(
            {"coverage": 3, "loyalty": 1, "important": 2, "nit": 4},
            comprehension=(7, 9), tokens=(48213, 51907), tool_calls=(37, 42), cost=14.2,
        )
        bottom_up_run = mode_run(
            {"coverage": 1, "loyalty": 3, "important": 0, "nit": 1},
            comprehension=(5, 8), tokens=(39554, 61022), tool_calls=(28, 49), cost=9.85,
        )
        packs = [write_pack(tmp_path, "widget-p1", top_down_run, bottom_up_run,
                            modes_by_label={"X": BOTTOM_UP, "Y": TOP_DOWN})]
        packs.append(write_pack(tmp_path, "widget-p2", EVEN_RUN, EVEN_RUN))
        packs += write_packs(tmp_path, {"one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS)})

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        row = find_pack_row(result.stdout, "widget", "1")
        assert {column: row[f"{TOP_DOWN} {column}"] for column in ("coverage", "loyalty", "important", "nit", "accuracy")} == {
            "coverage": "3", "loyalty": "1", "important": "2", "nit": "4", "accuracy": "7/9",
        }
        assert {column: row[f"{BOTTOM_UP} {column}"] for column in ("coverage", "loyalty", "important", "nit", "accuracy")} == {
            "coverage": "1", "loyalty": "3", "important": "0", "nit": "1", "accuracy": "5/8",
        }
        assert to_number(row[f"{TOP_DOWN} reader tokens"]) == pytest.approx(50060)
        assert to_number(row[f"{TOP_DOWN} tool calls"]) == pytest.approx(39.5)
        assert to_number(row[f"{TOP_DOWN} cost"]) == pytest.approx(14.2)
        assert to_number(row[f"{BOTTOM_UP} reader tokens"]) == pytest.approx(50288)
        assert to_number(row[f"{BOTTOM_UP} tool calls"]) == pytest.approx(38.5)
        assert to_number(row[f"{BOTTOM_UP} cost"]) == pytest.approx(9.85)

    def test_reads_a_hyphenated_fixture_name_and_its_run_number_from_the_pack_folder_name(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        pack_rows = read_markdown_table(result.stdout, "run")
        assert sorted((row["fixture"], row["run"]) for row in pack_rows) == [
            ("one-pr-flow", "1"), ("one-pr-flow", "2"), ("widget", "1"), ("widget", "2"),
        ]


class TestCellCalls:
    def test_prints_each_cells_mean_and_spread_per_quality_measure(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": [
                (mode_run({"coverage": 3, "loyalty": 2, "important": 0}, comprehension=(7, 9)),
                 mode_run({"coverage": 2, "loyalty": 2, "important": 4}, comprehension=(6, 9))),
                (mode_run({"coverage": 1, "loyalty": 2, "important": 1}, comprehension=(5, 9)),
                 mode_run({"coverage": 2, "loyalty": 2, "important": 1}, comprehension=(6, 9))),
            ],
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        coverage = find_cell_row(result.stdout, "widget", "coverage")
        important = find_cell_row(result.stdout, "widget", "important")
        accuracy = find_cell_row(result.stdout, "widget", "accuracy")
        assert [to_number(coverage[column]) for column in (
            f"{TOP_DOWN} mean", f"{TOP_DOWN} spread", f"{BOTTOM_UP} mean", f"{BOTTOM_UP} spread",
        )] == pytest.approx([2, 2, 2, 0])
        assert [to_number(important[column]) for column in (
            f"{TOP_DOWN} mean", f"{TOP_DOWN} spread", f"{BOTTOM_UP} mean", f"{BOTTOM_UP} spread",
        )] == pytest.approx([0.5, 1, 2.5, 3])
        assert [to_number(accuracy[column]) for column in (
            f"{TOP_DOWN} mean", f"{TOP_DOWN} spread", f"{BOTTOM_UP} mean", f"{BOTTOM_UP} spread",
        )] == pytest.approx([6 / 9, 2 / 9, 6 / 9, 0], abs=0.01)

    @pytest.mark.parametrize("measure", ["coverage", "loyalty"])
    def test_calls_the_higher_mean_the_winner_when_the_gap_equals_the_wider_cell_spread(
            self, tmp_path, environment, measure):
        top_down_runs = [mode_run({"coverage": 2, "loyalty": 2, measure: value, "important": 1}) for value in (3, 2)]
        bottom_up_runs = [mode_run({"coverage": 2, "loyalty": 2, measure: value, "important": 1}) for value in (1, 2)]
        packs = write_packs(tmp_path, {
            "widget": list(zip(top_down_runs, bottom_up_runs)),
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert find_cell_row(result.stdout, "widget", measure)["call"] == TOP_DOWN

    def test_calls_a_tie_when_the_gap_is_smaller_than_the_spread_of_only_one_cell(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": [
                (mode_run({"coverage": 3, "loyalty": 2, "important": 1}),
                 mode_run({"coverage": 1, "loyalty": 2, "important": 1})),
                (mode_run({"coverage": 1, "loyalty": 2, "important": 1}),
                 mode_run({"coverage": 1, "loyalty": 2, "important": 1})),
            ],
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert find_cell_row(result.stdout, "widget", "coverage")["call"] == "tie"

    def test_calls_the_mode_with_fewer_important_findings_the_winner(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": [
                (mode_run({"coverage": 2, "loyalty": 2, "important": 3}),
                 mode_run({"coverage": 2, "loyalty": 2, "important": 0})),
                (mode_run({"coverage": 2, "loyalty": 2, "important": 2}),
                 mode_run({"coverage": 2, "loyalty": 2, "important": 0})),
            ],
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert find_cell_row(result.stdout, "widget", "important")["call"] == BOTTOM_UP

    def test_calls_the_mode_whose_readers_answered_more_questions_correctly_the_accuracy_winner(
            self, tmp_path, environment):
        top_down_run = mode_run(
            {"coverage": 2, "loyalty": 2, "important": 1}, comprehension=(8, 9), tokens=(70000, 70000),
        )
        bottom_up_run = mode_run(
            {"coverage": 2, "loyalty": 2, "important": 1}, comprehension=(5, 9), tokens=(40000, 40000),
        )
        packs = write_packs(tmp_path, {
            "widget": repeat_runs(top_down_run, bottom_up_run, PILOT_RUNS),
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert find_cell_row(result.stdout, "widget", "accuracy")["call"] == TOP_DOWN

    def test_calls_the_mode_whose_readers_spent_fewer_tokens_the_accuracy_winner_when_accuracy_ties(
            self, tmp_path, environment):
        top_down_run = mode_run(
            {"coverage": 2, "loyalty": 2, "important": 1}, comprehension=(7, 9), tokens=(60000, 62000),
        )
        bottom_up_run = mode_run(
            {"coverage": 2, "loyalty": 2, "important": 1}, comprehension=(7, 9), tokens=(41000, 39000),
        )
        packs = write_packs(tmp_path, {
            "widget": repeat_runs(top_down_run, bottom_up_run, PILOT_RUNS),
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert find_cell_row(result.stdout, "widget", "accuracy")["call"] == BOTTOM_UP


BOTTOM_UP_BETTER = mode_run({"coverage": 3, "loyalty": 3, "important": 0}, comprehension=(8, 9))
TOP_DOWN_WORSE = mode_run({"coverage": 2, "loyalty": 3, "important": 2}, comprehension=(8, 9))
TOP_DOWN_BETTER = mode_run({"coverage": 3, "loyalty": 3, "important": 1}, comprehension=(7, 9))
BOTTOM_UP_WORSE = mode_run({"coverage": 1, "loyalty": 1, "important": 1}, comprehension=(7, 9))


def with_cost(run, cost):
    return {**run, "cost": cost}


class TestPilotOutcome:
    def test_retires_top_down_when_bottom_up_ties_or_wins_every_measure_in_both_fixtures_and_top_down_saves_under_25_percent(
            self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_WORSE, 10.0)
        bottom_up_run = with_cost(BOTTOM_UP_BETTER, 12.0)
        packs = write_packs(tmp_path, {
            fixture: repeat_runs(top_down_run, bottom_up_run, PILOT_RUNS) for fixture in PILOT_FIXTURES
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: retire")

    def test_keeps_top_down_opt_in_when_its_mean_cost_per_run_is_exactly_25_percent_below_bottom_ups(
            self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_WORSE, 9.0)
        bottom_up_run = with_cost(BOTTOM_UP_BETTER, 12.0)
        packs = write_packs(tmp_path, {
            fixture: repeat_runs(top_down_run, bottom_up_run, PILOT_RUNS) for fixture in PILOT_FIXTURES
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        outcome = read_outcome(result.stdout)
        assert outcome.startswith("outcome: opt-in")
        assert "cost" in outcome

    def test_keeps_top_down_opt_in_when_it_wins_one_measure_in_only_one_pilot_fixture(self, tmp_path, environment):
        bottom_up_run = with_cost(BOTTOM_UP_BETTER, 12.0)
        top_down_run = with_cost(TOP_DOWN_WORSE, 11.0)
        top_down_wins_coverage = with_cost(BOTTOM_UP_BETTER, 11.0)
        bottom_up_loses_coverage = with_cost({**BOTTOM_UP_BETTER, "coverage": 1}, 12.0)
        packs = write_packs(tmp_path, {
            "widget": repeat_runs(top_down_run, bottom_up_run, PILOT_RUNS),
            "one-pr-flow": repeat_runs(top_down_wins_coverage, bottom_up_loses_coverage, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: opt-in")

    def test_never_promotes_top_down_in_the_pilot_even_when_it_wins_every_measure_for_less(
            self, tmp_path, environment):
        top_down_run = with_cost(mode_run({"coverage": 3, "loyalty": 3, "important": 0}, comprehension=(9, 9)), 8.0)
        bottom_up_run = with_cost(mode_run({"coverage": 0, "loyalty": 0, "important": 5}, comprehension=(2, 9)), 12.0)
        packs = write_packs(tmp_path, {
            fixture: repeat_runs(top_down_run, bottom_up_run, PILOT_RUNS) for fixture in PILOT_FIXTURES
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: opt-in")


def write_full_packs(root, runs_by_fixture):
    return write_packs(root, {
        fixture: repeat_runs(top_down_run, bottom_up_run, FULL_RUNS)
        for fixture, (top_down_run, bottom_up_run) in runs_by_fixture.items()
    })


class TestFullOutcome:
    def test_keeps_top_down_opt_in_when_it_wins_a_measure_in_contract_merge_alone_though_bottom_up_ties_or_wins_the_pilot_fixtures_for_under_25_percent_savings(
            self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_WORSE, 10.0)
        bottom_up_run = with_cost(BOTTOM_UP_BETTER, 12.0)
        top_down_wins_coverage = with_cost(BOTTOM_UP_BETTER, 10.0)
        bottom_up_loses_coverage = with_cost({**BOTTOM_UP_BETTER, "coverage": 1}, 12.0)
        packs = write_full_packs(tmp_path, {
            "widget": (top_down_run, bottom_up_run),
            "one-pr-flow": (top_down_run, bottom_up_run),
            "contract-merge": (top_down_wins_coverage, bottom_up_loses_coverage),
        })

        result = run_table(environment, "full", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: opt-in")

    def test_promotes_top_down_when_it_wins_two_measures_and_loses_none_in_every_fixture_at_exactly_25_percent_more_cost(
            self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_BETTER, 15.0)
        bottom_up_run = with_cost(BOTTOM_UP_WORSE, 12.0)
        packs = write_full_packs(tmp_path, {fixture: (top_down_run, bottom_up_run) for fixture in FULL_FIXTURES})

        result = run_table(environment, "full", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: promote")

    def test_keeps_top_down_opt_in_when_it_costs_more_than_25_percent_above_bottom_up(self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_BETTER, 15.6)
        bottom_up_run = with_cost(BOTTOM_UP_WORSE, 12.0)
        packs = write_full_packs(tmp_path, {fixture: (top_down_run, bottom_up_run) for fixture in FULL_FIXTURES})

        result = run_table(environment, "full", packs)

        assert result.returncode == 0, result.stderr
        outcome = read_outcome(result.stdout)
        assert outcome.startswith("outcome: opt-in")
        assert "cost" in outcome

    def test_keeps_top_down_opt_in_when_it_loses_the_important_findings_measure_in_contract_merge_alone(
            self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_BETTER, 13.0)
        bottom_up_run = with_cost(BOTTOM_UP_WORSE, 12.0)
        top_down_more_findings = with_cost({**TOP_DOWN_BETTER, "important": 4}, 13.0)
        packs = write_full_packs(tmp_path, {
            "widget": (top_down_run, bottom_up_run),
            "one-pr-flow": (top_down_run, bottom_up_run),
            "contract-merge": (top_down_more_findings, bottom_up_run),
        })

        result = run_table(environment, "full", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: opt-in")

    def test_keeps_top_down_opt_in_when_one_fixture_gives_it_a_single_win_even_though_the_wins_summed_over_fixtures_reach_two(
            self, tmp_path, environment):
        top_down_run = with_cost(TOP_DOWN_BETTER, 13.0)
        bottom_up_run = with_cost(BOTTOM_UP_WORSE, 12.0)
        bottom_up_matching_loyalty = with_cost({**BOTTOM_UP_WORSE, "loyalty": 3}, 12.0)
        packs = write_full_packs(tmp_path, {
            "widget": (top_down_run, bottom_up_run),
            "one-pr-flow": (top_down_run, bottom_up_run),
            "contract-merge": (top_down_run, bottom_up_matching_loyalty),
        })

        result = run_table(environment, "full", packs)

        assert result.returncode == 0, result.stderr
        assert read_outcome(result.stdout).startswith("outcome: opt-in")


class TestRefusals:
    @pytest.mark.parametrize("missing_file", ["key.json", "scores.json"])
    def test_refuses_a_pack_missing_its_key_or_scores_file(self, tmp_path, environment, missing_file):
        packs = write_packs(tmp_path, {
            fixture: repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS) for fixture in PILOT_FIXTURES
        })
        (packs[1] / missing_file).unlink()

        result = run_table(environment, "pilot", packs)

        assert result.returncode != 0
        assert OUTCOME_PREFIX not in result.stdout
        assert missing_file in result.stderr
        assert packs[1].name in result.stderr

    def test_refuses_a_pack_whose_key_has_no_cost_because_no_usage_report_was_given(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": [(EVEN_RUN, EVEN_RUN), (with_cost(EVEN_RUN, None), EVEN_RUN)],
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode != 0
        assert OUTCOME_PREFIX not in result.stdout
        assert "widget-p2" in result.stderr

    def test_refuses_a_phase_other_than_pilot_or_full(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            fixture: repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS) for fixture in PILOT_FIXTURES
        })

        result = run_table(environment, "final", packs)

        assert result.returncode != 0
        assert OUTCOME_PREFIX not in result.stdout
        assert "final" in result.stderr

    def test_refuses_a_fixture_with_a_single_run_per_mode(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": repeat_runs(EVEN_RUN, EVEN_RUN, 1),
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })

        result = run_table(environment, "pilot", packs)

        assert result.returncode != 0
        assert OUTCOME_PREFIX not in result.stdout
        assert "widget" in result.stderr

    def test_refuses_the_full_phase_without_the_contract_merge_fixture(self, tmp_path, environment):
        packs = write_full_packs(tmp_path, {fixture: (EVEN_RUN, EVEN_RUN) for fixture in PILOT_FIXTURES})

        result = run_table(environment, "full", packs)

        assert result.returncode != 0
        assert OUTCOME_PREFIX not in result.stdout
        assert "contract-merge" in result.stderr

    def test_refuses_a_fixture_whose_packs_give_one_mode_more_runs_than_the_other(self, tmp_path, environment):
        packs = write_packs(tmp_path, {
            "widget": repeat_runs(EVEN_RUN, EVEN_RUN, 1),
            "one-pr-flow": repeat_runs(EVEN_RUN, EVEN_RUN, PILOT_RUNS),
        })
        packs.append(write_pack(tmp_path, "widget-p2", EVEN_RUN, EVEN_RUN,
                                modes_by_label={"X": TOP_DOWN, "Y": TOP_DOWN}))
        packs.append(write_pack(tmp_path, "widget-p3", EVEN_RUN, EVEN_RUN))

        result = run_table(environment, "pilot", packs)

        assert result.returncode != 0
        assert OUTCOME_PREFIX not in result.stdout
        assert "widget" in result.stderr
