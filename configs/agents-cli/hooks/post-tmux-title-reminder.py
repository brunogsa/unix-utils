#!/usr/bin/env python3
"""SessionStart hook: tell the first top-level Claude of a tmux
window to title it once, after the goal.

A shell hook cannot summarize a request into a short title, so
this hands the model a directive instead (SessionStart
additionalContext). Pass --codex for the Codex wording of where
the goal comes from.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

import tmux_title_directive

CODEX_FLAG = "--codex"
CLAIM_FLAG = "--claim-owner"

CODEX_GOAL_SOURCE = (
    "When the first user request names the task, derive the title directly from it and run the title"
    " command as your first tool call, before other work.\n"
    'Only for a bare skill call with no topic (for example "/implement"), look up the open PR title with'
    " `gh pr view --json title`. If that lookup finds no title, use the Git branch topic, then fall back to"
    " the first request. Drop ticket IDs and Conventional Commit prefixes before choosing the label."
)

CLAUDE_GOAL_SOURCE = (
    "Pick the goal from the first of these sources that exists, in this order:\n"
    "  1. The open PR's title: run `gh pr view --json title` yourself. Drop ticket IDs and \"feat(...)\"-style"
    " prefixes from it. If the lookup fails or finds nothing, go to the next source.\n"
    "  2. The git branch topic, with the ticket ID dropped: read the branch name yourself.\n"
    "  3. The goal of the user's first real request.\n"
    'Use this order whenever the first request is a bare skill call with no topic (for example "/implement").'
)

LATERAL_GOAL_SOURCE = (
    "If the initial request points to a lateral handoff, read the handoff before choosing the title from its"
    " underlying goal. Otherwise derive the goal from the first real user request."
)

DIRECTIVE_OPENING = (
    "You are running inside tmux. Set the tmux window title ONCE, {timing}, to the SHORTEST name that conveys the"
    " session's goal. Rules: hyphen-separated (no spaces), no prefixes, at most 16 characters (the script"
    " truncates longer ones), only lowercase letters, digits and hyphens ([a-z0-9-]) so a quote, \"$\","
    " backtick or \";\" copied from a PR title or branch name never reaches the command, and shorter is always"
    " better -- prefer \"auth-fix\" over \"fix-the-auth-bug\". The title names the goal, never a skill name, a"
    " step name, or an issue-tracker ID. Set it by running:\n"
    "  ~/unix-utils/configs/agents-cli/scripts/tmux-window-title.py '<title>'"
)

DIRECTIVE_RULES = (
    "Never re-title before the first main compaction, even when the conversation changes subject. The script"
    " refuses a second title and exits 0 with a note saying so; do not retry it.\n"
    'A window name starting with "." is the user\'s own: it is never changed before the first main compaction'
    " and its root is never replaced after one. The script refuses it and exits 0 with a note; do not retry.\n"
    "If the user asks for a new title before the first main compaction, do not call the script and never call"
    ' "tmux rename-window" directly. Reply that they rename the window by hand with "prefix ," (tmux\'s'
    " rename-window key).\n"
    "Pass ONLY the goal label, never a composed title. Once this session has survived a compaction the script"
    ' prefixes the title it froze beforehand, rendering "<root>/<tail>[M+S]" inside a wider 32-character cap'
    " -- M is this session's own compactions, S is subagent compactions (S is dropped entirely when zero) --"
    ' so never type a "/" or a "[M+S]" yourself, and never try to restate the original title from memory.'
    " Post-root, the root keeps its own fixed 16 characters and your tail label shares a second 16-character"
    ' tail with the leading "/" and the [M+S] counter -- so up to 12 characters with [1], 10 with [1+1], and'
    ' fewer as the counter widens. The script owns that composition; handing it "<root>/<tail>" would nest a'
    " second root inside the first.\n"
    "This applies only to you, the top-level session -- sub-agents spawned via the Agent/Task tool must never"
    " call tmux-window-title.py or be told to, since their fragment would clobber the window's real title."
)


def title_directive(is_codex):
    goal_source = CODEX_GOAL_SOURCE if is_codex else CLAUDE_GOAL_SOURCE
    timing = "now"
    if os.environ.get("LATERAL_PROMPT_FILE"):
        goal_source = LATERAL_GOAL_SOURCE
        timing = "after identifying the goal"
    return "\n".join([DIRECTIVE_OPENING.format(timing=timing), goal_source, DIRECTIVE_RULES])


def main(arguments):
    if not tmux_title_directive.is_interactive_tmux_session(os.environ):
        return 0
    event = sys.stdin.read()
    if tmux_title_directive.is_subagent_event(event):
        return 0

    # The claim races the title script's own --reset-counter
    # claim on the same atomic tmux option, so whichever runs
    # first owns the window.
    if not tmux_title_directive.title_script_agrees(CLAIM_FLAG, session_start=event):
        return 0
    is_codex = bool(arguments) and arguments[0] == CODEX_FLAG
    print(tmux_title_directive.session_start_output(title_directive(is_codex)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
