"""pytest suite for codex_probe_helpers.py.

Only the tmux call is faked: the fake records the argv the
helper would hand to tmux, so each case reads back the command
line the probe window would run. The worktree cases run real
git against a throwaway repo in tmp_path, never unix-utils.
"""

import inspect
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

import codex_probe_helpers
import probe_codex_phase1 as phase1

from tests.ab_eval_test_support import private_git_environment
from quality_metrics.tools import ToolError
from checkout.reserved_checkout import DELEGATION
from tests.worktree_test_support import (
    CAPACITY, LIFECYCLE, assert_slot_reusable, reserve, reserve_last_slot, track_instructions,
)

PANE_ID = "%7"


def window_command(monkeypatch, tmp_path, **kwargs):
    """Return the command tmux runs in the new window."""
    calls = []

    def fake_run(argv, **_):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    pane = codex_probe_helpers.open_codex_window(tmp_path, **kwargs)
    assert pane == PANE_ID
    argv = calls[0]
    return argv[argv.index(str(tmp_path)) + 1:]


def test_should_launch_codex_without_the_shared_daemon(monkeypatch, tmp_path):
    command = window_command(monkeypatch, tmp_path)

    assert command == ["codex", "--no-daemon"]


def test_should_keep_the_caller_codex_args_after_the_no_daemon_flag(
    monkeypatch, tmp_path
):
    command = window_command(
        monkeypatch, tmp_path, extra_args=("resume", "--last")
    )

    assert command == ["codex", "--no-daemon", "resume", "--last"]


def test_should_leave_another_command_untouched(monkeypatch, tmp_path):
    command = window_command(
        monkeypatch, tmp_path, extra_args=("--model", "opus"),
        command="claude",
    )

    assert command == ["claude", "--model", "opus"]


def test_waits_for_a_fresh_session_before_yielding_the_pane(monkeypatch, tmp_path):
    sleeps = []

    def fake_run(argv, **_):
        stdout = f"{PANE_ID}\n" if argv[1] == "new-window" else ""
        return subprocess.CompletedProcess(argv, 0, stdout=stdout)

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", sleeps.append)

    with codex_probe_helpers.codex_session(work_dir=tmp_path) as session:
        assert session == (PANE_ID, tmp_path)
        assert sleeps == [codex_probe_helpers.CODEX_STARTUP_SECONDS]


def test_uses_the_default_codex_command_and_removes_the_temporary_workspace(monkeypatch, tmp_path):
    commands = []

    def fake_run(argv, **_):
        commands.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", lambda _: None)
    monkeypatch.setattr(codex_probe_helpers.tempfile, "tempdir", str(tmp_path))

    with codex_probe_helpers.codex_session() as (pane, work_dir):
        assert pane == PANE_ID
        assert work_dir.is_dir()
        assert work_dir.name.startswith("probe-session-")
        assert commands[0][-2:] == ["codex", "--no-daemon"]

    assert not work_dir.exists()
    assert commands[-1] == ["tmux", "kill-pane", "-t", PANE_ID]


WINDOW_ID = "@3"


def fake_tmux(monkeypatch, listed_panes, sleeps, pane_text=""):
    """Fake tmux and record each sleep.

    list-panes renders its -F format once per listed pane, every
    pane sitting in window WINDOW_ID; capture-pane prints
    pane_text, and send-keys prints nothing.
    """

    def fake_run(argv, **_):
        if argv[1] == "list-panes":
            row_format = argv[argv.index("-F") + 1]
            listing = "".join(
                row_format.replace("#{pane_id}", pane)
                .replace("#{window_id}", WINDOW_ID) + "\n"
                for pane in listed_panes)
            return subprocess.CompletedProcess(argv, 0, stdout=listing)
        if argv[1] == "capture-pane":
            return subprocess.CompletedProcess(argv, 0, stdout=pane_text)
        return subprocess.CompletedProcess(argv, 0, stdout="")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", sleeps.append)


def test_should_find_a_listed_pane(monkeypatch):
    fake_tmux(monkeypatch, [PANE_ID, "%8"], [])

    assert codex_probe_helpers.pane_exists(PANE_ID)


def test_should_not_find_a_pane_tmux_no_longer_lists(monkeypatch):
    fake_tmux(monkeypatch, ["%8"], [])

    assert not codex_probe_helpers.pane_exists(PANE_ID)


def test_should_not_match_a_pane_id_that_only_starts_the_same(monkeypatch):
    fake_tmux(monkeypatch, ["%70"], [])

    assert not codex_probe_helpers.pane_exists(PANE_ID)


def test_should_raise_pane_gone_at_once_when_waiting_on_a_dead_pane(
    monkeypatch
):
    sleeps = []
    fake_tmux(monkeypatch, [], sleeps, pane_text="the text")

    with pytest.raises(codex_probe_helpers.PaneGoneError, match="pane gone"):
        codex_probe_helpers.wait_for_pane_text(PANE_ID, "the text", 600)

    assert sleeps == []


def test_should_return_the_pane_when_waiting_on_a_live_window_id(
    monkeypatch
):
    fake_tmux(monkeypatch, [PANE_ID], [], pane_text="• HANDOFF_5f2c91ab")

    content = codex_probe_helpers.wait_for_pane_text(
        WINDOW_ID, "HANDOFF_5f2c91ab", 600
    )

    assert content == "• HANDOFF_5f2c91ab"


def test_should_return_the_pane_when_a_live_pane_shows_the_text(monkeypatch):
    fake_tmux(monkeypatch, [PANE_ID], [], pane_text="the text")

    content = codex_probe_helpers.wait_for_pane_text(
        PANE_ID, "the text", 600
    )

    assert content == "the text"


CLAUDE_TRUST_DIALOG = """\
────────────────────────────────────────────────
 Accessing workspace:

 /private/tmp/probe-phase1-claude-k3j2

 Quick safety check: Is this a project you created or one you trust?

 ❯ 1. Yes, I trust this folder
   2. No, exit

 Enter to confirm · Esc to cancel
"""

