"""Tests for scripts/build-ab-eval-pack.py, which packs two
implement runs of one spec - one top-down, one bottom-up - into
blind X/Y folders for a fresh-context judge, plus a private
key.json.

Usage:
  ./run-tests.py <this file>
"""

import io
import json
import os
import runpy
import shutil
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ab_eval_test_support

environment = ab_eval_test_support.git_environment

SCRIPT = Path(__file__).resolve().parent.parent / "build-ab-eval-pack.py"
TOP_DOWN_BRANCH = "ab/widget-export/top-down/run1"
BOTTOM_UP_BRANCH = "ab/widget-export/bottom-up/run1"
DEFAULT_SEED_ARGS = ("--seed", "7")
SPEC_TEXT = "# Spec: Widget export\n\n### UTAC-1: When the operator requests an export, the system shall stream the file\n"


def run_git(repo, environment, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        env=environment, check=True, capture_output=True, text=True,
    ).stdout.strip()


def write_files_on_branch(repo, environment, branch, files_by_path):
    run_git(repo, environment, "checkout", "-q", "-b", branch, "main")
    for relative_path, text in files_by_path.items():
        path = repo / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    run_git(repo, environment, "add", "-A")
    run_git(repo, environment, "-c", "maintenance.auto=false", "commit", "-q", "-m", f"work on {branch}")
    run_git(repo, environment, "checkout", "-q", "main")


@pytest.fixture(scope="module")
def repo_template(tmp_path_factory):
    template_root = tmp_path_factory.mktemp("ab-eval-pack-template")
    environment = ab_eval_test_support.private_git_environment(template_root)
    path = template_root / "repo"
    path.mkdir()
    run_git(path, environment, "init", "-q", "--template=", "-b", "main")
    (path / "README.md").write_text("widget service\n")
    run_git(path, environment, "add", "-A")
    run_git(path, environment, "-c", "maintenance.auto=false", "commit", "-q", "-m", "base")
    write_files_on_branch(path, environment, TOP_DOWN_BRANCH, {
        "src/export.py": "def export_widgets(rows):\n    return 'top-down stream'\n",
        "tests/e2e/test_export_e2e.py": "def test_streams_the_file():\n    assert True\n",
        "plan_widget-export.md": "# Plan\n\ntdd-mode: top-down\n",
    })
    write_files_on_branch(path, environment, BOTTOM_UP_BRANCH, {
        "src/export.py": "def export_widgets(rows):\n    return 'bottom-up stream'\n",
        "src/export.test.js": "test('streams the file', () => {});\n",
        "plan_widget-export.md": "# Plan\n\ntdd-mode: bottom-up\n",
    })
    return path


@pytest.fixture
def repo(tmp_path, repo_template):
    path = tmp_path / "repo"
    shutil.copytree(repo_template, path)
    return path


@pytest.fixture
def spec_path(tmp_path):
    path = tmp_path / "spec_widget-export.md"
    path.write_text(SPEC_TEXT)
    return path


def pack_args(repo, environment, out_dir, spec_path, extra_args):
    base = run_git(repo, environment, "rev-parse", "main")
    return [
        "--repo", str(repo),
        "--base", base,
        "--top-down", TOP_DOWN_BRANCH,
        "--bottom-up", BOTTOM_UP_BRANCH,
        "--spec", str(spec_path),
        "--out", str(out_dir),
        *extra_args,
    ]


def run_pack(repo, environment, out_dir, spec_path, extra_args=DEFAULT_SEED_ARGS):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *pack_args(repo, environment, out_dir, spec_path, extra_args)],
        env=environment, capture_output=True, text=True,
    )


def run_pack_in_process(repo, environment, out_dir, spec_path, extra_args=DEFAULT_SEED_ARGS):
    args = pack_args(repo, environment, out_dir, spec_path, extra_args)
    main = runpy.run_path(str(SCRIPT))["main"]
    stdout, stderr = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, environment, clear=True), redirect_stdout(stdout), redirect_stderr(stderr):
        returncode = main(args)
    return subprocess.CompletedProcess(args, returncode, stdout.getvalue(), stderr.getvalue())


