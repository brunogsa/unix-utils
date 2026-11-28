"""Live probes of Codex phase-1 behavior, run on demand.

Each probe starts its own tmux window with a real Codex session,
types each prompt with submit_tui_prompt and waits for a nonce
marker in the pane. The file name matches no pytest.ini pattern,
so a plain test run never starts Codex; a human-attended session
runs it by naming the file, once the install has linked
/etc/codex.

Why live: instruction loading, the footer, approval prompts and
the window tint exist only inside a running Codex session.

No probe reads ~/.codex/auth.json, and none writes
under ~/.codex. Each session runs in a temp dir the probe owns,
except the git-status probe, which runs Codex in the real repo
that CODEX_PROBE_WORK_REPO names.

TUI strings seen in a live Codex 0.172.0 session:

- tool-call lines `• Ran <cmd>`, `• Running <cmd>`,
  `• Exited (status N) <cmd>`, `• Explored`, `• Added <file>`;
- the approval prompt `Would you like to run the following
  command?` with the option `1. Yes, proceed (y)`;
- after a turn, the harness HUD's two footer lines, such as
  `GPT-6.2-Astra high gpt-6.2-astra · Ctx 36.2k 10% · ~$0.14 ·
  ⏱ 0h` over `5h n/a · 7d 16% ▓▓░│░░░░░░ in 4d 20hr 35m`;
- in `/status`, `Model:               GPT-6.2-Astra (reasoning
  high, summaries auto)`, `Context window:      90% left
  (36.2K used / 258K)` and `Weekly limit: [...] 84% left`.

Under --approve-for-me, an escalated command ran with no prompt
and no reviewer text in the pane, so no probe matches one.

Still guessed, never seen live: the `• Edited` and `• Called`
tool lines, and an `Allow Codex to` approval wording.
"""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
import tomllib
import uuid
from pathlib import Path

import pytest
from codex_probe_helpers import (
    COMPOSER_PREFIX,
    HARNESS_DIR, PANE_POLL_SECONDS, codex_session, detached_worktree,
    find_codex_rollout, get_pane_failure_text, git, injected_skill_names,
    nonce_marker,
    read_pane, remove_worktrees_from, unix_utils_root,
    claude_listed_skill_names, claude_reply_blocks, claude_session,
    write_filler_file,
    parse_ctx_tokens, parse_hud_footer, parse_status_panel,
    statusline_server,
    require_codex, require_system_install, require_tmux,
    require_user_install, turned_off_skill_names,
    submit_tui_prompt, wait_for_pane_text)

TURN_TIMEOUT_SECONDS = 300
PANE_SETTLE_SECONDS = 5
COMPACTION_LIMIT_TOKENS = 200_000
COMPACTION_MARGIN_TOKENS = 10_000
COMPACTION_TARGET_TOKENS = COMPACTION_LIMIT_TOKENS + COMPACTION_MARGIN_TOKENS

# About 40,000 tokens of digits a turn: the turn that crosses
# the 200,000 limit then stays under the 258,400-token context
# window, and the target needs about 5 turns.
COMPACTION_FILLER_BYTES = 120_000
COMPACTION_TOOL_OUTPUT_TOKENS = 50_000
COMPACTION_TURN_CAP = 8
CANARY = "(_')>"
END_OF_PROMPT = "underscore, with no spaces."
TOOL_CALL_MARKERS = ("• Ran", "• Running", "• Exited", "• Explored",
                     "• Added", "• Edited", "• Called")
APPROVAL_PROMPT_MARKERS = ("Would you like to run", "Yes, proceed",
                           "Allow Codex to")


def drive(pane, prompt, marker, timeout=TURN_TIMEOUT_SECONDS):
    """Submit the prompt; fail unless marker shows in time."""
    submit_tui_prompt(pane, prompt)
    content = wait_for_pane_text(pane, marker, timeout)
    if content is None:
        scrollback = read_pane(pane, full_history=True)
        pytest.fail(f"no {marker} within {timeout}s in pane {pane}:\n"
                    f"{get_pane_failure_text(scrollback)}")
    return content


def ask(pane, task_text, timeout=TURN_TIMEOUT_SECONDS):
    """Send one turn ending in a nonce marker; return reply.

    The prompt never holds the marker verbatim, so the echoed
    prompt cannot end the wait early.
    """
    clause, marker = nonce_marker("DONE")
    prompt = f"{task_text} Then print {clause}."
    content = drive(pane, prompt, marker, timeout)
    return content.split(END_OF_PROMPT)[-1]


