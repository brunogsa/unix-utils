"""Blackbox CLI tests for check-auto-solve-judge-coverage.py.

The auto-solve judge of address-pr-comments rules every
candidate review thread once, as AI!, AI? or none, and backs
each ruling with text and evidence a reader can open.

Fixtures: each test writes a throwaway candidates.json and
judge-rulings.json under tmp_path. Nothing reads the live repo.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-auto-solve-judge-coverage.py"
sys.path.insert(0, str(SCRIPT.parent / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

RETRY_THREAD = "PRRT_kwDOAbc123"
NAMING_THREAD = "PRRT_kwDOAbc456"
STALE_THREAD = "PRRT_kwDOAbc789"

EVERY_THREAD = [RETRY_THREAD, NAMING_THREAD, STALE_THREAD]

REVIEW_URL = "https://github.com/acme/widgets/pull/7#discussion_r1234567"
FULL_SHA = "3f9c2a7e1b4d6c8e0a2f4b6d8c0e2a4f6b8d0c2e"


def _candidate(thread_id):
    return {
        "thread_id": thread_id,
        "path": "src/widgets/cart.py",
        "line": 42,
        "comments": [{"author": "alice", "body": "Should this retry on a timeout?"}],
        "diff_hunk": "@@ -40,3 +40,4 @@\n+    response = client.get(url)",
    }


def _command(text="Retry the cart fetch once on a timeout"):
    return {"ruling": "AI!", "text": text, "evidence": ["src/widgets/cart.py:42"]}


def _question(text="Does the cart fetch already retry inside the client?"):
    return {"ruling": "AI?", "text": text, "evidence": ["src/widgets/client.py:88"]}


def _none(reason="Já tratado: o cliente já repete a chamada no timeout.", evidence=None):
    return {
        "ruling": "none",
        "text": reason,
        "evidence": ["src/widgets/client.py:88"] if evidence is None else evidence,
    }


def _every_thread_ruled():
    return {RETRY_THREAD: _command(), NAMING_THREAD: _question(), STALE_THREAD: _none()}


def _run(tmp_path, rulings, candidates=None):
    candidates_path = tmp_path / "candidates.json"
    candidates_path.write_text(
        json.dumps([_candidate(thread) for thread in (candidates or EVERY_THREAD)]),
        encoding="utf-8",
    )
    rulings_path = tmp_path / "judge-rulings.json"
    rulings_path.write_text(json.dumps(rulings), encoding="utf-8")
    return run_python_cli(SCRIPT, "--candidates", candidates_path, "--rulings", rulings_path)


class TestEveryThreadRuled:
    def test_should_pass_when_each_candidate_holds_one_command_question_or_backed_none(
        self, tmp_path
    ):
        completed = _run(tmp_path, _every_thread_ruled())

        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert completed.stdout == ""

    @pytest.mark.parametrize("evidence", [
        "src/widgets/client.py:88",
        "src/widgets/client.py:88-95",
        "Makefile:12",
        REVIEW_URL,
        FULL_SHA,
        "3f9c2a7",
    ])
    def test_should_accept_a_none_backed_by_a_path_line_a_url_or_a_sha(
        self, tmp_path, evidence
    ):
        rulings = {**_every_thread_ruled(), STALE_THREAD: _none(evidence=[evidence])}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 0, completed.stdout + completed.stderr


class TestThreadsRuledWrong:
    @pytest.mark.parametrize("kind", ["AI!", "AI?"])
    def test_rejects_a_command_or_question_without_evidence(self, tmp_path, kind):
        rulings = {**_every_thread_ruled(), RETRY_THREAD: {"ruling": kind, "text": "Check retries"}}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [f"{RETRY_THREAD}: {kind} ruling gives no evidence"]

    @pytest.mark.parametrize("kind", ["AI!", "AI?"])
    def test_rejects_a_blank_command_or_question(self, tmp_path, kind):
        rulings = {
            **_every_thread_ruled(),
            RETRY_THREAD: {"ruling": kind, "text": " ", "evidence": [REVIEW_URL]},
        }

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [f"{RETRY_THREAD}: {kind} ruling gives no reason"]

    def test_should_fail_naming_the_candidate_the_judge_left_without_a_ruling(self, tmp_path):
        rulings = _every_thread_ruled()
        del rulings[NAMING_THREAD]

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [f"{NAMING_THREAD}: no ruling"]

    @pytest.mark.parametrize("kind", ["AI:", "ai!", "skip", ""])
    def test_should_fail_a_ruling_that_is_not_a_command_a_question_or_none(
        self, tmp_path, kind
    ):
        rulings = {**_every_thread_ruled(), RETRY_THREAD: {"ruling": kind, "text": "Retry once"}}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [
            f'{RETRY_THREAD}: ruling "{kind}" is not one of AI!, AI?, none'
        ]

    def test_should_fail_a_none_whose_reason_is_blank(self, tmp_path):
        rulings = {**_every_thread_ruled(), STALE_THREAD: _none(reason="  ")}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [f"{STALE_THREAD}: none ruling gives no reason"]

    def test_should_fail_a_none_that_cites_no_evidence(self, tmp_path):
        rulings = {**_every_thread_ruled(), STALE_THREAD: _none(evidence=[])}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [f"{STALE_THREAD}: none ruling gives no evidence"]

    # Each value looks like evidence to a loose match but opens
    # nothing: a Portuguese word spelled in hex letters, a bare
    # number, a clock time, a sentence naming a file.
    @pytest.mark.parametrize("evidence", [
        "acabada",
        "1234567",
        "10:30",
        "see client.py",
        "https://",
    ])
    def test_should_fail_a_none_whose_evidence_a_reader_cannot_open(self, tmp_path, evidence):
        rulings = {**_every_thread_ruled(), STALE_THREAD: _none(evidence=[evidence])}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == [
            f'{STALE_THREAD}: evidence "{evidence}" is not a path:line, URL or SHA'
        ]

    def test_should_fail_naming_a_ruled_thread_that_is_not_a_candidate(self, tmp_path):
        rulings = {**_every_thread_ruled(), "PRRT_kwDOAbc000": _command()}

        completed = _run(tmp_path, rulings)

        assert completed.returncode == 1
        assert completed.stdout.splitlines() == ["PRRT_kwDOAbc000: not a candidate thread"]


class TestUnusableInput:
    def test_rejects_duplicate_rulings_for_one_thread(self, tmp_path):
        candidates_path = tmp_path / "candidates.json"
        candidates_path.write_text(json.dumps([_candidate(RETRY_THREAD)]), encoding="utf-8")
        rulings_path = tmp_path / "judge-rulings.json"
        ruling = json.dumps(_command())
        rulings_path.write_text(
            f'{{"{RETRY_THREAD}":{ruling},"{RETRY_THREAD}":{ruling}}}', encoding="utf-8"
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--candidates", str(candidates_path),
             "--rulings", str(rulings_path)],
            capture_output=True, text=True,
        )

        assert completed.returncode == 2
        assert RETRY_THREAD in completed.stderr

    def test_should_exit_2_naming_the_rulings_file_when_it_is_missing(self, tmp_path):
        candidates_path = tmp_path / "candidates.json"
        candidates_path.write_text(json.dumps([_candidate(RETRY_THREAD)]))

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--candidates", str(candidates_path),
             "--rulings", str(tmp_path / "judge-rulings_missing.json")],
            capture_output=True, text=True,
        )

        assert completed.returncode == 2
        assert "judge-rulings_missing.json" in completed.stderr

    def test_should_exit_2_naming_the_rulings_file_when_it_is_not_a_json_object(self, tmp_path):
        candidates_path = tmp_path / "candidates.json"
        candidates_path.write_text(json.dumps([_candidate(RETRY_THREAD)]))
        rulings_path = tmp_path / "judge-rulings.json"
        rulings_path.write_text(json.dumps([_command()]))

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--candidates", str(candidates_path),
             "--rulings", str(rulings_path)],
            capture_output=True, text=True,
        )

        assert completed.returncode == 2
        assert "judge-rulings.json" in completed.stderr
