import importlib
import io
import os
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
THREAD_ID = "019b3c52-7e1a-7d44-8f0b-2c6a91d4e5f3"


def prepare_scratchpad_under_umask(monkeypatch, root, umask):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    scratchpad = importlib.import_module("codex_scratchpad")
    previous_umask = os.umask(umask)
    try:
        return scratchpad.main([THREAD_ID], io.StringIO(""), root)
    finally:
        os.umask(previous_umask)


def test_should_create_the_scratchpad_dirs_private_to_their_owner_under_a_group_writable_umask(tmp_path, monkeypatch):
    root = tmp_path / "agent-cli" / "codex"

    exit_code = prepare_scratchpad_under_umask(monkeypatch, root, 0o002)

    created = [tmp_path / "agent-cli", root, root / THREAD_ID, root / THREAD_ID / "scratchpad"]
    assert exit_code == 0
    assert {str(path): oct(path.stat().st_mode & 0o777) for path in created} == {
        str(path): oct(0o700) for path in created
    }


def test_should_leave_the_mode_of_a_scratchpad_root_that_already_exists_unchanged(tmp_path, monkeypatch):
    root = tmp_path / "codex"
    root.mkdir(mode=0o755)
    root.chmod(0o755)

    exit_code = prepare_scratchpad_under_umask(monkeypatch, root, 0o002)

    assert exit_code == 0
    assert oct(root.stat().st_mode & 0o777) == oct(0o755)


def test_should_find_the_same_checkout_root_from_source_and_mutation_sandbox(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    scratchpad = importlib.import_module("codex_scratchpad")
    checkout = tmp_path.resolve() / "agent_cli"
    scripts = checkout / "scripts"

    assert scratchpad._checkout_root(scripts / "codex_scratchpad.py") == checkout
    assert scratchpad._checkout_root(scripts / "mutants" / "codex_scratchpad.py") == checkout


@pytest.fixture
def scratchpad_module(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS_DIR))
    return importlib.import_module("codex_scratchpad")


def test_untrusted_file_warning_names_the_skipped_path_and_reason(scratchpad_module, capsys):
    scratchpad_module.note_untrusted_file("example.md", "unreadable file")
    stderr = capsys.readouterr().err
    assert "example.md" in stderr
    assert "unreadable file" in stderr


@pytest.mark.parametrize("target", [f"project/{THREAD_ID}", "-project/other-session"])
def test_unexpected_legacy_alias_reports_the_rejected_session(scratchpad_module, tmp_path, target):
    (tmp_path / target / "scratchpad").mkdir(parents=True)
    session = tmp_path / THREAD_ID
    session.symlink_to(target, target_is_directory=True)
    skipped = []
    result = scratchpad_module.read_legacy_tasklist(
        session / "scratchpad", note_skipped=lambda path, reason: skipped.append((path, reason))
    )
    assert result is None
    assert len(skipped) == 1
    path, reason = skipped[0]
    assert path == session
    assert reason and "alias" in reason.lower()


def test_group_writable_legacy_directory_reports_why_it_cannot_be_read(scratchpad_module, tmp_path):
    scratchpad = tmp_path / THREAD_ID / "scratchpad"
    scratchpad.mkdir(parents=True)
    scratchpad.chmod(0o770)
    skipped = []
    result = scratchpad_module.read_legacy_tasklist(
        scratchpad, note_skipped=lambda path, reason: skipped.append((path, reason))
    )
    assert result is None
    assert len(skipped) == 1
    path, reason = skipped[0]
    assert path == scratchpad
    assert "group- or world-writable" in reason


def test_legacy_scratchpad_open_error_reaches_the_caller_with_path_and_error(scratchpad_module, tmp_path):
    scratchpad = tmp_path / THREAD_ID / "scratchpad"
    scratchpad.parent.mkdir()
    scratchpad.touch()
    skipped = []
    result = scratchpad_module.read_legacy_tasklist(
        scratchpad, note_skipped=lambda path, reason: skipped.append((path, reason))
    )
    assert result is None
    assert len(skipped) == 1
    path, reason = skipped[0]
    assert path == scratchpad
    assert isinstance(reason, NotADirectoryError)


def test_missing_tasklist_retains_the_durable_location(scratchpad_module, tmp_path):
    durable = tmp_path / "durable" / "tasklist.md"
    scratchpad = tmp_path / THREAD_ID / "scratchpad"
    assert scratchpad_module.read_session_tasklist(durable, scratchpad=scratchpad) == (durable, None)
