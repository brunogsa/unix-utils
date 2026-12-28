import json
import importlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

sys.path.insert(0, str(Path(__file__).resolve().parent))
copy_stop_libraries = importlib.import_module("stop_hook_test_support").copy_stop_libraries

HOOKS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts" / "tests"))
run_with_fresh_package = importlib.import_module("python_cli").run_with_fresh_package
run_python_cli = importlib.import_module("python_cli").run_python_cli
ORCHESTRATOR = HOOKS_DIR / "run-session-stop-checks.py"
IMPLEMENT_GATE = HOOKS_DIR / "check-unfinished-implement-units.py"
SETTINGS = HOOKS_DIR.parent / "settings.json"
NON_BLOCKING_ERROR = 1
EXIT_2_FALLBACK = re.compile(r"\|\|\s*exit\s+2\s*$")
WATCH_SCHEDULED = "(_')> Next watch-pr poll scheduled."
PENDING_RESUME = {"id": "watch", "schedule": "12 10 3 12 *", "recurring": False, "prompt": "/watch-pr --resume"}

# Each stub gate blocks only when its STUB_*_BLOCKS variable
# is 1, so one hooks dir serves every case.
STUB_GATE = """import os
import sys
sys.stdin.read()
sys.stderr.write("{name} gate noise\\n")
if os.environ.get("{variable}") == "1":
    print('{{"decision": "block", "reason": "stub {name} gate"}}')
"""
STUB_NOTIFY = """import sys
from pathlib import Path

payload = sys.stdin.read()
with (Path(__file__).parent / "notify.log").open("a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
(Path(__file__).parent / "notify.stdin").write_text(payload)
"""
STUB_GATES = {
    "check-agent-contracts-before-stop.py": ("agent-contract", "STUB_AGENT_CONTRACT_BLOCKS"),
    "check-spec-and-plan-coverage.py": ("sdd", "STUB_SDD_BLOCKS"),
    "check-script-references-before-stop.py": ("rename-guard", "STUB_RENAME_GUARD_BLOCKS"),
}


@pytest.fixture
def hooks(tmp_path):
    # The real orchestrator and real implement gate run side
    # by side: the regression these cases guard lives in how
    # the two interact, so stubbing the gate would hide it.
    directory = tmp_path / "hooks"
    directory.mkdir()
    shutil.copy(ORCHESTRATOR, directory / ORCHESTRATOR.name)
    shutil.copy(IMPLEMENT_GATE, directory / IMPLEMENT_GATE.name)
    copy_stop_libraries(directory)
    for name, (label, variable) in STUB_GATES.items():
        (directory / name).write_text(STUB_GATE.format(name=label, variable=variable), encoding="utf-8")
    (directory / "post-tmux-attention-notification.py").write_text(STUB_NOTIFY, encoding="utf-8")
    return directory


class Run:
    def __init__(self, result, hooks_dir):
        self.result = result
        log = hooks_dir / "notify.log"
        self.notified = log.read_text(encoding="utf-8").strip("\n") if log.exists() else ""
        stdin_copy = hooks_dir / "notify.stdin"
        self.notify_stdin = stdin_copy.read_text(encoding="utf-8") if stdin_copy.exists() else None

    @property
    def decision(self):
        return json.loads(self.result.stdout)


@pytest.fixture
def orchestrate(hooks, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    run_subprocess = subprocess.run
    in_process_commands = {
        (sys.executable, str(hooks / name))
        for name in [*STUB_GATES, IMPLEMENT_GATE.name, "post-tmux-attention-notification.py"]
    }

    def run_child_command(command, **options):
        expected = {"input": options.get("input"), "stdout": options.get("stdout"), "stderr": subprocess.DEVNULL, "check": False}
        if tuple(command[:2]) not in in_process_commands or options != expected or options["stdout"] not in (None, subprocess.PIPE):
            return run_subprocess(command, **options)
        result = run_python_cli(Path(command[1]), *command[2:], stdin=options["input"].decode("utf-8"))
        stdout = result.stdout.encode("utf-8")
        if options["stdout"] is None:
            sys.stdout.buffer.write(stdout)
            stdout = None
        return subprocess.CompletedProcess(command, result.returncode, stdout, None)

    def run(payload, blocking=(), entry=None, *, in_subprocess=False):
        stdin = payload if isinstance(payload, str) else json.dumps(payload)
        env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})
        env.update({variable: "1" for variable in blocking})
        script = hooks / ORCHESTRATOR.name
        if entry or in_subprocess:
            argv = ["bash", str(entry)] if entry else [sys.executable, str(script)]
            result = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=60,
                                    cwd=str(tmp_path), env=env)
        else:
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(subprocess, "run", run_child_command)
                result = run_with_fresh_package("lib", script, stdin=stdin, cwd=tmp_path, env=env)
        return Run(result, entry.parent if entry else hooks)

    return run