def read_key(out_dir):
    key_path = out_dir / "key.json"
    assert key_path.is_file(), f"no key.json written under {out_dir}"
    return json.loads(key_path.read_text())


def read_judge_file(out_dir, label, name):
    path = out_dir / "judge" / label / name
    assert path.is_file(), f"no {name} written for label {label}"
    return path.read_text()


def find_label_for_mode(key, mode):
    labels = [label for label, entry in key["labels"].items() if entry["mode"] == mode]
    assert len(labels) == 1, f"expected one label for {mode}, got {key['labels']}"
    return labels[0]


def write_usage_report(path, total, session_hours, compactions):
    path.write_text(json.dumps({
        "total": total,
        "main_cost": 4.44,
        "subagent_cost": round(total - 4.44, 2),
        "compactions": compactions,
        "kpis": {"session_hours": session_hours},
    }))
    return path


class TestBlindPacking:
    def test_writes_each_runs_diff_into_the_label_the_private_key_names_for_its_mode(
            self, repo, environment, tmp_path, spec_path):
        out_dir = tmp_path / "pack"

        result = run_pack(repo, environment, out_dir, spec_path)

        assert result.returncode == 0, result.stderr
        key = read_key(out_dir)
        top_down_label = find_label_for_mode(key, "top-down")
        bottom_up_label = find_label_for_mode(key, "bottom-up")
        assert "top-down stream" in read_judge_file(out_dir, top_down_label, "diff.patch")
        assert "bottom-up stream" in read_judge_file(out_dir, bottom_up_label, "diff.patch")

    def test_lists_only_the_test_files_each_run_added_or_changed(
            self, repo, environment, tmp_path, spec_path):
        out_dir = tmp_path / "pack"

        run_pack(repo, environment, out_dir, spec_path)

        key = read_key(out_dir)
        top_down_tests = read_judge_file(out_dir, find_label_for_mode(key, "top-down"), "tests.txt")
        bottom_up_tests = read_judge_file(out_dir, find_label_for_mode(key, "bottom-up"), "tests.txt")
        assert top_down_tests.splitlines() == ["tests/e2e/test_export_e2e.py"]
        assert bottom_up_tests.splitlines() == ["src/export.test.js"]

    def test_keeps_the_plan_file_and_its_tdd_mode_line_out_of_the_judge_folders(
            self, repo, environment, tmp_path, spec_path):
        out_dir = tmp_path / "pack"

        run_pack(repo, environment, out_dir, spec_path)

        for label in ("X", "Y"):
            diff_text = read_judge_file(out_dir, label, "diff.patch")
            assert "plan_widget-export.md" not in diff_text
            assert "tdd-mode" not in diff_text

    def test_copies_the_spec_beside_the_label_folders_for_the_judge(
            self, repo, environment, tmp_path, spec_path):
        out_dir = tmp_path / "pack"

        run_pack(repo, environment, out_dir, spec_path)

        spec_copy = out_dir / "judge" / "spec.md"
        assert spec_copy.is_file()
        assert spec_copy.read_text() == SPEC_TEXT


class TestSeededLabels:
    def test_repeats_the_same_label_assignment_for_the_same_seed(
            self, repo, environment, tmp_path, spec_path):
        run_pack_in_process(repo, environment, tmp_path / "first", spec_path, extra_args=("--seed", "11"))
        run_pack_in_process(repo, environment, tmp_path / "second", spec_path, extra_args=("--seed", "11"))

        first_key = read_key(tmp_path / "first")
        second_key = read_key(tmp_path / "second")
        assert first_key["labels"] == second_key["labels"]
        assert first_key["seed"] == 11

    def test_gives_top_down_label_x_for_some_seeds_and_label_y_for_others(
            self, repo, environment, tmp_path, spec_path):
        top_down_labels = set()
        for seed in range(8):
            out_dir = tmp_path / f"pack-{seed}"
            run_pack_in_process(repo, environment, out_dir, spec_path, extra_args=("--seed", str(seed)))
            top_down_labels.add(find_label_for_mode(read_key(out_dir), "top-down"))

        assert top_down_labels == {"X", "Y"}


