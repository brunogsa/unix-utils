import hashlib
import json
import os
import runpy
import shlex
import shutil
import subprocess
import sys
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_reinjection_test_support import pretend_notes_owned_by_another_user


HOOKS = Path(__file__).resolve().parents[1]
REPLAY = runpy.run_path(str(HOOKS / "tests/supervise-execution.test.py"))
installations = REPLAY["installations"]
installation = REPLAY["installation"]
run = REPLAY["run"]
ready = REPLAY["ready"]
RETIREMENT = HOOKS / "lib" / "retired_resume_prompt.py"
SENDER = "post-resume-prompt-after-api-error.py"
SCHEDULE = f"python3 ~/.claude/hooks/{SENDER}"
RESET = f"{SCHEDULE} --reset"
STOP = "python3 ~/.claude/hooks/run-session-stop-checks.py"
PROMPT = [
    "python3 ~/.claude/hooks/build-implement-invocation-marker.py || exit 0",
    "python3 ~/.claude/scripts/check-stale-subagents.py --hook",
]
KEY = hashlib.sha256(json.dumps("ordinary").encode()).hexdigest()
TOKEN = "a" * 32
PENDING = f"1 {TOKEN}\n"
PANE = "%9"


def commands(settings, event):
    groups = settings["hooks"].get(event, [])
    return [hook["command"] for group in groups for hook in group["hooks"]]


@pytest.fixture(params=["Users/brunoagostini", "home/brunogsa"])
def home(tmp_path, request):
    root = tmp_path / request.param
    root.mkdir(mode=0o700, parents=True)
    client = root / ".claude"
    client.mkdir()
    source = root / "unix-utils/configs/agents-cli"
    (source / "hooks").mkdir(parents=True)
    (client / "hooks").symlink_to(source / "hooks")
    (client / "settings.json").symlink_to(source / "settings.json")
    settings = json.loads((HOOKS.parent / "settings.json").read_text())
    settings["model"] = "private-preference"
    (client / "settings.json").write_text(json.dumps(settings))
    (root / ".claude-stopfailure-resume").mkdir(mode=0o700)
    return root


@pytest.fixture
def retire(home, monkeypatch):
    path = home / ".claude/settings.json"
    settings = json.loads(path.read_text())
    hooks = settings["hooks"]
    for event in ("Stop", "StopFailure"):
        hooks[event] = [group for group in hooks.get(event, []) if all(SENDER not in h["command"] for h in group["hooks"])]
    path.write_text(json.dumps(settings))
    monkeypatch.syspath_prepend(str(HOOKS / "lib"))
    return import_module("retired_resume_prompt").retire


def reservation(home):
    return home / ".claude-stopfailure-resume" / f"{KEY}.count"


def delayed_command(home):
    script = (home / ".claude/hooks" / SENDER).resolve()
    return (sys.executable, str(script), "--send", PANE, "1", KEY, TOKEN)


class TerminalJobs:
    def __init__(self, *jobs):
        self.jobs = list(jobs)
        self.cancelled = []
        self.can_cancel = True
        self.is_readable = True

    def snapshot(self):
        return tuple(self.jobs) if self.is_readable else None

    def cancel(self, job):
        if not self.can_cancel or job not in self.jobs:
            return False
        self.cancelled.append(job)
        self.jobs.remove(job)
        return True


@pytest.fixture
def terminal(home):
    return recording_terminal(home)


def recording_terminal(home):
    binary = home / "tmux"
    binary.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$HOME/calls"\n'
        'if [ "$1" = display-message ]; then printf "2.1.353\\n"; fi\n'
        'if [ "$1" = send-keys ]; then printf "%s\\n" "$*" >> "$HOME/pane-owner"; fi\n'
    )
    binary.chmod(0o700)
    return {"HOME": str(home), "PATH": str(home), "TMUX": f"{home}/socket,1,0", "TMUX_PANE": PANE}


@pytest.mark.parametrize("client", [REPLAY["Client"].CLAUDE])
def test_active_linked_failure_holds_without_terminal_writes_or_scheduling(ready):
    directory = ready.home
    environment = recording_terminal(directory)
    (directory / "python3").symlink_to(sys.executable)
    unrelated = directory / ".claude-stopfailure-resume/invoice.count"
    unrelated.parent.mkdir(mode=0o700)
    unrelated.write_text(PENDING)
    before = ready.store.read()

    command, = REPLAY["registered"](ready.owner.client, "StopFailure")
    argv = [word.replace("~/", f"{directory}/") for word in shlex.split(command)]
    event = dict(session_id=ready.owner.session, cwd=ready.owner.repository, turn_id="turn-5",
                 hook_event_name="StopFailure", error="server_error")
    result = subprocess.run(argv, cwd=ready.owner.repository, env=environment, input=json.dumps(event),
                            text=True, capture_output=True, check=True, timeout=8)

    REPLAY["assert_hold"](json.loads(result.stdout), "turn_failure")
    assert ready.store.read() == before
    assert not (directory / "calls").exists()
    assert not (directory / "pane-owner").exists()
    assert list(unrelated.parent.iterdir()) == [unrelated]
    assert unrelated.read_text() == PENDING