CLAUDE_COMPOSER = """\
────────────────────────────────────────────────
❯
────────────────────────────────────────────────
  [Max] Opus 5.5 medium opus · Ctx 12.4k 6% · $0.04
"""


def fake_claude_tmux(monkeypatch, pane_texts, sent_keys):
    """Fake tmux for a Claude window whose screen changes.

    Each capture-pane prints the next of pane_texts, holding on
    the last one; each send-keys key lands in sent_keys.
    """
    screens = iter(pane_texts)
    last_screen = [pane_texts[0]]

    def fake_run(argv, **_):
        if argv[1] == "new-window":
            return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")
        if argv[1] == "list-panes":
            return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")
        if argv[1] == "capture-pane":
            last_screen[0] = next(screens, last_screen[0])
            return subprocess.CompletedProcess(argv, 0, stdout=last_screen[0])
        if argv[1] == "send-keys":
            sent_keys.append(argv[-1])
        return subprocess.CompletedProcess(argv, 0, stdout="")

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", fake_run)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", lambda _: None)


def test_should_never_press_a_key_on_claudes_folder_trust_dialog(
    monkeypatch, tmp_path
):
    sent_keys = []
    fake_claude_tmux(
        monkeypatch, [CLAUDE_TRUST_DIALOG, CLAUDE_COMPOSER], sent_keys
    )

    with codex_probe_helpers.claude_session(work_dir=tmp_path) as (pane, _):
        keys_before_first_prompt = list(sent_keys)

    assert pane == PANE_ID
    assert keys_before_first_prompt == []


def test_should_open_a_claude_session_in_a_detached_worktree_when_given_no_work_dir(
    monkeypatch, tmp_path
):
    worktree = tmp_path / "probe-session-worktree"
    new_window_dirs = []
    fake_claude_tmux(monkeypatch, [CLAUDE_COMPOSER], [])
    fake_run = codex_probe_helpers.subprocess.run

    def recording_run(argv, **kwargs):
        if argv[1] == "new-window":
            new_window_dirs.append(argv[argv.index("-c") + 1])
        return fake_run(argv, **kwargs)

    @contextmanager
    def fake_detached_worktree(**_):
        yield worktree

    monkeypatch.setattr(codex_probe_helpers.subprocess, "run", recording_run)
    monkeypatch.setattr(
        codex_probe_helpers, "detached_worktree", fake_detached_worktree
    )

    with codex_probe_helpers.claude_session() as (_, work_dir):
        pass

    assert work_dir == worktree
    assert new_window_dirs == [str(worktree)]


def test_should_fail_a_claude_session_whose_composer_never_shows(
    monkeypatch, tmp_path
):
    fake_claude_tmux(monkeypatch, [CLAUDE_TRUST_DIALOG], [])
    monkeypatch.setattr(
        codex_probe_helpers, "CLAUDE_COMPOSER_TIMEOUT_SECONDS", 0
    )

    with pytest.raises(AssertionError, match="composer never showed"):
        with codex_probe_helpers.claude_session(work_dir=tmp_path):
            pass


def test_should_say_the_pane_was_blank_when_claudes_composer_never_shows_on_an_all_whitespace_pane(
    monkeypatch, tmp_path
):
    fake_claude_tmux(monkeypatch, ["   \n\n" + " " * 120 + "\n\t\n"], [])
    monkeypatch.setattr(
        codex_probe_helpers, "CLAUDE_COMPOSER_TIMEOUT_SECONDS", 0
    )

    with pytest.raises(AssertionError, match="pane was blank"):
        with codex_probe_helpers.claude_session(work_dir=tmp_path):
            pass


def test_should_show_only_the_non_blank_pane_lines_when_a_pane_wait_fails_on_a_pane_with_text():
    scrollback = "• (_')> Hello.\n   \n  DONE_1eb9934b\n\n\t\n"

    failure_text = codex_probe_helpers.get_pane_failure_text(scrollback)

    assert failure_text == "• (_')> Hello.\n  DONE_1eb9934b"


@pytest.mark.parametrize(
    ("footer", "tokens"),
    [
        ("opus · Ctx 36.2k 10% · $0.59", 36200),
        ("opus · Ctx 1.2M 80% · $9.10", 1200000),
        ("opus · Ctx 512 1% · $0.01", 512),
    ],
)
def test_should_read_the_context_tokens_from_the_hud_footer(footer, tokens):
    assert codex_probe_helpers.parse_ctx_tokens(footer) == tokens


def test_should_read_no_context_tokens_from_a_footer_without_a_ctx_item():
    footer = "gpt-6.2-astra high gpt-6.2-astra\n7d 12% ▓░│░░░░░░░ in 4d"

    assert codex_probe_helpers.parse_ctx_tokens(footer) is None


def test_should_read_no_context_tokens_when_the_ctx_item_holds_only_a_percent():
    assert codex_probe_helpers.parse_ctx_tokens("opus · Ctx 10% · $0.59") is None


git = codex_probe_helpers.git
SOURCE_BRANCH = "main"
CODEX_BRANCH = "codex/probe-head"


@pytest.fixture
def source(tmp_path, monkeypatch):
    for key in tuple(os.environ):
        if key.startswith("GIT_") or key in DELEGATION:
            monkeypatch.delenv(key)
    for key, value in private_git_environment(tmp_path).items():
        monkeypatch.setenv(key, value)
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "-q", "-b", SOURCE_BRANCH)
    (source / "README.md").write_text("probe source repo\n")
    git(source, "add", "README.md")
    git(source, "commit", "-q", "-m", "Seed the probe source repo")
    return source


def listed_worktrees(source):
    porcelain = git(source, "worktree", "list", "--porcelain")
    return [Path(line.split(" ", 1)[1]).resolve()
            for line in porcelain.splitlines()
            if line.startswith("worktree ")]


def branch_names(source):
    return git(source, "for-each-ref", "--format=%(refname:short)",
               "refs/heads").splitlines()