class TestCostFields:
    def test_prints_each_modes_cost_wall_time_and_compactions_from_its_usage_report(
            self, repo, environment, tmp_path, spec_path):
        top_down_usage = write_usage_report(tmp_path / "td.json", total=41.37, session_hours=2.3, compactions=2)
        bottom_up_usage = write_usage_report(tmp_path / "bu.json", total=28.05, session_hours=1.6, compactions=0)

        result = run_pack(repo, environment, tmp_path / "pack", spec_path, extra_args=(
            *DEFAULT_SEED_ARGS,
            "--usage-top-down", str(top_down_usage),
            "--usage-bottom-up", str(bottom_up_usage),
        ))

        assert result.returncode == 0, result.stderr
        assert "top-down: total=$41.37 main=$4.44 subagents=$36.93 hours=2.3 compactions=2" in result.stdout
        assert "bottom-up: total=$28.05 main=$4.44 subagents=$23.61 hours=1.6 compactions=0" in result.stdout

    def test_prints_not_available_for_a_mode_given_no_usage_report(
            self, repo, environment, tmp_path, spec_path):
        result = run_pack(repo, environment, tmp_path / "pack", spec_path)

        assert "top-down: cost n/a (no usage report given)" in result.stdout
        assert "bottom-up: cost n/a (no usage report given)" in result.stdout

    def test_records_the_cost_fields_only_in_the_private_key_never_in_the_judge_folders(
            self, repo, environment, tmp_path, spec_path):
        top_down_usage = write_usage_report(tmp_path / "td.json", total=41.37, session_hours=2.3, compactions=2)
        out_dir = tmp_path / "pack"

        run_pack(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--usage-top-down", str(top_down_usage),
        ))

        assert read_key(out_dir)["cost"]["top-down"]["total"] == 41.37
        judge_text = "".join(path.read_text() for path in (out_dir / "judge").rglob("*") if path.is_file())
        assert "41.37" not in judge_text


class TestRefusals:
    def test_refuses_a_run_whose_diff_names_its_tdd_mode_outside_the_plan_file(
            self, repo, environment, tmp_path, spec_path):
        run_git(repo, environment, "checkout", "-q", TOP_DOWN_BRANCH)
        (repo / "src" / "export.py").write_text("# tdd-mode: top-down slice 1\ndef export_widgets(rows):\n    return ''\n")
        run_git(repo, environment, "commit", "-q", "-am", "leak the mode")
        run_git(repo, environment, "checkout", "-q", "main")
        out_dir = tmp_path / "pack"

        result = run_pack(repo, environment, out_dir, spec_path)

        assert result.returncode == 1
        assert TOP_DOWN_BRANCH in result.stderr
        assert not (out_dir / "judge").exists()

    def test_refuses_an_output_folder_that_already_holds_files(
            self, repo, environment, tmp_path, spec_path):
        out_dir = tmp_path / "pack"
        out_dir.mkdir()
        (out_dir / "notes.md").write_text("judge scores from round 1\n")

        result = run_pack(repo, environment, out_dir, spec_path)

        assert result.returncode == 1
        assert str(out_dir) in result.stderr
        assert (out_dir / "notes.md").read_text() == "judge scores from round 1\n"

    def test_refuses_a_branch_the_repo_does_not_have(
            self, repo, environment, tmp_path, spec_path):
        base = run_git(repo, environment, "rev-parse", "main")
        result = subprocess.run(
            [
                sys.executable, str(SCRIPT), "--repo", str(repo), "--base", base,
                "--top-down", "ab/widget-export/top-down/run9",
                "--bottom-up", BOTTOM_UP_BRANCH,
                "--spec", str(spec_path), "--out", str(tmp_path / "pack"), "--seed", "7",
            ],
            env=environment, capture_output=True, text=True,
        )

        assert result.returncode == 1
        assert "ab/widget-export/top-down/run9" in result.stderr

    def test_prints_usage_to_stdout_and_exits_zero_for_help(self, environment):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"], env=environment, capture_output=True, text=True,
        )

        assert result.returncode == 0
        assert "--top-down" in result.stdout