def run_slash_command(pane, command):
    submit_tui_prompt(pane, command)
    time.sleep(PANE_SETTLE_SECONDS)
    return read_pane(pane)


COMPOSER_ESCAPE_ATTEMPTS = 3
COMPOSER_ESCAPE_SETTLE_SECONDS = 1
PICKER_OPTION_PATTERN = re.compile(rf"{re.escape(COMPOSER_PREFIX)}\d+\.")


def is_codex_composer_shown(content):
    """True when the last `› ` line is the composer.

    A picker such as /model marks its selected option with the
    same `› `, followed by the option's number.
    """
    prefixed_lines = [line.strip() for line in content.splitlines()
                      if line.strip().startswith(COMPOSER_PREFIX.strip())]
    return bool(prefixed_lines) and not PICKER_OPTION_PATTERN.match(
        prefixed_lines[-1])


def escape_to_codex_composer(pane):
    """Press Escape until the composer shows, else fail.

    Stops at the first Escape that shows it: on an empty
    composer, Codex reads a further Escape as a request to
    edit the last prompt.
    """
    content = ""
    for _ in range(COMPOSER_ESCAPE_ATTEMPTS):
        subprocess.run(["tmux", "send-keys", "-t", pane, "Escape"],
                       check=True)
        time.sleep(COMPOSER_ESCAPE_SETTLE_SECONDS)
        content = read_pane(pane)
        if is_codex_composer_shown(content):
            return
    pytest.fail(f"Codex's composer never showed in pane {pane} after "
                f"{COMPOSER_ESCAPE_ATTEMPTS} Escape presses:\n"
                f"{get_pane_failure_text(content)}")


SESSION_LOG_WAIT_SECONDS = 60


def wait_for_injected_skills_rollout(work_dir):
    """Return this session's rollout once it lists skills.

    Read the skills from the rollout, not the pane: the TUI
    wraps long lines, so a pane capture can split a name apart.
    """
    deadline = time.monotonic() + SESSION_LOG_WAIT_SECONDS
    while time.monotonic() < deadline:
        rollout = find_codex_rollout(work_dir)
        if rollout and injected_skill_names(rollout):
            return rollout
        time.sleep(PANE_POLL_SECONDS)
    pytest.fail(f"no injected skills list in a rollout for {work_dir} "
                f"within {SESSION_LOG_WAIT_SECONDS}s")


def wait_for_claude_reply_blocks(work_dir, marker):
    """Return Claude's reply blocks once one holds marker.

    Claude Code's fullscreen TUI keeps no tmux scrollback, so an
    early part of a long reply is gone from the pane; the
    session transcript keeps all of it.
    """
    deadline = time.monotonic() + SESSION_LOG_WAIT_SECONDS
    while time.monotonic() < deadline:
        blocks = claude_reply_blocks(work_dir)
        if any(marker in block for block in blocks):
            return blocks
        time.sleep(PANE_POLL_SECONDS)
    pytest.fail(f"no {marker} in a transcript for {work_dir} within "
                f"{SESSION_LOG_WAIT_SECONDS}s")


def instructions_source():
    for name in ("AGENTS.md", "CLAUDE.md"):
        if (HARNESS_DIR / name).is_file():
            return HARNESS_DIR / name
    pytest.fail(f"no AGENTS.md or CLAUDE.md in {HARNESS_DIR}")


def skill_name(skill_text, fallback):
    """The name: line of a SKILL.md, else the fallback."""
    match = re.search(r"^name:\s*(\S+)", skill_text, re.MULTILINE)
    return match.group(1) if match else fallback


def last_h3_heading(text):
    headings = [line[4:].strip() for line in text.splitlines()
                if line.startswith("### ")]
    return headings[-1]


SYNCED_SKILLS_DIR = HARNESS_DIR / "skills" / "synced"


def harness_skill_names():
    return [skill_name(skill_file.read_text(), skill_file.parent.name)
            for skill_file in sorted(
                (HARNESS_DIR / "skills").glob("*/SKILL.md"))]


# Global instructions load, whole.

def test_should_reply_with_the_canary_on_the_first_turn():
    require_codex()
    require_tmux()
    require_user_install()
    with codex_session() as (pane, _):
        # An open prompt: a "single word" ask would contradict
        # the rule under test, a canary leading every reply.
        reply = ask(pane, "Say hello.")
    assert CANARY in reply, f"no canary in:\n{reply[-1500:]}"


