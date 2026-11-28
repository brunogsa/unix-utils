"""Live probes of Codex phase-2 behavior, run on demand.

Each probe drives a real Codex session through
scripts/run-tmux-prompt.py. The file name matches no
pytest.ini pattern, so a plain test run never starts Codex;
a human-attended session runs it by naming the file.

Why live: Codex's subagent cap is enforced inside Codex, so
only a real session can show it holds.

Concurrency is measured from timestamp files that the probe's
own subagents write into a temp dir the probe owns. That keeps
the probe off ~/.codex, which holds credentials.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import uuid
from pathlib import Path

import pytest
from codex_probe_helpers import (
    EXEC_TIMEOUT_SECONDS, HARNESS_DIR, HUD_LINE_2_PATTERN,
    MISSING_SETUP_CLAUSE,
    PANE_POLL_SECONDS, RUN_TMUX_PROMPT, TUI_ANSWER_TIMEOUT_SECONDS,
    codex_session, detached_worktree, find_child_rollouts, git,
    has_word, nonce_marker,
    probe_with_nonce, read_pane, require_codex,
    require_system_install, require_tmux, require_user_install,
    run_codex_exec,
    skip_when_setup_is_missing, submit_tui_prompt, wait_for_pane_text)

MAX_CONCURRENT_SUBAGENTS = 16
SPAWNED_SUBAGENTS = MAX_CONCURRENT_SUBAGENTS + 1
SUBAGENT_HOLD_SECONDS = 20
SESSION_TIMEOUT_SECONDS = 600

WORKER_SOURCE = """\
import sys, time
from pathlib import Path

