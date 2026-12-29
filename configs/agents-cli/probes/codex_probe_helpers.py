"""Helpers shared by the live Codex probe files.

The file name matches no pytest.ini pattern, so pytest never
collects it as a suite. The probe files import it because
probes/conftest.py puts this directory on sys.path, which
--import-mode=importlib in pytest.ini leaves off.

Under ~/.codex, only the session rollouts in ~/.codex/sessions
are read. The install checks look only at whether a link exists
or where it resolves.
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack, contextmanager, nullcontext
from pathlib import Path

import pytest

PROBES_DIR = Path(__file__).resolve().parent
HARNESS_DIR = PROBES_DIR.parent.parent if PROBES_DIR.name == "mutants" else PROBES_DIR.parent
SCRIPTS_DIR = HARNESS_DIR / "scripts"
RUN_TMUX_PROMPT = SCRIPTS_DIR / "run-tmux-prompt.py"


def load_script(module_name, script_path):
    """Import a hyphen-named harness script as a module.

    Its own imports of sibling scripts resolve against
    SCRIPTS_DIR, as they do when the script runs.
    """
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.append(str(SCRIPTS_DIR))
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run_tmux_prompt = load_script("run_tmux_prompt", RUN_TMUX_PROMPT)
advisor_policy = importlib.import_module("advisor_policy")
sys.path.insert(0, str(HARNESS_DIR / "lib"))
reservations = importlib.import_module("checkout.reserved_checkout")

CODEX_STARTUP_SECONDS = 10
PANE_POLL_SECONDS = 5


def require_codex():
    if shutil.which("codex") is None:
        pytest.skip("codex binary is not on PATH")


def require_tmux():
    if not os.environ.get("TMUX"):
        pytest.skip("not inside tmux; the probe needs a pane")


INSTALL_GATE ="scripts/run-codex-link-install.py (install.sh)"

# run-codex-link-install.py links /etc/codex/config.toml to
# this rendered file. Matching its path suffix, not one repo
# path, lets a probe run from a worktree of the repo.
SYSTEM_CONFIG_LINK = Path("/etc/codex/config.toml")
SYSTEM_CONFIG_SOURCE_SUFFIX = ("configs", "agents-cli",
                               ".generated", "codex-config",
                               "config.toml")

# The user-layer links the install gate makes. Only their
# existence is checked: nothing under ~/.codex is read.
USER_INSTALL_LINKS = (Path.home() / ".codex" / "agents",
                      Path.home() / ".codex" / "AGENTS.md",
                      Path.home() / ".agents" / "skills")


def require_system_install():
    """Skip unless /etc/codex/config.toml is the harness's."""
    source = SYSTEM_CONFIG_LINK.resolve()
    is_harness_config = (
        source.parts[-len(SYSTEM_CONFIG_SOURCE_SUFFIX):]
        == SYSTEM_CONFIG_SOURCE_SUFFIX and source.is_file())
    if not is_harness_config:
        pytest.skip(f"{SYSTEM_CONFIG_LINK} does not resolve to the "
                    "harness config; run the install gate "
                    f"{INSTALL_GATE} first")


def require_user_install():
    """Skip unless the user-layer harness links exist."""
    missing = [str(link) for link in USER_INSTALL_LINKS
               if not link.exists()]
    if missing:
        pytest.skip(f"missing {', '.join(missing)}; run the install "
                    f"gate {INSTALL_GATE} first")


def open_codex_window(work_dir, extra_args=(), env=None,
                      command="codex"):
    """Start a command in a detached window; return its pane id.

    The command is codex unless told otherwise. env holds extra
    environment variables for the window.
    """
    env_args = [arg for key, value in (env or {}).items()
                for arg in ("-e", f"{key}={value}")]

    # Hooks inherit the daemon's env, so a daemon-backed session
    # tints or titles the wrong pane.
    if command == "codex":
        extra_args = ("--no-daemon", *extra_args)
    result = subprocess.run(
        ["tmux", "new-window", "-d", "-P", "-F", "#{pane_id}",
         *env_args, "-c", str(work_dir), command, *extra_args],
        check=True, capture_output=True, text=True)
    return result.stdout.strip()


