#!/usr/bin/env python3
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOP_DOWN = "top-down"
BOTTOM_UP = "bottom-up"
LABELS = ("X", "Y")
REVIEW_BRANCH = "candidate"
MODE_LEAK_MARKER = "tdd-mode"
PLAN_FILE_EXCLUDE = ":(exclude,glob)**/plan_*.md"
TEST_PATH_PATTERN = re.compile(
    r"(^|/)(tests?|__tests__|e2e)/|(^|/)test_[^/]*$|_test\.[^/]+$|\.(test|spec)\.[^/]+$"
)
QUESTION_HEADING_PATTERN = re.compile(r"^### Q(\d+) \((behavior|location)\)$")
ANSWER_LINE_PREFIX_BY_KIND = {"behavior": "Answer:", "location": "Change:"}
ANSWER_LINE_PREFIXES = tuple(ANSWER_LINE_PREFIX_BY_KIND.values())
MIN_QUESTION_COUNT = 10
MAX_QUESTION_COUNT = 15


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
                        [--answer-key <answer-key.md>] [--review-dir <dir>]

Writes:
  <out>/judge/spec.md        the spec, for the judge
  <out>/judge/X/diff.patch   one run's diff against --base, plan_*.md excluded
  <out>/judge/X/tests.txt    the test files that run added or changed
  <out>/judge/Y/...          the other run
  <out>/key.json             private: label -> mode and branch, seed, cost fields
  <out>/questions.md         with --answer-key only: the readers' copy of the key,
                             every Answer:/Change: line removed
  <review-dir>/X, <review-dir>/Y
                             with --review-dir only: a clone of --repo per label
                             on branch candidate - the base plus one commit
                             "candidate <label>" holding that label's diff.patch -
                             with no remote and no other branch or tag

The seed decides which mode gets label X, so a rerun with the same seed
rebuilds the same pack. Give the judge only <out>/judge, and the readers
only <out>/questions.md. /quality-gate and the readers read the code from
<review-dir>/<label>, so no branch name or commit message reveals the mode.

--usage-* take the JSON of
  skills/usage-audit/scripts/claude-usage-report.py --session <sid> --json
for the run's main session; their cost fields go to stdout and key.json only.

--answer-key takes the fixture's answer key: 10 to 15 question blocks numbered
Q1..Qn with no gap or repeat, each a heading, the question text, then exactly
one answer line - Answer: for a behavior question, Change: for a location one.

  ### Q1 (behavior)
  What does `merge_contracts` return when both inputs are empty?
  Answer: an empty list.

  ### Q2 (location)
  Where would you change the retry limit?
  Change: the constant or argument that caps retries.

A malformed key writes no pack at all. Nothing from the key goes to key.json
or <out>/judge.