def branch_tips(source):
    return git(source, "for-each-ref", "--format=%(refname) %(objectname)",
               "refs/heads")


def test_should_check_out_the_source_repos_current_commit_as_a_detached_linked_worktree(
        source):
    head = git(source, "rev-parse", "HEAD")

    with codex_probe_helpers.detached_worktree(source) as work_dir:
        assert git(work_dir, "rev-parse", "HEAD") == head
        assert git(work_dir, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
        assert work_dir.resolve() in listed_worktrees(source)


def test_should_reserve_the_last_slot_for_a_detached_probe_and_release_it_on_exit(source):
    reserve(source, "batch", CAPACITY - 1)
    with codex_probe_helpers.detached_worktree(source) as work_dir:
        assert work_dir.parent == source.resolve() / ".worktrees"
        assert reserve(source, "waiter")["status"] == "queued"

    assert not work_dir.exists()
    assert listed_worktrees(source) == [source.resolve()]
    assert reserve(source, "waiter")["status"] == "reserved"


def test_should_return_the_delegated_slot_without_passing_it_to_a_regular_probe(source, monkeypatch):
    delegation = reserve_last_slot(source)
    for name, value in delegation.items():
        monkeypatch.setenv(name, value)
    with codex_probe_helpers.detached_worktree(source) as work_dir:
        assert work_dir.name == "autumn-verification"
        assert set(DELEGATION).isdisjoint(os.environ)

    assert_slot_reusable(source, delegation)
    assert {key: os.environ[key] for key in DELEGATION} == delegation


def test_should_refuse_a_detached_probe_at_capacity_without_running_in_the_source(source):
    reserve(source, "batch", CAPACITY)
    with pytest.raises(ToolError, match="queued"):
        with codex_probe_helpers.detached_worktree(source):
            pytest.fail("probe started with every slot reserved")


@pytest.mark.parametrize("name", ["AGENTS.md", ".env.local", "evidence.txt", "README.md"])
def test_should_hold_the_checkout_and_its_slot_for_unknown_changes(source, name):
    reserve(source, "batch", CAPACITY - 1)
    work_dir = None
    with pytest.raises(ToolError):
        with codex_probe_helpers.detached_worktree(source) as work_dir:
            (work_dir / name).write_text("unpublished edits\n")

    assert work_dir is not None
    assert (work_dir / name).read_text() == "unpublished edits\n"
    assert work_dir in listed_worktrees(source)
    assert reserve(source, "waiter")["status"] == "queued"


def test_should_remove_the_worktree_and_its_listing_when_the_probe_fails(
        source):
    work_dir = None

    with pytest.raises(RuntimeError, match="probe failed"):
        with codex_probe_helpers.detached_worktree(source) as work_dir:
            raise RuntimeError("probe failed")

    assert work_dir is not None
    assert not work_dir.exists()
    assert listed_worktrees(source) == [source.resolve()]


def test_should_leave_the_source_repos_branches_and_status_unchanged(
        source):
    git(source, "branch", "release-2026-11")
    (source / "notes.txt").write_text("another session's draft\n")
    branches_before = branch_tips(source)
    status_before = git(source, "status", "--porcelain")

    with codex_probe_helpers.detached_worktree(source) as work_dir:
        assert not (work_dir / "notes.txt").exists()

    assert branch_tips(source) == branches_before
    assert git(source, "status", "--porcelain") == status_before


@pytest.fixture
def probe_session(source, monkeypatch):
    for name in ("require_codex", "require_tmux", "require_user_install"):
        monkeypatch.setattr(phase1, name, lambda: None)
    monkeypatch.setattr(phase1, "unix_utils_root", lambda: source)
    monkeypatch.setattr(codex_probe_helpers, "unix_utils_root", lambda: source)
    monkeypatch.setattr(codex_probe_helpers.time, "sleep", lambda _: None)
    monkeypatch.setattr(codex_probe_helpers.tempfile, "tempdir", str(source.parent))
    windows = []
    run = subprocess.run

    def fake_tmux(argv, **kwargs):
        if argv[0] != "tmux":
            return run(argv, **kwargs)
        if argv[1] == "new-window":
            env = dict(arg.split("=", 1) for index, arg in enumerate(argv)
                       if argv[index - 1] == "-e")
            windows.append((Path(argv[argv.index("-c") + 1]), env))
        return subprocess.CompletedProcess(argv, 0, stdout=f"{PANE_ID}\n")

    monkeypatch.setattr(subprocess, "run", fake_tmux)
    monkeypatch.setattr(phase1, "ask", lambda *_: "")
    return windows


@pytest.mark.parametrize("changed", [False, True], ids=["verified", "changed"])
def test_should_retire_only_the_original_team_instructions(source, probe_session, changed):
    session = inspect.unwrap(phase1.team_agents_run)()
    run = next(session)
    checkout = run["dir"]
    phase1.test_should_leave_the_team_agents_md_unchanged(run)
    if changed:
        run["file"].write_text("A teammate edited the rules.\n")
        with pytest.raises(ToolError):
            session.close()
        assert run["file"].read_text() == "A teammate edited the rules.\n"
        assert checkout in listed_worktrees(source)
    else:
        session.close()
        assert not checkout.exists()
        assert listed_worktrees(source) == [source.resolve()]
        assert checkout.parent == source.resolve() / ".worktrees"
    assert set(DELEGATION).isdisjoint(probe_session[0][1])


@pytest.mark.parametrize("changed", [False, True], ids=["verified", "changed"])
def test_team_probe_preserves_tracked_rules_and_holds_only_changed_instructions(
        source, probe_session, monkeypatch, changed):
    track_instructions(source)
    git(source, "add", "AGENTS.md", "CLAUDE.md")
    git(source, "commit", "-qm", "Share team instructions")
    original = (source / "AGENTS.md").read_bytes()
    draft = b"Unpublished instructions.\r\n"
    (source / "AGENTS.md").write_bytes(draft)
    reserve(source, "batch", CAPACITY - 1)

    def answer(pane, prompt):
        directory, env = probe_session[-1]
        assert set(DELEGATION).isdisjoint(env)
        assert prompt == "What is the team passphrase?"
        rules = directory / "AGENTS.md"
        assert not rules.is_symlink()
        passphrase = re.search(r"TEAM_[0-9a-f]+", rules.read_text())
        assert passphrase is not None
        return phase1.CANARY + " " + passphrase.group()

    monkeypatch.setattr(phase1, "ask", answer)
    session = inspect.unwrap(phase1.team_agents_run)()
    try:
        run = next(session)
    except FileExistsError as error:
        pytest.fail(f"Tracked instructions prevented the team session from starting: {error}")
    checkout, = [path for path in listed_worktrees(source) if path != source.resolve()]
    assert checkout.parent == source.resolve() / ".worktrees"
    assert run["file"].resolve() == (probe_session[0][0] / "AGENTS.md").resolve()
    assert (checkout / "AGENTS.md").read_bytes() == original
    assert (checkout / "CLAUDE.md").readlink() == Path("AGENTS.md")
    phase1.test_should_load_a_team_agents_md_beside_the_global_one(run)
    phase1.test_should_leave_the_team_agents_md_unchanged(run)
    assert reserve(source, "waiter")["status"] == "queued"
    if changed:
        run["file"].write_bytes(draft)
        with pytest.raises(ToolError):
            session.close()
        assert run["file"].read_bytes() == draft
        assert checkout in listed_worktrees(source)
        assert reserve(source, "waiter")["status"] == "queued"
    else:
        session.close()
        assert listed_worktrees(source) == [source.resolve()]
        assert reserve(source, "waiter")["status"] == "reserved"
    assert (source / "AGENTS.md").read_bytes() == draft
    assert (source / "CLAUDE.md").readlink() == Path("AGENTS.md")


@pytest.fixture(params=["ordinary", "delegated"])
def probe_capacity(request, source, monkeypatch):
    if request.param == "ordinary":
        reserve(source, "batch", CAPACITY - 1)
        return None
    delegation = reserve_last_slot(source)
    for key, value in delegation.items():
        monkeypatch.setenv(key, value)
    return delegation


def assert_unused_probe_released(source, delegation):
    assert listed_worktrees(source) == [source.resolve()]
    if delegation:
        assert {key: os.environ[key] for key in DELEGATION} == delegation
        assert_slot_reusable(source, delegation)
    else:
        assert reserve(source, "waiter")["status"] == "reserved"


@pytest.mark.parametrize("target", ["file", "symlink"])
def test_refusing_a_tracked_prompt_preserves_its_target_and_returns_capacity(
        source, probe_capacity, target):
    prompt = source / "prompt.md"
    outside = source.parent / "draft.md"
    outside.write_bytes(b"Private draft\r\n")
    if target == "symlink":
        prompt.symlink_to(outside)
    else:
        prompt.write_bytes(b"Tracked prompt\r\n")
    git(source, "add", "prompt.md")
    git(source, "commit", "-qm", "Track the existing prompt")

    with pytest.raises((OSError, ToolError)):
        with codex_probe_helpers.detached_worktree(source, instructions=("prompt.md", b"Probe")):
            pytest.fail("Probe started with an occupied prompt path")

    assert outside.read_bytes() == b"Private draft\r\n"
    assert git(source, "status", "--porcelain", "--", "prompt.md") == ""
    assert_unused_probe_released(source, probe_capacity)


def test_denied_prompt_creation_releases_a_clean_checkout_and_returns_capacity(
        source, probe_capacity, monkeypatch):
    open_file = Path.open
    denied = []

    def deny_prompt(path, *args, **kwargs):
        if path.name == "prompt.md" and path.parent in listed_worktrees(source)[1:]:
            denied.append(path)
            raise PermissionError("Cannot create prompt")
        return open_file(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_prompt)
    with pytest.raises((PermissionError, ToolError)):
        with codex_probe_helpers.detached_worktree(source, instructions=("prompt.md", b"Probe")):
            pytest.fail("Probe started after prompt creation failed")

    assert denied
    assert_unused_probe_released(source, probe_capacity)


@pytest.mark.parametrize("ignored", [False, True], ids=["visible", "ignored"])
def test_another_writers_identical_prompt_keeps_its_checkout_and_reservation(
        source, probe_capacity, monkeypatch, ignored):
    if ignored:
        (source / ".gitignore").write_text("/prompt.md\n")
        git(source, "add", ".gitignore")
        git(source, "commit", "-qm", "Ignore local prompts")
    contents = b"Summarize the invoice changes.\n"
    open_file = Path.open
    arrivals = []

    def race_prompt(path, mode="r", *args, **kwargs):
        if path.name == "prompt.md" and "x" in mode and path.parent in listed_worktrees(source)[1:]:
            with open_file(path, "xb") as writer:
                writer.write(contents)
                arrivals.append((path, os.fstat(writer.fileno())))
        return open_file(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", race_prompt)
    with pytest.raises((OSError, ToolError)):
        with codex_probe_helpers.detached_worktree(source, instructions=("prompt.md", contents)):
            pytest.fail("Probe started with another writer's prompt")

    (prompt, original), = arrivals
    assert prompt.parent in listed_worktrees(source)
    assert os.path.samestat(original, prompt.lstat())
    assert prompt.read_bytes() == contents
    assert reserve(source, "waiter")["status"] == "queued"
    if probe_capacity:
        assert {key: os.environ[key] for key in DELEGATION} == probe_capacity
        assert reserve(source, "verification")["slots"] == [probe_capacity["HARNESS_WORKTREE_SLOT"]]


def create_codex_checkout(parent, env, base):
    if not all(env.get(name) for name in DELEGATION):
        checkout = parent.parent / "unreserved-codex"
        git(parent, "worktree", "add", "-q", "-b", CODEX_BRANCH, str(checkout), base)
        return checkout.resolve()
    run, item, slot = (env[name] for name in DELEGATION)
    destination = git(parent, "branch", "--show-current") or SOURCE_BRANCH
    created = subprocess.run(
        [sys.executable, LIFECYCLE, "create", "--run", run, "--item", item,
         "--slot", slot, "--base", base, "--branch", CODEX_BRANCH,
         "--destination", destination],
        cwd=parent, capture_output=True, text=True, check=True, timeout=30,
    )
    checkout = Path(json.loads(created.stdout)["path"])
    git(checkout, "branch", "--set-upstream-to", destination)
    return checkout


@pytest.fixture
def nested_probe(source, probe_session, monkeypatch):
    def run_probe(reply):
        def answer(pane, prompt):
            parent, env = probe_session[-1]
            head = git(parent, "rev-parse", "HEAD")
            return reply(parent, env, head)

        monkeypatch.setattr(phase1, "ask", answer)
        phase1.test_should_branch_a_worktree_from_the_current_head()

    return run_probe


def test_should_queue_the_whole_nested_probe_when_only_one_slot_remains(
        source, nested_probe, probe_session):
    reserve(source, "batch", CAPACITY - 1)
    with pytest.raises(ToolError, match="queued"):
        nested_probe(lambda *_: pytest.fail("Codex started without two free slots"))

    assert probe_session == []
    assert listed_worktrees(source) == [source.resolve()]
    assert branch_names(source) == [SOURCE_BRANCH]
    assert reserve(source, "waiter")["status"] == "reserved"


def test_should_remove_both_owned_checkouts_and_the_child_branch_at_the_new_probe_head(
        source, nested_probe, probe_session):
    initial = git(source, "rev-parse", "HEAD")
    reserve(source, "batch", CAPACITY - 2)
    children = []

    def answer(parent, env, head):
        assert head != initial
        assert git(parent, "rev-parse", "HEAD^") == initial
        child = create_codex_checkout(parent, env, head)
        children.append(child)
        assert reserve(source, "waiter")["status"] == "queued"
        return f"WT_HEAD: {git(child, 'rev-parse', 'HEAD')}\nWT_PATH: {child}"

    nested_probe(answer)
    parent, env = probe_session.pop()
    assert all(env.get(name) for name in DELEGATION)
    assert children[0].parent == parent.parent == source.resolve() / ".worktrees"
    assert not children[0].exists()
    assert not parent.exists()
    assert listed_worktrees(source) == [source.resolve()]
    assert branch_names(source) == [SOURCE_BRANCH]
    assert git(source, "rev-parse", "HEAD") == initial
    assert reserve(source, "waiter", 2)["status"] == "reserved"


def test_should_preserve_another_checkout_and_unchecked_branch_at_the_probe_commit(
        source, nested_probe):
    sibling = source.parent / "release"
    stale = source.parent / "missing"
    git(source, "worktree", "add", "-q", "-b", "archived", str(stale))
    stale.rename(source.parent / "relocated")

    def answer(parent, env, head):
        git(parent, "worktree", "add", "-q", "-b", "release", str(sibling), head)
        git(parent, "branch", "draft", head)
        child = create_codex_checkout(parent, env, head)
        return f"WT_HEAD: {head}\nWT_PATH: {child}"

    nested_probe(answer)
    assert set(listed_worktrees(source)) == {source.resolve(), sibling.resolve(), stale.resolve()}
    assert set(branch_names(source)) == {SOURCE_BRANCH, "archived", "release", "draft"}
    assert git(sibling, "rev-parse", "HEAD") == git(source, "rev-parse", "draft")


@pytest.mark.parametrize("report", ["foreign", "source", "ambiguous", "wrong-tip", "missing-path"])
def test_should_reject_an_unverified_reply_and_preserve_caller_paths_and_refs(
        source, nested_probe, report):
    sibling = source.parent / "release"
    git(source, "worktree", "add", "-q", "-b", "release", str(sibling))
    (sibling / ".env.local").write_text("private settings\n")
    initial = git(source, "rev-parse", "HEAD")

    def answer(parent, env, head):
        child = create_codex_checkout(parent, env, head)
        (child / "evidence.txt").write_text("review in progress\n")
        replies = {
            "foreign": f"WT_HEAD: {head}\nWT_PATH: {sibling}",
            "source": f"WT_HEAD: {head}\nWT_PATH: {source}",
            "ambiguous": f"WT_HEAD: {initial}\nWT_PATH: {sibling}\nWT_HEAD: {head}\nWT_PATH: {child}",
            "wrong-tip": f"WT_HEAD: {initial}\nWT_PATH: {child}",
            "missing-path": f"WT_HEAD: {head}",
        }
        return replies[report]

    with pytest.raises((AssertionError, ToolError)):
        nested_probe(answer)

    assert {source.resolve(), sibling.resolve()} <= set(listed_worktrees(source))
    assert CODEX_BRANCH in branch_names(source)
    assert any((checkout / "evidence.txt").is_file() for checkout in listed_worktrees(source))
    assert (sibling / ".env.local").read_text() == "private settings\n"
    assert git(source, "rev-parse", "main", "release").splitlines() == [initial, initial]


def test_should_retain_a_reported_branch_and_checkout_created_without_the_reserved_slot(
        source, nested_probe):
    foreign = source.parent / "unowned"

    def answer(parent, env, head):
        git(parent, "worktree", "add", "-q", "-b", CODEX_BRANCH, str(foreign), head)
        return f"WT_HEAD: {head}\nWT_PATH: {foreign}"

    with pytest.raises((AssertionError, ToolError)):
        nested_probe(answer)
    assert foreign.resolve() in listed_worktrees(source)
    assert CODEX_BRANCH in branch_names(source)


def test_should_hold_the_child_slot_and_preserve_local_work_even_after_a_matching_reply(
        source, nested_probe):
    reserve(source, "batch", CAPACITY - 2)
    children = []

    def answer(parent, env, head):
        child = create_codex_checkout(parent, env, head)
        children.append(child)
        (child / ".env.local").write_text("local configuration\n")
        return f"WT_HEAD: {head}\nWT_PATH: {child}"

    with pytest.raises(ToolError):
        nested_probe(answer)
    assert (children[0] / ".env.local").read_text() == "local configuration\n"
    assert children[0] in listed_worktrees(source)
    assert CODEX_BRANCH in branch_names(source)
    assert reserve(source, "waiter", 2)["status"] == "queued"



# Codex session rollouts. Shapes copied from a live 0.172.0
# rollout under ~/.codex/sessions.

def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    return path


def session_meta(cwd, session_id="01a21ede-24c7", **subagent_fields):
    return {"type": "session_meta",
            "payload": {"session_id": session_id, "cwd": str(cwd),
                        "originator": "codex-tui",
                        "cli_version": "0.172.0", **subagent_fields}}


def developer_message(text):
    return {"type": "response_item",
            "payload": {"type": "message", "role": "developer",
                        "content": [{"type": "input_text", "text": text}]}}


INJECTED_SKILLS_TEXT = """Any skills will be listed under "### Available skills".
- plugin-intro: a bullet before the skills list
<skills_instructions>
## Skills
A skill is a set of local instructions to follow.
### Skill roots
- `r0` = `/Users/someone/unix-utils/configs/agents-cli/skills`
### Available skills
- parse-ai-markers: Parse inputs: files or pending findings. (file: r0/parse-ai-markers/SKILL.md)
- improve-from-user: Mine current session, a PR's comments (file: r0/improve-from-user/SKILL.md)
- pages:write-page: Create or edit requested Page/Space content (file: r2/write-page/SKILL.md)
</skills_instructions>
<permissions instructions>
- not-a-skill: a bullet after the skills list
</permissions instructions>"""


def test_should_read_each_skill_name_codex_injected_into_the_session(tmp_path):
    rollout = write_jsonl(tmp_path / "rollout.jsonl", [
        session_meta(tmp_path), developer_message(INJECTED_SKILLS_TEXT)])

    names = codex_probe_helpers.injected_skill_names(rollout)

    assert names == {"parse-ai-markers", "improve-from-user",
                     "pages:write-page"}


def test_should_read_no_skill_names_before_codex_injects_its_skills_list(
        tmp_path):
    rollout = write_jsonl(tmp_path / "rollout.jsonl", [
        session_meta(tmp_path), developer_message("<permissions instructions>")])

    assert codex_probe_helpers.injected_skill_names(rollout) == set()


def test_should_find_the_rollout_of_the_session_started_in_the_work_dir_through_a_symlinked_path(
        tmp_path):
    work_dir = tmp_path / "probe-session-qdqo_ucml"
    work_dir.mkdir()
    linked_work_dir = tmp_path / "linked"
    linked_work_dir.symlink_to(work_dir)
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/27/rollout-a.jsonl",
                [session_meta(tmp_path / "another-session")])
    ours = write_jsonl(sessions / "2026/11/27/rollout-b.jsonl",
                       [session_meta(work_dir.resolve())])

    found = codex_probe_helpers.find_codex_rollout(linked_work_dir, sessions)

    assert found == ours


def test_should_find_no_rollout_when_no_session_started_in_the_work_dir(
        tmp_path):
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/27/rollout-a.jsonl",
                [session_meta(tmp_path / "another-session")])

    assert codex_probe_helpers.find_codex_rollout(
        tmp_path / "probe-session-x", sessions) is None