ANSWER_KEY_ITEMS = [
    ("behavior", "What does `export_widgets` return when given no rows?", "Answer: an empty stream with only the CSV header."),
    ("location", "Where would you change the exported file name?", "Change: the filename argument the stream writer receives."),
    ("behavior", "What happens when a row has a missing price?", "Answer: the row is skipped and counted in the skipped total."),
    ("location", "Where would you add a new export column?", "Change: the column list the header builder reads."),
    ("behavior", "What does the export do with duplicate widget ids?", "Answer: it keeps the first row for each id."),
    ("location", "Where would you change the row batch size?", "Change: the constant that caps rows per flush."),
    ("behavior", "In what order are rows written?", "Answer: ascending by widget creation date."),
    ("location", "Where would you change the date format in the file?", "Change: the formatter passed to the row serializer."),
    ("behavior", "What status does the endpoint return for an unknown tenant?", "Answer: 404 with the tenant id in the body."),
    ("location", "Where would you change who may request an export?", "Change: the permission check in the export route guard."),
    ("behavior", "What does the export write for a price of 1058.33?", "Answer: the string 1058.33 with two decimals."),
    ("location", "Where would you change the retry limit for the storage upload?", "Change: the retry count argument of the upload client."),
    ("behavior", "What happens when the storage upload keeps failing?", "Answer: the export is marked failed and the operator is notified."),
    ("location", "Where would you change the notification channel?", "Change: the channel name in the notifier settings."),
    ("behavior", "What does the export do with widgets archived last month?", "Answer: it leaves them out of the file."),
    ("location", "Where would you include archived widgets again?", "Change: the archived filter in the row query."),
]
ANSWER_LINE_PREFIX_BY_KIND = {"behavior": "Answer:", "location": "Change:"}


def format_question_block(number, kind, question, answer_lines):
    lines = [f"### Q{number} ({kind})", question, *answer_lines]
    return "\n".join(lines) + "\n"


def build_answer_key_text(question_count):
    blocks = [
        format_question_block(index + 1, kind, question, [answer_line])
        for index, (kind, question, answer_line) in enumerate(ANSWER_KEY_ITEMS[:question_count])
    ]
    return "\n".join(blocks)


def write_answer_key(path, text):
    path.write_text(text)
    return path


def build_key_with_q3_answer_lines(answer_lines):
    blocks = []
    for index, (kind, question, answer_line) in enumerate(ANSWER_KEY_ITEMS[:10]):
        number = index + 1
        block_answer_lines = answer_lines if number == 3 else [answer_line]
        blocks.append(format_question_block(number, kind, question, block_answer_lines))
    return "\n".join(blocks)


def build_key_with_numbers(numbers):
    blocks = [
        format_question_block(number, kind, question, [answer_line])
        for number, (kind, question, answer_line) in zip(numbers, ANSWER_KEY_ITEMS)
    ]
    return "\n".join(blocks)


Q3_ANSWER_LINE = ANSWER_KEY_ITEMS[2][2]
MALFORMED_KEYS = {
    "a question with no answer line": (build_key_with_q3_answer_lines([]), "Q3"),
    "a behavior question answered with a Change line": (
        build_key_with_q3_answer_lines(["Change: the row filter in the export query."]), "Q3",
    ),
    "a question with two answer lines": (
        build_key_with_q3_answer_lines([Q3_ANSWER_LINE, "Answer: the row is written with a zero price."]), "Q3",
    ),
    "numbering that skips Q3": (build_key_with_numbers([1, 2, 4, 5, 6, 7, 8, 9, 10, 11]), "Q4"),
    "numbering that repeats Q2": (build_key_with_numbers([1, 2, 2, 3, 4, 5, 6, 7, 8, 9]), "Q2"),
}


