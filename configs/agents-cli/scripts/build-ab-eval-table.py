#!/usr/bin/env python3
import json
import re
import sys
from fractions import Fraction
from pathlib import Path
from statistics import mean

TOP_DOWN = "top-down"
BOTTOM_UP = "bottom-up"
MODES = (TOP_DOWN, BOTTOM_UP)
TIE = "tie"
PHASE_PILOT = "pilot"
PHASE_FULL = "full"
PHASES = (PHASE_PILOT, PHASE_FULL)
FULL_ONLY_FIXTURE = "contract-merge"
KEY_FILE = "key.json"
SCORES_FILE = "scores.json"
PACK_NAME = re.compile(r"(.+)-p(\d+)")
MIN_RUNS_PER_CELL = 2
MEASURES = ("coverage", "loyalty", "important", "accuracy")
LOWER_WINS_MEASURES = ("important",)
PROMOTE_MIN_WINS = 2
RETIRE_MAX_COST_RATIO = Fraction(3, 4)
PROMOTE_MAX_COST_RATIO = Fraction(5, 4)
PACK_COLUMNS = ("coverage", "loyalty", "important", "nit", "accuracy", "reader tokens", "tool calls", "cost")
CELL_COLUMNS = ("mean", "spread")


class RefusalError(Exception):
    pass


def print_help():
    print(f"""build-ab-eval-table.py - Unblind one phase of scored A/B eval packs and apply the decision rule

Usage:
  build-ab-eval-table.py --phase pilot|full <pack-dir>...

Reads, per pack directory named <fixture>-p<run> (e.g. one-pr-flow-p2):
  {KEY_FILE}     written by build-ab-eval-pack.py: "labels" maps X and Y to a mode
               ({TOP_DOWN} or {BOTTOM_UP}); "cost" holds each mode's dollar "total"
  {SCORES_FILE}  written by record-ab-eval-scores.py: per label coverage, loyalty,
               important, nit, comprehension_correct, comprehension_total, and
               "readers" with each reader's tokens and tool_calls

stdout:
  1. A pack table: one row per pack with fixture, run, and per mode coverage,
     loyalty, [Important] and [Nit] findings, accuracy (correct/total), mean
     reader tokens, mean reader tool calls, and cost in dollars.
  2. A cell table: per fixture and quality measure, each mode's mean and spread
     over its runs, and the call: {TOP_DOWN}, {BOTTOM_UP} or {TIE}.
  3. Exactly one line: "outcome: retire", "outcome: promote" or "outcome: opt-in",
     followed by the clause that decided it.

The rule, as this script encodes it:
  - A cell is one fixture x one mode. Its value per measure is the mean over the
    cell's runs; its spread is the maximum minus the minimum over those runs.
  - Quality measures (4): coverage (higher wins), loyalty (higher wins),
    important (fewer [Important] findings wins), accuracy = correct/total per run
    (higher wins).
  - Per fixture and measure, the call is {TIE} when the two means are equal, or when
    their gap is smaller than the spread of either cell. Otherwise the better
    mean wins; a gap equal to the wider spread is a win.
  - When accuracy is a {TIE}, mean reader tokens per run decide it by the same
    tie rule, lower wins; equal tokens leave accuracy a {TIE}.
  - Cost per run is the mode's "total" dollars in {KEY_FILE}; each mode's mean cost
    per run is taken over every run in the phase.
  - retire: in EVERY fixture given (phase full includes {FULL_ONLY_FIXTURE}), {BOTTOM_UP}
    ties or wins all 4 measures, and {TOP_DOWN}'s mean cost per run is not 25% or
    more below {BOTTOM_UP}'s (above 75% of it).
  - promote (phase full only): wins are counted per fixture, never summed across
    fixtures. In EVERY fixture {TOP_DOWN} wins at least {PROMOTE_MIN_WINS} of the 4 measures and loses
    none, and its mean cost per run is at most 25% above {BOTTOM_UP}'s.
  - Otherwise opt-in. Phase pilot never prints promote.

Refuses, with no outcome line and exit 1, when:
  - --phase is not pilot or full;
  - a pack lacks {KEY_FILE} or {SCORES_FILE}, its name is not <fixture>-p<run>, its key
    does not map one label to each mode, or its key has no cost for a mode
    (the pack was built without a usage report);
  - a fixture has fewer than {MIN_RUNS_PER_CELL} packs, so a cell has fewer than {MIN_RUNS_PER_CELL} runs;
  - phase full lacks the {FULL_ONLY_FIXTURE} fixture.

exit: 0 with the outcome printed, 1 on a refusal""")


def parse_args(args):
    if len(args) < 3 or args[0] != "--phase":
        raise RefusalError("Expected --phase pilot|full and at least one pack directory. See --help.")
    phase = args[1]
    if phase not in PHASES:
        raise RefusalError(f"--phase must be pilot or full; got '{phase}'. See --help.")
    return phase, [Path(arg) for arg in args[2:]]