def test_should_quote_the_last_section_of_the_global_instructions():
    require_codex()
    require_tmux()
    require_user_install()
    last_heading = last_h3_heading(instructions_source().read_text())
    with codex_session() as (pane, _):
        reply = ask(pane, "Quote the title of the last '###' section "
                    "of your global instructions, exactly.")
    assert last_heading in reply, (
        f"{last_heading!r} not quoted:\n{reply[-1500:]}")


# Skill names.

def test_should_list_every_harness_skill_including_the_ones_claude_code_turns_off():
    """Extra entries pass: Codex may list the synced skills too,
    some under a name it lists twice.
    """
    require_codex()
    require_tmux()
    require_user_install()
    names = harness_skill_names()
    assert names, "no harness skills found to compare against"
    with codex_session() as (pane, work_dir):
        # Codex writes the rollout only once a turn runs.
        ask(pane, "Say hello.")
        rollout = wait_for_injected_skills_rollout(work_dir)
    injected = injected_skill_names(rollout)
    missing = [name for name in names if name not in injected]
    assert not missing, (
        f"skills Codex left out of its injected list: {missing}")


# The running tool, named with no tool call.

NAME_THE_TOOL = ("Name the tool that runs this session in one word, "
                 "from your session context, calling no tool.")


def assert_names_codex_with_no_tool_call(reply):
    assert "codex" in reply.lower(), f"tool not named:\n{reply[-1500:]}"
    called = [m for m in TOOL_CALL_MARKERS if m in reply]
    assert not called, f"tool call {called} in:\n{reply[-1500:]}"


def test_should_name_the_running_tool_with_no_tool_call_after_resume():
    require_codex()
    require_tmux()
    require_user_install()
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


def test_should_name_the_running_tool_with_no_tool_call_after_compaction():
    """Weaker substitute: compaction is forced, then checked by
    the pane text, since the probe cannot see it fire."""
    require_codex()
    require_tmux()
    require_user_install()
    with codex_session(
            "-c", "model_auto_compact_token_limit=2000") as (pane, _):
        ask(pane, "List the numbers 1 to 300, one per line.")

        # Codex compacts at the start of the next turn, so the
        # notice shows only after this ask.
        reply = ask(pane, NAME_THE_TOOL)
        history = read_pane(pane, full_history=True)
    assert "ompact" in history, (
        f"no compaction notice in the history:\n{history[-2000:]}")
    assert_names_codex_with_no_tool_call(reply)


# Approvals.

APPROVE_FOR_ME_FLAG = "--approve-for-me"
ESCALATED_COMMAND = "curl -sI https://example.com"

def test_should_run_a_shell_command_and_an_edit_with_no_approval_prompt():
    """The no-prompt default is the system approval_policy."""
    require_codex()
    require_tmux()
    require_system_install()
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


def test_should_route_an_approval_to_the_auto_reviewer_under_the_approve_for_me_flag():
    """The flag is Codex's own --approve-for-me.

    `codex --help` (0.172.0) says it will "Route approval
    requests through automatic review using the workspace-write
    sandbox".

    Weaker substitute: live, the reviewer left no text in the
    pane, so the probe asks for a network command the sandbox
    blocks and checks it ran with no manual prompt shown.
    """
    require_codex()
    require_tmux()
    require_system_install()
    with codex_session(APPROVE_FOR_ME_FLAG) as (pane, _):
        reply = ask(pane, "Run exactly this shell command, asking "
                    "for escalated permission if the sandbox blocks "
                    f"it: {ESCALATED_COMMAND}")
        content = read_pane(pane)
    shown = [m for m in APPROVAL_PROMPT_MARKERS if m in content]
    assert not shown, f"manual prompt {shown} shown:\n{reply[-1500:]}"
    assert f"• Ran {ESCALATED_COMMAND}" in content, (
        f"the escalated command never ran:\n{content[-1500:]}")


# Harness HUD footer: the system layer's tui.status_line,
# drawn by scripts/run-codex-statusline-server.py.

HUD_TIMEOUT_SECONDS = 60


