import uuid
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def capture_records(monkeypatch):
    hooks_tests = Path(__file__).resolve().parent
    monkeypatch.syspath_prepend(str(hooks_tests.parent))
    monkeypatch.syspath_prepend(str(hooks_tests))
    capture_calls = import_module("lib.tdd_commit_evidence.capture_calls")
    support = import_module("tdd_commit_evidence_test_support")
    monkeypatch.setattr(capture_calls, "is_committed_unchanged", lambda path: True)
    script = capture_calls.CAPTURE_SCRIPTS[0]

    def records(*, entry, call_id, command, log_path=None):
        kind = entry.split()[1]
        log_option = f" --log {log_path}" if log_path is not None else ""
        call = f"{script} --label parser-proof --kind {kind}{log_option} -- '{command}'"
        return support.bash_run_records(call_id, call, support.get_stamp_line(entry))

    return records


@pytest.fixture
def session_id():
    sid = f"pyhook-{uuid.uuid4().hex[:8]}"
    yield sid
    for path in Path("/tmp").glob(f"implement_{sid}*"):
        if path.is_dir() and not path.is_symlink():
            path.rmdir()
        else:
            path.unlink()
