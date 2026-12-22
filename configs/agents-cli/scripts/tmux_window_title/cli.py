"""Command-line entry for tmux-window-title: the argument and
environment guards, then one mode per run."""

from dataclasses import dataclass, replace
from typing import Callable, Mapping, Optional, TextIO

from . import ownership, titling
from .pane import Pane, TmuxFailed
from .usage import HELP_TEXT

HELP_FLAGS = ("-h", "--help")
INTERACTIVE_ENTRYPOINT = "cli"
HOOK_MODES = frozenset({"--reset-counter", "--release-owner", "--bump-counter", "--bump-subagent-counter"})
MISSING_TITLE = "tmux-window-title: missing <title> (try --help)\n"
EMPTY_TITLE = "tmux-window-title: <title> is empty after sanitizing\n"


@dataclass
class Invocation:
    """What one run reads and writes: its environment, a stdin
    reader, its output streams and a tmux client returning
    `(exit code, stdout, stderr)` for a tmux argument list."""

    env: Mapping[str, str]
    read_stdin: Callable[[], str]
    out: TextIO
    err: TextIO
    run_tmux: Callable[[list[str]], tuple[int, str, str]]
    hook_session_id: Optional[str] = None


def is_headless(env):
    """Whether a `claude -p` or SDK run launched this hook; it
    inherits the parent's TMUX_PANE and must not touch its
    window. An unset entrypoint predates the variable, so it is
    interactive."""
    entrypoint = env.get("CLAUDE_CODE_ENTRYPOINT", "")
    return entrypoint not in ("", INTERACTIVE_ENTRYPOINT)


def run_claim(pane, invocation):
    return 0 if ownership.claim(pane, session_id=invocation.hook_session_id) else 1


def run_is_owner(pane, _invocation):
    return 0 if ownership.is_owner(pane) else 1


def run_release(pane, invocation):
    ownership.release(pane, invocation.read_stdin())
    return 0


def run_bump(half):
    def run(pane, invocation):
        if ownership.ensure_bump_owner(pane, hook_session_id=invocation.hook_session_id):
            titling.bump(pane, half, invocation.out)
        return 0
    return run


def run_reset(pane, invocation):
    titling.reset(pane, session_id=invocation.hook_session_id)
    return 0


MODES = {
    "--claim-owner": run_claim,
    "--is-owner": run_is_owner,
    "--release-owner": run_release,
    "--bump-counter": run_bump(titling.MAIN_HALF),
    "--bump-subagent-counter": run_bump(titling.SUBAGENT_HALF),
    "--reset-counter": run_reset,
}


def run_title(pane, raw_title, invocation):
    try:
        refusal = titling.set_title(pane, raw_title)
    except titling.TitleRejected:
        invocation.err.write(EMPTY_TITLE)
        return 1
    if refusal:
        invocation.err.write(f"{titling.REFUSAL_PREFIX}{refusal}\n")
    return 0


def run_mode(mode, pane, invocation):
    if mode in MODES:
        return MODES[mode](pane, invocation)
    return run_title(pane, mode, invocation)


def main(arguments, invocation):
    """Run tmux-window-title with `arguments`; return the exit
    code."""
    mode = arguments[0] if arguments else ""
    if mode in HELP_FLAGS:
        invocation.out.write(HELP_TEXT)
        return 0
    if not mode:
        invocation.err.write(MISSING_TITLE)
        return 1
    env = invocation.env
    if not env.get("TMUX") or not env.get("TMUX_PANE"):
        return 0
    is_nested_codex = bool(env.get("CODEX_TOOL_CALL_ID"))
    if mode == "--claim-owner" and is_nested_codex:
        return 1
    if mode in HOOK_MODES and (is_headless(env) or is_nested_codex):
        return 0
    has_hook_session = arguments[1:] == ["--hook-session"] and mode in (
        "--claim-owner", "--bump-counter", "--bump-subagent-counter",
    )
    if mode == "--reset-counter" or has_hook_session:
        session_id = ownership.event_session_id(invocation.read_stdin())
        invocation = replace(invocation, hook_session_id=session_id)
    pane = Pane(invocation.run_tmux, env["TMUX_PANE"])
    try:
        with ownership.window_lock(pane, tmux=env["TMUX"]):
            return run_mode(mode, pane, invocation)
    except OSError as failure:
        invocation.err.write(f"tmux-window-title: {failure}\n")
        return 1
    except TmuxFailed as failure:
        invocation.err.write(failure.stderr)
        return failure.code