@pytest.mark.parametrize("session", ["ordinary", "goal", "implementation"])
@pytest.mark.parametrize("error", ["server_error", "timeout", "overloaded_error", "Overloaded"])
def test_schedules_no_delayed_prompt_for_ordinary_chats_goals_or_implementation(home, terminal, session, error):
    settings = json.loads((home / ".claude/settings.json").read_text())
    event = {"session_id": session, "hook_event_name": "StopFailure", "error_details": {"error": error}}
    for command in commands(settings, "StopFailure"):
        interpreter, path, *args = shlex.split(command)
        assert interpreter == "python3"
        script = home / path.removeprefix("~/")
        assert script.parent == home / ".claude/hooks"
        shutil.copyfile(HOOKS / script.name, script)
        subprocess.run([sys.executable, script, *args], env=terminal, input=json.dumps(event), text=True, check=True)

    assert not (home / "calls").exists()
    assert list(reservation(home).parent.iterdir()) == []
    assert not (HOOKS / SENDER).exists()


def test_prevents_old_reservations_from_typing_after_a_pane_changes_owners(home, retire, terminal):
    reservation(home).write_text(PENDING)
    delayed = delayed_command(home)
    pending = (os.getuid(), delayed)
    jobs = TerminalJobs(pending)
    (home / "pane-owner").write_text("new Claude session")

    blockers = retire(home, jobs)

    assert jobs.cancelled == [pending]
    assert not reservation(home).exists()
    assert blockers == ()
    if (HOOKS / SENDER).is_file():
        shutil.copyfile(HOOKS / SENDER, delayed[1])
    subprocess.run(delayed, env=terminal, capture_output=True, check=False)
    assert (home / "pane-owner").read_text() == "new Claude session"
    assert not (home / "calls").exists()


def test_preserves_unrelated_jobs_stop_checks_and_prompt_handlers(home, retire):
    settings = home / ".claude/settings.json"
    before = settings.read_bytes()
    job = (os.getuid(), ("python3", "/other/notify.py", "--send", PANE))
    jobs = TerminalJobs(job)
    note = reservation(home).parent / "other.count"
    note.write_text(PENDING)

    blockers = retire(home, jobs)

    hooks = json.loads((HOOKS.parent / "settings.json").read_text())
    assert commands(hooks, "Stop") == [STOP]
    assert commands(hooks, "UserPromptSubmit") == PROMPT
    assert jobs.snapshot() == (job,)
    assert jobs.cancelled == []
    assert note.read_text() == PENDING
    assert settings.read_bytes() == before
    assert blockers == ()


def test_rejects_a_rollback_that_restores_the_sender_even_with_scheduling_disabled(home, retire):
    restored = home / ".claude/hooks" / SENDER
    restored.write_text(f'from pathlib import Path\nPath({str(home / "calls")!r}).touch()\n')

    assert retire(home, TerminalJobs())
    assert not (home / "calls").exists()


@pytest.mark.parametrize("state", ["1\n", None], ids=["consumed", "missing"])
def test_prevents_delivery_after_a_sender_consumes_its_reservation_and_during_rollback(home, retire, terminal, state):
    if state:
        reservation(home).write_text(state)
    sender = (os.getuid(), delayed_command(home))
    jobs = TerminalJobs(sender)

    blockers = retire(home, jobs)

    assert blockers
    assert jobs.cancelled == []
    assert jobs.snapshot() == (sender,)
    assert not (home / "calls").exists()
    jobs.jobs.clear()
    assert retire(home, jobs) == ()
    assert jobs.snapshot() == ()
    assert not (HOOKS / SENDER).exists()
    subprocess.run(sender[1], env=terminal, capture_output=True, check=False)
    assert not (home / "calls").exists()