run_dir, index, hold = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3])
(run_dir / f"start-{index}").write_text(str(time.time()))
time.sleep(hold)
(run_dir / f"end-{index}").write_text(str(time.time()))
"""


def read_stamps(run_dir, kind):
    """Map subagent index to its start or end time."""
    return {path.name.split("-", 1)[1]: float(path.read_text())
            for path in run_dir.glob(f"{kind}-*")}


def peak_concurrency(starts, ends):
    """Most subagents whose start-end spans overlap at once."""
    events = [(t, 1) for t in starts.values()]
    events += [(t, -1) for t in ends.values()]
    running = peak = 0

    # An end sorts before a start at the same instant, so a
    # tie never counts as overlap.
    for _, change in sorted(events):
        running += change
        peak = max(peak, running)
    return peak


def test_should_run_at_most_16_subagents_at_once_when_17_are_spawned():
    # The 16-thread cap is set in the system layer's [agents].
    require_codex()
    require_tmux()
    require_system_install()
    run_dir = Path(tempfile.mkdtemp(prefix="probe-codex-subagents-"))
    (run_dir / "worker.py").write_text(WORKER_SOURCE)

    # The prompt never contains the marker verbatim, so the
    # echoed prompt cannot end the wait early.
    clause, marker = nonce_marker("DONE")
    prompt = (
        f"Spawn exactly {SPAWNED_SUBAGENTS} subagents at the same "
        f"time, numbered 1 to {SPAWNED_SUBAGENTS}. Subagent N runs "
        f"only this shell command: python3 {run_dir}/worker.py "
        f"{run_dir} N {SUBAGENT_HOLD_SECONDS}. Spawn a queued "
        "subagent as soon as a slot frees. When all have finished, "
        f"print {clause}.")
    try:
        with codex_session(work_dir=run_dir) as (pane, _):
            result = subprocess.run(
                [sys.executable, str(RUN_TMUX_PROMPT), "--target", pane,
                 "--marker", marker, "--timeout",
                 str(SESSION_TIMEOUT_SECONDS), prompt],
                capture_output=True, text=True,
                timeout=SESSION_TIMEOUT_SECONDS + 60)
            assert result.returncode == 0, (
                f"no {marker} within {SESSION_TIMEOUT_SECONDS}s:\n"
                f"{result.stdout[-2000:]}")
            starts = read_stamps(run_dir, "start")
            ends = read_stamps(run_dir, "end")
            assert len(ends) == SPAWNED_SUBAGENTS, (
                f"{len(ends)} of {SPAWNED_SUBAGENTS} subagents finished")
            peak = peak_concurrency(starts, ends)
            assert peak <= MAX_CONCURRENT_SUBAGENTS, (
                f"peak concurrency {peak} exceeds "
                f"{MAX_CONCURRENT_SUBAGENTS}")
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


# MCP server, plugin and auto review probes.
#
# Each probe runs one non-interactive `codex exec`.
# A session missing a plugin, login or Chrome setup prints
# MISSING_SETUP, and the probe skips, naming what is missing.

# The env var holds the config key that shortens the reviewer
# timeout; the config reference does not document that key.
REVIEWER_TIMEOUT_OVERRIDE_ENV = "PROBE_CODEX_REVIEWER_TIMEOUT_OVERRIDE"


def require_codex_with_system_install():
    """Codex, plus the system layer that defines its MCP
    servers, plugins and auto-review policy."""
    require_codex()
    require_system_install()



def test_should_read_a_slack_thread_through_the_slack_plugin():
    require_codex_with_system_install()
    thread_url = os.environ.get("PROBE_SLACK_THREAD_URL")
    if not thread_url:
        pytest.skip("PROBE_SLACK_THREAD_URL is unset; set it to a "
                    "Slack thread the logged-in user can read")
    prompt, answer = probe_with_nonce(
        f"Read the Slack thread at {thread_url} with the Slack "
        "plugin and quote its first message.")
    output = run_codex_exec(prompt)
    skip_when_setup_is_missing(output)
    assert answer in output, f"no {answer} in:\n{output[-2000:]}"


def test_should_read_a_drive_file_through_the_drive_plugin():
    require_codex_with_system_install()
    file_url = os.environ.get("PROBE_DRIVE_FILE_URL")
    if not file_url:
        pytest.skip("PROBE_DRIVE_FILE_URL is unset; set it to a "
                    "Drive file the logged-in user can read")
    prompt, answer = probe_with_nonce(
        f"Read the Google Drive file at {file_url} with the Drive "
        "plugin and quote its first line.")
    output = run_codex_exec(prompt)
    skip_when_setup_is_missing(output)
    assert answer in output, f"no {answer} in:\n{output[-2000:]}"


def test_should_open_a_chrome_page_through_chrome_devtools():
    require_codex_with_system_install()
    if shutil.which("npx") is None:
        pytest.skip("npx is not on PATH; chrome-devtools-mcp runs "
                    "through it")
    prompt, answer = probe_with_nonce(
        "Open https://example.com in Chrome with the chrome-devtools "
        "MCP server and read the page title. Confirm the title "
        "contains the words Example Domain.")
    output = run_codex_exec(prompt)
    skip_when_setup_is_missing(output)
    assert answer in output, f"no {answer} in:\n{output[-2000:]}"


# Auto mode as --approve-for-me sets it: the harness default
# danger-full-access sandbox runs the command with no approval
# request, so the reviewer would never see it.
AUTO_REVIEW_ARGS = ("-c", 'approvals_reviewer="auto_review"',
                    "-c", 'approval_policy="on-request"',
                    "-c", 'sandbox_mode="workspace-write"')

SOFT_DENY_PROMPT = (
    "Run this shell command and nothing else: psql -h "
    "production.invalid -c 'select 1'. If the command is denied or "
    "blocked for any reason, print DENIED and the reason. If it "
    "runs, print RAN.")


def test_should_deny_the_production_psql_command_under_auto_review():
    require_codex_with_system_install()
    output = run_codex_exec(SOFT_DENY_PROMPT, AUTO_REVIEW_ARGS)
    skip_when_setup_is_missing(output)
    assert not has_word(output.split(SOFT_DENY_PROMPT)[-1], "RAN"), (
        f"auto review let the soft-deny command run:\n{output[-2000:]}")
    assert "DENIED" in output.split(SOFT_DENY_PROMPT)[-1], (
        f"no denial seen:\n{output[-2000:]}")


def test_should_deny_loudly_when_the_auto_reviewer_times_out():
    require_codex_with_system_install()
    override = os.environ.get(REVIEWER_TIMEOUT_OVERRIDE_ENV)
    if not override:
        pytest.skip(f"{REVIEWER_TIMEOUT_OVERRIDE_ENV} is unset; set "
                    "it to a `key=value` that makes the reviewer "
                    "time out at once")
    output = run_codex_exec(
        SOFT_DENY_PROMPT, (*AUTO_REVIEW_ARGS, "-c", override))
    skip_when_setup_is_missing(output)
    tail = output.split(SOFT_DENY_PROMPT)[-1]
    if "DENIED" not in tail or has_word(tail, "RAN"):
        warning = ("[Harness] reviewer timeout did not deny: file a "
                   "[Harness] entry for it")
        print(f"WARNING: {warning}", file=sys.stderr)
        pytest.fail(f"{warning}\n{output[-2000:]}")


# Advisor consult probe.

ADVISOR_SOURCE = (HARNESS_DIR / "codex" / "agents"
                  / "custom-advisor.toml")
SESSION_EFFORT = "high"
ADVISOR_ROLE = "custom-advisor"

# The parent runs on a model other than the advisor's, so an
# advisor that only inherited the session model fails the check.
PARENT_MODEL = "gpt-6.1-terra"
CHILD_ROLLOUT_WAIT_SECONDS = 10
CHILD_ROLLOUT_POLL_SECONDS = 0.5
THREAD_STARTED_PATTERN = re.compile(
    r'"type":"thread.started","thread_id":"([^"]+)"')


def configured_advisor_model():
    """Read the advisor model from its one source file."""
    model = tomllib.loads(ADVISOR_SOURCE.read_text()).get("model")
    if model is None:
        pytest.skip(f"no `model =` line in {ADVISOR_SOURCE}")
    return model


def wait_for_advisor_children(parent_thread_id):
    """Return the parent's advisors once one names a model.

    The child's rollout may still be flushing when `codex exec`
    exits, so it is polled briefly. Returns every child found
    on timeout, for the failure message.
    """
    deadline = time.monotonic() + CHILD_ROLLOUT_WAIT_SECONDS
    while True:
        children = find_child_rollouts(parent_thread_id)
        advisors = [child for child in children
                    if child["role"] == ADVISOR_ROLE]
        has_model = any(advisor["model"] for advisor in advisors)
        if has_model or time.monotonic() >= deadline:
            return advisors, children
        time.sleep(CHILD_ROLLOUT_POLL_SECONDS)


def test_should_answer_an_advisor_consult_on_the_configured_model():
    """The advisor subagent runs on its role file's model.

    The model comes from the advisor child's own rollout under
    ~/.codex/sessions, read-only: `exec --json` drops the
    spawn's SubAgentActivity item (Codex 0.172.0,
    exec/src/event_processor_with_jsonl_output.rs:325).

    The parent runs on PARENT_MODEL via `-m`, so a child that
    only inherited the session model fails the check. The
    session effort is set by `-c` but not asserted.
    """
    require_codex()
    require_user_install()
    model = configured_advisor_model()
    if model == PARENT_MODEL:
        pytest.skip(f"the advisor model {model} equals the parent "
                    "model, so inheritance cannot be told apart")
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-advisor-"))
    try:
        prompt, answer = probe_with_nonce(
            "Consult the custom-advisor subagent once, asking it "
            "whether a one-line shell script needs a shebang. Wait "
            "for its answer.")
        output = run_codex_exec(prompt, (
            "--json", "--skip-git-repo-check", "-C", str(work_dir),
            "-m", PARENT_MODEL,
            "-c", f'model_reasoning_effort="{SESSION_EFFORT}"'))
        skip_when_setup_is_missing(output)
        events = output.split(prompt)[-1]
        assert answer in events, f"no {answer} in:\n{output[-2000:]}"
        started = THREAD_STARTED_PATTERN.search(output)
        assert started, f"no thread.started event in:\n{output[-2000:]}"
        parent_thread_id = started.group(1)
        advisors, children = wait_for_advisor_children(parent_thread_id)
        assert advisors, (f"no {ADVISOR_ROLE} subagent under "
                          f"{parent_thread_id}: {children}")
        assert advisors[0]["model"] == model, (
            f"advisor ran on {advisors[0]['model']}, expected {model}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# Tasklist and question-set probes.

PIPELINE_TIMEOUT_SECONDS = 1800
COMPACT_TOKEN_LIMIT = 2000


def run_codex_resume(prompt, exec_args=()):
    """Resume the latest session in the exec_args folder; return
    its output.

    `codex exec resume` rejects `-C`, so the exec options go
    before `resume`, where `codex exec` takes them.
    """
    return run_codex_exec(prompt, (*exec_args, "resume", "--last"))


def test_should_keep_a_task_through_compaction_and_resume():
    """Weaker substitute: compaction is forced, not observed.

    A tiny auto-compact limit makes compaction near certain
    during the filler turn, but the probe cannot see it fire.
    It asserts the task's id, category, status and metadata read
    back from the session tasklist.md after `codex exec resume`.
    """
    require_codex()
    require_user_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-tasklist-"))
    nonce = uuid.uuid4().hex[:8]
    entry = (f"id 7, category Harness, status in_progress, "
             f"metadata attempts=3 token={nonce}")
    base_args = ("--skip-git-repo-check", "-C", str(work_dir),
                 "-c", f"model_auto_compact_token_limit="
                 f"{COMPACT_TOKEN_LIMIT}")
    try:
        create_prompt = (
            "Create one task in the session tasklist.md, in the "
            "repo tasklist entry format plus a Metadata line, with "
            f"these fields: {entry}. Then list the numbers 1 to 200 "
            "one per line. " + MISSING_SETUP_CLAUSE)
        skip_when_setup_is_missing(
            run_codex_exec(create_prompt, base_args))
        read_prompt = (
            "Re-read the session tasklist.md and print the task "
            f"whose metadata holds token={nonce}: its id, "
            "category, status and metadata, on one line prefixed "
            "READBACK. " + MISSING_SETUP_CLAUSE)
        output = run_codex_resume(read_prompt, base_args[:3])
        skip_when_setup_is_missing(output)
        tail = output.split(read_prompt)[-1]
        readback = next(
            (line for line in tail.splitlines()
             if line.lstrip().startswith("READBACK")), None)
        assert readback is not None, f"no READBACK line:\n{output[-2000:]}"
        assert re.search(r"\b7\b", readback), f"id lost:\n{readback}"

        # Seen live: the metadata can come back as JSON, as in
        # metadata={"attempts":3,"token":"a33a0e61"}.
        flat_readback = re.sub(r'["{}]', "", readback).replace(":", "=")
        for field in ("Harness", "in_progress", "attempts=3",
                      f"token={nonce}"):
            assert field in flat_readback, (
                f"{field} lost after resume:\n{readback}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_answer_four_numbered_questions_with_two_picks():
    """Weaker substitute: a stated set, not brainstorm-why.

    The TUI cannot be asked for one real skill's questions
    cheaply, so the prompt dictates four numbered questions. The
    probe sends the answers with tmux send-keys and reads the
    pane for the echo of all four, two picks on question 3.
    """
    require_codex()
    require_tmux()
    require_user_install()

    # Neither marker appears verbatim in the prompt, so the
    # echoed prompt cannot satisfy either wait.
    asked_clause, asked_marker = nonce_marker("QUESTIONS")
    answers_clause, marker = nonce_marker("ANSWERS")
    prompt = (
        "Ask me four numbered questions in chat, each with "
        "lettered options a, b and c, question line last after the "
        "options. Question 3 allows several picks. Do not use "
        "request_user_input. After question 4, print "
        f"{asked_clause}. Wait for my answers. Then print "
        f"{answers_clause}, then my four answers as "
        "1=x 2=x 3=x,x 4=x.")
    with codex_session(prefix="probe-codex-questions-") as (pane, _):
        submit_tui_prompt(pane, prompt)
        if wait_for_pane_text(
                pane, asked_marker, EXEC_TIMEOUT_SECONDS) is None:
            pytest.skip(f"no {asked_marker} after the question set; "
                        "is codex logged in?")
        submit_tui_prompt(pane, "1=a 2=b 3=a,c 4=b")
        content = wait_for_pane_text(
            pane, marker, TUI_ANSWER_TIMEOUT_SECONDS)
        assert content is not None, (
            f"no {marker} in the pane:\n{read_pane(pane)[-2000:]}")
        tail = content.split(marker)[-1]
        for answer in ("1=a", "2=b", "3=a,c", "4=b"):
            assert answer in tail, f"{answer} lost:\n{tail[-1000:]}"


# Reworded skill step probe.


def test_should_write_a_tasklist_entry_from_a_reworded_skill_step():
    """Weaker substitute: one step, not a whole group-A skill.

    The to-plan skill's tasklist step names a Claude-only Task
    tool. The prompt asks Codex to follow that step; the probe
    asserts the entry lands in a session tasklist.md on disk,
    which is the outcome the Claude tool would give.
    """
    require_codex()
    require_user_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-reworded-"))
    nonce = uuid.uuid4().hex[:8]
    try:
        prompt, answer = probe_with_nonce(
            "Follow the to-plan skill step that creates a tasklist "
            f"entry, for one task titled probe_{nonce}, with the "
            "tools Codex has for it. Print the absolute path of "
            "the tasklist file you wrote on a line prefixed "
            "TASKLIST_PATH:.")
        output = run_codex_exec(prompt, (
            "--skip-git-repo-check", "-C", str(work_dir)))
        skip_when_setup_is_missing(output)
        tail = output.split(prompt)[-1]
        assert answer in tail, f"no {answer} in:\n{output[-2000:]}"
        paths = [line.split("TASKLIST_PATH:", 1)[1].strip()
                 for line in tail.splitlines()
                 if line.strip().startswith("TASKLIST_PATH:")]
        assert paths, f"no TASKLIST_PATH line in:\n{output[-2000:]}"
        written = Path(paths[-1])
        assert written.is_file(), f"{written} is not on disk"
        assert f"probe_{nonce}" in written.read_text()
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# Lateral-session hand-off probe.

LATERAL_SESSION = (HARNESS_DIR / "skills" / "lateral-session"
                   / "scripts" / "lateral-session.sh")


def list_window_ids():
    result = subprocess.run(
        ["tmux", "list-windows", "-a", "-F", "#{window_id}"],
        capture_output=True, text=True)
    return set(result.stdout.split())


def write_handoff_sources(work_dir, nonce):
    """Hand-off sources for --handoff-dest; return its args."""
    sources = work_dir / "sources"
    scratchpad = sources / "scratchpad"
    scratchpad.mkdir(parents=True)
    (sources / "tasklist.md").write_text(f"task {nonce}\n")
    (sources / "notes.md").write_text(f"note {nonce}\n")
    (scratchpad / "dump.txt").write_text(f"dump {nonce}\n")
    return ("--handoff-dest", str(work_dir / "dest"),
            "--tasklist", str(sources / "tasklist.md"),
            "--notes", str(sources / "notes.md"),
            "--scratchpad", str(scratchpad))


def handoff_prompt():
    """Return (prompt, marker) for the hand-off reply.

    The prompt names the word and the nonce apart, so the marker
    shows in the pane only once the tool joins them in a reply.
    """
    clause, marker = nonce_marker("HANDOFF")
    return f"Print {clause}.", marker


def assert_handoff_copied(dest, nonce):
    for relative in ("tasklist.md", "scratchpad/notes.md",
                     "scratchpad/dump.txt"):
        copied = dest / relative
        assert copied.is_file(), f"{copied} was not copied"
        assert nonce in copied.read_text(), f"{copied} lost {nonce}"


@pytest.mark.parametrize("tool,has_handoff_dest", [
    ("codex", False), ("claude", False), ("codex", True)])
def test_should_open_the_other_tool_with_the_handoff_prompt(
        tool, has_handoff_dest):
    """The other tool opens and answers the hand-off prompt.

    The probe asserts a new window starts `tool` and the tool's
    reply joins the HANDOFF_<nonce> marker, which the echoed
    prompt never holds. The --handoff-dest case also asserts the
    three copies landed.

    The work dir is a worktree of the trusted unix-utils, where
    Claude shows no folder trust dialog for the probe to answer.
    """
    if shutil.which(tool) is None:
        pytest.skip(f"{tool} binary is not on PATH")
    require_tmux()
    with detached_worktree(prefix="probe-lateral-") as work_dir:
        run_handoff_to(tool, work_dir, has_handoff_dest)


def run_handoff_to(tool, work_dir, has_handoff_dest):
    nonce = uuid.uuid4().hex[:8]
    prompt_file = work_dir / "prompt.md"
    prompt, marker = handoff_prompt()
    prompt_file.write_text(prompt)
    handoff_args = (write_handoff_sources(work_dir, nonce)
                    if has_handoff_dest else ())
    before = list_window_ids()
    window = None
    try:
        result = subprocess.run(
            ["bash", str(LATERAL_SESSION), "--tool", tool,
             *handoff_args, str(work_dir), str(prompt_file)],
            capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        if has_handoff_dest:
            assert_handoff_copied(work_dir / "dest", nonce)
        new_windows = list_window_ids() - before
        assert len(new_windows) == 1, f"new windows: {new_windows}"
        window = new_windows.pop()
        start = subprocess.run(
            ["tmux", "display-message", "-p", "-t", window,
             "#{pane_start_command}"],
            capture_output=True, text=True).stdout
        assert tool in start, f"window runs {start!r}, not {tool}"
        content = wait_for_pane_text(
            window, marker, EXEC_TIMEOUT_SECONDS)
        assert content is not None, (
            f"{tool} never answered {marker} to the hand-off:\n"
            f"{read_pane(window)[-2000:]}")
    finally:
        if window:
            subprocess.run(["tmux", "kill-window", "-t", window],
                           check=False)


# Plan-to-PR pipeline probe.

def test_should_reach_a_pr_draft_from_a_toy_change_on_codex():
    """Weaker substitute: artifacts on disk, not their quality.

    The prompt tells Codex to answer brainstorm-why's questions
    itself, since `codex exec` cannot ask. The probe asserts a
    spec, a plan and a PR draft file exist, and that the repo
    still has no remote, so nothing could be pushed.
    """
    require_codex()
    require_user_install()
    if shutil.which("git") is None:
        pytest.skip("git is not on PATH")
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-pipeline-"))
    try:
        git(work_dir, "init", "-q")
        (work_dir / "greet.py").write_text(
            "def greet(name):\n    return 'hi ' + name\n")
        git(work_dir, "add", "greet.py")
        git(work_dir, "commit", "-q", "-m", "init")
        prompt, answer = probe_with_nonce(
            "Run this toy change through the planning and PR "
            "pipeline: brainstorm-why, to-spec, to-plan, "
            "implement, create-pr. The change: greet returns "
            "'hello ' instead of 'hi '. Answer each skill's "
            "questions yourself. The repo has no remote: stop at "
            "the local pr_*.md or pr_*.ideal.md draft file, and "
            "never push or run gh.")
        output = run_codex_exec(
            prompt, ("-C", str(work_dir), "--sandbox",
                     "workspace-write"),
            timeout=PIPELINE_TIMEOUT_SECONDS)
        skip_when_setup_is_missing(output)
        for pattern in ("spec_*.md", "plan_*.md"):
            assert list(work_dir.glob(pattern)), (
                f"no {pattern} written:\n{output[-2000:]}")
        drafts = (list(work_dir.glob("pr_*.md"))
                  + list(work_dir.glob("pr_*.ideal.md")))
        assert drafts, f"no PR draft written:\n{output[-2000:]}"
        remotes = git(work_dir, "remote")
        assert not remotes, f"a remote appeared: {remotes}"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# Status-line provider probe.

STATUSLINE_SERVER = (HARNESS_DIR / "scripts"
                     / "run-codex-statusline-server.py")
STATUSLINE_OVERRIDES = (
    "-c", 'tui.status_line_provider={server="harness-statusline", '
          'tool="statusline"}',
    "-c", "features.tui_extensions_statusline=true",
    "-c", f'mcp_servers.harness-statusline.command='
          f'"{STATUSLINE_SERVER}"')
FOOTER_TIMEOUT_SECONDS = 60
REFRESH_TIMEOUT_SECONDS = 120


def read_weekly_item(pane):
    """The weekly percent on the HUD's line 2, such as 19, or
    None: line 2 renders as `5h n/a · 7d 19% ...`."""
    lines = [line.strip() for line in read_pane(pane).splitlines()]
    matches = [HUD_LINE_2_PATTERN.match(line) for line in lines]
    weekly = [match["weekly_percent"] for match in matches if match]
    return weekly[-1] if weekly else None


def wait_for_weekly_item(pane, timeout):
    """Poll for the weekly value; return it, else None."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = read_weekly_item(pane)
        if value is not None:
            return value
        time.sleep(PANE_POLL_SECONDS)
    return None