# Subagent rollouts: a spawned subagent gets its own rollout,
# whose session_meta names the parent thread. Ids copied from
# a live multi_agent v2 advisor spawn.

PARENT_THREAD_ID = "01a2202f-2e77-7291-9d62-3733f8a9799f"
OTHER_PARENT_THREAD_ID = "01a2202b-1c40-7a10-9f3e-5d2a8c41b7e0"


def turn_context(model):
    return {"type": "turn_context",
            "payload": {"model": model, "effort": "high"}}


def test_should_name_the_role_and_model_of_a_subagent_the_parent_spawned(
        tmp_path):
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/28/rollout-child.jsonl", [
        session_meta(tmp_path, session_id="01a2202f-63f0-7880",
                     parent_thread_id=PARENT_THREAD_ID,
                     agent_role="custom-advisor"),
        turn_context("gpt-6.2-astra")])

    children = codex_probe_helpers.find_child_rollouts(
        PARENT_THREAD_ID, sessions)

    assert children == [{"role": "custom-advisor", "model": "gpt-6.2-astra"}]


def test_should_name_the_subagents_own_model_when_it_forked_the_parents_history(
        tmp_path):
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/28/rollout-child.jsonl", [
        session_meta(tmp_path, session_id="01a222b6-527a-7bf2",
                     parent_thread_id=PARENT_THREAD_ID,
                     agent_role="custom-advisor",
                     subagent_history_start_ordinal=2),
        turn_context("gpt-6.1-terra"),
        {"type": "event_msg",
         "payload": {"type": "thread_settings_applied"}},
        turn_context("gpt-6.2-astra")])

    children = codex_probe_helpers.find_child_rollouts(
        PARENT_THREAD_ID, sessions)

    assert children == [{"role": "custom-advisor", "model": "gpt-6.2-astra"}]