def read_json(pack, file_name):
    path = pack / file_name
    if not path.is_file():
        raise RefusalError(f"{pack.name}: {file_name} is missing at {path}")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise RefusalError(f"{pack.name}: {file_name} is not valid JSON: {error}") from error


def to_fraction(number):
    return Fraction(str(number))


def get_run(label_scores, cost_fields):
    readers = label_scores["readers"]
    return {
        "coverage": to_fraction(label_scores["coverage"]),
        "loyalty": to_fraction(label_scores["loyalty"]),
        "important": to_fraction(label_scores["important"]),
        "nit": label_scores["nit"],
        "correct": label_scores["comprehension_correct"],
        "total": label_scores["comprehension_total"],
        "accuracy": Fraction(label_scores["comprehension_correct"], label_scores["comprehension_total"]),
        "reader tokens": mean(to_fraction(reader["tokens"]) for reader in readers),
        "tool calls": mean(to_fraction(reader["tool_calls"]) for reader in readers),
        "cost": to_fraction(cost_fields["total"]),
    }


def get_runs_by_mode(pack, key, scores):
    modes_by_label = {label: entry["mode"] for label, entry in key["labels"].items()}
    if sorted(modes_by_label.values()) != sorted(MODES):
        raise RefusalError(f"{pack.name}: {KEY_FILE} must map one label to each of {', '.join(MODES)}; got {modes_by_label}")
    runs_by_mode = {}
    for label, mode in modes_by_label.items():
        cost_fields = key["cost"][mode]
        if cost_fields is None:
            raise RefusalError(f"{pack.name}: {KEY_FILE} has no cost for {mode}; rebuild the pack with a usage report")
        runs_by_mode[mode] = get_run(scores[label], cost_fields)
    return runs_by_mode


def read_pack(pack):
    name_match = PACK_NAME.fullmatch(pack.name)
    if name_match is None:
        raise RefusalError(f"{pack.name}: a pack directory must be named <fixture>-p<run>")
    key = read_json(pack, KEY_FILE)
    scores = read_json(pack, SCORES_FILE)
    try:
        runs_by_mode = get_runs_by_mode(pack, key, scores)
    except (KeyError, TypeError, ZeroDivisionError) as error:
        raise RefusalError(f"{pack.name}: {KEY_FILE} or {SCORES_FILE} lacks a field the table needs: {error!r}") from error
    return {"fixture": name_match[1], "run": int(name_match[2]), "runs_by_mode": runs_by_mode}


def get_packs_by_fixture(packs, phase):
    packs_by_fixture = {}
    for pack in sorted(packs, key=lambda pack: (pack["fixture"], pack["run"])):
        packs_by_fixture.setdefault(pack["fixture"], []).append(pack)
    for fixture, fixture_packs in packs_by_fixture.items():
        if len(fixture_packs) < MIN_RUNS_PER_CELL:
            raise RefusalError(
                f"{fixture}: each mode needs at least {MIN_RUNS_PER_CELL} runs; got {len(fixture_packs)}")
    if phase == PHASE_FULL and FULL_ONLY_FIXTURE not in packs_by_fixture:
        raise RefusalError(f"phase full needs the {FULL_ONLY_FIXTURE} fixture; got {', '.join(packs_by_fixture)}")
    return packs_by_fixture


def get_spread(values):
    return max(values) - min(values)


def get_call(top_down_values, bottom_up_values, is_lower_better):
    gap = mean(top_down_values) - mean(bottom_up_values)
    widest_spread = max(get_spread(top_down_values), get_spread(bottom_up_values))
    if gap == 0 or abs(gap) < widest_spread:
        return TIE
    is_top_down_better = gap < 0 if is_lower_better else gap > 0
    return TOP_DOWN if is_top_down_better else BOTTOM_UP


def get_cell_values(fixture_packs, mode, measure):
    return [pack["runs_by_mode"][mode][measure] for pack in fixture_packs]


def get_measure_call(fixture_packs, measure):
    def get_values_call(values_measure, is_lower_better):
        return get_call(
            get_cell_values(fixture_packs, TOP_DOWN, values_measure),
            get_cell_values(fixture_packs, BOTTOM_UP, values_measure),
            is_lower_better,
        )

    call = get_values_call(measure, measure in LOWER_WINS_MEASURES)
    if measure == "accuracy" and call == TIE:
        return get_values_call("reader tokens", is_lower_better=True)
    return call


def format_number(value):
    return f"{float(value):.3f}".rstrip("0").rstrip(".")


def format_row(cells):
    return "| " + " | ".join(cells) + " |"


def format_table(headers, rows):
    return [format_row(headers), format_row(["---"] * len(headers)), *(format_row(row) for row in rows)]


def get_pack_cells(run):
    return [
        format_number(run["coverage"]), format_number(run["loyalty"]), format_number(run["important"]),
        str(run["nit"]), f"{run['correct']}/{run['total']}", format_number(run["reader tokens"]),
        format_number(run["tool calls"]), f"${float(run['cost']):.2f}",
    ]


