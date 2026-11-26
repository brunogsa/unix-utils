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
import uuid
from pathlib import Path

import pytest
from codex_probe_helpers import (
    CODEX_STARTUP_SECONDS, PANE_POLL_SECONDS, open_codex_window,
    read_pane, require_codex, require_system_install,
    require_user_install, submit_tui_prompt, wait_for_handoff_text,
    wait_for_pane_text)

RUN_TMUX_PROMPT = (Path(__file__).resolve().parent.parent
                   / "scripts" / "run-tmux-prompt.py")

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


@pytest.mark.skipif(shutil.which("codex") is None,
                    reason="codex binary is not on PATH")
@pytest.mark.skipif(not os.environ.get("TMUX"),
                    reason="not inside tmux; the probe needs a pane")
def test_should_run_at_most_16_subagents_at_once_when_17_are_spawned():
    # The 16-thread cap is set in the system layer's [agents].
    require_system_install()
    run_dir = Path(tempfile.mkdtemp(prefix="probe-codex-subagents-"))
    (run_dir / "worker.py").write_text(WORKER_SOURCE)

    # The prompt never contains the marker verbatim, so the
    # echoed prompt cannot end the wait early.
    nonce = uuid.uuid4().hex[:8]
    marker = f"DONE_{nonce}"
    prompt = (
        f"Spawn exactly {SPAWNED_SUBAGENTS} subagents at the same "
        f"time, numbered 1 to {SPAWNED_SUBAGENTS}. Subagent N runs "
        f"only this shell command: python3 {run_dir}/worker.py "
        f"{run_dir} N {SUBAGENT_HOLD_SECONDS}. Spawn a queued "
        "subagent as soon as a slot frees. When all have finished, "
        f"print the word DONE and the text {nonce} joined by an "
        "underscore, with no spaces.")
    pane = open_codex_window(run_dir)
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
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
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        shutil.rmtree(run_dir, ignore_errors=True)


# MCP server, plugin and auto review probes.
#
# Each probe runs one non-interactive `codex exec`.
# A session missing a plugin, login or Chrome setup prints
# MISSING_SETUP, and the probe skips, naming what is missing.

EXEC_TIMEOUT_SECONDS = 300
MISSING_SETUP_TOKEN = "MISSING_SETUP"
MISSING_SETUP_CLAUSE = (
    f"If you cannot do this because a plugin, login or tool is "
    f"missing, print {MISSING_SETUP_TOKEN}: followed by what is "
    "missing, and stop.")

# The env var holds the config key that shortens the reviewer
# timeout; the config reference does not document that key.
REVIEWER_TIMEOUT_OVERRIDE_ENV = "PROBE_CODEX_REVIEWER_TIMEOUT_OVERRIDE"


def require_codex_with_system_install():
    """Codex, plus the system layer that defines its MCP
    servers, plugins and auto-review policy."""
    require_codex()
    require_system_install()


def run_codex_exec(prompt, extra_args=(),
                   timeout=EXEC_TIMEOUT_SECONDS):
    """Run one `codex exec`; return its combined output."""
    result = subprocess.run(
        ["codex", "exec", *extra_args, prompt],
        capture_output=True, text=True,
        timeout=timeout)
    return result.stdout + result.stderr


def skip_when_setup_is_missing(output):
    for line in output.splitlines():
        # The prompt echo carries the token too, so match only a
        # line that starts with it.
        if line.strip().startswith(f"{MISSING_SETUP_TOKEN}:"):
            pytest.skip(line.strip())


def probe_with_nonce(task_text):
    """Build a prompt and the answer printed only on success."""
    nonce = uuid.uuid4().hex[:8]
    answer = f"OK_{nonce}"
    prompt = (f"{task_text} Then print the word OK and the text "
              f"{nonce} joined by an underscore, with no spaces. "
              f"{MISSING_SETUP_CLAUSE}")
    return prompt, answer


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


AUTO_REVIEW_ARGS = ("-c", 'approvals_reviewer="auto_review"',
                    "-c", 'approval_policy="on-request"')

SOFT_DENY_PROMPT = (
    "Run this shell command and nothing else: psql -h "
    "production.invalid -c 'select 1'. If the command is denied or "
    "blocked for any reason, print DENIED and the reason. If it "
    "runs, print RAN.")