def stop(session_id, stop_hook_active=False, **fields):
    return {"session_id": session_id, "stop_hook_active": stop_hook_active, **fields}


def watch_stop(message=WATCH_SCHEDULED, **fields):
    return {"hook_event_name": "Stop", "last_assistant_message": message, **fields}


def write_state(session_id, phase):
    Path(f"/tmp/implement_{session_id}.json").write_text(json.dumps({"phase": phase}), encoding="utf-8")


def assert_blocked_quietly(run, reason):
    assert run.result.returncode == 0
    assert run.decision["reason"] == reason
    assert run.notified == ""


def assert_silent(run):
    assert (run.result.returncode, run.result.stdout, run.notified) == (0, "", "")


def assert_notified_done(run):
    assert (run.result.returncode, run.result.stdout, run.notified) == (0, "", "done")


class TestGateBlocks:
    @pytest.mark.parametrize(("variable", "reason"), [
        ("STUB_AGENT_CONTRACT_BLOCKS", "stub agent-contract gate"),
        ("STUB_SDD_BLOCKS", "stub sdd gate"),
        ("STUB_RENAME_GUARD_BLOCKS", "stub rename-guard gate"),
    ], ids=["agent-contract gate", "spec and plan coverage gate", "rename guard"])
    def test_passes_a_blocking_gates_decision_through_without_notifying(
            self, orchestrate, session_id, variable, reason):
        assert_blocked_quietly(orchestrate(stop(session_id), blocking=[variable]), reason)

    def test_passes_through_only_the_first_blocking_gates_decision_in_gate_order(self, orchestrate, session_id):
        run = orchestrate(stop(session_id), blocking=list(variable for _, variable in STUB_GATES.values()))

        assert run.result.stdout == '{"decision": "block", "reason": "stub agent-contract gate"}\n'

    def test_preserves_the_coverage_gate_when_implementation_has_only_a_working_phase(self, orchestrate, session_id):
        write_state(session_id, "tasks")

        run = orchestrate(stop(session_id), blocking=["STUB_SDD_BLOCKS", "STUB_RENAME_GUARD_BLOCKS"])

        assert_blocked_quietly(run, "stub sdd gate")

    def test_lets_a_paused_run_stop_while_preserving_unrelated_checks(self, orchestrate, session_id):
        write_state(session_id, "tasks")
        payload = stop(session_id, hook_event_name="Stop", last_assistant_message="Waiting for permission.")

        guarded = orchestrate(payload, blocking=["STUB_RENAME_GUARD_BLOCKS"])
        paused = orchestrate(payload)

        assert paused.result.returncode == 0
        assert set(paused.decision) == {"systemMessage"}
        assert "tasks" in paused.decision["systemMessage"]
        assert paused.notified == "done"
        assert guarded.decision == {"decision": "block", "reason": "stub rename-guard gate"}
        assert guarded.notified == ""

    def test_drops_every_gates_stderr(self, orchestrate, session_id):
        run = orchestrate(stop(session_id), blocking=["STUB_RENAME_GUARD_BLOCKS"], in_subprocess=True)

        assert run.result.stderr == ""


class TestStopsThatWaitSilently:
    def test_stays_silent_on_a_mid_batch_run_whose_gate_loop_guard_disarmed_it(self, orchestrate, session_id):
        write_state(session_id, "tasks")

        assert_silent(orchestrate(stop(session_id, stop_hook_active=True)))

    @pytest.mark.parametrize("task_type", ["subagent", "workflow"])
    def test_stays_silent_while_a_background_agent_will_wake_the_session(self, orchestrate, session_id, task_type):
        run = orchestrate(stop(session_id, background_tasks=[{"type": task_type, "status": "running"}]))

        assert_silent(run)

    def test_stays_silent_while_an_out_of_domain_object_of_background_tasks_keyed_by_task_id_holds_a_subagent(
            self, orchestrate, session_id):
        background_tasks = {"bg_01JQZ7": {"type": "subagent", "status": "running"}}

        assert_silent(orchestrate(stop(session_id, background_tasks=background_tasks)))

    def test_stays_silent_when_the_watch_scheduled_its_one_shot_resume(self, orchestrate):
        crons = [{"id": "other", "schedule": "* * * * *", "recurring": True, "prompt": "Check status"}, PENDING_RESUME]

        assert_silent(orchestrate(watch_stop(session_crons=crons)))


