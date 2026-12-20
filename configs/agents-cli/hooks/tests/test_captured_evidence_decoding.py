from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def ascii_default_evidence_path(tmp_path, monkeypatch):
    hooks_tests = Path(__file__).resolve().parent
    monkeypatch.syspath_prepend(str(hooks_tests.parent))
    monkeypatch.syspath_prepend(str(hooks_tests))
    evidence_path = tmp_path / "evidence.md"
    real_read_text = Path.read_text

    def read_text(path, encoding=None, errors=None, **kwargs):
        if path == evidence_path and encoding is None:
            encoding = "ascii"
        return real_read_text(path, encoding=encoding, errors=errors, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    return evidence_path


@pytest.mark.parametrize(("output_bytes", "expected_output"), [
    pytest.param("café".encode("utf-8"), "café", id="utf8-under-ascii-default"),
    pytest.param(b"malformed \xff", "malformed \ufffd", id="malformed-utf8"),
])
def test_reads_unstamped_red_evidence_with_utf8_and_replacement_for_invalid_bytes(
    ascii_default_evidence_path, output_bytes, expected_output,
):
    captured_evidence = import_module("lib.tdd_commit_evidence.captured_evidence")
    support = import_module("tdd_commit_evidence_test_support")
    evidence_path = ascii_default_evidence_path
    evidence_path.write_bytes(support.RED_ENTRY.encode("utf-8") + output_bytes + b"\n")
    expected = captured_evidence.red_proof.RedEntry(
        support.RED_ENTRY + expected_output + "\n",
        support.recorded_log_digest(support.RED_ENTRY),
        datetime(2026, 11, 16, 14, 18, 55, tzinfo=timezone.utc),
    )

    assert captured_evidence.get_unstamped_red_entries(evidence_path, []) == [expected]
