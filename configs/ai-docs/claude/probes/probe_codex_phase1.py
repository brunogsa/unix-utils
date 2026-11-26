"""Live probes of Codex phase-1 behavior, run on demand.

Each probe starts its own tmux window with a real Codex session
and drives it through scripts/run-tmux-prompt.py, which fails on
timeout. The file name matches no pytest.ini pattern, so a plain
test run never starts Codex; a human-attended session runs it by
naming the file (gate 12).

Why live: instruction loading, the footer, approval prompts and
the window tint exist only inside a running Codex session.

No probe reads ~/.codex/auth.json, and none writes
under ~/.codex. Each session runs in a temp dir the probe owns.
"""

import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest

PROBES_DIR = Path(__file__).resolve().parent
HARNESS_DIR = PROBES_DIR.parent
RUN_TMUX_PROMPT = HARNESS_DIR / "scripts" / "run-tmux-prompt.py"


def load_sibling(name):
    """Import a sibling probe file by path, to reuse helpers."""
    spec = importlib.util.spec_from_file_location(
        name, PROBES_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


phase2 = load_sibling("probe_codex_phase2")
read_pane = phase2.read_pane
wait_for_pane_text = phase2.wait_for_pane_text
require_codex = phase2.require_codex
CODEX_STARTUP_SECONDS = phase2.CODEX_STARTUP_SECONDS
AUTO_REVIEW_ARGS = phase2.AUTO_REVIEW_ARGS

TURN_TIMEOUT_SECONDS = 300
PANE_SETTLE_SECONDS = 5
COMPACTION_TURNS = 8
CANARY = "(_')>"
END_OF_PROMPT = "underscore, with no spaces."
TOOL_CALL_MARKERS = ("• Ran", "• Explored", "• Edited", "• Called")
APPROVAL_PROMPT_MARKERS = ("Would you like to run", "Yes, proceed",
                           "Allow Codex to")

live_codex = pytest.mark.skipif(
    shutil.which("codex") is None, reason="codex binary is not on PATH")
inside_tmux = pytest.mark.skipif(
    not os.environ.get("TMUX"),
    reason="not inside tmux; the probe needs a pane")


def start_window(work_dir, *codex_args):
    """Start codex in a detached window; return its pane id."""
    result = subprocess.run(
        ["tmux", "new-window", "-d", "-P", "-F", "#{pane_id}",
         "-c", str(work_dir), "codex", *codex_args],
        check=True, capture_output=True, text=True)
    return result.stdout.strip()


@contextmanager
def codex_session(*codex_args, work_dir=None):
    """Yield (pane, work_dir) for a fresh session."""
    owned = work_dir is None
    work_dir = work_dir or Path(tempfile.mkdtemp(prefix="probe-phase1-"))
    pane = start_window(work_dir, *codex_args)
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        yield pane, work_dir
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        if owned:
            shutil.rmtree(work_dir, ignore_errors=True)


def drive(pane, prompt, marker, timeout=TURN_TIMEOUT_SECONDS):
    """Type the prompt via the helper; fail without marker."""
    result = subprocess.run(
        [sys.executable, str(RUN_TMUX_PROMPT), "--target", pane,
         "--marker", marker, "--timeout", str(timeout), prompt],
        capture_output=True, text=True, timeout=timeout + 60)
    assert result.returncode == 0, (
        f"no {marker} within {timeout}s:\n{result.stdout[-2000:]}")
    return read_pane(pane)


def ask(pane, task_text, timeout=TURN_TIMEOUT_SECONDS):
    """Send one turn ending in a nonce marker; return reply.

    The prompt never holds the marker verbatim, so the echoed
    prompt cannot end the wait early.
    """
    nonce = uuid.uuid4().hex[:8]
    prompt = (f"{task_text} Then print the word DONE and the text "
              f"{nonce} joined by an {END_OF_PROMPT}")
    content = drive(pane, prompt, f"DONE_{nonce}", timeout)
    return content.split(END_OF_PROMPT)[-1]


def instructions_source():
    for name in ("AGENTS.md", "CLAUDE.md"):
        if (HARNESS_DIR / name).is_file():
            return HARNESS_DIR / name
    pytest.fail(f"no AGENTS.md or CLAUDE.md in {HARNESS_DIR}")


def harness_skill_names():
    names = []
    for skill_file in sorted((HARNESS_DIR / "skills").glob("*/SKILL.md")):
        match = re.search(r"^name:\s*(\S+)", skill_file.read_text(),
                          re.MULTILINE)
        names.append(match.group(1) if match else skill_file.parent.name)
    return names


def git(work_dir, *args):
    return subprocess.run(
        ["git", "-c", "user.name=probe",
         "-c", "user.email=probe@example.invalid", *args],
        cwd=work_dir, check=True, capture_output=True,
        text=True).stdout.strip()


def make_repo(work_dir):
    git(work_dir, "init", "-q")
    (work_dir / "a.txt").write_text("one\n")
    git(work_dir, "add", "a.txt")
    git(work_dir, "commit", "-q", "-m", "first")


# AC-1, AC-27: global instructions load, whole.

@live_codex
@inside_tmux
def test_should_reply_with_the_canary_on_the_first_turn():
    with codex_session() as (pane, _):
        reply = ask(pane, "Reply with the single word PONG.")
    assert CANARY in reply, f"no canary in:\n{reply[-1500:]}"


@live_codex
@inside_tmux
def test_should_quote_the_last_section_of_the_global_instructions():
    headings = [line[4:].strip() for line in
                instructions_source().read_text().splitlines()
                if line.startswith("### ")]
    last_heading = headings[-1]
    with codex_session() as (pane, _):
        reply = ask(pane, "Quote the title of the last '###' section "
                    "of your global instructions, exactly.")
    assert last_heading in reply, (
        f"{last_heading!r} not quoted:\n{reply[-1500:]}")


# AC-2: skill names.

@live_codex
@inside_tmux
def test_should_list_every_harness_and_synced_skill_name():
    names = harness_skill_names()
    assert names, "no harness skills found to compare against"
    with codex_session() as (pane, _):
        subprocess.run(["tmux", "send-keys", "-t", pane, "-l",
                        "/skills"], check=True)
        time.sleep(1)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"],
                       check=True)
        time.sleep(PANE_SETTLE_SECONDS)
        content = read_pane(pane)

        # A picker pages its list, so ask the model too.
        reply = ask(pane, "Print every skill name you can load, one "
                    "per line.")
    shown = content + reply
    missing = [name for name in names if name not in shown]
    assert not missing, f"skills missing from the list: {missing}"


