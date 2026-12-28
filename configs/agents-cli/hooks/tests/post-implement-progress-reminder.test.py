import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
HOOK = HOOKS_DIR / "post-implement-progress-reminder.py"
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

STATE_DIR = Path("/tmp")
BATCH_BASE_SHA = "3f9a1c4d5e6b7a8c9d0e1f2a3b4c5d6e7f8a9b0c"
PUSH_STEP = "git push -u origin refs/heads/<branch>:refs/heads/<branch>"
BATCH_END_OPENER = "do NOT let the batch end at the last task"
TASK_LOOP_OPENER = "Keep working the task loop"


def unit_state(tasks, **fields):
    return {
        "slug": "shared-worktree-guard",
        "phase": "tasks",
        "batch_base_sha": BATCH_BASE_SHA,
        "tasks": tasks,
        "pr": {"wanted": True},
        "quality_gate": {"wanted": True},
        "repo_green_gate": {"wanted": True},
        **fields,
    }


DRAINED_TASKS = [{"id": "7", "status": "done"}, {"id": "8", "status": "done"}]


def unfinished_tasks(last_status):
    return [{"id": "7", "status": "done"}, {"id": "31", "status": "in_progress"}, {"id": "42", "status": last_status}]


@pytest.fixture
def write_state(session_id):
    def write(content, suffix=""):
        path = STATE_DIR / f"implement_{session_id}{suffix}.json"
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return path

    return write


@pytest.fixture
def hook(tmp_path, child_process_env):
    home = tmp_path / "home"
    home.mkdir()

    def run(stdin, argv=None):
        env = child_process_env({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})
        if argv is None and not isinstance(stdin, str):
            return run_python_cli(HOOK, stdin=json.dumps(stdin), env=env, cwd=tmp_path)
        return subprocess.run(
            argv or [sys.executable, str(HOOK)],
            input=stdin if isinstance(stdin, str) else json.dumps(stdin),
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(tmp_path),
            env=env,
        )

    return run


def directive_of(result):
    if not result.stdout.strip():
        return ""
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def compact(session_id, **fields):
    return {"session_id": session_id, "source": "compact", **fields}


@pytest.fixture
def directive_for_tasks(hook, session_id, write_state):
    def run(tasks):
        write_state(unit_state(tasks))
        return directive_of(hook(compact(session_id)))

    return run


class TestOwningSession:
    def test_tells_the_session_that_owns_the_state_file_not_to_end_the_batch_at_the_last_task(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))

        result = hook(compact(session_id))

        assert result.returncode == 0
        assert BATCH_END_OPENER in directive_of(result)

    def test_names_the_owning_runs_slug_so_the_reminder_is_about_its_own_batch(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))

        assert "'shared-worktree-guard'" in directive_of(hook(compact(session_id)))

    def test_hands_a_compacting_subagent_no_directive_since_it_shares_the_session_id_but_not_the_authority_to_push(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))

        result = hook(compact(session_id, agent_id="a99fe40a2c619d271"))

        assert result.returncode == 0
        assert result.stdout == ""

    def test_still_reminds_a_main_session_started_with_the_agent_flag(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))

        assert BATCH_END_OPENER in directive_of(hook(compact(session_id, agent_type="tdd-green-coder")))

    def test_treats_an_empty_agent_id_as_the_owning_session(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))

        assert BATCH_END_OPENER in directive_of(hook(compact(session_id, agent_id="")))

    def test_reminds_a_codex_session_whose_compact_payload_carries_codex_fields(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))
        payload = compact(session_id, hook_event_name="SessionStart", model="gpt-5.5-codex", cwd="/home/dev/project", permission_mode="bypassPermissions")

        assert BATCH_END_OPENER in directive_of(hook(payload))


class TestTaskLoopStillRunning:
    @pytest.fixture
    def directive(self, hook, session_id, write_state):
        write_state(unit_state(unfinished_tasks("pending")))
        return directive_of(hook(compact(session_id)))

    def test_sends_the_owner_back_to_the_task_loop_while_a_task_is_unfinished(self, directive):
        assert TASK_LOOP_OPENER in directive

    def test_names_every_unfinished_task_so_the_owner_resumes_without_rereading_the_state_file(self, directive):
        assert "2 task(s) not yet done: 31, 42." in directive

    @pytest.mark.parametrize("batch_end_text", ["git push", "§8", "repo-green gate", "Branch:", "batch-end package"])
    def test_orders_no_batch_end_step_while_tasks_remain(self, directive, batch_end_text):
        assert batch_end_text not in directive

    def test_treats_a_blocked_task_as_unfinished_and_withholds_the_push(self, hook, session_id, write_state):
        write_state(unit_state(unfinished_tasks("blocked")))

        directive = directive_of(hook(compact(session_id)))

        assert TASK_LOOP_OPENER in directive
        assert "git push" not in directive

    @pytest.mark.parametrize(("tasks", "listed"), [
        ({"t31": {"id": "31", "status": "pending"}, "t7": {"id": "7", "status": "done"}}, "1 task(s) not yet done: 31."),
        ([{"id": 42, "status": "pending"}], "1 task(s) not yet done: 42."),
    ], ids=["out-of-domain object keyed by task", "out-of-domain numeric task id"])
    def test_names_the_unfinished_task_for_an_out_of_domain_task_list_that_still_reads_as_tasks_with_scalar_ids(
            self, directive_for_tasks, tasks, listed):
        assert listed in directive_for_tasks(tasks)