stdout: one cost line per mode, then the pack paths
exit: 0 on success, 1 on bad input, a missing branch, a non-empty --out,
      a diff that still names its tdd mode, a malformed answer key,
      a <review-dir>/X or /Y that already exists, or a diff.patch that does not
      apply cleanly to --base (a binary change, since diff.patch is plain git diff).
      Each refusal writes neither the pack nor any review copy.""")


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
    parser.add_argument("--review-dir", dest="review_dir", type=Path)
    return parser.parse_args(args)


def run_git(repo, *args, environment=None, input_text=None):
    result = subprocess.run(
        ["git", "-C", repo, *args], input=input_text, capture_output=True, text=True, env=environment,
    )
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


def get_answer_key_blocks(key_path):
    try:
        key_lines = key_path.read_text().splitlines()
    except OSError as error:
        raise UsageError(f"cannot read answer key {key_path}: {error}")
    blocks = []
    for line in key_lines:
        heading = QUESTION_HEADING_PATTERN.match(line)
        if heading:
            number, kind = heading.groups()
            blocks.append({"name": f"Q{number}", "kind": kind, "heading": line, "lines": []})
        elif blocks:
            blocks[-1]["lines"].append(line)
        elif line.strip():
            raise UsageError(
                f"answer key {key_path} must open with a '### Q1 (behavior|location)' heading; got {line!r}"
            )
    return blocks


def is_answer_line(line):
    return line.lstrip().startswith(ANSWER_LINE_PREFIXES)


def require_well_formed_block(block, expected_name):
    if block["name"] != expected_name:
        raise UsageError(
            f"answer key questions must run Q1..Qn without gaps or repeats; "
            f"expected {expected_name}, got {block['name']}"
        )
    answer_lines = [line.lstrip() for line in block["lines"] if is_answer_line(line)]
    expected_prefix = ANSWER_LINE_PREFIX_BY_KIND[block["kind"]]
    if len(answer_lines) != 1:
        raise UsageError(
            f"{block['name']} must hold exactly one '{expected_prefix}' line; got {len(answer_lines)} answer lines"
        )
    if not answer_lines[0].startswith(expected_prefix):
        raise UsageError(
            f"{block['name']} is a {block['kind']} question, so its answer line must start with "
            f"'{expected_prefix}'; got {answer_lines[0]!r}"
        )


def get_readers_questions_text(key_path):
    blocks = get_answer_key_blocks(key_path)
    if not MIN_QUESTION_COUNT <= len(blocks) <= MAX_QUESTION_COUNT:
        raise UsageError(
            f"answer key {key_path} must hold {MIN_QUESTION_COUNT} to {MAX_QUESTION_COUNT} "
            f"questions; got {len(blocks)}"
        )
    readers_blocks = []
    for index, block in enumerate(blocks):
        require_well_formed_block(block, f"Q{index + 1}")
        question_lines = [line for line in block["lines"] if line.strip() and not is_answer_line(line)]
        readers_blocks.append("\n".join([block["heading"], *question_lines]) + "\n")
    return "\n".join(readers_blocks)


def get_modes_by_label(seed):
    is_top_down_first = random.Random(seed).random() < 0.5
    ordered_modes = (TOP_DOWN, BOTTOM_UP) if is_top_down_first else (BOTTOM_UP, TOP_DOWN)
    return dict(zip(LABELS, ordered_modes))


def get_review_copy_dirs(review_dir):
    if review_dir is None:
        return {}
    copy_dirs = {label: review_dir / label for label in LABELS}
    for copy_dir in copy_dirs.values():
        if copy_dir.exists():
            raise UsageError(f"{copy_dir} already exists; give a --review-dir without an X or Y folder")
    return copy_dirs


def require_patch_applies_to_base(*, repo, base, patch_text, label):
    if not patch_text:
        return
    with tempfile.TemporaryDirectory() as scratch_dir:
        environment = {**os.environ, "GIT_INDEX_FILE": str(Path(scratch_dir) / "index")}
        run_git(repo, "read-tree", base, environment=environment)
        checked = subprocess.run(
            ["git", "-C", repo, "apply", "--cached", "--check", "-"],
            input=patch_text, capture_output=True, text=True, env=environment,
        )
    if checked.returncode != 0:
        raise UsageError(
            f"label {label}'s diff.patch does not apply cleanly to {base}, so its review copy "
            f"would not match the judged diff: {checked.stderr.strip()}"
        )


def create_review_copy(*, repo, base, patch_text, label, copy_dir):
    run_git(".", "clone", "--quiet", "--no-checkout", str(Path(repo).resolve()), str(copy_dir))
    run_git(copy_dir, "checkout", "--quiet", "-b", REVIEW_BRANCH, base)
    if patch_text:
        run_git(copy_dir, "apply", "--index", "-", input_text=patch_text)
    run_git(copy_dir, "commit", "--quiet", "--allow-empty", "-m", f"candidate {label}")
    run_git(copy_dir, "remote", "remove", "origin")
    other_refs = [
        ref for ref in run_git(copy_dir, "for-each-ref", "--format=%(refname)").splitlines()
        if ref != f"refs/heads/{REVIEW_BRANCH}"
    ]
    for ref in other_refs:
        run_git(copy_dir, "update-ref", "-d", ref)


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
    questions_text = None if options.answer_key is None else get_readers_questions_text(options.answer_key)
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
    patches_by_label = {label: snapshots_by_mode[mode]["diff"] for label, mode in modes_by_label.items()}
    review_copy_dirs = get_review_copy_dirs(options.review_dir)
    for label in review_copy_dirs:
        require_patch_applies_to_base(
            repo=options.repo, base=options.base, patch_text=patches_by_label[label], label=label,
        )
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
    if questions_text is not None:
        (options.out / "questions.md").write_text(questions_text)
        print(f"readers' questions: {options.out / 'questions.md'}")
    for label, copy_dir in review_copy_dirs.items():
        create_review_copy(
            repo=options.repo, base=options.base, patch_text=patches_by_label[label],
            label=label, copy_dir=copy_dir,
        )
        print(f"review copy {label}: {copy_dir}")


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