class TestReadersQuestionsFile:
    def test_writes_every_heading_and_question_in_key_order_without_any_answer_line(
            self, repo, environment, tmp_path, spec_path):
        answer_key = write_answer_key(tmp_path / "answer-key.md", build_answer_key_text(10))
        out_dir = tmp_path / "pack"

        result = run_pack(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--answer-key", str(answer_key),
        ))

        assert result.returncode == 0, result.stderr
        questions_path = out_dir / "questions.md"
        assert questions_path.is_file(), f"no questions.md written under {out_dir}"
        questions_text = questions_path.read_text()
        positions = []
        for index, (kind, question, answer_line) in enumerate(ANSWER_KEY_ITEMS[:10]):
            heading = f"### Q{index + 1} ({kind})"
            assert heading in questions_text
            assert question in questions_text
            assert answer_line not in questions_text
            positions.append(questions_text.index(heading))
        assert positions == sorted(positions)
        assert "Answer:" not in questions_text
        assert "Change:" not in questions_text

    def test_accepts_a_key_with_fifteen_questions_the_top_of_the_protocols_range(
            self, repo, environment, tmp_path, spec_path):
        answer_key = write_answer_key(tmp_path / "answer-key.md", build_answer_key_text(15))
        out_dir = tmp_path / "pack"

        result = run_pack(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--answer-key", str(answer_key),
        ))

        assert result.returncode == 0, result.stderr
        questions_path = out_dir / "questions.md"
        assert questions_path.is_file(), f"no questions.md written under {out_dir}"
        assert "### Q15 (behavior)" in questions_path.read_text()

    def test_writes_the_questions_file_beside_the_judge_folder_never_inside_it(
            self, repo, environment, tmp_path, spec_path):
        answer_key = write_answer_key(tmp_path / "answer-key.md", build_answer_key_text(10))
        out_dir = tmp_path / "pack"

        run_pack(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--answer-key", str(answer_key),
        ))

        assert (out_dir / "questions.md").is_file()
        assert list((out_dir / "judge").rglob("questions.md")) == []

    def test_keeps_every_answer_out_of_the_private_key_and_the_judge_folder(
            self, repo, environment, tmp_path, spec_path):
        answer_key = write_answer_key(tmp_path / "answer-key.md", build_answer_key_text(10))
        out_dir = tmp_path / "pack"

        run_pack(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--answer-key", str(answer_key),
        ))

        assert (out_dir / "questions.md").is_file(), "the key was never read, so this check would pass vacuously"
        key_text = (out_dir / "key.json").read_text()
        judge_text = "".join(path.read_text() for path in (out_dir / "judge").rglob("*") if path.is_file())
        for _, question, answer_line in ANSWER_KEY_ITEMS[:10]:
            assert answer_line not in key_text
            assert answer_line not in judge_text
            assert question not in judge_text

    def test_writes_no_questions_file_when_no_answer_key_is_given(
            self, repo, environment, tmp_path, spec_path):
        out_dir = tmp_path / "pack"

        result = run_pack(repo, environment, out_dir, spec_path)

        assert result.returncode == 0, result.stderr
        assert sorted(path.name for path in out_dir.iterdir()) == ["judge", "key.json"]

    def test_lists_the_answer_key_option_in_help(self, environment):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"], env=environment, capture_output=True, text=True,
        )

        assert "--answer-key" in result.stdout


@pytest.fixture
def run_pack_with_answer_key(repo, environment, spec_path):
    def build_pack(out_dir, answer_key):
        return run_pack(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--answer-key", str(answer_key),
        ))

    return build_pack


@pytest.fixture
def run_pack_with_answer_key_in_process(repo, environment, spec_path):
    def build_pack(out_dir, answer_key):
        return run_pack_in_process(repo, environment, out_dir, spec_path, extra_args=(
            *DEFAULT_SEED_ARGS, "--answer-key", str(answer_key),
        ))

    return build_pack