class TestBatchEndDirective:
    @pytest.fixture
    def directive(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS))
        return directive_of(hook(compact(session_id)))

    def test_resumes_the_batch_end_procedure_once_the_task_loop_has_drained(self, directive):
        assert "Resume the §8 batch-end procedure" in directive

    def test_orders_the_push_of_the_named_branch_once_the_task_loop_has_drained(self, directive):
        assert PUSH_STEP in directive

    def test_never_orders_a_push_of_head(self, directive):
        assert "origin HEAD" not in directive

    def test_orders_the_pr_opened_after_the_repo_green_gate_when_the_run_wants_a_pr(self, directive):
        assert directive.index("§8.3 repo-green gate") < directive.index("pr-creator agent")

    def test_does_not_order_a_pr_description_refresh_after_the_gates(self, directive):
        assert "refresh the PR description" not in directive

    def test_names_the_review_start_at_the_runs_batch_base_sha(self, directive):
        assert f"(review starts at {BATCH_BASE_SHA})." in directive

    def test_reads_a_unit_with_no_task_list_as_having_none_unfinished_at_phase_gates(self, hook, session_id, write_state):
        write_state({"slug": "post-loop", "phase": "gates", "pr": {"wanted": False}})

        directive = directive_of(hook(compact(session_id)))

        assert PUSH_STEP in directive
        assert "pr-creator agent" not in directive
        assert "(review starts at <BATCH_BASE_SHA>)." in directive

    def test_names_a_pr_label_run_by_its_pr_and_counts_the_units_still_pending(self, hook, session_id, write_state):
        write_state(unit_state(DRAINED_TASKS, pr_label="pr2"), suffix="_pr2")
        write_state(unit_state(DRAINED_TASKS, pr_label="pr3", phase="halted"), suffix="_pr3")
        write_state(unit_state(DRAINED_TASKS, pr_label="pr1", phase="presented"), suffix="_pr1")

        directive = directive_of(hook(compact(session_id)))

        assert "has PR 'pr2' mid-flight (state phase: 'tasks')" in directive
        assert "1 more unit(s) remain after this one." in directive


UNREADABLE_TASK_CASES = pytest.mark.parametrize(("tasks", "named_item"), [
    ([{"id": "31", "status": "pending"}, "task-42"], "tasks[1] (not an object)"),
    ([{"id": "7", "status": "done"}, None], "tasks[1] (not an object)"),
    ({"t31": "pending", "t7": {"id": "7", "status": "done"}}, 'tasks["t31"] (not an object)'),
    ([{"id": {"number": 31}, "status": "pending"}], "tasks[0] (its id is not a scalar)"),
    ([{"id": ["31"], "status": "pending"}], "tasks[0] (its id is not a scalar)"),
    ([{"status": "pending"}], "tasks[0] (it has no id)"),
    ([{"id": "", "status": "pending"}], "tasks[0] (it has no id)"),
    ("31, 42", "tasks (not a list or object)"),
], ids=[
    "out-of-domain non-object item beside a pending task",
    "out-of-domain null item beside a done task",
    "out-of-domain non-object item in a task object",
    "out-of-domain object id on a pending task",
    "out-of-domain list id on a pending task",
    "out-of-domain pending task with no id",
    "out-of-domain pending task with an empty id",
    "out-of-domain task list that is a plain string",
])


class TestUnreadableTaskItem:
    @UNREADABLE_TASK_CASES
    def test_orders_no_batch_end_step_while_any_task_item_is_unreadable(self, directive_for_tasks, tasks, named_item):
        directive = directive_for_tasks(tasks)

        assert "git push" not in directive
        assert "§8" not in directive

    @UNREADABLE_TASK_CASES
    def test_names_each_unreadable_task_item_and_why_it_cannot_be_read(self, directive_for_tasks, tasks, named_item):
        assert named_item in directive_for_tasks(tasks)

    def test_asks_the_owner_to_fix_the_unreadable_item_in_place_in_the_named_state_file(self, hook, session_id, write_state):
        path = write_state(unit_state([{"id": "31", "status": "pending"}, "task-42"]))

        assert f"Fix each unreadable task item in place in {path} before proceeding" in directive_of(hook(compact(session_id)))