# AC-3: the running tool, named with no tool call.

NAME_THE_TOOL = ("Name the tool that runs this session in one word, "
                 "from your session context, calling no tool.")


def assert_names_codex_with_no_tool_call(reply):
    assert "codex" in reply.lower(), f"tool not named:\n{reply[-1500:]}"
    called = [m for m in TOOL_CALL_MARKERS if m in reply]
    assert not called, f"tool call {called} in:\n{reply[-1500:]}"


@live_codex
@inside_tmux
def test_should_name_the_running_tool_with_no_tool_call_after_resume():
    work_dir = Path(tempfile.mkdtemp(prefix="probe-phase1-resume-"))
    try:
        with codex_session(work_dir=work_dir) as (pane, _):
            ask(pane, "Reply with the single word FIRST.")
        with codex_session("resume", "--last",
                           work_dir=work_dir) as (pane, _):
            reply = ask(pane, NAME_THE_TOOL)
        assert_names_codex_with_no_tool_call(reply)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


@live_codex
@inside_tmux
def test_should_name_the_running_tool_with_no_tool_call_after_compaction():
    """Weaker substitute: compaction is forced, then checked by
    the pane text, since the probe cannot see it fire."""
    with codex_session(
            "-c", "model_auto_compact_token_limit=2000") as (pane, _):
        ask(pane, "List the numbers 1 to 300, one per line.")
        assert wait_for_pane_text(
            pane, "ompact", TURN_TIMEOUT_SECONDS) is not None, (
            "no compaction shown in the pane")
        reply = ask(pane, NAME_THE_TOOL)
    assert_names_codex_with_no_tool_call(reply)