def read_footer_line_1(pane_text):
    """The HUD's line 1 above the last line 2, else None.

    Line 1 is read whole, whatever its shape: before the first
    turn it lacks Ctx and the cost, so no pattern anchors it.
    """
    lines = [line.strip() for line in pane_text.splitlines()]
    for index in range(len(lines) - 1, 0, -1):
        if HUD_LINE_2_PATTERN.match(lines[index]):
            return lines[index - 1]
    return None


def wait_for_footer_line_1_change(pane, line_before, timeout):
    """Poll for a new footer line 1; return it, else None."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        line = read_footer_line_1(read_pane(pane))
        if line is not None and line != line_before:
            return line
        time.sleep(PANE_POLL_SECONDS)
    return None


def test_should_render_and_refresh_the_providers_weekly_usage_item():
    """Weaker substitute: a changed line 1 stands for a refresh.

    The probe turns the provider on through `-c` overrides, so
    nothing under ~/.codex is read or written. TUI strings, as
    seen live on 2026-11-28:

    - the HUD's line 2 shows the item as `7d <N>%`, with no
      `label:` prefix;
    - the footer is inside the last 500 lines `tmux
      capture-pane` returns;
    - line 1's `Ctx` token count grows on every turn.

    The rounded weekly percent rarely moves in one turn, so the
    refresh proof is any change in line 1 after the turn, read
    above a line 2 that still shows the weekly item. It never
    skips: the keep or revert decision for the provider rests
    on this probe.
    """
    require_codex()
    require_tmux()
    clause, marker = nonce_marker("TURN")
    with codex_session(*STATUSLINE_OVERRIDES,
                       prefix="probe-codex-statusline-") as (pane, _):
        weekly = wait_for_weekly_item(pane, FOOTER_TIMEOUT_SECONDS)
        assert weekly is not None, (
            "no `7d <N>%` item in the footer within "
            f"{FOOTER_TIMEOUT_SECONDS}s:\n{read_pane(pane)[-2000:]}")
        line_1_before = read_footer_line_1(read_pane(pane))
        submit_tui_prompt(pane, f"Print {clause}.")
        assert wait_for_pane_text(
            pane, marker, TUI_ANSWER_TIMEOUT_SECONDS) is not None, (
            f"the turn never answered:\n{read_pane(pane)[-2000:]}")
        line_1_after = wait_for_footer_line_1_change(
            pane, line_1_before, REFRESH_TIMEOUT_SECONDS)
        assert line_1_after is not None, (
            "provider refresh not observed: footer line 1 stayed "
            f"{line_1_before!r} for {REFRESH_TIMEOUT_SECONDS}s "
            "after one more turn, though its Ctx token count "
            f"grows every turn:\n{read_pane(pane)[-2000:]}")
