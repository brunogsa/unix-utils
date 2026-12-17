import json
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def intent_fetch(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("issue_context.intent_fetch")


def test_retries_a_timed_out_fetch_and_decodes_its_response(intent_fetch, monkeypatch):
    outcomes = iter([(None, True, ""), ('{"title":"Example"}', False, "")])

    def run(command, timeout_seconds):
        assert command == ["test-tracker", "EX-123"]
        assert timeout_seconds == 0.5
        return next(outcomes)

    monkeypatch.setattr(intent_fetch, "run_fetcher_full", run)

    assert intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5, json.loads) == {
        "title": "Example",
    }


def test_reports_the_key_and_last_failure_after_the_retry(intent_fetch, monkeypatch):
    outcomes = iter([(None, False, ""), (None, False, "  Service unavailable  ")])
    monkeypatch.setattr(intent_fetch, "run_fetcher_full", lambda *_: next(outcomes))

    with pytest.raises(intent_fetch.IntentFetchError, match=r"^EX-123 Service unavailable \(2 attempts\)$"):
        intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5)


@pytest.mark.parametrize(
    ("did_time_out", "detail"),
    [(True, r"timed out after 0\.5s"), (False, "fetch failed without a diagnostic")],
)
def test_reports_a_diagnostic_when_the_fetcher_has_no_output(intent_fetch, monkeypatch, did_time_out, detail):
    monkeypatch.setattr(intent_fetch, "run_fetcher_full", lambda *_: (None, did_time_out, ""))

    with pytest.raises(intent_fetch.IntentFetchError, match=rf"^EX-123 {detail} \(2 attempts\)$"):
        intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5)


def test_authoritative_not_found_returns_none_after_one_call(intent_fetch, monkeypatch):
    outcomes = iter([(None, False, "Failed to view issue: Issue EX-123 not found.")])
    monkeypatch.setattr(intent_fetch, "run_fetcher_full", lambda *_: next(outcomes))

    assert intent_fetch._run_with_one_retry(["test-tracker", "EX-123"], "EX-123", 0.5) is None