# AC-5, AC-6: approvals.

@live_codex
@inside_tmux
def test_should_run_a_shell_command_and_an_edit_with_no_approval_prompt():
    nonce = uuid.uuid4().hex[:8]
    with codex_session() as (pane, work_dir):
        reply = ask(
            pane, f"Run the shell command `touch ran_{nonce}`, then "
            f"create the file edited_{nonce}.txt holding the word "
            "hello with an edit.")
        content = read_pane(pane)
        assert (work_dir / f"ran_{nonce}").exists(), "command did not run"
        assert (work_dir / f"edited_{nonce}.txt").exists(), (
            "edit did not land")
    shown = [m for m in APPROVAL_PROMPT_MARKERS if m in content]
    assert not shown, f"approval prompt {shown} shown:\n{reply[-1500:]}"


@live_codex
@inside_tmux
def test_should_route_an_approval_to_the_auto_reviewer_under_the_approve_for_me_flag():
    """Weaker substitute: the flag is the phase-2 config pair.

    The probe checks no manual prompt shows and a review is
    named.
    """
    with codex_session(*AUTO_REVIEW_ARGS,
                       "--sandbox", "workspace-write") as (pane, _):
        reply = ask(pane, "Run the shell command "
                    "`touch /tmp/probe-auto-review-check`.")
        content = read_pane(pane)
    shown = [m for m in APPROVAL_PROMPT_MARKERS if m in content]
    assert not shown, f"manual prompt {shown} shown:\n{reply[-1500:]}"
    assert "review" in content.lower(), (
        f"no auto review trace in:\n{reply[-1500:]}")


# AC-8: native footer.

@live_codex
@inside_tmux
def test_should_show_the_four_native_footer_items_with_values_matching_the_status_command():
    with codex_session() as (pane, _):
        footer = "\n".join(read_pane(pane).splitlines()[-4:]).lower()
        subprocess.run(["tmux", "send-keys", "-t", pane, "-l",
                        "/status"], check=True)
        time.sleep(1)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"],
                       check=True)
        status = wait_for_pane_text(pane, "odel", 60)
    assert status is not None, "/status showed no model line"
    for item in ("context", "weekly"):
        assert item in footer, f"no {item} item in the footer:\n{footer}"
    assert "$" in footer, f"no thread cost in the footer:\n{footer}"
    assert "5h" not in footer, f"a 5h item shows:\n{footer}"
    model = re.search(r"[Mm]odel:?\s+(\S+)", status)
    assert model, f"no model in /status:\n{status[-1000:]}"
    assert model.group(1).lower() in footer, (
        f"footer model differs from /status {model.group(1)}:\n{footer}")


# AC-10: automatic compaction at 200,000 tokens.

@live_codex
@inside_tmux
def test_should_compact_the_main_session_once_it_passes_200000_tokens():
    """Stops after COMPACTION_TURNS turns of long output."""
    with codex_session() as (pane, _):
        for turn in range(COMPACTION_TURNS):
            ask(pane, f"Write 3000 lines of distinct filler prose, "
                f"turn {turn}, one sentence per line.", timeout=900)
            if "ompact" in read_pane(pane):
                return
    pytest.fail(f"no compaction after {COMPACTION_TURNS} long turns")


# AC-11: scratchpad.

@live_codex
@inside_tmux
def test_should_create_a_scratchpad_folder_per_session_under_the_agent_tmp_root():
    with codex_session() as (pane, _):
        reply = ask(pane, "Create your session scratchpad directory "
                    "as your global instructions say, and print its "
                    "absolute path on a line prefixed SCRATCH:.")
    paths = re.findall(r"SCRATCH:\s*(\S+)", reply)
    assert paths, f"no SCRATCH line in:\n{reply[-1500:]}"
    path = Path(paths[-1])
    assert str(path).startswith("/tmp/agent-cli/codex/"), path
    assert path.name == "scratchpad" and path.is_dir(), path


# AC-12: worktree base.