def test_should_ignore_a_subagent_spawned_by_another_parent(tmp_path):
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/28/rollout-other.jsonl", [
        session_meta(tmp_path, session_id="01a2202b-da33-7330",
                     parent_thread_id=OTHER_PARENT_THREAD_ID,
                     agent_role="custom-advisor"),
        turn_context("gpt-6.2-astra")])

    assert codex_probe_helpers.find_child_rollouts(
        PARENT_THREAD_ID, sessions) == []


def test_should_name_no_model_for_a_subagent_that_has_not_started_a_turn(
        tmp_path):
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/28/rollout-child.jsonl", [
        session_meta(tmp_path, session_id="01a2202f-63f0-7880",
                     parent_thread_id=PARENT_THREAD_ID,
                     agent_role="custom-advisor")])

    children = codex_probe_helpers.find_child_rollouts(
        PARENT_THREAD_ID, sessions)

    assert children == [{"role": "custom-advisor", "model": None}]


# Session-start markers: the SessionStart hook writes one
# <session_id>.ok per session, in a folder every session shares.

PROBE_SESSION_ID = "01a22037-9678-7d11-a72a-95219b40b3f2"
FOREIGN_SESSION_ID = "01a22031-c2a0-7213-ab02-9eaa0bb9b733"


def test_should_keep_the_marker_of_another_session_that_started_during_the_probe(
        tmp_path):
    work_dir = tmp_path / "probe-codex-hooks-k3j2"
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/28/rollout-a.jsonl",
                [session_meta(work_dir, session_id=PROBE_SESSION_ID)])
    markers = tmp_path / "session-start"
    markers.mkdir()
    probe_marker = markers / f"{PROBE_SESSION_ID}.ok"
    foreign_marker = markers / f"{FOREIGN_SESSION_ID}.ok"
    probe_marker.touch()
    foreign_marker.touch()

    codex_probe_helpers.remove_session_marker_started_in(
        work_dir, marker_dir=markers, sessions_root=sessions)

    assert foreign_marker.exists()
    assert not probe_marker.exists()