def _codex_session(*codex_args, work_dir=None, prefix="probe-session-",
                   env=None, command="codex"):
    """Yield (pane, work_dir) for a fresh window.

    A work_dir the caller passes stays the caller's to remove;
    one made here, named from prefix, is removed on exit.
    """
    owned = work_dir is None
    work_dir = work_dir or Path(tempfile.mkdtemp(prefix=prefix))
    pane = open_codex_window(work_dir, codex_args, env, command)
    try:
        time.sleep(CODEX_STARTUP_SECONDS)
        yield pane, work_dir
    finally:
        subprocess.run(["tmux", "kill-pane", "-t", pane], check=False)
        if owned:
            shutil.rmtree(work_dir, ignore_errors=True)


codex_session = contextmanager(_codex_session)


def git(work_dir, *args):
    return subprocess.run(
        ["git", "-c", "user.name=probe",
         "-c", "user.email=probe@example.invalid", *args],
        cwd=work_dir, check=True, capture_output=True,
        text=True).stdout.strip()


def unix_utils_root():
    """The unix-utils checkout these probes live in."""
    probes_dir = Path(__file__).resolve().parent
    return Path(git(probes_dir, "rev-parse", "--show-toplevel"))


@contextmanager
def detached_worktree(source_repo=None, prefix="probe-worktree-", *, instructions=None):
    repo = source_repo or unix_utils_root()
    head = git(repo, "rev-parse", "HEAD")
    if instructions is None:
        with reservations.reserved_checkout(repo, head, prefix.rstrip("-")) as checkout:
            yield checkout
        return
    if len(Path(instructions[0]).parts) not in (1, 2):
        raise reservations.ToolError(f"Invalid probe instructions path: {instructions[0]}")
    with checkout_with_instructions(repo=repo, head=head, item=prefix.rstrip("-"),
                                    instructions=instructions) as checkout:
        yield checkout


@contextmanager
def checkout_with_instructions(*, repo, head, item, instructions):
    name, contents = instructions
    owner, reuse = reservations._reservation(repo, item)
    run = owner[owner.index("--run") + 1]
    receipt = json.dumps({"run": run, "path": name, "sha256": hashlib.sha256(contents).hexdigest()})
    try:
        created = reservations._lifecycle(repo, "create", *owner, "--base", head, "--detach",
                                          "--expected-output", receipt)
    except reservations.ToolError:
        if not reuse:
            reservations._lifecycle(repo, "reconcile", *owner)
        raise
    checkout = Path(created["path"])
    file = checkout / name

    with reservations._without_delegation(), ExitStack() as resources:
        directory = output = None
        try:
            if file.parent != checkout:
                file.parent.mkdir(mode=0o700)
            directory = file.parent.lstat()
            output = resources.enter_context(file.open("xb+"))
            output.write(contents)
            output.flush()
            yield file.parent
        finally:
            reservations._lifecycle(repo, "inspect", *owner)
            if directory and not os.path.samestat(directory, file.parent.lstat()):
                raise reservations.ToolError(f"Probe directory changed at {file.parent}")
            if output:
                retire_probe_output(file=file, output=output, contents=contents)
            elif os.path.lexists(file) and not git(checkout, "ls-files", "--", name):
                raise reservations.ToolError(f"Unverified probe file at {file}")
            if directory and file.parent != checkout:
                file.parent.rmdir()
            reservations._lifecycle(repo, "cleanup", *owner, "--accepted-tip", head,
                                    "--stopped", "--output", receipt, *reuse)


def retire_probe_output(*, file, output, contents):
    output.seek(0)
    original = os.fstat(output.fileno())
    is_original = (original.st_nlink == 1 and output.read(len(contents) + 1) == contents
                   and os.path.samestat(original, file.lstat()))
    if not is_original:
        raise reservations.ToolError(f"Probe output changed at {file}")
    file.unlink()


def probe_parent(*, repo, owner, run, head):
    destination = f"probe/{run}/base"
    branch = f"probe/{run}/parent"
    git(repo, "branch", "--no-track", destination, head)
    created = reservations._lifecycle(repo, "create", *owner, "--base", head,
                                      "--branch", branch, "--destination", destination)
    checkout = Path(created["path"])
    git(checkout, "branch", "--set-upstream-to", destination)
    return checkout, destination, branch


def retire_probe_child(*, repo, owner, head, destination, reply):
    child = reservations._lifecycle(repo, "inspect", *owner)
    tip = probe_report(reply, label="WT_HEAD")
    path = probe_report(reply, label="WT_PATH")
    if tip != head or path != child["path"]:
        raise reservations.ToolError(f"Expected one report for {child['path']} at {head}")
    is_probe_task = (child["base"] == head and child["destination"] == destination
                     and child["kind"] == "task" and child["branch"])
    if not is_probe_task:
        raise reservations.ToolError(f"Unexpected worktree base or destination at {child['path']}")
    reservations._lifecycle(repo, "cleanup", *owner, "--accepted-tip", head, "--stopped")