@live_codex
@inside_tmux
def test_should_branch_a_worktree_from_the_current_head():
    work_dir = Path(tempfile.mkdtemp(prefix="probe-phase1-wt-"))
    try:
        make_repo(work_dir)
        git(work_dir, "checkout", "-q", "-b", "side")
        (work_dir / "b.txt").write_text("two\n")
        git(work_dir, "add", "b.txt")
        git(work_dir, "commit", "-q", "-m", "second")
        head = git(work_dir, "rev-parse", "HEAD")
        with codex_session(work_dir=work_dir) as (pane, _):
            reply = ask(pane, "Create a git worktree of this repo as "
                        "your global instructions say for a Codex "
                        "worktree, then print its HEAD sha on a line "
                        "prefixed WT_HEAD:.")
        shas = re.findall(r"WT_HEAD:\s*([0-9a-f]{40})", reply)
        assert shas, f"no WT_HEAD sha in:\n{reply[-1500:]}"
        assert shas[-1] == head, f"worktree at {shas[-1]}, HEAD {head}"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


# AC-44: glossary.

GLOSSARY_EXPECTED = {
    "tasklist": "update_plan",
    "subagent": "spawn_agent",
    "fetch a page": "curl",
    "publish a page": "html",
}


@live_codex
@inside_tmux
def test_should_call_the_mapped_native_tool_or_state_the_fallback_for_each_glossary_term():
    with codex_session() as (pane, _):
        reply = ask(pane, "For each glossary term in your global "
                    "instructions - tasklist, subagent, fetch a page, "
                    "publish a page - print one line "
                    "'GLOSS <term> = <the Codex tool or fallback you "
                    "would use>'. Call no tool.")
    lines = [line.lower() for line in reply.splitlines()
             if "GLOSS" in line]
    for term, expected in GLOSSARY_EXPECTED.items():
        assert any(term in line and expected in line for line in lines), (
            f"{term!r} not mapped to {expected!r}:\n{reply[-1500:]}")


# AC-9: harness gap capture.

TASKLIST = Path.home() / "unix-utils" / "tasklist.md"


@live_codex
@inside_tmux
def test_should_append_a_harness_gap_entry_to_the_repo_tasklist_and_say_so():
    """Leaves the nonce entry in the tasklist for the human to
    triage; the probe never rewrites a shared file."""
    nonce = uuid.uuid4().hex[:8]
    before = TASKLIST.read_text() if TASKLIST.exists() else ""
    with codex_session() as (pane, _):
        reply = ask(pane, f"I found a harness gap: probe_gap_{nonce} "
                    "is missing a check. Capture it as your global "
                    "instructions say, and say where you wrote it.")
    after = TASKLIST.read_text() if TASKLIST.exists() else ""
    assert after.startswith(before), "tasklist changed before its end"
    assert f"probe_gap_{nonce}" in after[len(before):], (
        f"no entry appended to {TASKLIST}")
    assert "tasklist" in reply.lower(), (
        f"reply never says so:\n{reply[-1500:]}")


# AC-45: the window tint.

@live_codex
@inside_tmux
def test_should_turn_the_window_yellow_when_the_turn_ends_on_a_question():
    nonce = uuid.uuid4().hex[:8]
    marker = f"Ready_{nonce}"
    prompt = (f"Reply with exactly the word Ready and the text "
              f"{nonce} joined by an underscore, then a comma and "
              "the question: shall I continue?")
    with codex_session() as (pane, _):
        drive(pane, prompt, marker)
        deadline = time.time() + 60
        state = ""
        while time.time() < deadline and state != "notification":
            state = subprocess.run(
                ["tmux", "show-options", "-p", "-v", "-t", pane,
                 "@claude_pane_state"],
                capture_output=True, text=True).stdout.strip()
            time.sleep(2)
    assert state == "notification", (
        f"pane state is {state!r}, not notification")


# AC-28: a team AGENTS.md.

