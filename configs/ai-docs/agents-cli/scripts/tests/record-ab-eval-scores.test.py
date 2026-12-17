"""Tests for scripts/record-ab-eval-scores.py, which reads one blind
A/B eval pack's judge replies, both labels' quality-gate verdicts and
the four readers' effort, then writes <pack>/scores.json once.

Each test builds a pack folder under tmp_path holding scores.md and
comprehension.md in the judges' fixed reply formats, writes one
verdict file per label, and runs the script in a subprocess with an
explicit environment allowlist.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "record-ab-eval-scores.py"
SCORES_TEXT = "## Scores\nX coverage: 2\nX loyalty: 3\nY coverage: 1\nY loyalty: 2\n\n## Why\nX covers UTAC-1 and UTAC-2.\n"
COMPREHENSION_TEXT = "## Accuracy\nX: 7/9\nY: 5/9\n"
DEFAULT_EFFORTS = ("X-1=48213,37", "X-2=51907,42", "Y-1=39554,28", "Y-2=61022,49")
VERDICT_WITH_NO_FINDINGS = "# Quality gate verdict\n\n## Findings\n\nFindings written: 0.\n\n## Dropped\n"


@pytest.fixture
def environment(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    environment = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": str(home)}
    if "COVERAGE_PROCESS_CONFIG" in os.environ:
        environment["COVERAGE_PROCESS_CONFIG"] = os.environ["COVERAGE_PROCESS_CONFIG"]
    return environment


def write_pack(tmp_path, scores_text=SCORES_TEXT, comprehension_text=COMPREHENSION_TEXT):
    pack = tmp_path / "pack"
    pack.mkdir(parents=True)
    (pack / "scores.md").write_text(scores_text)
    (pack / "comprehension.md").write_text(comprehension_text)
    return pack


def write_verdict(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return path


def run_record(pack, environment, verdict_x, verdict_y, efforts=DEFAULT_EFFORTS):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *record_arguments(pack, verdict_x, verdict_y, efforts)],
        env=environment, capture_output=True, text=True,
    )


def record_arguments(pack, verdict_x, verdict_y, efforts=DEFAULT_EFFORTS):
    effort_args = [arg for effort in efforts for arg in ("--effort", effort)]
    return [str(pack), "--verdict-x", str(verdict_x), "--verdict-y", str(verdict_y), *effort_args]


def read_scores(pack):
    scores_path = pack / "scores.json"
    assert scores_path.is_file(), f"no scores.json written under {pack}"
    return json.loads(scores_path.read_text())


def verdict_with_findings(*finding_headings):
    findings = "".join(f"{heading}\n\nBody of the finding.\n\n" for heading in finding_headings)
    return f"# Quality gate verdict\n\n## Findings\n\nFindings written: {len(finding_headings)}.\n\n{findings}## Dropped\n"


class TestRecordedScores:
    def test_records_each_labels_judge_scores_finding_counts_comprehension_and_reader_effort(
            self, tmp_path, environment):
        pack = write_pack(
            tmp_path,
            scores_text="## Scores\nX coverage: 2\nX loyalty: 3\nY coverage: 1\nY loyalty: 0\n",
            comprehension_text="## Accuracy\nX: 7/9\nY: 4/8\n",
        )
        verdict_x = write_verdict(tmp_path, "verdict-x.md", verdict_with_findings(
            "### 1. 🔴 [Important][auto-review][correctness] `src/export.py:12-14`",
            "### 2. 🟢 [Nit][refactor] `src/export.py:30-31`",
            "### 3. 🟢 [Nit][refactor] `src/rows.py:8-9`",
        ))
        verdict_y = write_verdict(tmp_path, "verdict-y.md", verdict_with_findings(
            "### 1. 🔴 [Important][auto-review][testing] `src/export.test.js:4-9`",
            "### 2. 🔴 [Important][auto-review][proof-review] NOT PROVEN: the export stream was never run",
        ))

        result = run_record(pack, environment, verdict_x, verdict_y, efforts=(
            "X-1=48213,37", "X-2=51907,42", "Y-1=39554,28", "Y-2=61022,49",
        ))

        assert result.returncode == 0, result.stderr
        assert read_scores(pack) == {
            "X": {
                "coverage": 2, "loyalty": 3, "important": 1, "nit": 2,
                "comprehension_correct": 7, "comprehension_total": 9,
                "readers": [{"tokens": 48213, "tool_calls": 37}, {"tokens": 51907, "tool_calls": 42}],
            },
            "Y": {
                "coverage": 1, "loyalty": 0, "important": 2, "nit": 0,
                "comprehension_correct": 4, "comprehension_total": 8,
                "readers": [{"tokens": 39554, "tool_calls": 28}, {"tokens": 61022, "tool_calls": 49}],
            },
        }

    def test_lists_each_labels_readers_by_reader_number_whatever_order_the_effort_flags_come_in(
            self, tmp_path, environment):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        result = run_record(pack, environment, verdict, verdict, efforts=(
            "Y-2=61022,49", "X-2=51907,42", "Y-1=39554,28", "X-1=48213,37",
        ))

        assert result.returncode == 0, result.stderr
        scores = read_scores(pack)
        assert scores["X"]["readers"] == [{"tokens": 48213, "tool_calls": 37}, {"tokens": 51907, "tool_calls": 42}]
        assert scores["Y"]["readers"] == [{"tokens": 39554, "tool_calls": 28}, {"tokens": 61022, "tool_calls": 49}]

    def test_documents_every_scores_json_field_in_help_on_stdout_with_exit_zero(self, environment):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--help"], env=environment, capture_output=True, text=True,
        )

        assert result.returncode == 0
        for field in ("scores.json", "coverage", "loyalty", "important", "nit",
                      "comprehension_correct", "comprehension_total", "readers", "tokens", "tool_calls"):
            assert field in result.stdout, f"--help does not mention {field}"


class TestFindingCounts:
    def test_counts_findings_whose_heading_carries_a_done_status_marker(self, tmp_path, environment):
        pack = write_pack(tmp_path)
        verdict_x = write_verdict(tmp_path, "verdict-x.md", verdict_with_findings(
            "### 3. [Done]🔴 [Important][auto-review][correctness] `src/export.py:157-157`",
            "### 49. [Done]🟢 [Nit][refactor] `src/rows.py:222-248`",
        ))
        verdict_y = write_verdict(tmp_path, "verdict-y.md", VERDICT_WITH_NO_FINDINGS)

        run_record(pack, environment, verdict_x, verdict_y)

        scores = read_scores(pack)
        assert (scores["X"]["important"], scores["X"]["nit"]) == (1, 1)

    @pytest.mark.parametrize("verdict_text", [
        pytest.param(
            "# Quality gate verdict\n\n## Tooling / Process issues\n\n### Deferred metrics (1)\n\n"
            "### 1. 🔴 [Important][metrics] Surviving mutant - 2 measurements\n\n"
            "## Findings\n\n### 2. 🟢 [Nit][refactor] `src/rows.py:8-9`\n\n## Dropped\n",
            id="tooling-heading-before-findings",
        ),
        pytest.param(
            "# Quality gate verdict\n\n## Findings\n\n### 2. 🟢 [Nit][refactor] `src/rows.py:8-9`\n\n"
            "## Dropped\n\n### 7. 🔴 [Important][auto-review][testing] duplicate of finding 2\n",
            id="dropped-heading-after-findings",
        ),
    ])
    def test_ignores_important_headings_outside_the_findings_section(
            self, tmp_path, environment, verdict_text):
        pack = write_pack(tmp_path)
        verdict_x = write_verdict(tmp_path, "verdict-x.md", verdict_text)
        verdict_y = write_verdict(tmp_path, "verdict-y.md", VERDICT_WITH_NO_FINDINGS)

        run_record(pack, environment, verdict_x, verdict_y)

        scores = read_scores(pack)
        assert (scores["X"]["important"], scores["X"]["nit"]) == (0, 1)

    def test_ignores_recommended_findings_and_severity_labels_that_appear_only_in_a_finding_body(
            self, tmp_path, environment):
        pack = write_pack(tmp_path)
        verdict_x = write_verdict(tmp_path, "verdict-x.md", (
            "# Quality gate verdict\n\n## Findings\n\n"
            "### 18. 🟡 [Recommended][auto-review][testing] `src/export.test.js:137-142`\n\n"
            "**🟢 [Nit]** was the first triage, raised to [Important] on review.\n\n"
            "### 49. 🟢 [Nit][refactor] `src/rows.py:222-248`\n\n"
            "**🟢 [Nit]**\n\n## Dropped\n"
        ))
        verdict_y = write_verdict(tmp_path, "verdict-y.md", VERDICT_WITH_NO_FINDINGS)

        run_record(pack, environment, verdict_x, verdict_y)

        scores = read_scores(pack)
        assert (scores["X"]["important"], scores["X"]["nit"]) == (0, 1)


class TestRefusals:
    @pytest.mark.parametrize("scores_text, named_line", [
        pytest.param("## Scores\nX coverage: 2\nX loyalty: 3\nY coverage: 1\n", "Y loyalty", id="missing"),
        pytest.param("## Scores\nX coverage: 2\nX loyalty: 3\nY coverage: 1\nY loyalty: 2\nX loyalty: 1\n",
                     "X loyalty", id="repeated"),
        pytest.param("## Scores\nX coverage: 4\nX loyalty: 3\nY coverage: 1\nY loyalty: 2\n",
                     "X coverage", id="above-three"),
    ])
    def test_refuses_a_spec_judge_score_line_that_is_missing_repeated_or_outside_zero_to_three(
            self, tmp_path, environment, scores_text, named_line):
        pack = write_pack(tmp_path, scores_text=scores_text)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        result = run_record(pack, environment, verdict, verdict)

        assert result.returncode != 0
        assert "scores.md" in result.stderr
        assert named_line in result.stderr
        assert not (pack / "scores.json").exists()

    @pytest.mark.parametrize("comprehension_text, named_line", [
        pytest.param("## Accuracy\nX: 7/9\n", "Y:", id="missing"),
        pytest.param("## Accuracy\nX: 7/9\nY: 10/9\n", "Y: 10/9", id="more-correct-than-total"),
        pytest.param("## Accuracy\nX: 0/0\nY: 5/9\n", "X: 0/0", id="zero-questions"),
    ])
    def test_refuses_a_comprehension_accuracy_line_that_is_missing_exceeds_its_total_or_has_no_questions(
            self, tmp_path, environment, comprehension_text, named_line):
        pack = write_pack(tmp_path, comprehension_text=comprehension_text)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        result = run_record(pack, environment, verdict, verdict)

        assert result.returncode != 0
        assert "comprehension.md" in result.stderr
        assert named_line in result.stderr
        assert not (pack / "scores.json").exists()

    def test_refuses_a_verdict_file_with_no_findings_section(self, tmp_path, environment):
        pack = write_pack(tmp_path)
        verdict_x = write_verdict(tmp_path, "verdict-x.md", VERDICT_WITH_NO_FINDINGS)
        verdict_y = write_verdict(tmp_path, "verdict-y.md", (
            "# Quality gate verdict\n\n## Tooling / Process issues\n\n"
            "### 1. 🔴 [Important][metrics] Surviving mutant - 2 measurements\n"
        ))

        result = run_record(pack, environment, verdict_x, verdict_y)

        assert result.returncode != 0
        assert str(verdict_y) in result.stderr
        assert not (pack / "scores.json").exists()

    @pytest.mark.parametrize("efforts, named_field", [
        pytest.param(("X-1=48213,37", "X-2=51907,42", "Y-1=39554,28"), "Y-2", id="missing"),
        pytest.param(("X-1=48213,37", "X-1=50110,40", "X-2=51907,42", "Y-1=39554,28", "Y-2=61022,49"),
                     "X-1", id="repeated"),
        pytest.param(("X-1=48213", "X-2=51907,42", "Y-1=39554,28", "Y-2=61022,49"), "X-1=48213", id="no-tool-calls"),
        pytest.param(("X-1=48213,37", "X-2=-5,42", "Y-1=39554,28", "Y-2=61022,49"), "X-2=-5,42", id="negative-tokens"),
        pytest.param(("X-1=48213,37", "X-2=51907,42", "Y-1=39554,28", "Z-1=61022,49"), "Z-1", id="unknown-reader"),
    ])
    def test_refuses_reader_effort_that_is_missing_repeated_malformed_or_names_an_unknown_reader(
            self, tmp_path, environment, efforts, named_field):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        result = run_record(pack, environment, verdict, verdict, efforts=efforts)

        assert result.returncode != 0
        assert "--effort" in result.stderr
        assert named_field in result.stderr
        assert not (pack / "scores.json").exists()

    def test_refuses_to_overwrite_scores_already_recorded_for_the_pack(self, tmp_path, environment):
        pack = write_pack(tmp_path)
        recorded = '{"X": {"coverage": 3}, "Y": {"coverage": 1}}\n'
        (pack / "scores.json").write_text(recorded)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        result = run_record(pack, environment, verdict, verdict)

        assert result.returncode != 0
        assert "scores.json" in result.stderr
        assert (pack / "scores.json").read_text() == recorded


class TestBlindness:
    def test_writes_the_same_scores_whether_or_not_the_private_key_sits_in_the_pack(self, tmp_path, environment):
        verdict = write_verdict(tmp_path, "verdict.md", verdict_with_findings(
            "### 1. 🔴 [Important][auto-review][correctness] `src/export.py:12-14`",
        ))
        without_key = write_pack(tmp_path / "without-key")
        with_key = write_pack(tmp_path / "with-key")
        (with_key / "key.json").write_text(json.dumps({
            "seed": 7,
            "labels": {"X": {"mode": "top-down"}, "Y": {"mode": "bottom-up"}},
        }))

        run_record(without_key, environment, verdict, verdict)
        run_record(with_key, environment, verdict, verdict)

        assert read_scores(with_key)["X"]["important"] == 1
        assert (with_key / "scores.json").read_bytes() == (without_key / "scores.json").read_bytes()


@pytest.fixture
def record_main():
    return runpy.run_path(str(SCRIPT), run_name="record-ab-eval-scores")["main"]


class TestScoreRecording:
    def test_preserves_perfect_comprehension_with_zero_reader_effort(self, tmp_path, capsys, record_main):
        pack = write_pack(tmp_path, comprehension_text="## Accuracy\nX: 1/1\nY: 0/8\n")
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)
        efforts = ("X-1=0,0", "X-2=51907,42", "Y-1=39554,28", "Y-2=61022,49")

        assert record_main(record_arguments(pack, verdict, verdict, efforts)) == 0

        captured = capsys.readouterr()
        assert captured.out == f"{pack / 'scores.json'}\n"
        assert captured.err == ""
        scores = read_scores(pack)
        assert scores["X"]["comprehension_correct"] == scores["X"]["comprehension_total"] == 1
        assert scores["X"]["readers"] == [{"tokens": 0, "tool_calls": 0}, {"tokens": 51907, "tool_calls": 42}]
        assert scores["Y"]["comprehension_correct"] == 0
        assert scores["Y"]["comprehension_total"] == 8

    @staticmethod
    @pytest.mark.parametrize("accuracy, diagnostic", [
        pytest.param("X: 9/9\nY: five of eight\n", "'Y: five of eight' must read", id="malformed"),
        pytest.param("X: 9/9\nY: 5/8\nY: 4/8\n", "must appear once", id="repeated"),
        pytest.param("X: 9/9\n", "missing line 'Y: <correct>/<total>'", id="missing"),
        pytest.param("X: 9/9\nY: 9/8\n", "'Y: 9/8' must have a total above 0", id="more-correct-than-total"),
        pytest.param("X: 9/9\nY: 0/0\n", "'Y: 0/0' must have a total above 0", id="zero-total"),
    ])
    def test_rejects_an_unusable_comprehension_reply(tmp_path, capsys, record_main, accuracy, diagnostic):
        pack = write_pack(tmp_path, comprehension_text=accuracy)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main(record_arguments(pack, verdict, verdict)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert str(pack / "comprehension.md") in captured.err
        assert diagnostic in captured.err
        assert not (pack / "scores.json").exists()

    @staticmethod
    @pytest.mark.parametrize("scores_text, diagnostic", [
        pytest.param(
            SCORES_TEXT.replace("Y loyalty: 2\n", ""),
            "missing line 'Y loyalty: <0-3>'",
            id="missing-loyalty",
        ),
        pytest.param(
            f"{SCORES_TEXT}\nX coverage: 1\n",
            "'X coverage' must appear once",
            id="duplicate-coverage",
        ),
        pytest.param(
            SCORES_TEXT.replace("X loyalty: 3", "X loyalty: 4"),
            "'X loyalty' must be 0-3; got 'X loyalty: 4'",
            id="out-of-range-loyalty",
        ),
    ])
    def test_refuses_an_incomplete_or_invalid_judge_score(tmp_path, capsys, record_main, scores_text, diagnostic):
        pack = write_pack(tmp_path, scores_text=scores_text)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main(record_arguments(pack, verdict, verdict)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"{pack / 'scores.md'}: {diagnostic}" in captured.err
        assert not (pack / "scores.json").exists()

    def test_records_only_numbered_findings_between_verdict_sections(self, tmp_path, record_main):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", (
            "## Tooling\n"
            "### 1. 🟢 [Nit] Missing timing receipt\n"
            "## Findings\n"
            "### 2. 🔴 [Important] Partial shipment may duplicate allocation\n"
            "### 🟢 [Nit] Editorial note\n"
            "## Dropped\n"
            "### 3. 🔴 [Important] Already verified by the receipt\n"
        ))
        empty_verdict = write_verdict(tmp_path, "empty-verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main(record_arguments(pack, verdict, empty_verdict)) == 0

        scores = read_scores(pack)
        assert (scores["X"]["coverage"], scores["X"]["loyalty"]) == (2, 3)
        assert (scores["Y"]["coverage"], scores["Y"]["loyalty"]) == (1, 2)
        assert (scores["X"]["important"], scores["X"]["nit"]) == (1, 0)
        assert (scores["Y"]["important"], scores["Y"]["nit"]) == (0, 0)

    def test_refuses_a_verdict_without_a_findings_section(self, tmp_path, capsys, record_main):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", "## Tooling\n### 1. 🟢 [Nit] Missing timing receipt\n")
        empty_verdict = write_verdict(tmp_path, "empty-verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main(record_arguments(pack, empty_verdict, verdict)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"{verdict}: no '## Findings' section" in captured.err
        assert not (pack / "scores.json").exists()

    def test_reports_a_missing_verdict_path(self, tmp_path, capsys, record_main):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)
        missing = tmp_path / "missing-verdict.md"

        assert record_main(record_arguments(pack, verdict, missing)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"{missing}: cannot read:" in captured.err
        assert not (pack / "scores.json").exists()

    @staticmethod
    @pytest.mark.parametrize("supplied, missing", [
        pytest.param("--verdict-x", "--verdict-y", id="missing-y"),
        pytest.param("--verdict-y", "--verdict-x", id="missing-x"),
    ])
    def test_reports_a_missing_required_verdict_option(tmp_path, capsys, record_main, supplied, missing):
        pack = tmp_path / "pack"
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main([str(pack), supplied, str(verdict)]) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"the following arguments are required: {missing}" in captured.err
        assert "See --help." in captured.err
        assert not (pack / "scores.json").exists()

    def test_standalone_help_explains_the_blind_recording_contract(self, capsys, record_main):
        assert record_main(["--help"]) == 0

        captured = capsys.readouterr()
        assert captured.err == ""
        assert "Record one blind A/B eval pack's scores" in captured.out
        assert "Never reads <pack>/key.json" in captured.out
        assert "--effort X-1=<tokens>,<tool_calls>" in captured.out

    def test_refuses_help_mixed_with_recording_arguments(self, tmp_path, capsys, record_main):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main([*record_arguments(pack, verdict, verdict), "--help"]) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert "unrecognized arguments: --help" in captured.err
        assert not (pack / "scores.json").exists()

    @staticmethod
    @pytest.mark.parametrize("efforts, diagnostic", [
        pytest.param((), "--effort missing for reader X-1, X-2, Y-1, Y-2", id="no-effort"),
        pytest.param(
            (*DEFAULT_EFFORTS, "Y-2=51000,30"),
            "--effort Y-2 must be given once; it is repeated",
            id="duplicate-reader",
        ),
        pytest.param(
            ("X-1=48213,37=41", *DEFAULT_EFFORTS[1:]),
            "--effort 'X-1=48213,37=41' must read <reader>=<tokens>,<tool_calls> with non-negative integers",
            id="extra-equals-sign",
        ),
        pytest.param(
            ("Z-1=48213,37", *DEFAULT_EFFORTS[1:]),
            "--effort 'Z-1=48213,37': reader 'Z-1' must be one of X-1, X-2, Y-1, Y-2",
            id="unknown-reader",
        ),
    ])
    def test_refuses_invalid_reader_effort_with_a_diagnostic(tmp_path, capsys, record_main, efforts, diagnostic):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main(record_arguments(pack, verdict, verdict, efforts)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err.strip() == diagnostic
        assert not (pack / "scores.json").exists()

    def test_refuses_to_write_scores_through_a_dangling_link(self, tmp_path, capsys, record_main):
        pack = write_pack(tmp_path)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)
        destination = tmp_path / "outside-pack.json"
        output = pack / "scores.json"
        output.symlink_to(destination)

        assert record_main(record_arguments(pack, verdict, verdict)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"{output}: cannot write:" in captured.err
        assert output.readlink() == destination
        assert not destination.exists()

    def test_refuses_to_replace_an_existing_blind_score_record(self, tmp_path, capsys, record_main):
        pack = write_pack(tmp_path)
        output = pack / "scores.json"
        recorded = '{"X": {"coverage": 3}, "Y": {"coverage": 1}}\n'
        output.write_text(recorded)
        verdict = write_verdict(tmp_path, "verdict.md", VERDICT_WITH_NO_FINDINGS)

        assert record_main(record_arguments(pack, verdict, verdict)) == 1

        captured = capsys.readouterr()
        assert captured.out == ""
        assert f"{output} already exists; scores are recorded once" in captured.err
        assert output.read_text() == recorded