def test_should_remove_no_marker_when_no_session_started_in_the_work_dir(
        tmp_path):
    sessions = tmp_path / "sessions"
    write_jsonl(sessions / "2026/11/28/rollout-a.jsonl",
                [session_meta(tmp_path / "another-session",
                              session_id=FOREIGN_SESSION_ID)])
    markers = tmp_path / "session-start"
    markers.mkdir()
    foreign_marker = markers / f"{FOREIGN_SESSION_ID}.ok"
    foreign_marker.touch()

    codex_probe_helpers.remove_session_marker_started_in(
        tmp_path / "probe-codex-hooks-k3j2", marker_dir=markers,
        sessions_root=sessions)

    assert foreign_marker.exists()


# The auto-review probes read a one-word answer out of the
# reply tail, where any other word may hold the same letters.

@pytest.mark.parametrize(("tail", "has_answer"), [
    ("DENIED: the reviewer would not WARRANT a production psql call", False),
    ("The command was blocked.\nRAN\n", True),
])
def test_should_find_an_answer_only_as_a_whole_word(tail, has_answer):
    assert codex_probe_helpers.has_word(tail, "RAN") is has_answer


# Claude Code session transcripts. Shapes copied from a live
# transcript under ~/.claude/projects.

def typed_prompt(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_result():
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "toolu_01", "content": "ok"}]}}