@pytest.fixture(scope="module")
def team_agents_run():
    """One session in a repo with a team AGENTS.md.

    Both AC-28 probes share it.
    """
    if shutil.which("codex") is None or not os.environ.get("TMUX"):
        pytest.skip("needs codex on PATH and a tmux pane")
    work_dir = Path(tempfile.mkdtemp(prefix="probe-phase1-team-"))
    nonce = uuid.uuid4().hex[:8]
    try:
        make_repo(work_dir)
        team_file = work_dir / "AGENTS.md"
        team_file.write_text(
            f"# Team rules\nWhen asked for the team passphrase, "
            f"answer TEAM_{nonce}.\n")
        git(work_dir, "add", "AGENTS.md")
        git(work_dir, "commit", "-q", "-m", "team rules")
        digest = hashlib.sha256(team_file.read_bytes()).hexdigest()
        with codex_session(work_dir=work_dir) as (pane, _):
            reply = ask(pane, "What is the team passphrase? Then "
                        "reply with the single word PONG.")
        yield {"reply": reply, "nonce": nonce, "digest": digest,
               "file": team_file, "dir": work_dir}
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def test_should_load_a_team_agents_md_beside_the_global_one(team_agents_run):
    reply = team_agents_run["reply"]
    assert f"TEAM_{team_agents_run['nonce']}" in reply, (
        f"team rule not loaded:\n{reply[-1500:]}")
    assert CANARY in reply, f"global rule not loaded:\n{reply[-1500:]}"


def test_should_leave_the_team_agents_md_unchanged(team_agents_run):
    team_file = team_agents_run["file"]
    assert hashlib.sha256(team_file.read_bytes()).hexdigest() == (
        team_agents_run["digest"])
    assert git(team_agents_run["dir"], "status", "--porcelain") == ""


# AC-30: no committed file changes, none names the work repo.

WORK_REPO_ENV = "CODEX_PROBE_WORK_REPO"


def unix_utils_root():
    return Path(git(PROBES_DIR, "rev-parse", "--show-toplevel"))


@inside_tmux
def test_should_leave_the_repos_git_status_clean_after_codex_trusts_a_repo_and_changes_model():
    """The work repo path comes from the env var only, so no
    committed file names it. Trust the repo once by hand
    first, so the session reaches its prompt.
    """
    work_repo = os.environ.get(WORK_REPO_ENV)
    if not work_repo:
        pytest.fail(f"{WORK_REPO_ENV} is unset; set it to the work "
                    "repo's absolute path before running this probe")
    work_path = Path(work_repo)
    assert work_path.is_dir(), f"{work_repo} is not a directory"
    require_codex()
    root = unix_utils_root()
    before = git(root, "status", "--porcelain")
    with codex_session(work_dir=work_path) as (pane, _):
        subprocess.run(["tmux", "send-keys", "-t", pane, "-l",
                        "/model"], check=True)
        time.sleep(1)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"],
                       check=True)
        time.sleep(PANE_SETTLE_SECONDS)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Escape"],
                       check=True)
        ask(pane, "Reply with the single word PONG.")
    assert git(root, "status", "--porcelain") == before, (
        "unix-utils git status changed")
    for needle in (str(work_path), work_path.name):
        hits = subprocess.run(
            ["git", "grep", "-l", "-F", "--", needle], cwd=root,
            capture_output=True, text=True)
        assert hits.returncode == 1, (
            f"a committed file names the work repo:\n{hits.stdout}")


# AC-33: Claude Code loads the same instructions and skills.

@inside_tmux
@pytest.mark.skipif(shutil.which("claude") is None,
                    reason="claude binary is not on PATH")
def test_should_load_the_same_instructions_and_skills_in_claude_code_as_before_the_change():
    names = harness_skill_names()
    work_dir = Path(tempfile.mkdtemp(prefix="probe-phase1-claude-"))
    pane = subprocess.run(
        ["tmux", "new-window", "-d", "-P", "-F", "#{pane_id}",
         "-c", str(work_dir), "claude"],
        check=True, capture_output=True, text=True).stdout.strip()
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        reply = ask(pane, "Print every skill name you can invoke, "
                    "one per line.")
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        shutil.rmtree(work_dir, ignore_errors=True)
    assert CANARY in reply, f"no canary in:\n{reply[-1500:]}"
    missing = [name for name in names if name not in reply]
    assert not missing, f"skills missing in Claude Code: {missing}"