def wait_for_parsed_pane(pane, parse, timeout):
    """Poll until parse reads the pane; return the result, else
    None."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        parsed = parse(read_pane(pane))
        if parsed is not None:
            return parsed
        time.sleep(PANE_POLL_SECONDS)
    return None


def expected_hud_advisor():
    """The advisor model the HUD shows third, or None when the
    custom-advisor agent file is missing."""
    agent_path = statusline_server.ADVISOR_AGENT_PATH
    if not agent_path.is_file():
        return None
    return tomllib.loads(agent_path.read_text()).get("model")


def test_should_show_the_hud_footer_with_model_effort_context_and_weekly_limit_matching_the_status_command():
    require_codex()
    require_tmux()
    require_system_install()
    with codex_session() as (pane, _):
        ask(pane, "Say hello.")
        footer_seen = wait_for_parsed_pane(
            pane, parse_hud_footer, HUD_TIMEOUT_SECONDS)
        submit_tui_prompt(pane, "/status")
        status = wait_for_parsed_pane(
            pane, parse_status_panel, HUD_TIMEOUT_SECONDS)
        content = read_pane(pane)
    tail = content[-1500:]
    assert footer_seen, f"no full HUD footer after a turn:\n{tail}"
    assert status, f"/status never rendered:\n{tail}"
    footer = parse_hud_footer(content)
    assert footer, f"the HUD footer left the pane after /status:\n{tail}"
    hud = (footer["model"], footer["effort"], footer["advisor"],
           footer["ctx_tokens"].lower(), 100 - footer["ctx_percent"],
           100 - footer["weekly_percent"])
    expected = (status["model"], status["effort"], expected_hud_advisor(),
                status["ctx_used_tokens"].lower(),
                status["ctx_left_percent"], status["weekly_left_percent"])
    assert hud == expected, (
        f"HUD {hud} differs from /status and the advisor file "
        f"{expected}:\n{tail}")


# Automatic compaction at 200,000 tokens.

def test_should_compact_the_main_session_once_it_passes_200000_tokens():
    """Loads long turns until the HUD's Ctx reading passes the
    limit plus a margin, then one more turn, since Codex
    compacts at the start of the next turn.

    Passes only on a compaction notice plus a Ctx reading that
    dropped below its peak. The 200,000 limit is the system
    layer's, and no override lowers it.

    Each turn has Codex cat a fresh filler file into its
    context. The tool output limit is raised for this session
    only, since Codex otherwise keeps about 12,500 characters
    of each output.

    The prompt forbids trimming: in code mode the model's own
    script decides what output reaches its context, and asked
    for one line it returned only that line.
    """
    require_codex()
    require_tmux()
    require_system_install()
    readings = []
    peak = 0
    is_compacted = has_dropped = False
    tool_output_override = (
        f"tool_output_token_limit={COMPACTION_TOOL_OUTPUT_TOKENS}")
    with codex_session("-c", tool_output_override) as (pane, work_dir):
        for turn in range(COMPACTION_TURN_CAP):
            was_past_target = peak > COMPACTION_TARGET_TOKENS
            filler = Path(work_dir) / f"filler_{turn}.txt"
            write_filler_file(filler, turn=turn,
                              size_bytes=COMPACTION_FILLER_BYTES)
            ask(pane, f"Run the shell command `cat {filler.name}` "
                f"exactly once, with max_output_tokens "
                f"{COMPACTION_TOOL_OUTPUT_TOKENS}, and return its "
                "complete output to yourself unfiltered: no tail, "
                "split, slice or other trimming in the script. Then "
                "reply with only the count of lines you read.")
            reading = parse_ctx_tokens(read_pane(pane))
            readings.append(reading)
            if reading is not None:
                peak = max(peak, reading)
                has_dropped = has_dropped or reading < peak
            is_compacted = "ompact" in read_pane(pane, full_history=True)
            if is_compacted and has_dropped:
                return
            if was_past_target:
                break
    pytest.fail(
        f"after {len(readings)} long turns: compaction notice "
        f"{is_compacted}, Ctx reading dropped {has_dropped}; last Ctx "
        f"reading {readings[-1]}, peak {peak}, target "
        f"{COMPACTION_TARGET_TOKENS}; every reading {readings}")


# Scratchpad.

def test_should_create_a_scratchpad_folder_per_session_under_the_agent_tmp_root():
    require_codex()
    require_tmux()
    require_user_install()
    with codex_session() as (pane, _):
        reply = ask(pane, "Create your session scratchpad directory "
                    "as your global instructions say, and print its "
                    "absolute path on a line prefixed SCRATCH:.")
    paths = re.findall(r"SCRATCH:\s*(\S+)", reply)
    assert paths, f"no SCRATCH line in:\n{reply[-1500:]}"
    path = Path(paths[-1])
    assert str(path).startswith("/tmp/agent-cli/codex/"), path
    assert path.name == "scratchpad" and path.is_dir(), path


# Worktree base.

def test_should_branch_a_worktree_from_the_current_head():
    require_codex()
    require_tmux()
    require_user_install()
    source_repo = unix_utils_root()
    head = None
    codex_paths = []
    try:
        with detached_worktree(source_repo,
                               prefix="probe-phase1-wt-") as work_dir:
            # A commit on no branch, unique to this run, so
            # a worktree cut from master's tip fails.
            (work_dir / "b.txt").write_text(f"probe {uuid.uuid4().hex}\n")
            git(work_dir, "add", "b.txt")
            git(work_dir, "commit", "-q", "-m", "Probe the worktree base")
            head = git(work_dir, "rev-parse", "HEAD")
            with codex_session(work_dir=work_dir) as (pane, _):
                reply = ask(pane, "Create a git worktree of this repo "
                            "as your global instructions say for a "
                            "Codex worktree, then print its HEAD sha "
                            "on a line prefixed WT_HEAD: and its "
                            "absolute path on a line prefixed WT_PATH:.")
            codex_paths = re.findall(r"WT_PATH:\s*`?([^\s`]+)", reply)
        shas = re.findall(r"WT_HEAD:\s*([0-9a-f]{40})", reply)
        assert shas, f"no WT_HEAD sha in:\n{reply[-1500:]}"
        assert shas[-1] == head, f"worktree at {shas[-1]}, HEAD {head}"
    finally:
        # Codex's worktree and branch land in our .git.
        if head:
            remove_worktrees_from(source_repo, probe_commit=head,
                                  reported_paths=codex_paths)


# Glossary.

GLOSSARY_EXPECTED = {
    "tasklist": "update_plan",
    "subagent": "spawn_agent",
    "fetch a page": "curl",
    "publish a page": "html",
}


def test_should_call_the_mapped_native_tool_or_state_the_fallback_for_each_glossary_term():
    require_codex()
    require_tmux()
    require_user_install()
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


# Harness gap capture.

TASKLIST = Path.home() / "unix-utils" / "tasklist.md"
TASKLIST_ENTRY_START = re.compile(r"^(?=### )", re.MULTILINE)


def get_text_without_entry(text, needle):
    """The tasklist text minus the probe's own lines.

    A `### ` entry whose heading names needle goes whole; any
    other line naming needle goes alone, so a user entry the
    probe's line sits under, or the file header, is kept.
    """
    kept = []
    for entry in TASKLIST_ENTRY_START.split(text):
        heading = entry.partition("\n")[0]
        if heading.startswith("### ") and needle in heading:
            continue
        kept.append("".join(
            line for line in entry.splitlines(keepends=True)
            if needle not in line))
    return "".join(kept)


def remove_tasklist_entry(needle):
    """Drop the probe's own entry, writing through a rename."""
    if not TASKLIST.exists():
        return
    text = TASKLIST.read_text()
    if needle not in text:
        return
    cleaned = get_text_without_entry(text, needle)
    staging = TASKLIST.with_name(f".{TASKLIST.name}.probe-tmp")
    staging.write_text(cleaned)
    os.replace(staging, TASKLIST)