class TestAnswerKeyRefusals:
    @pytest.mark.parametrize(("key_text", "offending_question"), MALFORMED_KEYS.values(), ids=MALFORMED_KEYS.keys())
    def test_refuses_a_malformed_key_naming_the_offending_question_and_writes_no_questions_file(
            self, tmp_path, run_pack_with_answer_key_in_process, key_text, offending_question):
        answer_key = write_answer_key(tmp_path / "answer-key.md", key_text)
        out_dir = tmp_path / "pack"

        result = run_pack_with_answer_key_in_process(out_dir, answer_key)

        assert result.returncode == 1
        assert offending_question in result.stderr
        assert not (out_dir / "questions.md").exists()

    @pytest.mark.parametrize("question_count", [9, 16], ids=["nine questions", "sixteen questions"])
    def test_refuses_a_key_outside_the_ten_to_fifteen_question_range(
            self, tmp_path, run_pack_with_answer_key, question_count):
        answer_key = write_answer_key(tmp_path / "answer-key.md", build_answer_key_text(question_count))
        out_dir = tmp_path / "pack"

        result = run_pack_with_answer_key(out_dir, answer_key)

        assert result.returncode == 1
        assert not (out_dir / "questions.md").exists()


REVIEW_BRANCH = "candidate"
EXPECTED_FILES_BY_MODE = {
    "top-down": ["README.md", "src/export.py", "tests/e2e/test_export_e2e.py"],
    "bottom-up": ["README.md", "src/export.py", "src/export.test.js"],
}
EXPECTED_EXPORT_TEXT_BY_MODE = {
    "top-down": "def export_widgets(rows):\n    return 'top-down stream'\n",
    "bottom-up": "def export_widgets(rows):\n    return 'bottom-up stream'\n",
}


def run_pack_with_review_dir(repo, environment, out_dir, spec_path, review_dir):
    return run_pack(repo, environment, out_dir, spec_path, extra_args=(
        *DEFAULT_SEED_ARGS, "--review-dir", str(review_dir),
    ))


def require_review_copy(review_dir, label):
    copy = review_dir / label
    assert (copy / ".git").exists(), f"no review copy cloned at {copy}"
    return copy


def read_commit_messages(repo, environment, *log_args):
    return run_git(repo, environment, "log", "--format=%B%x00", *log_args).split("\x00")


