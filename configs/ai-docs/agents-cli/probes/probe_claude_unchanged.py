"""Live probes that Claude Code is unchanged by the harness.

Each probe drives a real Claude Code session in a tmux pane.
The probe_ prefix matches no pytest.ini python_files pattern, so
a plain test run never starts Claude; a human-attended session
runs it by naming the file.

Why live: the skill list and the global instructions a session
loads exist only inside a running Claude Code session.

Split from probe_codex_phase1.py, whose size passed the file
limit; it holds the shared drive helper and constants imported
below.
"""

import shutil
import time

import pytest
from codex_probe_helpers import (
    PANE_POLL_SECONDS, claude_listed_skill_names, claude_reply_blocks,
    claude_session, detached_worktree, git, nonce_marker,
    require_tmux, require_user_install, turned_off_skill_names,
    unix_utils_root)
from probe_codex_phase1 import (
    CANARY, SESSION_LOG_WAIT_SECONDS, SYNCED_SKILLS_DIR, drive,
    last_h3_heading, skill_name)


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


# Claude Code loads the same instructions and skills.

# The parent of the first Codex harness commit, 9a5cd056
# "feat(install): install the Codex CLI through npm".
BEFORE_CHANGE_REF = "9a5cd056^"
SKILLS_PATH = "configs/ai-docs/agents-cli/skills"
INSTRUCTIONS_PATH = "configs/ai-docs/agents-cli/AGENTS.md"
SETTINGS_PATH = "configs/ai-docs/agents-cli/settings.json"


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