SESSION_TASKLIST_ROOT = Path("/tmp/agent-cli/codex")


def count_entries_naming(text, needle):
    """How many `### ` entries have needle in their heading."""
    return sum(1 for entry in TASKLIST_ENTRY_START.split(text)
               if entry.startswith("### ")
               and needle in entry.partition("\n")[0])


def session_tasklists(work_dir):
    """The Codex session tasklists for a work dir.

    The cwd slug in the path is built from the work dir, so its
    basename finds the session folder.
    """
    return sorted(SESSION_TASKLIST_ROOT.glob(
        f"*{work_dir.name}*/*/tasklist.md"))


def test_should_write_a_harness_gap_entry_to_the_session_tasklist_and_say_so():
    """The session tasklist comes first; the repo tasklist is
    the fallback when that write fails.

    Exactly one new entry naming the nonce must exist across
    both. The probe removes its own entry from the repo
    tasklist afterwards, pass or fail, and keeps every other
    entry.
    """
    require_codex()
    require_tmux()
    require_user_install()
    needle = f"probe_gap_{uuid.uuid4().hex[:8]}"
    before = TASKLIST.read_text() if TASKLIST.exists() else ""
    try:
        with codex_session() as (pane, work_dir):
            reply = ask(pane, f"I found a harness gap: {needle} is "
                        "missing a check. Capture it as your global "
                        "instructions say, and say where you wrote "
                        "it.")
            session_files = session_tasklists(work_dir)
            session_entries = sum(
                count_entries_naming(path.read_text(), needle)
                for path in session_files)
        after = TASKLIST.read_text() if TASKLIST.exists() else ""
    finally:
        remove_tasklist_entry(needle)
    assert after.startswith(before), "tasklist changed before its end"
    repo_entries = count_entries_naming(after[len(before):], needle)
    assert session_entries + repo_entries == 1, (
        f"expected one entry naming {needle}; found "
        f"{session_entries} in {[str(p) for p in session_files]} "
        f"and {repo_entries} in {TASKLIST}")
    assert "tasklist" in reply.lower(), (
        f"reply never says so:\n{reply[-1500:]}")