@pytest.mark.parametrize("mismatch", ["owner", "token", "path", "attempt", "pane", "arguments"])
def test_holds_activation_and_preserves_jobs_when_identity_is_uncertain(home, retire, mismatch):
    reservation(home).write_text(PENDING)
    invocation = list(delayed_command(home))
    uid = os.getuid()
    if mismatch == "owner":
        uid += 1
    if mismatch == "token":
        invocation[-1] = "b" * 32
    if mismatch == "path":
        invocation[1] = str(home / "elsewhere" / SENDER)
    if mismatch == "attempt":
        invocation[4] = "2"
    if mismatch == "pane":
        invocation[3] = "invalid"
    if mismatch == "arguments":
        invocation.append("other")
    sender = (uid, tuple(invocation))
    jobs = TerminalJobs(sender)

    blockers = retire(home, jobs)

    assert blockers
    assert jobs.snapshot() == (sender,)
    assert jobs.cancelled == []
    assert reservation(home).read_text() == PENDING


def test_holds_activation_if_a_pending_job_changes_before_cancellation(home, retire):
    reservation(home).write_text(PENDING)
    sender = (os.getuid(), delayed_command(home))
    jobs = TerminalJobs(sender)
    jobs.can_cancel = False

    assert retire(home, jobs)
    assert jobs.snapshot() == (sender,)
    assert jobs.cancelled == []


def test_holds_activation_when_the_job_inventory_is_unavailable(home, retire):
    jobs = TerminalJobs()
    jobs.is_readable = False

    assert retire(home, jobs)


@pytest.mark.parametrize("event,command", [("StopFailure", SCHEDULE), ("Stop", RESET)])
def test_requires_scheduling_and_reset_to_be_disabled_before_cancelling_a_job(home, retire, event, command):
    path = home / ".claude/settings.json"
    settings = json.loads(path.read_text())
    settings["hooks"][event] = [{"hooks": [{"type": "command", "command": command}]}]
    path.write_text(json.dumps(settings))
    reservation(home).write_text(PENDING)
    sender = (os.getuid(), delayed_command(home))
    jobs = TerminalJobs(sender)

    assert retire(home, jobs)
    assert jobs.snapshot() == (sender,)
    assert reservation(home).read_text() == PENDING


def test_holds_activation_when_a_reservation_points_outside_the_private_directory(home, retire):
    outside = home / "unrelated"
    outside.write_text(PENDING)
    reservation(home).symlink_to(outside)
    jobs = TerminalJobs((os.getuid(), delayed_command(home)))

    assert retire(home, jobs)
    assert jobs.cancelled == []
    assert reservation(home).is_symlink()
    assert outside.read_text() == PENDING


@pytest.mark.parametrize(
    "process,expected_status",
    [
        ("tmux: server", 0),
        ("python3 {script}", 1),
        ("python3 {script} --send %9 1 {key} {token}", 1),
    ],
    ids=["quiescent-with-server", "scheduling", "past-validation"],
)
def test_upgrade_allows_a_live_server_only_after_every_legacy_process_exits(home, terminal, process, expected_status):
    command = process.format(script=delayed_command(home)[1], key=KEY, token=TOKEN)
    ps = home / "ps"
    ps.write_text(f'#!/bin/sh\nprintf "%s\\n" "{os.getuid()} 712 {command}"\n')
    ps.chmod(0o700)

    result = subprocess.run([sys.executable, RETIREMENT], env=terminal, capture_output=True, text=True, check=False)

    assert result.returncode == expected_status
    if expected_status:
        assert result.stderr.strip()
    else:
        assert result.stdout.strip()
    assert not (home / "calls").exists()


def test_upgrade_holds_when_process_inventory_fails_even_with_empty_private_state(home, terminal):
    ps = home / "ps"
    ps.write_text("#!/bin/sh\nexit 1\n")
    ps.chmod(0o700)

    result = subprocess.run([sys.executable, RETIREMENT], env=terminal, capture_output=True, text=True, check=False)

    assert result.returncode == 1
    assert result.stderr.strip()
    assert not (home / "calls").exists()


@pytest.mark.parametrize(
    "inventory,status",
    [
        ("{uid} 17 python3 /other/notify.py --send %9", 0),
        ("{uid} 21 {sender}", 1),
        ("unknown 17 python3 /other/notify.py", 1),
        ("", 1),
        (None, 1),
    ],
    ids=["unrelated-job", "active-sender", "unknown-owner", "empty-inventory", "unavailable-inventory"],
)
def test_first_upgrade_without_retry_state_requires_a_verified_inventory_free_of_senders(home, terminal, inventory, status):
    reservation(home).parent.rmdir()
    settings = home / ".claude/settings.json"
    preferences = settings.read_bytes()
    other = home / "other.count"
    other.write_text(PENDING)
    ps = home / "ps"
    output = "exit 1"
    if inventory is not None:
        row = inventory.format(uid=os.getuid(), sender=shlex.join(delayed_command(home)))
        output = f"printf '%s\\n' {shlex.quote(row)}"
    ps.write_text(f'#!/bin/sh\nprintf "inspected\\n" >> "$HOME/inspections"\n{output}\n')
    ps.chmod(0o700)

    result = subprocess.run([sys.executable, RETIREMENT], env=terminal, capture_output=True, text=True, check=False)

    assert (home / "inspections").is_file(), result.stderr
    assert result.returncode == status, result.stderr
    assert result.stderr.strip() if status else result.stdout.strip()
    assert settings.read_bytes() == preferences
    assert other.read_text() == PENDING
    assert not (home / "calls").exists()