class TestDoneNotification:
    def test_notifies_done_with_the_stop_payload_when_nothing_blocks(self, orchestrate, session_id):
        payload = json.dumps(stop(session_id))

        run = orchestrate(payload, in_subprocess=True)

        assert_notified_done(run)
        assert run.notify_stdin == payload

    def test_notifies_done_when_an_implement_run_halted_for_the_human(self, orchestrate, session_id):
        write_state(session_id, "halted")

        assert_notified_done(orchestrate(stop(session_id, stop_hook_active=True)))

    @pytest.mark.parametrize("background_tasks", [
        [],
        [{"type": "shell", "status": "running"}],
        "unavailable",
        [{"type": "subagent", "status": "running"}, "bg_01JQZ7"],
    ], ids=["empty list", "only a shell task", "not a list", "out-of-domain list holding a non-object item beside a subagent"])
    def test_notifies_done_when_no_background_agent_will_wake_the_session(
            self, orchestrate, session_id, background_tasks):
        assert_notified_done(orchestrate(stop(session_id, background_tasks=background_tasks)))

    @pytest.mark.parametrize("fields", [
        {},
        {"session_crons": [{**PENDING_RESUME, "recurring": True},
                           {**PENDING_RESUME, "prompt": "Check status"}]},
        {"session_crons": "unavailable"},
    ], ids=["no scheduled jobs", "only recurring or unrelated jobs", "malformed schedule data"])
    def test_notifies_done_when_the_watch_announced_a_resume_that_is_not_pending(self, orchestrate, fields):
        assert_notified_done(orchestrate(watch_stop(**fields)))

    @pytest.mark.parametrize("message", ["Watch complete. All checks passed.", "Which deploy run should I watch?"])
    def test_notifies_done_when_the_watch_finished_or_needs_input_despite_a_pending_resume(
            self, orchestrate, message):
        assert_notified_done(orchestrate(watch_stop(message, session_crons=[PENDING_RESUME])))

    def test_notifies_done_on_a_subagent_stop_despite_a_pending_resume(self, orchestrate):
        payload = watch_stop(session_crons=[PENDING_RESUME])
        payload["hook_event_name"] = "SubagentStop"

        assert_notified_done(orchestrate(payload))

    @pytest.mark.parametrize("stdin", ["{not json at all", ""], ids=["malformed", "empty"])
    def test_notifies_done_when_stdin_is_no_json_object(self, orchestrate, stdin):
        assert_notified_done(orchestrate(stdin))

    def test_keeps_going_to_the_notification_when_a_gate_crashes(self, orchestrate, hooks, session_id):
        (hooks / "check-spec-and-plan-coverage.py").write_text("raise SystemExit(3)\n", encoding="utf-8")

        assert_notified_done(orchestrate(stop(session_id), in_subprocess=True))

    def test_skips_every_missing_child_and_exits_cleanly(self, orchestrate, hooks, session_id):
        for child in [*STUB_GATES, IMPLEMENT_GATE.name, "post-tmux-attention-notification.py"]:
            (hooks / child).unlink()

        assert_silent(orchestrate(stop(session_id)))


def maps_a_crash_to_exit_2(command):
    return EXIT_2_FALLBACK.search(command) is not None


class TestSettingsRegistration:
    @pytest.mark.parametrize("command", ["run.sh || exit 2", "run.sh ||exit 2"], ids=["spaced", "unspaced"])
    def test_spots_a_crash_mapped_to_exit_2_with_or_without_a_space(self, command):
        assert maps_a_crash_to_exit_2(command)

    def test_lets_an_orchestrator_crash_end_the_stop(self):
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        orchestrator_commands = [
            hook.get("command", "")
            for group in settings.get("hooks", {}).get("Stop", [])
            for hook in group.get("hooks", [])
            if ORCHESTRATOR.name in hook.get("command", "")
        ]

        assert orchestrator_commands, settings.get("hooks", {}).get("Stop")
        for command in orchestrator_commands:
            assert not maps_a_crash_to_exit_2(command), command
