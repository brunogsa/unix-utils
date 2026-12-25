import importlib.util
import io
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNNER_NAME = "run-tests.py"


class FlushRecordingStream(io.StringIO):
    def __init__(self):
        super().__init__()
        self._buffer = io.BytesIO()
        self.flushed_chunks = []
        self.flushed_offset = 0

    @property
    def buffer(self) -> io.BytesIO:
        return self._buffer

    def flush(self):
        pending_text = self.getvalue()
        self.flushed_chunks.append(pending_text[self.flushed_offset:])
        self.flushed_offset = len(pending_text)
        super().flush()


def reported_stdout_chunks(runner, monkeypatch, passed, log):
    stream = FlushRecordingStream()
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stream)
        runner.report_pytest(passed, log)
    return stream.flushed_chunks


class TestOutputFlushing:
    @pytest.fixture
    def runner(self, monkeypatch):
        spec = importlib.util.spec_from_file_location("run-tests", REPO_ROOT / RUNNER_NAME)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, spec.name, module)
        spec.loader.exec_module(module)
        return module

    def test_should_flush_the_invalid_suite_diagnostic_before_returning(
        self, runner, monkeypatch, tmp_path
    ):
        stderr = FlushRecordingStream()
        monkeypatch.setattr(sys, "stderr", stderr)
        missing_suite = tmp_path / "missing.test.py"

        runner.report_unusable_paths([str(missing_suite)])

        assert stderr.flushed_chunks == [f"run-tests.py: {missing_suite}: no such file\n"]

    @pytest.mark.parametrize(
        "pytest_result, status",
        [((True, b"1 passed in 0.03s\n"), "PASS"), ((False, b"1 failed in 0.04s\n"), "FAIL")],
    )
    def test_should_flush_the_pytest_status_before_printing_the_report(
        self, runner, monkeypatch, pytest_result, status
    ):
        passed, log = pytest_result
        chunks = reported_stdout_chunks(runner, monkeypatch, passed, log)

        assert chunks[:1] == [f"{status}  pytest\n"]

    def test_should_flush_the_failure_header_before_replaying_the_log(self, runner, monkeypatch):
        chunks = reported_stdout_chunks(runner, monkeypatch, False, b"1 failed in 0.04s\n")

        assert chunks[1:3] == ["\n===== pytest =====\n", ""]

    def test_should_flush_the_filtered_pytest_counts_before_the_suite_tally(
        self, runner, monkeypatch
    ):
        chunks = reported_stdout_chunks(runner, monkeypatch, True, b"2 passed, 1 skipped in 0.03s\n")

        assert "pytest: 2 passed, 0 failed, 1 skipped, 0 errors\n" in chunks