def format_pack_table(packs_by_fixture):
    headers = ["fixture", "run", *(f"{mode} {column}" for mode in MODES for column in PACK_COLUMNS)]
    rows = [
        [pack["fixture"], str(pack["run"]), *(cell for mode in MODES for cell in get_pack_cells(pack["runs_by_mode"][mode]))]
        for fixture_packs in packs_by_fixture.values()
        for pack in fixture_packs
    ]
    return format_table(headers, rows)


def get_cell_cells(fixture_packs, measure):
    cells = []
    for mode in MODES:
        values = get_cell_values(fixture_packs, mode, measure)
        cells += [format_number(mean(values)), format_number(get_spread(values))]
    return cells


def format_cell_table(packs_by_fixture, calls_by_fixture):
    headers = ["fixture", "measure", *(f"{mode} {column}" for mode in MODES for column in CELL_COLUMNS), "call"]
    rows = [
        [fixture, measure, *get_cell_cells(fixture_packs, measure), calls_by_fixture[fixture][measure]]
        for fixture, fixture_packs in packs_by_fixture.items()
        for measure in MEASURES
    ]
    return format_table(headers, rows)


def get_mean_costs(packs_by_fixture):
    all_packs = [pack for fixture_packs in packs_by_fixture.values() for pack in fixture_packs]
    return {mode: mean(pack["runs_by_mode"][mode]["cost"] for pack in all_packs) for mode in MODES}


def is_promote_quality_met(calls):
    top_down_wins = list(calls.values()).count(TOP_DOWN)
    return top_down_wins >= PROMOTE_MIN_WINS and BOTTOM_UP not in calls.values()


def get_retire_outcome(mean_costs, cost_text):
    if mean_costs[TOP_DOWN] > mean_costs[BOTTOM_UP] * RETIRE_MAX_COST_RATIO:
        return (f"outcome: retire - {BOTTOM_UP} ties or wins all 4 measures in every fixture, and {TOP_DOWN} "
                f"saves less than 25% of {BOTTOM_UP}'s cost ({cost_text})")
    return (f"outcome: opt-in - {BOTTOM_UP} ties or wins all 4 measures in every fixture, but {TOP_DOWN}'s "
            f"mean cost per run is 25% or more below {BOTTOM_UP}'s ({cost_text})")


def get_promote_outcome(calls_by_fixture, mean_costs, cost_text):
    failing_fixtures = [fixture for fixture, calls in calls_by_fixture.items() if not is_promote_quality_met(calls)]
    if failing_fixtures:
        return (f"outcome: opt-in - {TOP_DOWN} wins a measure, so retire fails, and promote needs "
                f"{PROMOTE_MIN_WINS}+ wins and no loss in every fixture, which fails in {', '.join(failing_fixtures)}")
    if mean_costs[TOP_DOWN] <= mean_costs[BOTTOM_UP] * PROMOTE_MAX_COST_RATIO:
        return (f"outcome: promote - {TOP_DOWN} wins {PROMOTE_MIN_WINS}+ measures and loses none in every fixture, "
                f"at most 25% above {BOTTOM_UP}'s cost ({cost_text})")
    return (f"outcome: opt-in - {TOP_DOWN} wins {PROMOTE_MIN_WINS}+ measures and loses none in every fixture, "
            f"but its mean cost per run is more than 25% above {BOTTOM_UP}'s ({cost_text})")


def get_outcome(phase, calls_by_fixture, mean_costs):
    cost_text = (f"mean cost per run: {TOP_DOWN} ${float(mean_costs[TOP_DOWN]):.2f}, "
                 f"{BOTTOM_UP} ${float(mean_costs[BOTTOM_UP]):.2f}")
    fixtures_top_down_wins = [fixture for fixture, calls in calls_by_fixture.items() if TOP_DOWN in calls.values()]
    if not fixtures_top_down_wins:
        return get_retire_outcome(mean_costs, cost_text)
    if phase == PHASE_PILOT:
        return (f"outcome: opt-in - {TOP_DOWN} wins a measure in {', '.join(fixtures_top_down_wins)}, "
                f"so retire fails, and phase pilot never promotes")
    return get_promote_outcome(calls_by_fixture, mean_costs, cost_text)


def build_report(phase, pack_dirs):
    packs = [read_pack(pack_dir) for pack_dir in pack_dirs]
    packs_by_fixture = get_packs_by_fixture(packs, phase)
    calls_by_fixture = {
        fixture: {measure: get_measure_call(fixture_packs, measure) for measure in MEASURES}
        for fixture, fixture_packs in packs_by_fixture.items()
    }
    outcome = get_outcome(phase, calls_by_fixture, get_mean_costs(packs_by_fixture))
    return [*format_pack_table(packs_by_fixture), "", *format_cell_table(packs_by_fixture, calls_by_fixture), "", outcome]


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    try:
        phase, pack_dirs = parse_args(args)
        report_lines = build_report(phase, pack_dirs)
    except (RefusalError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print("\n".join(report_lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
