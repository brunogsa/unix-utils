#!/usr/bin/env python3
"""SessionStart:compact hook: tell the Claude that owns the tmux window
to re-derive its title's tail.

A companion hook bumps the compaction counter mechanically, but only
the model can judge whether the tail still names the current sub-goal.
The root stays with tmux-window-title.py, because a compaction erases
the first turn it came from.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))

import tmux_title_directive

OWNER_CHECK_FLAG = "--is-owner"

DIRECTIVE = (
    "A compaction just happened. The tmux window's compaction counter was already bumped mechanically (a"
    " companion hook does that unconditionally), but the tail of the title was NOT re-derived -- that needs"
    " your judgment, not a shell script. Set the tail to the current sub-goal, phrased as a goal. Re-assess"
    " right now whether it still names what you are working toward: scope can drift across many compacted"
    " turns even without an obvious topic switch. Refresh it via:\n"
    "  ~/unix-utils/configs/ai-docs/agents-cli/scripts/tmux-window-title.py '<tail>'\n"
    "Pass ONLY the tail (the current sub-goal), never the root. The tail holds only lowercase letters, digits"
    ' and hyphens ([a-z0-9-]), so a quote, "$", backtick or ";" never reaches the command. The script composes'
    ' "<root>/<tail>[M+S]" itself -- M is this session\'s own compactions, S is subagent compactions (dropped'
    ' entirely when zero). So never type the root, the "/", or the "[M+S]" yourself -- the root is exactly'
    " what a compaction erases from your context, which is why the script keeps it instead of you. Your tail"
    ' shares a 16-character segment with the "/" and the [M+S] counter -- up to 12 characters with [1], 10'
    " with [1+1], and fewer as the counter widens -- so keep it short. If the tail still names the current"
    " sub-goal and fits, no action needed, but make that a deliberate check, not a default assumption."
)


def main():
    if not tmux_title_directive.is_interactive_tmux_session(os.environ):
        return 0
    if tmux_title_directive.is_subagent_event(sys.stdin.read()):
        return 0

    # Check only, never claim: a claim belongs to session start.
    if not tmux_title_directive.title_script_agrees(OWNER_CHECK_FLAG):
        return 0
    print(tmux_title_directive.session_start_output(DIRECTIVE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