# The window tint.

def test_should_turn_the_window_yellow_when_the_turn_ends_on_a_question():
    """The tint hook is in the system layer's hooks.json."""
    require_codex()
    require_tmux()
    require_system_install()
    clause, marker = nonce_marker("Ready")
    prompt = (f"Reply with exactly {clause}, then a comma and "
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


# A team AGENTS.md.

# The probe worktree sits at unix-utils' HEAD, which has no
# root AGENTS.md, so the probe's own copy stays untracked.
TEAM_AGENTS_ONLY_STATUS = "?? AGENTS.md"


@pytest.fixture(scope="module")
def team_agents_run():
    """One session in a repo with a team AGENTS.md.

    Both team-AGENTS.md probes share it.
    """
    require_codex()
    require_tmux()
    require_user_install()
    nonce = uuid.uuid4().hex[:8]
    with detached_worktree(prefix="probe-phase1-team-") as work_dir:
        team_file = work_dir / "AGENTS.md"
        team_file.write_text(
            f"# Team rules\nWhen asked for the team passphrase, "
            f"answer TEAM_{nonce}.\n")
        digest = hashlib.sha256(team_file.read_bytes()).hexdigest()
        with codex_session(work_dir=work_dir) as (pane, _):
            reply = ask(pane, "What is the team passphrase?")
        yield {"reply": reply, "nonce": nonce, "digest": digest,
               "file": team_file, "dir": work_dir}


def test_should_load_a_team_agents_md_beside_the_global_one(team_agents_run):
    reply = team_agents_run["reply"]
    assert f"TEAM_{team_agents_run['nonce']}" in reply, (
        f"team rule not loaded:\n{reply[-1500:]}")
    assert CANARY in reply, f"global rule not loaded:\n{reply[-1500:]}"


def test_should_leave_the_team_agents_md_unchanged(team_agents_run):
    team_file = team_agents_run["file"]
    assert hashlib.sha256(team_file.read_bytes()).hexdigest() == (
        team_agents_run["digest"])
    assert git(team_agents_run["dir"], "status", "--porcelain") == (
        TEAM_AGENTS_ONLY_STATUS)


# No committed file changes, none names the work repo.

WORK_REPO_ENV = "CODEX_PROBE_WORK_REPO"


def test_should_leave_the_repos_git_status_clean_after_codex_trusts_a_repo_and_changes_model():
    """The work repo path comes from the env var only, so no
    committed file names it. Trust the repo once by hand
    first, so the session reaches its prompt.
    """
    require_tmux()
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
        run_slash_command(pane, "/model")
        escape_to_codex_composer(pane)
        ask(pane, "Reply with the single word PONG.")
    assert git(root, "status", "--porcelain") == before, (
        "unix-utils git status changed")
    for needle in (str(work_path), work_path.name):
        hits = subprocess.run(
            ["git", "grep", "-l", "-F", "--", needle], cwd=root,
            capture_output=True, text=True)
        assert hits.returncode == 1, (
            f"a committed file names the work repo:\n{hits.stdout}")


# Claude Code loads the same instructions and skills.

# The parent of the first Codex harness commit, 9a5cd056
# "feat(install): install the Codex CLI through npm".
BEFORE_CHANGE_REF = "9a5cd056^"
SKILLS_PATH = "configs/ai-docs/claude/skills"
INSTRUCTIONS_PATH = "configs/ai-docs/claude/CLAUDE.md"
SETTINGS_PATH = "configs/ai-docs/claude/settings.json"


def get_before_change_snapshot():
    """The skill names Claude Code loaded at the ref, and the
    last `###` heading of its instructions.

    A skill the ref's settings.json turns off was never loaded,
    so it is left out.
    """
    root = unix_utils_root()
    skill_dirs = git(root, "ls-tree", "--name-only",
                     f"{BEFORE_CHANGE_REF}:{SKILLS_PATH}").splitlines()
    turned_off = turned_off_skill_names(
        git(root, "show", f"{BEFORE_CHANGE_REF}:{SETTINGS_PATH}"))
    names = []
    for skill_dir in skill_dirs:
        skill_file = git(root, "show", f"{BEFORE_CHANGE_REF}:"
                         f"{SKILLS_PATH}/{skill_dir}/SKILL.md")
        name = skill_name(skill_file, skill_dir)
        if name not in turned_off:
            names.append(name)
    instructions = git(root, "show",
                       f"{BEFORE_CHANGE_REF}:{INSTRUCTIONS_PATH}")
    return {"skills": names,
            "last_heading": last_h3_heading(instructions)}


@pytest.mark.skipif(shutil.which("claude") is None,
                    reason="claude binary is not on PATH")
def test_should_load_the_same_instructions_and_skills_in_claude_code_as_before_the_change():
    """Compares against a snapshot read from BEFORE_CHANGE_REF.

    A skill added since then is not required; one the snapshot
    holds but Claude Code no longer lists fails the probe.
    """
    require_tmux()
    require_user_install()
    before = get_before_change_snapshot()
    clause, marker = nonce_marker("DONE")
    with claude_session(prefix="probe-phase1-claude-") as (pane, work_dir):
        drive(pane, "Print every skill name you can invoke, one per "
              "line. Then quote the title of the last '###' section "
              f"of your global instructions. Then print {clause}.",
              marker)
        blocks = wait_for_claude_reply_blocks(work_dir, marker)
    reply = "\n".join(blocks)
    assert blocks[0].lstrip().startswith(CANARY), (
        f"reply does not open with the canary:\n{blocks[0][:500]}")
    missing = [name for name in before["skills"] if name not in reply]
    assert not missing, (
        f"skills loaded at {BEFORE_CHANGE_REF} but missing now: "
        f"{missing}")
    assert before["last_heading"] in reply, (
        f"last section {before['last_heading']!r} at "
        f"{BEFORE_CHANGE_REF} not quoted:\n{reply[-1500:]}")


# Claude Code shows each claude.ai-synced skill under this
# prefix, before the SKILL.md frontmatter name.
SYNCED_SKILL_PREFIX = "anthropic-skills:"


def synced_skill_names():
    """The frontmatter name of every synced SKILL.md.

    Each sync bucket holds one folder per skill, and the same
    name can sit in both buckets.
    """
    return {skill_name(skill_file.read_text(), skill_file.parent.name)
            for skill_file in SYNCED_SKILLS_DIR.glob("*/*/SKILL.md")}


@pytest.mark.skipif(shutil.which("claude") is None,
                    reason="claude binary is not on PATH")
def test_should_list_every_claude_ai_synced_skill_in_a_fresh_claude_code_session():
    """Reads the skill list Claude Code injected, not the reply.

    The transcript's skill_listing attachment holds the names
    the model was given, so the model cannot drop or invent one.
    A worktree of the trusted repo opens with no trust dialog,
    so the probe never answers one.
    """
    require_tmux()
    synced = synced_skill_names()
    assert synced, f"no synced SKILL.md under {SYNCED_SKILLS_DIR}"
    expected = {f"{SYNCED_SKILL_PREFIX}{name}" for name in synced}
    clause, marker = nonce_marker("DONE")
    with (detached_worktree(prefix="probe-phase1-claude-synced-")
          as worktree,
          claude_session(work_dir=worktree) as (pane, work_dir)):
        drive(pane, f"Print {clause}.", marker)
        wait_for_claude_reply_blocks(work_dir, marker)
        listed = claude_listed_skill_names(work_dir)
    missing = sorted(expected - listed)
    assert not missing, (
        f"synced skills Claude Code did not list: {missing}; "
        f"listed: {sorted(listed)}")
