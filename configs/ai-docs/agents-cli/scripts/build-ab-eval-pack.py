#!/usr/bin/env python3
import argparse
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

TOP_DOWN = "top-down"
BOTTOM_UP = "bottom-up"
LABELS = ("X", "Y")
MODE_LEAK_MARKER = "tdd-mode"
PLAN_FILE_EXCLUDE = ":(exclude,glob)**/plan_*.md"
TEST_PATH_PATTERN = re.compile(
    r"(^|/)(tests?|__tests__|e2e)/|(^|/)test_[^/]*$|_test\.[^/]+$|\.(test|spec)\.[^/]+$"
)


class UsageError(Exception):
    pass


class RefusingArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message}. See --help.")


def print_help():
    print("""build-ab-eval-pack.py - Pack two implement runs of one spec into blind X/Y folders

Usage:
  build-ab-eval-pack.py --base <sha> --top-down <branch> --bottom-up <branch>
                        --spec <spec.md> --out <dir> --seed <int>
                        [--repo <path>] [--usage-top-down <json>] [--usage-bottom-up <json>]

Writes:
  <out>/judge/spec.md        the spec, for the judge
  <out>/judge/X/diff.patch   one run's diff against --base, plan_*.md excluded
  <out>/judge/X/tests.txt    the test files that run added or changed
  <out>/judge/Y/...          the other run
  <out>/key.json             private: label -> mode and branch, seed, cost fields

The seed decides which mode gets label X, so a rerun with the same seed
rebuilds the same pack. Give the judge only <out>/judge.

--usage-* take the JSON of
  skills/usage-audit/scripts/claude-usage-report.py --session <sid> --json
for the run's main session; their cost fields go to stdout and key.json only.

stdout: one cost line per mode, then the pack paths
exit: 0 on success, 1 on bad input, a missing branch, a non-empty --out,
      or a diff that still names its tdd mode""")


def parse_args(args):
    parser = RefusingArgumentParser(add_help=False)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--base", required=True)
    parser.add_argument("--top-down", dest="top_down", required=True)
    parser.add_argument("--bottom-up", dest="bottom_up", required=True)
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--usage-top-down", dest="usage_top_down", type=Path)
    parser.add_argument("--usage-bottom-up", dest="usage_bottom_up", type=Path)
    parser.add_argument("--answer-key", dest="answer_key", type=Path)
    return parser.parse_args(args)


def run_git(repo, *args):
    result = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise UsageError(f"git {' '.join(args)} failed in {repo}: {result.stderr.strip()}")
    return result.stdout


def get_run_snapshot(repo, base, branch):
    verified = subprocess.run(
        ["git", "-C", repo, "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}"],
        capture_output=True, text=True,
    )
    if verified.returncode != 0:
        raise UsageError(f"branch {branch} does not exist in {repo}")
    diff_text = run_git(repo, "diff", base, branch, "--", ".", PLAN_FILE_EXCLUDE)
    if MODE_LEAK_MARKER in diff_text:
        raise UsageError(
            f"the diff of {branch} still names '{MODE_LEAK_MARKER}' outside plan_*.md, "
            "so the judge could learn its mode; remove that text from the branch first"
        )
    changed_paths = run_git(
        repo, "diff", "--name-only", "--diff-filter=AMR", base, branch, "--", ".", PLAN_FILE_EXCLUDE,
    ).splitlines()
    test_paths = sorted(path for path in changed_paths if TEST_PATH_PATTERN.search(path))
    return {"branch": branch, "diff": diff_text, "tests": test_paths}


def get_cost_fields(usage_path):
    if usage_path is None:
        return None
    try:
        report = json.loads(usage_path.read_text())
    except (OSError, ValueError) as error:
        raise UsageError(f"cannot read usage report {usage_path}: {error}")
    return {
        "total": report.get("total"),
        "main_cost": report.get("main_cost"),
        "subagent_cost": report.get("subagent_cost"),
        "session_hours": report.get("kpis", {}).get("session_hours"),
        "compactions": report.get("compactions"),
    }


def format_dollars(value):
    return "n/a" if value is None else f"${value:.2f}"


def format_cost_line(mode, cost):
    if cost is None:
        return f"{mode}: cost n/a (no usage report given)"
    hours = "n/a" if cost["session_hours"] is None else cost["session_hours"]
    compactions = "n/a" if cost["compactions"] is None else cost["compactions"]
    return (
        f"{mode}: total={format_dollars(cost['total'])} main={format_dollars(cost['main_cost'])} "
        f"subagents={format_dollars(cost['subagent_cost'])} hours={hours} compactions={compactions}"
    )


def get_modes_by_label(seed):
    is_top_down_first = random.Random(seed).random() < 0.5
    ordered_modes = (TOP_DOWN, BOTTOM_UP) if is_top_down_first else (BOTTOM_UP, TOP_DOWN)
    return dict(zip(LABELS, ordered_modes))


def require_empty_out_dir(out_dir):
    if out_dir.exists() and any(out_dir.iterdir()):
        raise UsageError(f"{out_dir} already holds files; give an empty or new --out folder")


def write_pack(out_dir, spec_path, snapshots_by_mode, modes_by_label, key):
    judge_dir = out_dir / "judge"
    for label, mode in modes_by_label.items():
        label_dir = judge_dir / label
        label_dir.mkdir(parents=True)
        (label_dir / "diff.patch").write_text(snapshots_by_mode[mode]["diff"])
        tests_text = "".join(f"{path}\n" for path in snapshots_by_mode[mode]["tests"])
        (label_dir / "tests.txt").write_text(tests_text)
    shutil.copyfile(spec_path, judge_dir / "spec.md")
    (out_dir / "key.json").write_text(json.dumps(key, indent=2) + "\n")


def build_pack(options):
    require_empty_out_dir(options.out)
    if not options.spec.is_file():
        raise UsageError(f"spec {options.spec} is not a file")
    branches_by_mode = {TOP_DOWN: options.top_down, BOTTOM_UP: options.bottom_up}
    snapshots_by_mode = {
        mode: get_run_snapshot(options.repo, options.base, branch)
        for mode, branch in branches_by_mode.items()
    }
    cost_by_mode = {
        TOP_DOWN: get_cost_fields(options.usage_top_down),
        BOTTOM_UP: get_cost_fields(options.usage_bottom_up),
    }
    modes_by_label = get_modes_by_label(options.seed)
    key = {
        "seed": options.seed,
        "base": options.base,
        "spec": str(options.spec),
        "labels": {
            label: {"mode": mode, "branch": branches_by_mode[mode]}
            for label, mode in modes_by_label.items()
        },
        "cost": cost_by_mode,
    }
    options.out.mkdir(parents=True, exist_ok=True)
    write_pack(options.out, options.spec, snapshots_by_mode, modes_by_label, key)
    for mode in (TOP_DOWN, BOTTOM_UP):
        print(format_cost_line(mode, cost_by_mode[mode]))
    print(f"judge folder: {options.out / 'judge'}")
    print(f"private key: {options.out / 'key.json'}")


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    try:
        build_pack(parse_args(args))
    except UsageError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