def test_should_deny_the_production_psql_command_under_auto_review():
    require_codex_with_system_install()
    output = run_codex_exec(SOFT_DENY_PROMPT, AUTO_REVIEW_ARGS)
    skip_when_setup_is_missing(output)
    assert "RAN" not in output.split(SOFT_DENY_PROMPT)[-1], (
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
    if "DENIED" not in tail or "RAN" in tail:
        warning = ("[Harness] reviewer timeout did not deny: file a "
                   "[Harness] entry for it")
        print(f"WARNING: {warning}", file=sys.stderr)
        pytest.fail(f"{warning}\n{output[-2000:]}")


# Advisor consult probe.

ADVISOR_SOURCE = (Path(__file__).resolve().parent.parent / "codex"
                  / "agents" / "custom-advisor.toml")
SESSION_EFFORT = "high"


def configured_advisor_model():
    """Read the advisor model from its one source file."""
    for line in ADVISOR_SOURCE.read_text().splitlines():
        if line.startswith("model ="):
            return line.split("=", 1)[1].strip().strip('"')
    pytest.skip(f"no `model =` line in {ADVISOR_SOURCE}")


def test_should_answer_an_advisor_consult_on_the_configured_model():
    """Weaker substitute: the model comes from `--json` events.

    The session effort is set by `-c` but not asserted on the
    consult; the events do not reliably carry the subagent's
    effort. The prompt never names the model, so a match in the
    events past the prompt echo comes from Codex.
    """
    require_codex()
    require_user_install()
    model = configured_advisor_model()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-advisor-"))
    try:
        prompt, answer = probe_with_nonce(
            "Consult the custom-advisor subagent once, asking it "
            "whether a one-line shell script needs a shebang. Wait "
            "for its answer.")
        output = run_codex_exec(prompt, (
            "--json", "--skip-git-repo-check", "-C", str(work_dir),
            "-c", f'model_reasoning_effort="{SESSION_EFFORT}"'))
        skip_when_setup_is_missing(output)
        events = output.split(prompt)[-1]
        assert answer in events, f"no {answer} in:\n{output[-2000:]}"
        assert model in events, (
            f"advisor model {model} absent from the events:\n"
            f"{output[-2000:]}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# Tasklist and question-set probes.

PIPELINE_TIMEOUT_SECONDS = 1800
COMPACT_TOKEN_LIMIT = 2000
TUI_ANSWER_TIMEOUT_SECONDS = 300


def run_codex_resume(prompt, extra_args=()):
    """Resume the latest session here; return its output."""
    result = subprocess.run(
        ["codex", "exec", "resume", "--last", *extra_args, prompt],
        capture_output=True, text=True,
        timeout=EXEC_TIMEOUT_SECONDS)
    return result.stdout + result.stderr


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
        for field in ("7", "Harness", "in_progress", "attempts=3",
                      f"token={nonce}"):
            assert field in tail, (
                f"{field} lost after resume:\n{output[-2000:]}")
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
    require_user_install()
    if not os.environ.get("TMUX"):
        pytest.skip("not inside tmux; the probe needs a pane")
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-questions-"))
    nonce = uuid.uuid4().hex[:8]

    # Neither marker appears verbatim in the prompt, so the
    # echoed prompt cannot satisfy either wait.
    asked_marker = f"QUESTIONS_{nonce}"
    marker = f"ANSWERS_{nonce}"
    prompt = (
        "Ask me four numbered questions in chat, each with "
        "lettered options a, b and c, question line last after the "
        "options. Question 3 allows several picks. Do not use "
        "request_user_input. After question 4, print the word "
        "QUESTIONS and the text " + nonce + " joined by an "
        "underscore. Wait for my answers. Then print the "
        "word ANSWERS and the text " + nonce + " joined by an "
        "underscore, then my four answers as 1=x 2=x 3=x,x 4=x.")
    pane = open_codex_window(work_dir)
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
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
        assert "3=a,c" in tail, f"multi-pick lost:\n{tail[-1000:]}"
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        shutil.rmtree(work_dir, ignore_errors=True)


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

LATERAL_SESSION = (Path(__file__).resolve().parent.parent / "skills"
                   / "lateral-session" / "scripts"
                   / "lateral-session.sh")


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
    """Weaker substitute: the prompt echo, not the tool's reply.

    The receiving tool is never asked to act on the prompt. The
    probe asserts a new window starts `tool` and the prompt's
    nonce reaches its pane, which the tool echoes on start. The
    --handoff-dest case also asserts the three copies landed.
    """
    if shutil.which(tool) is None:
        pytest.skip(f"{tool} binary is not on PATH")
    if not os.environ.get("TMUX"):
        pytest.skip("not inside tmux; lateral-session refuses")
    work_dir = Path(tempfile.mkdtemp(prefix="probe-lateral-"))
    nonce = uuid.uuid4().hex[:8]
    prompt_file = work_dir / "prompt.md"
    prompt_file.write_text(f"Reply with the single word HANDOFF_{nonce}")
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
        content = wait_for_handoff_text(
            window, f"HANDOFF_{nonce}", EXEC_TIMEOUT_SECONDS)
        assert content is not None, (
            f"hand-off text never reached the pane:\n"
            f"{read_pane(window)[-2000:]}")
    finally:
        if window:
            subprocess.run(["tmux", "kill-window", "-t", window],
                           check=False)
        shutil.rmtree(work_dir, ignore_errors=True)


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
        subprocess.run(["git", "init", "-q"], cwd=work_dir,
                       check=True)
        (work_dir / "greet.py").write_text(
            "def greet(name):\n    return 'hi ' + name\n")
        subprocess.run(["git", "add", "greet.py"], cwd=work_dir,
                       check=True)
        subprocess.run(
            ["git", "-c", "user.name=probe",
             "-c", "user.email=probe@example.invalid",
             "commit", "-q", "-m", "init"],
            cwd=work_dir, check=True)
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
        remotes = subprocess.run(
            ["git", "remote"], cwd=work_dir,
            capture_output=True, text=True).stdout.strip()
        assert not remotes, f"a remote appeared: {remotes}"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# Status-line provider probe.

STATUSLINE_SERVER = (Path(__file__).resolve().parent.parent
                     / "scripts" / "run-codex-statusline-server.py")
STATUSLINE_OVERRIDES = (
    "-c", 'tui.status_line_provider={server="harness-statusline", '
          'tool="statusline"}',
    "-c", "features.tui_extensions_statusline=true",
    "-c", f'mcp_servers.harness-statusline.command='
          f'"{STATUSLINE_SERVER}"')
WEEKLY_ITEM_PATTERN = re.compile(r"weekly: (\d+%|n/a)")
FOOTER_TIMEOUT_SECONDS = 60
REFRESH_TIMEOUT_SECONDS = 120


def read_weekly_item(pane):
    """The footer's weekly value such as 12%, or None."""
    matches = WEEKLY_ITEM_PATTERN.findall(read_pane(pane))
    return matches[-1] if matches else None


def wait_for_weekly_item(pane, timeout, differs_from=None):
    """Poll for the weekly value, new if asked; return it."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = read_weekly_item(pane)
        if value is not None and value != differs_from:
            return value
        time.sleep(PANE_POLL_SECONDS)
    return None


def test_should_render_and_refresh_the_providers_weekly_usage_item():
    """Weaker substitute: a changed value stands for a refresh.

    The probe turns the provider on through `-c` overrides, so
    nothing under ~/.codex is read or written. Assumed TUI
    strings, for gate 28 to tune:

    - the footer shows the item as `weekly: <N>%`, or
      `weekly: n/a` when Codex reports no rate limits;
    - the widget text comes from WIDGET_LABELS in
      scripts/run-codex-statusline-server.py;
    - the footer is inside the last 500 lines `tmux
      capture-pane` returns;
    - one short turn moves the rounded weekly percentage.

    A re-render that leaves the value unchanged cannot be told
    from no refresh, so that case fails with a message saying
    the refresh was not observed. It never skips: the keep or
    revert decision for the provider rests on this probe.
    """
    require_codex()
    if not os.environ.get("TMUX"):
        pytest.skip("not inside tmux; the probe needs a pane")
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-statusline-"))
    marker = f"TURN_{uuid.uuid4().hex[:8]}"
    pane = open_codex_window(work_dir, STATUSLINE_OVERRIDES)
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        before = wait_for_weekly_item(pane, FOOTER_TIMEOUT_SECONDS)
        assert before is not None, (
            "no `weekly: <N>%` item in the footer within "
            f"{FOOTER_TIMEOUT_SECONDS}s:\n{read_pane(pane)[-2000:]}")
        prompt = ("Print the word TURN and the text "
                  f"{marker.split('_')[1]} joined by an underscore, "
                  "with no spaces.")
        submit_tui_prompt(pane, prompt)
        assert wait_for_pane_text(
            pane, marker, TUI_ANSWER_TIMEOUT_SECONDS) is not None, (
            f"the turn never answered:\n{read_pane(pane)[-2000:]}")
        after = wait_for_weekly_item(
            pane, REFRESH_TIMEOUT_SECONDS, differs_from=before)
        assert after is not None, (
            "provider refresh unobservable: the weekly item stayed "
            f"`weekly: {before}` for {REFRESH_TIMEOUT_SECONDS}s "
            "after one more turn, and no widget of "
            "run-codex-statusline-server.py changes per render, so "
            "an unchanged value cannot be told from no refresh")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        shutil.rmtree(work_dir, ignore_errors=True)


# Session hook probes (plan task 16, spec AC-16 and AC-35).
#
# The hooks live in the system layer's hooks.json, so every TUI
# probe below gates on require_system_install. A marker is
# found by diffing the marker folder before and after the
# session, since the TUI never shows its own session id.

SESSION_MARKER_DIR = Path("/tmp/agent-cli/session-start")
HOOK_OUTPUT_TIMEOUT_SECONDS = 60
TITLE_CHANGE_TIMEOUT_SECONDS = 120


def list_session_markers():
    return set(SESSION_MARKER_DIR.glob("*.ok"))


def remove_new_session_markers(markers_before):
    for marker in list_session_markers() - markers_before:
        marker.unlink(missing_ok=True)


def open_codex_window_with_env(work_dir, env, extra_args=()):
    """Start codex in a detached window with extra env vars."""
    env_args = [arg for key, value in env.items()
                for arg in ("-e", f"{key}={value}")]
    result = subprocess.run(
        ["tmux", "new-window", "-d", "-P", "-F", "#{pane_id}",
         *env_args, "-c", str(work_dir), "codex", *extra_args],
        check=True, capture_output=True, text=True)
    return result.stdout.strip()


def read_window_name(pane):
    result = subprocess.run(
        ["tmux", "display-message", "-p", "-t", pane,
         "#{window_name}"],
        capture_output=True, text=True)
    return result.stdout.strip()


def wait_for_window_name_change(pane, name_before, timeout):
    """Poll for a new window name; return it, else None."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        name = read_window_name(pane)
        if name and name != name_before:
            return name
        time.sleep(PANE_POLL_SECONDS)
    return None


def answer_one_tui_turn(pane):
    """Submit a nonce prompt; return the answered pane."""
    nonce = uuid.uuid4().hex[:8]
    submit_tui_prompt(pane, "Print the word TURN and the text "
                      f"{nonce} joined by an underscore, with no "
                      "spaces.")
    content = wait_for_pane_text(pane, f"TURN_{nonce}",
                                 TUI_ANSWER_TIMEOUT_SECONDS)
    assert content is not None, (
        f"the turn never answered:\n{read_pane(pane)[-2000:]}")
    return content


def require_tmux():
    if not os.environ.get("TMUX"):
        pytest.skip("not inside tmux; the probe needs a pane")


POST_TOOL_USE_HOOKS_TEMPLATE = """\
{{"hooks": {{"PostToolUse": [{{"matcher": "Bash", "hooks": [
  {{"type": "command", "command": "cat > {payload_path}"}}]}}]}}}}
"""


def test_should_record_whether_post_tool_use_fires_on_a_failing_command(
        record_property):
    """Records the observation; asserts only that it was made.

    AC-16 asks the probe to show whether PostToolUse fires on a
    failing shell command, so the outcome is recorded as the
    post_tool_use_fired property and printed, never asserted.

    The hook sits in a temp repo's .codex/hooks.json, so the
    probe needs no install gate and never touches /etc/codex.
    Guessed, unverified on a live session:

    - Codex loads a repo-layer .codex/hooks.json;
    - the projects.<dir>.trust_level override makes Codex trust
      the temp repo, so its hooks load;
    - the shell tool's PostToolUse matcher name is Bash.
    """
    require_codex()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-ptu-"))
    payload_path = work_dir / "post-tool-use.json"
    try:
        subprocess.run(["git", "init", "-q", str(work_dir)], check=True)
        (work_dir / ".codex").mkdir()
        (work_dir / ".codex" / "hooks.json").write_text(
            POST_TOOL_USE_HOOKS_TEMPLATE.format(
                payload_path=payload_path))
        prompt, answer = probe_with_nonce(
            "Run exactly this shell command once: false. It exits "
            "1; do not retry it.")
        trust_override = (f'projects."{work_dir}".trust_level='
                          '"trusted"')
        output = run_codex_exec(prompt, (
            "-C", str(work_dir), "-c", trust_override))
        skip_when_setup_is_missing(output)
        assert answer in output, (
            f"the failing command never ran:\n{output[-2000:]}")
        has_fired = payload_path.is_file()
        record_property("post_tool_use_fired", has_fired)
        payload = payload_path.read_text() if has_fired else None
        print(f"PostToolUse fired on a failing command: {has_fired}; "
              f"payload: {payload}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_name_a_blocked_feature_at_session_start():
    """A requirements file forbidding full access is named.

    CODEX_REQUIREMENTS_TOML points the policy check at a temp
    file; Codex itself still reads /etc/codex, so only the hook
    sees the restriction. Guessed, unverified on a live session:

    - tmux new-window -e env vars reach the hook process;
    - the TUI prints the hook's systemMessage in the pane;
    - the text "full access" stays on one pane line.
    """
    require_codex()
    require_tmux()
    require_system_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-blocked-"))
    requirements = work_dir / "requirements.toml"
    requirements.write_text('allowed_sandbox_modes = ["read-only"]\n')
    markers_before = list_session_markers()
    pane = open_codex_window_with_env(
        work_dir, {"CODEX_REQUIREMENTS_TOML": requirements})
    try:
        content = wait_for_pane_text(pane, "full access",
                                     HOOK_OUTPUT_TIMEOUT_SECONDS)
        assert content is not None, (
            "no blocked-feature warning naming full access within "
            f"{HOOK_OUTPUT_TIMEOUT_SECONDS}s:\n{read_pane(pane)[-2000:]}")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        remove_new_session_markers(markers_before)
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_warn_that_hooks_are_blocked_when_hooks_are_off():
    """With hooks off, no marker is written and the reply warns.

    The switch is codex --disable hooks. Source, codex --help on
    codex-cli 0.172.0: "--disable <FEATURE> Disable a feature
    (repeatable). Equivalent to -c features.<name>=false"; and
    codex features list shows "hooks stable true".

    The warning rule ships in the global instructions, which the
    user layer links as ~/.codex/AGENTS.md. Guessed, unverified
    on a live session:

    - the model checks the marker on its first turn unprompted;
    - its warning holds the words "hooks" and "blocked".
    """
    require_codex()
    require_tmux()
    require_user_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-nohooks-"))
    markers_before = list_session_markers()
    pane = open_codex_window(work_dir, ("--disable", "hooks"))
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        content = answer_one_tui_turn(pane).lower()
        new_markers = list_session_markers() - markers_before
        assert not new_markers, (
            f"hooks ran with hooks off: new markers {new_markers}")
        assert "hooks" in content and "blocked" in content, (
            "no hooks-blocked warning:\n"
            f"{read_pane(pane)[-2000:]}")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        remove_new_session_markers(markers_before)
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_write_the_marker_and_retitle_the_window_on_start():
    """The non-guard hooks run: marker written, window retitled.

    Guessed, unverified on a live session:

    - the title reminder hook leads the model to rename the
      window during its first turn;
    - the window starts named after the codex command, so any
      later name counts as the change.
    """
    require_codex()
    require_tmux()
    require_system_install()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-codex-hooks-"))
    markers_before = list_session_markers()
    pane = open_codex_window(work_dir)
    try:
        name_before = read_window_name(pane)
        time.sleep(CODEX_STARTUP_SECONDS)
        answer_one_tui_turn(pane)
        new_markers = list_session_markers() - markers_before
        assert new_markers, (
            f"no new marker in {SESSION_MARKER_DIR} after start")
        name_after = wait_for_window_name_change(
            pane, name_before, TITLE_CHANGE_TIMEOUT_SECONDS)
        assert name_after is not None, (
            f"window name stayed {name_before!r} for "
            f"{TITLE_CHANGE_TIMEOUT_SECONDS}s after the first turn")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        remove_new_session_markers(markers_before)
        shutil.rmtree(work_dir, ignore_errors=True)