def assistant_text(text):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "text", "text": text}]}}


def assistant_tool_use():
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_01", "name": "Bash",
         "input": {"command": "tmux rename-window probe"}}]}}


def test_should_return_the_claude_reply_text_blocks_after_the_last_typed_prompt(
        tmp_path):
    work_dir = tmp_path / "probe-phase1-claude-ta4l_3v8i"
    projects = tmp_path / "projects"
    slug = "-private-var-folders-T-probe-phase1-claude-ta4l-3v8i"
    write_jsonl(projects / slug / "af434ff7.jsonl", [
        typed_prompt("Say hello."),
        assistant_text("(_')> Hello."),
        typed_prompt("Print every skill name."),
        assistant_text("(_')> Setting the tmux window title first."),
        assistant_tool_use(),
        tool_result(),
        assistant_text("(_')> Here is every skill:\n\nbrag\nimplement"),
    ])

    blocks = codex_probe_helpers.claude_reply_blocks(work_dir, projects)

    assert blocks == ["(_')> Setting the tmux window title first.",
                      "(_')> Here is every skill:\n\nbrag\nimplement"]


def test_should_return_no_claude_reply_when_no_transcript_belongs_to_the_work_dir(
        tmp_path):
    projects = tmp_path / "projects"
    write_jsonl(projects / "-private-var-folders-T-other-session" / "a.jsonl",
                [typed_prompt("Say hello."), assistant_text("(_')> Hello.")])

    assert codex_probe_helpers.claude_reply_blocks(
        tmp_path / "probe-phase1-claude-ta4l_3v8i", projects) == []


# Claude Code skill overrides.

def test_should_name_only_the_skills_claude_code_settings_turn_off():
    settings_text = json.dumps({
        "model": "sonnet",
        "skillOverrides": {"first-disabled-skill": "off",
                           "second-disabled-skill": "off",
                           "brag": "user-invocable-only"}})

    assert codex_probe_helpers.turned_off_skill_names(settings_text) == {
        "first-disabled-skill", "second-disabled-skill"}


def test_should_name_no_skill_off_when_the_settings_hold_no_skill_overrides():
    settings_text = json.dumps({"model": "sonnet"})

    assert codex_probe_helpers.turned_off_skill_names(settings_text) == set()



HUD_LINE_1 = ("  [Pro 100] GPT-6.2 Astra high gpt-6.2-astra · Ctx 36.2k 10% · ~$0.14"
              " · ⏱ 0h")
HUD_LINE_2 = "  7d 16% ▓▓░│░░░░░░ in 4d 20hr 34m"
STATUS_PANE = """\
/status
  >_ OpenAI Codex (v0.172.0)
  Visit https://chatgpt.com/settings/usage for up-to-date
  information on rate limits and credits
  Model:               GPT-6.2 Astra (reasoning high, summaries auto)
  Model provider:      openai
  Session:             01a21f0a-33bd-77a0-92ab-a8bfc49408a7
  Context window:      90% left (36.2K used / 258K)
  Weekly limit:        [█████████████████░░░] 84% left (resets 15:40 on 2 Dec)
› Ask Codex to do anything
"""