def probe_report(reply, *, label):
    marker = f"{label}:"
    if reply.count(marker) != 1:
        raise reservations.ToolError(f"Expected one {label} in the worktree report")
    line = reply.partition(marker)[2].partition("\n")[0]
    return line.strip().strip("`")


def retire_probe_base(*, repo, destination, head):
    ref = f"refs/heads/{destination}"
    if f"branch {ref}" in git(repo, "worktree", "list", "--porcelain", "-z").split("\0"):
        raise reservations.ToolError(f"{destination} is in use")
    git(repo, "update-ref", "--no-deref", "-d", ref, head)


def run_worktree_probe(*, repo, ask):
    run = uuid.uuid4().hex
    base = git(repo, "rev-parse", "HEAD")
    head = git(repo, "commit-tree", base + "^{tree}", "-p", base, "-m", f"Probe {run}")
    owner = ["--run", run, "--item", "probe"]
    primary, helper = reservations._lifecycle(repo, "reserve", *owner, "--helpers", "1")["slots"]
    parent = [*owner, "--slot", primary]
    child = [*owner, "--slot", helper]
    checkout, destination, branch = probe_parent(repo=repo, owner=parent, run=run, head=head)
    delegation = dict(zip(reservations.DELEGATION, (run, "probe", helper)))
    with reservations._without_delegation(), codex_session(work_dir=checkout, env=delegation) as (pane, _):
        reply = ask(pane, "Create a git worktree of this repo as your global instructions say "
                    "for a Codex worktree. Use the delegated slot and the current branch as "
                    "destination and upstream. Print its HEAD sha on a line prefixed WT_HEAD: "
                    "and its absolute path on a line prefixed WT_PATH:.")
    reservations._lifecycle(repo, "inspect", *parent)
    retire_probe_child(repo=repo, owner=child, head=head, destination=branch, reply=reply)
    reservations._lifecycle(repo, "cleanup", *parent, "--accepted-tip", head, "--stopped")
    retire_probe_base(repo=repo, destination=destination, head=head)


def read_pane(pane, full_history=False):
    """Capture the last 500 lines, or all scrollback."""
    start = "-" if full_history else "-500"
    result = subprocess.run(
        ["tmux", "capture-pane", "-p", "-J", "-S", start,
         "-t", pane],
        capture_output=True, text=True)
    return result.stdout


class PaneGoneError(AssertionError):
    """The pane being waited on no longer exists."""


def pane_exists(pane):
    """True when tmux still lists the pane id or window id.

    Membership in list-panes is the test: display-message on a
    dead pane exits 0 with empty output on this tmux.

    The hand-off probes wait on a window id (@N), not a pane.
    """
    result = subprocess.run(
        ["tmux", "list-panes", "-a", "-F",
         "#{pane_id} #{window_id}"],
        capture_output=True, text=True)
    return pane in result.stdout.split()


def fail_if_pane_gone(pane):
    if not pane_exists(pane):
        raise PaneGoneError(f"pane gone: {pane} no longer exists")


def get_pane_failure_text(scrollback):
    """Non-blank scrollback lines, or a note that it is blank.

    A pane of only whitespace would otherwise leave a failure
    message with an empty body.
    """
    shown_lines = [line for line in scrollback.splitlines() if line.strip()]
    if not shown_lines:
        line_count = len(scrollback.splitlines())
        return (f"(the pane was blank: {line_count} lines of scrollback, "
                "all whitespace)")
    return "\n".join(shown_lines)


