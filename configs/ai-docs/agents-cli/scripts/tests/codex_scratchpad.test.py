import importlib
import io
import os
from pathlib import Path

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