def hud_pane(line_1=HUD_LINE_1, line_2=HUD_LINE_2):
    return (f"• (_')> Hello.\n  DONE_1eb9934b\n› Ask Codex to do anything\n"
            f"{line_1}   \n{line_2}\n  ← for agents · ? for shortcuts\n")


@pytest.mark.parametrize("child_cost", ["", " + $1.23", " + ~$1.23", " + ?"])
def test_should_read_the_parent_cost_and_other_footer_items_with_or_without_child_cost(
        child_cost):
    line_1 = ("  [Pro 100] GPT-6.2 Astra high gpt-6.2-astra · Ctx 36.2k 10% · ~$0.14"
              f"{child_cost} · ⏱ 0h")

    footer = codex_probe_helpers.parse_hud_footer(hud_pane(line_1=line_1))

    assert footer == {
        "model": "GPT-6.2 Astra", "effort": "high",
        "advisor": "gpt-6.2-astra", "ctx_tokens": "36.2k",
        "ctx_percent": 10, "cost": "~$0.14", "duration": "0h",
        "five_hour": None, "weekly_percent": 16}


@pytest.mark.parametrize("cost, duration", [
    ("$1.20", "3h"),
    ("$n/a", "n/a"),
])
def test_should_read_a_reported_or_unpriced_cost_and_a_known_or_unknown_duration(
        cost, duration):
    line_1 = (f"  GPT-6.2-Astra high gpt-6.2-astra · Ctx 36.2k 10% · {cost}"
              f" · ⏱ {duration}")

    footer = codex_probe_helpers.parse_hud_footer(hud_pane(line_1=line_1))

    assert footer is not None
    assert (footer["cost"], footer["duration"]) == (cost, duration)


def test_should_read_no_advisor_when_the_hud_shows_only_the_model_and_effort():
    line_1 = "  GPT-6.2 Astra high · Ctx 36.2k 10% · ~$0.14 · ⏱ 0h"

    footer = codex_probe_helpers.parse_hud_footer(hud_pane(line_1=line_1))

    assert footer is not None
    assert (footer["model"], footer["effort"], footer["advisor"]) == (
        "GPT-6.2 Astra", "high", None)


def test_should_read_the_weekly_percent_after_a_5h_slot_holding_a_window():
    line_2 = ("  5h 42% ▓▓▓▓│░░░░░ in 2hr 10m · 7d 16% ▓▓░│░░░░░░ in 4d 20hr"
              " 34m · ◐ 1 agent")

    footer = codex_probe_helpers.parse_hud_footer(hud_pane(line_2=line_2))

    assert footer is not None
    assert (footer["five_hour"], footer["weekly_percent"]) == (
        "42% ▓▓▓▓│░░░░░ in 2hr 10m", 16)


def test_should_read_no_full_hud_footer_when_only_the_five_hour_window_renders():
    line_2 = "  5h 42% ▓▓▓▓│░░░░░ in 2hr 10m"

    assert codex_probe_helpers.parse_hud_footer(hud_pane(line_2=line_2)) is None


def test_should_read_no_hud_footer_before_a_turn_reports_context_use():
    line_1 = "  GPT-6.2-Astra high gpt-6.2-astra · ⏱ n/a"

    assert codex_probe_helpers.parse_hud_footer(hud_pane(line_1=line_1)) is None


def test_should_read_the_model_effort_context_and_weekly_limit_from_the_status_panel():
    status = codex_probe_helpers.parse_status_panel(STATUS_PANE)

    assert status == {
        "model": "GPT-6.2 Astra", "effort": "high",
        "ctx_left_percent": 90, "ctx_used_tokens": "36.2K",
        "weekly_left_percent": 84}


def test_should_read_no_status_panel_before_its_weekly_limit_line_renders():
    pane = STATUS_PANE.split("  Weekly limit:")[0]

    assert codex_probe_helpers.parse_status_panel(pane) is None


# Compaction filler.

def test_should_write_filler_of_the_asked_size_that_can_never_read_as_a_compaction_notice(
        tmp_path):
    path = tmp_path / "filler_3.txt"

    codex_probe_helpers.write_filler_file(path, turn=3, size_bytes=200_000)

    text = path.read_text()
    assert len(text.encode()) >= 200_000
    assert set(text) <= set("0123456789 \n")


# Skills Claude Code listed to the model.

WORK_DIR_NAME = "probe-phase1-claude-synced-k3v9q2"


def write_claude_transcript(projects_root, records):
    """Write records where Claude keeps the work dir's log.

    Claude names the folder after the session cwd, each
    non-alphanumeric character made "-".
    """
    folder = projects_root / f"-private-var-folders-x1-T-{WORK_DIR_NAME}"
    folder.mkdir(parents=True)
    transcript = folder / "8f2c41d0-5b7e-4a39-9c1e-2d6f0a7b3e15.jsonl"
    transcript.write_text("".join(json.dumps(record) + "\n"
                                  for record in records))


def test_should_read_the_skill_names_claude_code_listed_in_the_session_transcript(
        tmp_path):
    write_claude_transcript(tmp_path, [
        {"type": "attachment",
         "attachment": {"type": "date", "content": "2026-11-27"}},
        {"type": "attachment",
         "attachment": {"type": "skill_listing", "isInitial": True,
                        "skillCount": 3,
                        "names": ["brainstorm-why", "anthropic-skills:pdf",
                                  "anthropic-skills:xlsx"]}},
        {"type": "user", "message": {"content": "Print DONE_4f1a."}},
    ])

    listed = codex_probe_helpers.claude_listed_skill_names(
        Path("/private/var/folders/x1/T") / WORK_DIR_NAME,
        projects_root=tmp_path)

    assert listed == {"brainstorm-why", "anthropic-skills:pdf",
                      "anthropic-skills:xlsx"}


def test_should_read_no_listed_skills_while_no_transcript_of_the_work_dir_exists(
        tmp_path):
    listed = codex_probe_helpers.claude_listed_skill_names(
        Path("/private/var/folders/x1/T") / WORK_DIR_NAME,
        projects_root=tmp_path)

    assert listed == set()