class TestNeutralReviewCopies:
    def test_checks_out_one_candidate_commit_per_label_on_top_of_the_base(
            self, repo, environment, tmp_path, spec_path):
        review_dir = tmp_path / "review"
        base = run_git(repo, environment, "rev-parse", "main")

        result = run_pack_with_review_dir(repo, environment, tmp_path / "pack", spec_path, review_dir)

        assert result.returncode == 0, result.stderr
        for label in ("X", "Y"):
            copy = require_review_copy(review_dir, label)
            assert run_git(copy, environment, "symbolic-ref", "--short", "HEAD") == REVIEW_BRANCH
            assert run_git(copy, environment, "log", "-1", "--format=%s", REVIEW_BRANCH) == f"candidate {label}"
            assert run_git(copy, environment, "rev-parse", f"{REVIEW_BRANCH}^") == base
            assert run_git(copy, environment, "status", "--porcelain") == ""

    def test_holds_the_base_files_plus_exactly_the_changes_of_that_labels_diff(
            self, repo, environment, tmp_path, spec_path):
        review_dir = tmp_path / "review"
        out_dir = tmp_path / "pack"

        result = run_pack_with_review_dir(repo, environment, out_dir, spec_path, review_dir)

        assert result.returncode == 0, result.stderr
        for label, entry in read_key(out_dir)["labels"].items():
            copy = require_review_copy(review_dir, label)
            tracked_files = run_git(copy, environment, "ls-tree", "-r", "--name-only", REVIEW_BRANCH).splitlines()
            assert sorted(tracked_files) == EXPECTED_FILES_BY_MODE[entry["mode"]]
            export_text = run_git(copy, environment, "show", f"{REVIEW_BRANCH}:src/export.py") + "\n"
            assert export_text == EXPECTED_EXPORT_TEXT_BY_MODE[entry["mode"]]

    def test_leaves_no_remote_in_either_review_copy(
            self, repo, environment, tmp_path, spec_path):
        review_dir = tmp_path / "review"

        result = run_pack_with_review_dir(repo, environment, tmp_path / "pack", spec_path, review_dir)

        assert result.returncode == 0, result.stderr
        for label in ("X", "Y"):
            assert run_git(require_review_copy(review_dir, label), environment, "remote") == ""

    def test_leaves_candidate_as_the_only_branch_or_tag_even_when_the_source_repo_tags_an_arm(
            self, repo, environment, tmp_path, spec_path):
        run_git(repo, environment, "tag", "ab/widget-export/top-down/run1-final", TOP_DOWN_BRANCH)
        review_dir = tmp_path / "review"

        result = run_pack_with_review_dir(repo, environment, tmp_path / "pack", spec_path, review_dir)

        assert result.returncode == 0, result.stderr
        for label in ("X", "Y"):
            refs = run_git(require_review_copy(review_dir, label), environment, "for-each-ref", "--format=%(refname)").splitlines()
            assert refs == [f"refs/heads/{REVIEW_BRANCH}"]

    def test_keeps_every_commit_message_of_both_arms_out_of_the_review_copies_history(
            self, repo, environment, tmp_path, spec_path):
        run_git(repo, environment, "tag", "ab/widget-export/bottom-up/run1-final", BOTTOM_UP_BRANCH)
        arm_messages = [
            message.strip()
            for branch in (TOP_DOWN_BRANCH, BOTTOM_UP_BRANCH)
            for message in read_commit_messages(repo, environment, f"main..{branch}")
            if message.strip()
        ]
        assert arm_messages, "the arms hold no commits of their own, so this check would pass vacuously"
        review_dir = tmp_path / "review"

        result = run_pack_with_review_dir(repo, environment, tmp_path / "pack", spec_path, review_dir)

        assert result.returncode == 0, result.stderr
        for label in ("X", "Y"):
            copy = require_review_copy(review_dir, label)
            copy_messages = {message.strip() for message in read_commit_messages(copy, environment, "--all")}
            assert copy_messages.isdisjoint(arm_messages), f"review copy {label} still holds {copy_messages & set(arm_messages)}"

    def test_lists_the_review_dir_option_in_help(self, environment):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"], env=environment, capture_output=True, text=True,
        )

        assert "--review-dir" in result.stdout


class TestReviewCopyRefusals:
    def test_refuses_a_review_folder_already_holding_a_label_and_creates_nothing(
            self, repo, environment, tmp_path, spec_path):
        review_dir = tmp_path / "review"
        (review_dir / "X").mkdir(parents=True)
        (review_dir / "X" / "notes.md").write_text("quality-gate verdict from round 1\n")
        out_dir = tmp_path / "pack"

        result = run_pack_with_review_dir(repo, environment, out_dir, spec_path, review_dir)

        assert result.returncode == 1
        assert str(review_dir / "X") in result.stderr
        assert (review_dir / "X" / "notes.md").read_text() == "quality-gate verdict from round 1\n"
        assert not (review_dir / "Y").exists()
        assert not (out_dir / "judge").exists()

    def test_refuses_a_diff_that_does_not_apply_cleanly_to_the_base_and_creates_nothing(
            self, repo, environment, tmp_path, spec_path):
        run_git(repo, environment, "checkout", "-q", TOP_DOWN_BRANCH)
        (repo / "assets").mkdir()
        (repo / "assets" / "export-icon.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x10")
        run_git(repo, environment, "add", "-A")
        run_git(repo, environment, "commit", "-q", "-m", "add the export icon")
        run_git(repo, environment, "checkout", "-q", "main")
        review_dir = tmp_path / "review"
        out_dir = tmp_path / "pack"

        result = run_pack_with_review_dir(repo, environment, out_dir, spec_path, review_dir)

        assert result.returncode == 1
        assert not (review_dir / "X").exists()
        assert not (review_dir / "Y").exists()
        assert not (out_dir / "judge").exists()