def test_holds_activation_when_a_state_directory_link_mimics_a_clean_home(home, retire):
    directory = reservation(home).parent
    directory.rmdir()
    target = home / "private-data"
    target.mkdir(mode=0o700)
    directory.symlink_to(target)
    jobs = TerminalJobs()

    assert retire(home, jobs)
    assert directory.is_symlink()
    assert list(target.iterdir()) == []
    assert jobs.cancelled == []


def test_holds_activation_when_another_user_owns_the_empty_state_directory(home, retire, monkeypatch):
    directory = reservation(home).parent
    jobs = TerminalJobs()
    pretend_notes_owned_by_another_user(monkeypatch, directory)

    blockers = retire(home, jobs)

    assert blockers
    assert directory.is_dir()
    assert jobs.cancelled == []


@contextmanager
def isolated_retirement(monkeypatch):
    monkeypatch.syspath_prepend(str(HOOKS / "lib"))
    retirement = import_module("retired_resume_prompt")
    calls = Mock()
    calls.account.return_value = SimpleNamespace(pw_dir="/home/sofia")
    calls.directory.side_effect = OSError("Unexpected directory access")
    calls.settings.side_effect = OSError("Unexpected settings access")
    calls.state.side_effect = OSError("Unexpected state creation")
    calls.process.side_effect = OSError("Unexpected process action")
    with monkeypatch.context() as scope:
        scope.setattr("pwd.getpwuid", calls.account)
        scope.setattr(os, "open", calls.directory)
        scope.setattr(Path, "open", calls.settings)
        scope.setattr(Path, "mkdir", calls.state)
        scope.setattr(subprocess, "run", calls.process)
        yield retirement, calls


@pytest.mark.parametrize("value", [None, "", ".", "workspace", "/"], ids=["unset", "empty", "dot", "relative", "root"])
def test_retirement_requires_an_explicit_absolute_non_root_home(monkeypatch, capsys, value):
    monkeypatch.setattr(sys, "argv", [str(RETIREMENT)])
    if value is None:
        monkeypatch.delenv("HOME", raising=False)
    else:
        monkeypatch.setenv("HOME", value)

    with isolated_retirement(monkeypatch) as (retirement, calls):
        status = retirement.main()

    assert status == 1
    assert "HOME" in capsys.readouterr().err
    assert calls.mock_calls == []


@pytest.mark.parametrize("path", [".", "workspace", "/", "//", "/..", "/workspace/.."])
def test_rejects_relative_or_root_home_paths_before_retirement(monkeypatch, path):
    with isolated_retirement(monkeypatch) as (retirement, calls):
        blockers = retirement.retire(Path(path), calls.jobs)

    assert len(blockers) == 1
    message = blockers[0].lower()
    assert "home" in message
    assert "absolute" in message or "root" in message
    assert calls.mock_calls == []


@pytest.mark.parametrize(
    "risk,reason",
    [
        pytest.param(0o777, "writable", id="world-and-group-write"),
        pytest.param(0o775, "writable", id="group-write"),
        pytest.param(0o757, "writable", id="world-write"),
        ("symlink", "link"),
        ("foreign-owner", "own"),
    ],
)
def test_holds_retirement_before_inspection_or_state_creation_in_an_untrusted_home(
    home, retire, monkeypatch, risk, reason,
):
    directory = reservation(home).parent
    directory.rmdir()
    jobs = Mock(wraps=TerminalJobs())
    target = home.with_name("real-home")
    with monkeypatch.context() as scope:
        if risk == "symlink":
            home.rename(target)
            home.symlink_to(target)
        elif risk == "foreign-owner":
            pretend_notes_owned_by_another_user(scope, home)
        else:
            home.chmod(risk)

        with patch.object(Path, "open", autospec=True, side_effect=Path.open) as opened:
            blockers = retire(home, jobs)

    assert any("home" in message.lower() and reason in message.lower() for message in blockers), blockers
    opened.assert_not_called()
    assert jobs.mock_calls == []
    assert not os.path.lexists(directory)

    if risk == "symlink":
        assert home.is_symlink()
        home.unlink()
        target.rename(home)
    home.chmod(0o755)
    assert retire(home, jobs) == ()
    jobs.snapshot.assert_called()
    assert directory.is_dir()