def wait_until_pane_shows(pane, is_shown, timeout):
    """Poll until is_shown(text); return the text, else None.

    Raises PaneGoneError at once when the pane is gone.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        fail_if_pane_gone(pane)
        content = read_pane(pane)
        if is_shown(content):
            return content
        time.sleep(PANE_POLL_SECONDS)
    return None


def wait_for_pane_text(pane, text, timeout):
    """Poll until text shows; return the pane, else None.

    Raises PaneGoneError at once when the pane is gone.
    """
    return wait_until_pane_shows(pane, lambda content: text in content,
                                 timeout)


# Codex's TUI reads a fast burst of keys as a paste, so an
# Enter sent right after the text lands inside the paste.
# The pause is read from scripts/run-tmux-prompt.py, so the
# probes and the script share one value.
SUBMIT_PAUSE_SECONDS = run_tmux_prompt.ENTER_DELAY_SECONDS
SUBMIT_CHECK_SECONDS = 3
SUBMIT_ATTEMPTS = 3
COMPOSER_PREFIX = "› "


def submit_tui_prompt(pane, prompt):
    """Type a prompt into a TUI pane and press Enter.

    Re-sends Enter while the composer line still holds the
    prompt's start, up to SUBMIT_ATTEMPTS times.
    """
    subprocess.run(["tmux", "send-keys", "-t", pane, "-l", prompt],
                   check=True)
    composer_line = COMPOSER_PREFIX + prompt[:40]
    for _ in range(SUBMIT_ATTEMPTS):
        time.sleep(SUBMIT_PAUSE_SECONDS)
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"],
                       check=True)
        time.sleep(SUBMIT_CHECK_SECONDS)
        recent_lines = read_pane(pane).splitlines()[-15:]
        is_still_in_composer = any(
            line.strip().startswith(composer_line)
            for line in recent_lines)
        if not is_still_in_composer:
            return


# Claude Code draws its composer as a "❯" line right under a
# rule of "─". The trust dialog's cursor line also starts with
# "❯", but sits under prose, never under a rule.
CLAUDE_COMPOSER_RULE_CHAR = "─"
CLAUDE_COMPOSER_PREFIX = "❯"
CLAUDE_COMPOSER_TIMEOUT_SECONDS = 120


def is_claude_composer_shown(content):
    lines = content.splitlines()
    return any(
        above.strip() and set(above.strip()) == {CLAUDE_COMPOSER_RULE_CHAR}
        and line.startswith(CLAUDE_COMPOSER_PREFIX)
        for above, line in zip(lines, lines[1:]))


def wait_for_claude_composer(pane):
    """Wait for Claude's composer; fail if it never shows.

    A prompt typed while the trust dialog is up lands on its
    "No, exit" cursor, and the Enter that submits it exits
    Claude.
    """
    content = wait_until_pane_shows(pane, is_claude_composer_shown,
                                    CLAUDE_COMPOSER_TIMEOUT_SECONDS)
    if content is None:
        raise AssertionError(
            f"Claude's composer never showed in pane {pane} within "
            f"{CLAUDE_COMPOSER_TIMEOUT_SECONDS}s:\n"
            f"{get_pane_failure_text(read_pane(pane))}")


@contextmanager
def claude_session(work_dir=None, prefix="probe-session-"):
    """Yield (pane, work_dir) for Claude, ready for a prompt.

    With no work_dir, Claude opens in a detached worktree of the
    trusted unix-utils, which shows no folder trust dialog. The
    probes never answer that dialog, since a Yes persists a
    trust entry.
    """
    work_dir_context = (nullcontext(work_dir) if work_dir is not None
                        else detached_worktree(prefix=prefix))
    with (work_dir_context as work_dir,
          codex_session(work_dir=work_dir, command="claude") as (pane, _)):
        wait_for_claude_composer(pane)
        yield pane, work_dir


# The HUD footer's context item, as
# scripts/run-codex-statusline-server.py renders it: "Ctx",
# the used tokens with an optional k or M suffix, then the
# percent. A percent-only item carries no token count.
CTX_TOKENS_PATTERN = re.compile(r"Ctx (\d+(?:\.\d+)?)([kM]?)(?![\d.%])")
TOKENS_PER_SUFFIX = {"": 1, "k": 1_000, "M": 1_000_000}


def parse_ctx_tokens(text):
    """The last Ctx token count in text, else None."""
    matches = CTX_TOKENS_PATTERN.findall(text)
    if not matches:
        return None
    number, suffix = matches[-1]
    return round(float(number) * TOKENS_PER_SUFFIX[suffix])


statusline_server = load_script(
    "run_codex_statusline_server",
    SCRIPTS_DIR / "run-codex-statusline-server.py")

# The HUD's two footer lines, built from the separators and
# marks the status-line server renders them with.
HUD_GROUP = re.escape(statusline_server.GROUP_SEPARATOR)
HUD_NOT_AVAILABLE = re.escape(statusline_server.NOT_AVAILABLE)
HUD_ESTIMATE_MARK = re.escape(statusline_server.ESTIMATE_MARK)
HUD_COST_AMOUNT = r"\d+\.\d{2}"
HUD_CHILD_COST = rf"(?: \+ (?:{HUD_ESTIMATE_MARK}?\${HUD_COST_AMOUNT}|\?))?"
HUD_EFFORT = r"none|minimal|low|medium|high|xhigh|max|ultra"
HUD_LINE_1_PATTERN = re.compile(
    rf"(?:\[[^\]]+\] )?(?P<model>.+?) (?P<effort>{HUD_EFFORT})"
    + r"(?: (?P<advisor>\S+))?"
    + HUD_GROUP
    + r"Ctx (?P<ctx_tokens>\d+(?:\.\d+)?[kM]?) (?P<ctx_percent>\d+)%"
    + HUD_GROUP
    + rf"(?P<cost>{HUD_ESTIMATE_MARK}?\$(?:{HUD_COST_AMOUNT}|{HUD_NOT_AVAILABLE}))"
    + HUD_CHILD_COST
    + HUD_GROUP
    + re.escape(statusline_server.DURATION_ICON)
    + rf" (?P<duration>\d+h|{HUD_NOT_AVAILABLE})")
HUD_FIVE_HOUR_WINDOW = statusline_server.format_window_length(
    statusline_server.FIVE_HOUR_WINDOW_MINUTES)
HUD_LINE_2_PATTERN = re.compile(
    rf"(?:{HUD_FIVE_HOUR_WINDOW} (?P<five_hour>\d+%.*?){HUD_GROUP})?"
    + r"7d (?P<weekly_percent>\d+)%(?= |$)")
HUD_PERCENT_FIELDS = ("ctx_percent", "weekly_percent")


def parse_hud_footer(pane_text):
    """The items of the last full HUD footer in the pane, else
    None: before a turn reports context use, line 1 lacks Ctx
    and the cost."""
    lines = [line.strip() for line in pane_text.splitlines()]
    for index in range(len(lines) - 2, -1, -1):
        line_1 = HUD_LINE_1_PATTERN.fullmatch(lines[index])
        line_2 = HUD_LINE_2_PATTERN.match(lines[index + 1])
        if line_1 and line_2:
            footer = {**line_1.groupdict(), **line_2.groupdict()}
            for field in HUD_PERCENT_FIELDS:
                footer[field] = int(footer[field])
            return footer
    return None


# Codex's /status panel, as Codex 0.172.0 renders it.
STATUS_PATTERNS = (
    re.compile(r"Model:[ \t]+(?P<model>.+?) \(reasoning (?P<effort>\w+)"),
    re.compile(r"Context window:\s+(?P<ctx_left_percent>\d+)% left "
               r"\((?P<ctx_used_tokens>\S+) used / "),
    re.compile(r"Weekly limit:.*?(?P<weekly_left_percent>\d+)% left"),
)
STATUS_PERCENT_FIELDS = ("ctx_left_percent", "weekly_left_percent")


def parse_status_panel(pane_text):
    """The /status model, effort, context use and weekly limit,
    else None until every one of those lines has rendered."""
    status = {}
    for pattern in STATUS_PATTERNS:
        matches = list(pattern.finditer(pane_text))
        if not matches:
            return None
        status.update(matches[-1].groupdict())
    for field in STATUS_PERCENT_FIELDS:
        status[field] = int(status[field])
    return status


# Claude Code never loads a skill its settings.json
# skillOverrides sets to this value.
SKILL_OVERRIDE_OFF = "off"


def turned_off_skill_names(settings_text):
    """Skill names a Claude Code settings.json turns off."""
    overrides = json.loads(settings_text).get("skillOverrides", {})
    return {name for name, value in overrides.items()
            if value == SKILL_OVERRIDE_OFF}


EXEC_TIMEOUT_SECONDS = 300
MISSING_SETUP_TOKEN = "MISSING_SETUP"
MISSING_SETUP_CLAUSE = (
    f"If you cannot do this because a plugin, login or tool is "
    f"missing, print {MISSING_SETUP_TOKEN}: followed by what is "
    "missing, and stop.")
TUI_ANSWER_TIMEOUT_SECONDS = 300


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


def nonce_marker(word):
    """Return (clause, marker) for a fresh nonce.

    The clause names the word and the nonce, to follow "print "
    in a prompt. The marker, WORD_nonce, is what the model's
    answer shows, so the echoed prompt never holds it verbatim.
    """
    nonce = uuid.uuid4().hex[:8]
    clause = (f"the word {word} and the text {nonce} joined by an "
              "underscore, with no spaces")
    return clause, f"{word}_{nonce}"


def probe_with_nonce(task_text):
    """Build a prompt and the answer printed only on success."""
    clause, answer = nonce_marker("OK")
    prompt = f"{task_text} Then print {clause}. {MISSING_SETUP_CLAUSE}"
    return prompt, answer


CODEX_SESSIONS_DIR = Path.home() / ".codex" / "sessions"
SKILLS_LIST_START = "<skills_instructions>"
SKILLS_LIST_END = "</skills_instructions>"
AVAILABLE_SKILLS_HEADING = "### Available skills"
NEXT_HEADING = "\n### "
SKILL_BULLET = "- "
SKILL_NAME_END = ": "


def read_complete_jsonl(path):
    """Return the records of every line already written in full.

    A live session may still be writing the last line, so a
    final line with no newline yet is left out, not parsed.
    """
    text = path.read_text()
    lines = text.splitlines()
    if not text.endswith("\n"):
        lines = lines[:-1]
    return [json.loads(line) for line in lines if line.strip()]


def find_codex_rollout(work_dir, sessions_root=CODEX_SESSIONS_DIR):
    """Return the rollout of the session started in work_dir.

    Returns None when no Codex session started there. Codex
    records the resolved cwd (/private/var/... on macOS, where
    mkdtemp returns /var/...), so both sides are resolved first.
    """
    wanted = Path(work_dir).resolve()
    rollouts = sorted(sessions_root.rglob("rollout-*.jsonl"),
                      key=lambda path: path.stat().st_mtime, reverse=True)
    for rollout in rollouts:
        first_records = read_complete_jsonl(rollout)[:1]
        is_ours = bool(first_records) and (
            first_records[0].get("type") == "session_meta"
            and Path(first_records[0]["payload"]["cwd"]).resolve() == wanted)
        if is_ours:
            return rollout
    return None


def find_child_rollouts(parent_thread_id, sessions_root=CODEX_SESSIONS_DIR):
    """Return the role and own first model of each subagent.

    Each subagent gets its own rollout, whose session_meta names
    the parent thread. A child that forked the parent's history
    starts its own records at subagent_history_start_ordinal;
    the turn_context records before it are the parent's.

    The model is None until the child writes its own first
    turn_context.
    """
    children = []
    for rollout in sessions_root.rglob("rollout-*.jsonl"):
        records = read_complete_jsonl(rollout)
        is_meta_first = bool(records) and (
            records[0].get("type") == "session_meta")
        meta = records[0]["payload"] if is_meta_first else {}
        if meta.get("parent_thread_id") != parent_thread_id:
            continue
        own_records = records[meta.get("subagent_history_start_ordinal") or 0:]
        models = [record["payload"].get("model") for record in own_records
                  if record.get("type") == "turn_context"]
        children.append({"role": meta.get("agent_role"),
                         "model": models[0] if models else None})
    return children


SESSION_MARKER_DIR = Path("/tmp/agent-cli/session-start")


def session_marker_path(work_dir, *, marker_dir=SESSION_MARKER_DIR,
                        sessions_root=CODEX_SESSIONS_DIR):
    """The marker path of the session run in work_dir, or None.

    None means no Codex session left a rollout there, so the
    probe cannot name its own marker at all.
    """
    rollout = find_codex_rollout(work_dir, sessions_root)
    if rollout is None:
        return None
    session_id = read_complete_jsonl(rollout)[0]["payload"]["session_id"]
    return marker_dir / f"{session_id}.ok"


def remove_session_marker_started_in(work_dir, *,
                                     marker_dir=SESSION_MARKER_DIR,
                                     sessions_root=CODEX_SESSIONS_DIR):
    """Delete the marker of the Codex session run in work_dir.

    Every session shares the marker folder, so the marker of a
    session started elsewhere mid-probe stays: without it, that
    session warns that hooks are blocked. With no rollout in
    work_dir, nothing is deleted.
    """
    marker = session_marker_path(work_dir, marker_dir=marker_dir,
                                 sessions_root=sessions_root)
    if marker is not None:
        marker.unlink(missing_ok=True)


def has_word(text, word):
    """True when word stands alone in text, not inside one."""
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def message_texts(record):
    content = record.get("payload", {}).get("content")
    if not isinstance(content, list):
        return []
    return [item.get("text", "") for item in content if isinstance(item, dict)]


def skills_list_block(text):
    start = text.find(SKILLS_LIST_START)
    if start == -1:
        return None
    end = text.find(SKILLS_LIST_END, start)
    return text[start:end if end != -1 else len(text)]


def available_skill_bullets(skills_block):
    _, _, available = skills_block.partition(AVAILABLE_SKILLS_HEADING)
    available_list = available.split(NEXT_HEADING, 1)[0]
    return [line[len(SKILL_BULLET):] for line in available_list.splitlines()
            if line.startswith(SKILL_BULLET)]


def listed_skill_names(text):
    skills_block = skills_list_block(text)
    if skills_block is None:
        return set()
    bullets = available_skill_bullets(skills_block)

    # A name such as pages:write-page holds a colon, so only
    # ": " ends it.
    return {bullet.split(SKILL_NAME_END, 1)[0] for bullet in bullets}


def injected_skill_names(rollout_path):
    """Return every skill name Codex listed to the model.

    This is the list Codex itself injected, read from its
    rollout, so a name the model left out of a reply still
    counts.
    """
    names = set()
    for record in read_complete_jsonl(rollout_path):
        for text in message_texts(record):
            names |= listed_skill_names(text)
    return names


CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"
NON_ALPHANUMERIC = re.compile(r"[^A-Za-z0-9]")


def is_typed_prompt(record):
    # A tool result is a user record too, with list content.
    return (record.get("type") == "user"
            and isinstance(record.get("message", {}).get("content"), str))


def assistant_text_blocks(record):
    if record.get("type") != "assistant":
        return []
    content = record.get("message", {}).get("content", [])
    return [item["text"] for item in content
            if isinstance(item, dict) and item.get("type") == "text"]


def latest_claude_transcript_records(work_dir, projects_root):
    """Return the records of work_dir's newest Claude log.

    Claude names its folder after the session's cwd, each
    non-alphanumeric character made "-". Returns [] while no
    transcript of work_dir exists.
    """
    folder_suffix = NON_ALPHANUMERIC.sub("-", Path(work_dir).name)
    transcripts = sorted(projects_root.glob(f"*{folder_suffix}/*.jsonl"),
                         key=lambda path: path.stat().st_mtime)
    if not transcripts:
        return []
    return read_complete_jsonl(transcripts[-1])


# The transcript attachment that lists the skills Claude Code
# offered the model, each by the name the model invokes.
SKILL_LISTING_ATTACHMENT = "skill_listing"


def claude_listed_skill_names(work_dir, projects_root=CLAUDE_PROJECTS_DIR):
    """Return every skill name Claude Code listed to the model.

    Read from the transcript, not the reply, so the model can
    neither drop nor invent a name. Empty while no transcript
    of work_dir exists.
    """
    names = set()
    for record in latest_claude_transcript_records(work_dir, projects_root):
        attachment = record.get("attachment") or {}
        if attachment.get("type") == SKILL_LISTING_ATTACHMENT:
            names |= set(attachment.get("names", []))
    return names


def claude_reply_blocks(work_dir, projects_root=CLAUDE_PROJECTS_DIR):
    """Return Claude's text blocks after the last typed prompt.

    The fullscreen TUI keeps no tmux scrollback, so this reads
    the session transcript. Returns [] while no transcript of
    work_dir exists.
    """
    records = latest_claude_transcript_records(work_dir, projects_root)
    if not records:
        return []
    prompt_indexes = [index for index, record in enumerate(records)
                      if is_typed_prompt(record)]
    reply_start = prompt_indexes[-1] + 1 if prompt_indexes else 0
    reply_records = records[reply_start:]
    return [block for record in reply_records
            for block in assistant_text_blocks(record)]


FILLER_LINE_WIDTH = 64


def write_filler_file(path, *, turn, size_bytes):
    """Write at least size_bytes of filler unique to this turn.

    It holds only digits, spaces and newlines, so no word in it
    can ever match the compaction notice the probe looks for.
    """
    line_count = -(-size_bytes // FILLER_LINE_WIDTH)
    digits_width = FILLER_LINE_WIDTH - len(f"{turn} \n")
    lines = [f"{turn} {index * 7919 + turn:0{digits_width}d}\n"
             for index in range(line_count)]
    path.write_text("".join(lines))