class TestStayingSilent:
    def test_emits_nothing_when_this_session_never_started_a_batch(self, hook, session_id):
        result = hook(compact(session_id))

        assert result.returncode == 0
        assert result.stdout == ""

    def test_emits_nothing_once_the_batch_has_reached_its_presented_phase(self, hook, session_id, write_state):
        write_state({"slug": "already-done", "phase": "presented", "pr": {"wanted": False}})

        assert hook(compact(session_id)).stdout == ""

    def test_emits_nothing_when_the_payload_names_no_session(self, hook, write_state):
        write_state(unit_state(DRAINED_TASKS))

        result = hook({"source": "compact"})

        assert result.returncode == 0
        assert result.stdout == ""

    @pytest.mark.parametrize("stdin", ["{not-valid-json", "[1, 2]", ""], ids=["malformed", "not an object", "empty"])
    def test_emits_nothing_when_stdin_is_no_json_object(self, hook, stdin):
        result = hook(stdin)

        assert result.returncode == 0
        assert result.stdout == ""

    def test_emits_nothing_when_the_only_state_file_is_corrupt_json(self, hook, session_id, write_state):
        write_state('{"slug":"partial-write"')

        result = hook(compact(session_id))

        assert result.returncode == 0
        assert result.stdout == ""

    def test_skips_a_corrupt_state_file_and_reminds_from_the_next_valid_one(self, hook, session_id, write_state):
        write_state('{"slug":"partial-write"', suffix="_pr1")
        write_state(unit_state(DRAINED_TASKS, pr_label="pr2"), suffix="_pr2")

        assert "has PR 'pr2' mid-flight" in directive_of(hook(compact(session_id)))


PUBLICATION_CHECK = "reconcile-publication.py"
CREATOR = "pr-creator agent"
GATE_OWNER = "batch-end-review.md"


@pytest.mark.parametrize("registration", ["settings.json", "codex/hooks.json"])
def test_checks_for_a_lost_publication_before_asking_for_a_draft_even_after_a_normal_stop(
        hook, session_id, write_state, registration):
    settings = json.loads((HOOK.parent.parent / registration).read_text())
    commands = [entry["command"] for group in settings["hooks"]["SessionStart"]
                for entry in group["hooks"] if HOOK.name in entry.get("command", "")]
    write_state(unit_state(DRAINED_TASKS, phase="tails"))

    reminder = directive_of(hook(compact(session_id, hook_event_name="SessionStart")))

    assert len(commands) == 1
    assert PUBLICATION_CHECK in reminder
    assert reminder.index(PUBLICATION_CHECK) < reminder.index(CREATOR)
    assert "normal Stop" in reminder
    assert "draft only" in reminder.lower()
    assert "coordinator" in reminder.lower()
    assert "create only" not in reminder
    assert "open the draft PR via" not in reminder


@pytest.mark.parametrize("auto_fix", [False, True], ids=["report only", "fix authorized"])
def test_resumes_only_incomplete_steps_with_the_saved_fix_choice_and_safe_branch_route(
        hook, session_id, write_state, auto_fix):
    write_state(unit_state(DRAINED_TASKS, phase="tails", quality_gate={"wanted": True, "auto_fix": auto_fix}))

    reminder = directive_of(hook(compact(session_id)))

    assert "get-push-route.py" in reminder
    assert reminder.index("by-hand") < reminder.index(PUSH_STEP)
    assert all(branch in reminder for branch in ("main", "master"))
    assert "skip" in reminder.lower()
    assert "completed" in reminder.lower()
    assert "ALWAYS, no toggle" not in reminder
    assert GATE_OWNER in reminder and "§8" in reminder
    assert ("--report-only" in reminder) is (not auto_fix)
    assert reminder.index(PUSH_STEP) < reminder.index("§8.3 repo-green gate") < reminder.index(PUBLICATION_CHECK)


def test_skips_publication_prompts_when_the_unit_wants_no_pull_request(hook, session_id, write_state):
    write_state(unit_state(DRAINED_TASKS, phase="tails", pr={"wanted": False}))

    reminder = directive_of(hook(compact(session_id)))

    assert "get-push-route.py" in reminder
    assert GATE_OWNER in reminder
    assert all(prompt not in reminder for prompt in (PUBLICATION_CHECK, CREATOR, "open the draft PR"))
