#!/usr/bin/env python3
# check-tdd-green-coder-commit-evidence.py - deny a tdd-green-coder Bash
#   call that may run a git commit until its run's evidence
#   file holds a RED entry followed by a GREEN entry.
#
# A RED entry proves a failing run: its body carries a
# non-zero `exit: <code>` line, and its header a `date` or
# ISO 8601 timestamp no later than this call.
#
# Each entry the commit relies on must also match the
# evidence-stamp line, a sha256 of that entry, that
# capture-tdd-evidence.py printed last in a Bash call made of
# that script alone, in the agent's own transcript.
#
# The RED or NEVER-RED stamp must come before the GREEN one,
# and the script and its stamp lib must be committed
# unchanged, so a typed header or an echoed stamp never passes.
#
# A backgrounded capture call, or a result Claude Code cuts
# short, leaves no stamp line in the transcript, so its
# commit is denied; the capture call runs in the foreground.
#
# So a unit that edits either file can never commit itself: it
# stops and hands its diff to the main session, since trusting
# the edited copy would let it rewrite the code that judges it.
#
# A NEVER-RED entry stands in for RED when a unit's tests pass
# on their first run, but only for a guard chain whose git add
# steps name test files alone. The deny names any other path.
#
# Under NEVER-RED evidence, one lone `git [-C <dir>] restore
# --staged <files>` naming literal files also passes, since
# unstaging commits nothing.
#
# Each RED entry's capture call must save the run's full
# output with an absolute `--log <path>`. The entry must copy
# at least one output line and record the log's sha256.
#
# That log must end with those lines, match that sha256 and be
# no newer than the entry's header.
#
# The log must show a failed assertion from a runner this hook
# reads: pytest, jest, vitest, go test, node:test, bats, or a
# bash suite printing `N passed, M failed`.
#
# A log showing an import, syntax, compile or typecheck error,
# or a not-implemented throw, is denied, since such a run
# failed before any test asserted anything.
#
# Output from any other runner is denied too, since no failure
# can be read off it.
#
# Why only tdd-red-verifier makes the RED commit:
# skills/test-driven-development/references/three-step-dispatch.md
#
# It must be a guard chain that stages a test file, stages only
# literal files inside its repo, holds no file changed after the
# RED run, and names each RED log path in its message, so the
# commit carries its proof.
#
# A per-layer GREEN step trusts tdd-red-verifier's RED entry
# through the `RED sha256:` pin of a RED commit on HEAD's
# first-parent history, but only when this hook's pin store
# holds that pin.
#
# The hook appends it there when it lets the verifier's own call
# through, since any agent can write the line into a message.
# Its GREEN capture must launch after both that entry's header
# time and that commit's date.
#
# This hook cannot read the verifier's transcript at GREEN
# time, so it trusts a verifier-run commit as the verifier's:
# its stored pin, header time and committer date.
#
# It denies a call naming the pin store's leaf name, and a
# Write, Edit, MultiEdit, NotebookEdit or apply_patch into the
# store.
#
# A name built at run time, a script whose text names the store,
# or a process outside the hooked tools still writes it; only an
# HMAC key or another OS user closes that.
#
# A deny caused by a relative script after a `;`-joined cd,
# or by a path part starting with a bare * or ?, names that
# screen and its rewrite before the evidence it lacks.
#
# Usage (tdd-green-coder frontmatter PreToolUse Bash hook):
#   check-tdd-green-coder-commit-evidence.py
#
# stdin: the PreToolUse hook payload, as JSON
# reads: the agent's own JSONL transcript, for the run label,
#   and /tmp/tdd-green-coder_evidences_<run-label>.txt
#
# stdout: a PreToolUse deny decision as JSON when a possible
#   commit lacks that evidence; nothing otherwise
# exit: always 0; stdin that is not a JSON object fails open.
#
# The gated agent is the adversary, so this screens instead of
# parsing: any call whose raw text names the word commit, runs
# git with anything but a fixed no-commit subcommand, or runs
# a script file whose text does either, is a possible commit.
#
# So is any git call after a cd, pushd, popd or chdir, and
# any relative script after one, unless it sits in the && or
# | chain of one leading cd to a plain absolute path.
#
# So is any git call in a repo whose git config or hooks run
# a program of their own, and any call that names a git
# config path or exports a variable.
#
# A call made only of git status, diff, log or show reads
# runs only the hooks those reads fire, so a husky hooks dir
# passes; an active post-index-change still denies a status
# or diff, since both may write the index and fire it.
#
# A config path counts in any glob or splice, and in every
# alternative a brace group expands to; a group with no comma
# or .. is literal text, as in a jq object filter, unless
# xargs, find -exec or zsh's BRACE_CCL fills it in.
#
# A locale, time zone or color name set to a plain value
# before one command passes, since no such value runs code.
#
# A $(...) or backtick inside single quotes is text, not a
# command, so only one outside them is screened as one.
#
# A script committed and unchanged since is trusted, so
# tdd-green-coder's own preflight scripts never count.
#
# A prose-only call needs no evidence, since prose has no
# behavior to test. It stages only literal .md or .txt files,
# in a repo whose config and hooks run no program of their
# own.
#
# It is the git guard's chain `git diff --cached --quiet &&
# git add <paths> && git commit -m ...`, or one plain git add.
#
# Known limits: a name built at run time - concatenated
# strings, base64, an env var holding "commit" - passes the
# screen, as does a script another script runs, or one read
# in through $(cat ...).
#
# A forged tool result appended to the agent's own transcript
# passes the stamp check too, since the hook trusts that file.
#
# The real check stays with the caller, who re-runs
# Verification and reads the evidence file's entry order.

import hashlib
import importlib.util
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, TypeGuard


def load_evidence_package() -> ModuleType:
    path = Path(__file__).resolve().parent / "lib" / "tdd_commit_evidence" / "__init__.py"

    # A committed snapshot must load its own modules even if the
    # working hook was loaded in the same process.
    package_name = "_tdd_commit_evidence_" + hashlib.sha256(os.fsencode(path)).hexdigest()
    existing = sys.modules.get(package_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(package_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load commit evidence checks from {path}")
    package = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = package
    spec.loader.exec_module(package)
    return package


if TYPE_CHECKING:
    from lib import tdd_commit_evidence as evidence_checks
else:
    evidence_checks = load_evidence_package()

capture_calls = evidence_checks.capture_calls
captured_evidence = evidence_checks.captured_evidence
command_screen = evidence_checks.command_screen
commit_paths = evidence_checks.commit_paths
evidence_entries = evidence_checks.evidence_entries
git_reads = evidence_checks.git_reads
shell_words = evidence_checks.shell_words

red_proof = evidence_checks.dependencies.red_proof
report_files = evidence_checks.dependencies.report_files
suppression_patterns = evidence_checks.dependencies.suppression_patterns
vendor_adapter = evidence_checks.dependencies.vendor_adapter

get_red_output_problem = evidence_entries.get_red_output_problem
NO_COMMIT_GIT_SUBCOMMANDS = git_reads.NO_COMMIT_GIT_SUBCOMMANDS
is_plain_search = command_screen.is_plain_search

FILE_EDIT_PATH_KEYS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}

EVIDENCE_PATH = "/tmp/tdd-green-coder_evidences_{label}.txt"
RED_HEADER = "=== RED <timestamp> ==="
NEVER_RED_HEADER = "=== NEVER-RED <timestamp> <reason> ==="
GREEN_HEADER = "=== GREEN <timestamp> ==="

# Labels are plain tokens, so a test source's f-string such as
# {RUN_LABEL} or a * glob never reads as a run label.
RUN_FILE_LABEL = re.compile(r"/tmp/tdd-green-coder_(?:substeps|evidences)_([A-Za-z0-9._-]+?)\.(?:md|txt)\b")

SAFE_AGENT_ID = re.compile(r"[A-Za-z0-9_-]+")

CD_SCREEN_NOTE = (
    "this call runs a relative script after a `;`-joined cd, or after any cd outside the && or | "
    "chain of one leading `cd /plain/absolute/path &&`, which the screen counts as a possible "
    "commit, since that script may resolve where no check looked; use `cd X && ...` or an absolute "
    "script path"
)

EXPORT_SCREEN_NOTE = (
    "this call names `{word}`, which the export screen counts as a possible commit, since a variable "
    "it sets or names can reach every later program; reword that text, or pass capture-tdd-evidence.py "
    "free text as a single-quoted --reason or --note value, which the screen reads as data"
)

SCREEN_GUIDANCE = (
    "This hook screens every Bash call: one whose text names the word commit outside one plain "
    "grep or rg, runs git with "
    f"anything but `git <{'|'.join(sorted(NO_COMMIT_GIT_SUBCOMMANDS))}>` or `git -C <plain path> "
    "<status|diff|log|show>` in a repo whose config runs no program and has no such alias, runs git "
    "in a dir that is no repo or a bare one, names a GIT_*, IFS or already "
    "exported variable other than in a $NAME or ${NAME} read, exports any variable (NAME=value before "
    "a command, unless the name is LC_*, LANG, LANGUAGE, TZ, NO_COLOR or COLUMNS with a value of "
    "letters, digits and . @ : + / - only; env or export outside one plain grep or rg, declare -x, "
    "set -a), "
    "runs git after cd/pushd/popd/chdir or a relative script anywhere but in the && or | chain right "
    "after one leading `cd /plain/absolute/path &&`, before any later ;, ||, & or newline (else call "
    "the script by its absolute path), names a .git, "
    "gitconfig or gitattributes path in any case, glob or splice, runs git in a repo whose git config "
    "or includes run a program or whose hooks are active or outside the default hooks dir "
    "(except a call made only of && -joined `git [-C <plain path>] <status|diff|log|show>` reads, "
    "after at most one leading `cd /plain/absolute/path &&`, with no redirect, substitution or "
    "--output, which passes unless the config runs a program or, for status and diff, the hooks "
    "dir holds an active post-index-change hook), "
    "or runs a script not committed unchanged whose text does any of these, counts as a possible "
    "commit. If this call is no commit, reword it so it no longer does that; if it is "
    "one, append the GREEN entry first. To run a new, uncommitted test suite whose fixtures "
    "commit into scratch repos, call it through the repo's declared test runner (e.g. "
    "`./run-tests.py <path>`) rather than `bash <suite>`"
)


def get_prose_guidance(vendor: str) -> str:
    trailer = vendor_adapter.ATTRIBUTION_TRAILER_HINTS[vendor]
    return (
        "A prose-only call needs no evidence: the git guard's chain "
        "`git diff --cached --quiet && git add <paths> && git commit -m <message>`, or one plain "
        f"`git add [--] <paths>`, whose every path is a literal {' or '.join(suppression_patterns.PROSE_SUFFIXES)} "
        "file, with at least one -m or --message on the commit, no other option but -q, no pathspec "
        "after git commit, and no other separator, redirect, glob, $, backtick, backslash or #. "
        f"The git guard also needs a subject of at most 64 characters and {trailer} as the last -m"
    )



# Only the agent's file writes bind its run label: a Bash
# string or a Read can name any other run's files at will.
WRITE_TOOLS = {"Write", "Edit", "MultiEdit"}


def read_payload() -> dict | None:
    try:
        payload = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def is_possible_commit(command: str, cwd: str | None) -> bool:
    # The raw text includes heredoc bodies and quoted code, so
    # a script fed to any interpreter is screened with it.
    command = capture_calls.hide_capture_free_text(command)
    words = shell_words.get_command_words(command)
    if (
        command_screen.may_commit(hide_search_data_words(command), cwd)
        or words is None
        or command_screen.writes_program_input(words)
    ):
        return True

    # The words are the text after quote removal, so gi""t
    # com""mit reads as the git commit the shell runs.
    if command_screen.may_commit(hide_search_data_words(" ".join(words)), cwd):
        return True
    has_moved = command_screen.changes_directory(command, " ".join(words))
    placements = command_screen.get_script_placements(command, words, has_moved)
    return any(command_screen.names_commit_in_script(script, cwd, has_moved, place) for script, place in placements)


def hide_search_data_words(command: str) -> str:
    # A plain grep runs no program, so commit, env or export in
    # its words is data. Script text never gets this: perl reads
    # grep as code that can run anything.
    return command_screen.GREP_DATA_WORD.sub(" ", command) if is_plain_search(command) else command


def get_agent_transcript_path(payload: dict) -> Path | None:
    named_path = payload.get("agent_transcript_path")
    if isinstance(named_path, str) and named_path:
        return Path(named_path)

    # Claude Code keeps a subagent's transcript beside the
    # session's, at <session>/subagents/agent-<agent_id>.jsonl.
    session_path = payload.get("transcript_path")
    agent_id = payload.get("agent_id")
    if not isinstance(session_path, str) or not isinstance(agent_id, str):
        return None
    if not SAFE_AGENT_ID.fullmatch(agent_id):
        return None
    return Path(session_path).with_suffix("") / "subagents" / f"agent-{agent_id}.jsonl"


def get_written_label(block: dict) -> str | None:
    tool_input = block.get("input")
    is_file_write = block.get("type") == "tool_use" and block.get("name") in WRITE_TOOLS
    if not is_file_write or not isinstance(tool_input, dict):
        return None
    match = RUN_FILE_LABEL.search(str(tool_input.get("file_path", "")))
    return match.group(1) if match else None


def get_written_labels(records: list[dict]) -> list[str]:
    # The dispatch prompt's prose is not a tool call, so a
    # sibling or prior run's files named there never count.
    labels = {get_written_label(block) for block in report_files.iter_assistant_blocks(records)}
    return sorted(label for label in labels if label is not None)


def get_evidence_problem(evidence_path: Path, command: str, cwd: str | None) -> str | None:
    try:
        text = evidence_path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return f"{evidence_path} does not exist"
    except OSError as error:
        return f"{evidence_path} cannot be read ({error})"

    entries = evidence_entries.get_entries(text)
    if not any(entry[0] in evidence_entries.PROOF_KINDS for entry in entries):
        return f"{evidence_path} holds no {RED_HEADER} entry"
    attempt = evidence_entries.get_latest_attempt(entries)
    has_red = any(entry[0] == "RED" for entry in attempt)
    closing_green = evidence_entries.get_closing_green(entries)
    if closing_green is None and not has_red:
        return f"{evidence_path} holds no GREEN entry after its latest RED or NEVER-RED entry"

    now = datetime.now(timezone.utc)
    problems = (evidence_entries.get_entry_problem(evidence_path, entry, now) for entry in attempt)
    proof_problem = next((problem for problem in problems if problem is not None), None)
    entry_problem = proof_problem or evidence_entries.get_failing_green_problem(evidence_path, closing_green)
    if entry_problem is not None or has_red:
        return entry_problem
    return commit_paths.get_never_red_problem(evidence_path, command, cwd)


def print_deny(problem: str, vendor: str) -> None:
    reason = (
        f"{problem}. tdd-green-coder commits only after its evidence file holds a confirmed {RED_HEADER} entry, "
        f"with a non-zero `exit: <code>` line, or for a commit of test files only a {NEVER_RED_HEADER} "
        f"entry, followed by a confirmed {GREEN_HEADER} entry, appended as each run is read, "
        f"never reconstructed afterwards. {SCREEN_GUIDANCE}. {get_prose_guidance(vendor)}."
    )
    print_deny_reason(reason)


def print_deny_reason(reason: str) -> None:
    output = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
    print(json.dumps(output))


def get_label_problem(labels: list[str]) -> str | None:
    if not labels:
        return (
            "no Write or Edit of this run created its checklist or evidence file, so its run label "
            f"is unknown. Write {report_files.CHECKLIST_TEMPLATE} and append to "
            f"{report_files.EVIDENCE_TEMPLATE} under your run label first"
        )
    if len(labels) > 1:
        evidence_paths = ", ".join(EVIDENCE_PATH.format(label=label) for label in labels)
        return f"this run's file writes name {len(labels)} run labels ({evidence_paths}); one run owns one label"
    return None


def get_commit_problem(payload: dict, command: str) -> str | None:
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    if not is_possible_commit(command, cwd):
        return None
    if commit_paths.is_prose_only_call(command, cwd):
        return None
    problem = get_run_problem(payload, command, cwd)
    if problem is None:
        return None

    # A read-only call can trip a screen that reads as a commit,
    # so the deny names that screen first, before the evidence
    # it lacks.
    words = shell_words.get_command_words(command)
    has_bare_glob_part = words is not None and command_screen.names_bare_glob_part(words)
    note_checks = [
        (command_screen.BARE_GLOB_PART_NOTE, has_bare_glob_part),
        (CD_SCREEN_NOTE, command_screen.runs_unplaced_script(command)),
    ]
    notes = [note for note, applies in note_checks if applies]
    export_word = command_screen.get_environment_screen_word(
        hide_search_data_words(capture_calls.hide_capture_free_text(command))
    )
    if export_word is not None:
        notes.append(EXPORT_SCREEN_NOTE.format(word=export_word))
    return "; ".join([*notes, problem])


def get_run_records(payload: dict) -> list[dict]:
    # Codex names the subagent's own rollout as transcript_path,
    # per codex-rs/core/src/hook_runtime.rs.
    is_codex = vendor_adapter.vendor_of(payload) == vendor_adapter.VENDOR_CODEX
    named_path = payload.get("transcript_path")
    if is_codex:
        transcript_path = Path(named_path) if isinstance(named_path, str) and named_path else None
    else:
        transcript_path = get_agent_transcript_path(payload)
    records = report_files.read_transcript_records(str(transcript_path)) if transcript_path is not None else []
    return vendor_adapter.codex_records_as_claude(records) if is_codex else records


def get_run_labels(payload: dict, records: list[dict]) -> list[str]:
    if payload.get("agent_type") != red_proof.RED_VERIFIER_AGENT_TYPE:
        return get_written_labels(records)
    capture_words = [
        capture_calls.get_capture_words(window.command) or []
        for window in capture_calls.get_capture_windows(records).values()
    ]
    labels = {red_proof.get_capture_label(words) for words in capture_words}
    return sorted(label for label in labels if label is not None)


def get_run_problem(payload: dict, command: str, cwd: str | None) -> str | None:
    records = get_run_records(payload)
    labels = get_run_labels(payload, records)
    label_problem = get_label_problem(labels)
    if label_problem is not None:
        return label_problem

    evidence_path = Path(EVIDENCE_PATH.format(label=labels[0]))
    file_problem = get_evidence_problem(evidence_path, command, cwd) or evidence_entries.get_staleness_problem(
        evidence_path, records
    )
    if file_problem is not None:
        return file_problem
    vouched_logs = captured_evidence.get_vouched_red_logs(evidence_path, records, command, cwd)
    problem = (
        captured_evidence.get_stamp_problem(
            evidence_path, records, vendor=vendor_adapter.vendor_of(payload), vouched_logs=vouched_logs
        )
        or captured_evidence.get_raw_log_problem(evidence_path, records, vouched_logs)
        or captured_evidence.get_red_commit_problem(
            evidence_path,
            captured_evidence.get_red_captures(evidence_path, records, vouched_logs),
            command,
            cwd,
            payload.get("agent_type"),
        )
    )
    if problem is None and payload.get("agent_type") == red_proof.RED_VERIFIER_AGENT_TYPE:
        captured_evidence.record_verifier_stamped_red_pins(evidence_path, records)
    if problem is None and payload.get("agent_type") == report_files.AGENT_TYPE:
        return get_green_step_problem(evidence_path, records)
    return problem


def get_green_step_problem(evidence_path: Path, records: list[dict]) -> str | None:
    own_proof_kinds = {kind for kind, _digest in capture_calls.get_capture_windows(records)}
    if own_proof_kinds & set(evidence_entries.PROOF_KINDS):
        return (
            f"this run captured its own RED or NEVER-RED entry in {evidence_path}, but RED belongs to "
            f"{red_proof.RED_VERIFIER_AGENT_TYPE}: the GREEN step runs only after the verifier's RED commit "
            "and captures GREEN alone"
        )
    text = evidence_path.read_text(encoding="utf-8", errors="replace")
    if evidence_entries.get_closing_green(evidence_entries.get_entries(text)) is None:
        return (
            f"{evidence_path} holds no GREEN entry after its latest RED entry, and only "
            f"{red_proof.RED_VERIFIER_AGENT_TYPE} makes the RED commit; capture GREEN before committing"
        )
    return None


def is_gated_agent_call(payload: dict | None) -> TypeGuard[dict]:
    # A nested Explore's call can reach these agents' hooks, and
    # main never carries either agent_type.
    gated_agent_types = {report_files.AGENT_TYPE, red_proof.RED_VERIFIER_AGENT_TYPE}
    return payload is not None and payload.get("agent_type") in gated_agent_types


def is_file_edit_call(payload: dict | None) -> TypeGuard[dict]:
    tool_name = payload.get("tool_name") if payload is not None else None
    return is_gated_agent_call(payload) and (
        tool_name in FILE_EDIT_PATH_KEYS or tool_name == vendor_adapter.APPLY_PATCH_TOOL
    )


# Codex's apply_patch names its paths in the patch text.
def get_edited_paths(payload: dict) -> list[str]:
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        raise ValueError("a file edit call carries no tool_input object")
    if payload.get("tool_name") == vendor_adapter.APPLY_PATCH_TOOL:
        calls = vendor_adapter.parse_apply_patch(tool_input["command"])
        return [call_input["file_path"] for _, call_input in calls]
    path_key = FILE_EDIT_PATH_KEYS[payload["tool_name"]]
    return [tool_input[path_key]]


def writes_red_pin_store_or_is_unreadable(payload: dict) -> bool:
    try:
        cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
        return any(red_proof.writes_red_pin_store(path, cwd) for path in get_edited_paths(payload))
    except Exception:
        return True


def screen_file_edit_for_pin_store_only(payload: dict) -> int:
    if writes_red_pin_store_or_is_unreadable(payload):
        print_deny_reason(red_proof.RED_PIN_STORE_WRITE_PROBLEM)
    return 0


def get_tdd_green_coder_command(payload: dict | None) -> str | None:
    if not is_gated_agent_call(payload):
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    return command if isinstance(command, str) else None


def get_screened_problem(payload: dict, command: str) -> str | None:
    # A crash would exit non-zero, which reads as no decision
    # and lets the call run, so any failure here denies it.
    try:
        return get_commit_problem(payload, command)
    except Exception as error:
        return f"this hook failed ({type(error).__name__}: {error}), so the call is treated as a commit"


def main() -> int:
    payload = read_payload()
    if is_file_edit_call(payload):
        return screen_file_edit_for_pin_store_only(payload)
    command = get_tdd_green_coder_command(payload)
    if payload is None or command is None:
        return 0

    try:
        names_pin_store = red_proof.names_red_pin_store(command)
    except Exception:
        names_pin_store = True
    if names_pin_store:
        print_deny_reason(red_proof.RED_PIN_STORE_PROBLEM)
        return 0
    if capture_calls.runs_capture_in_pipe_or_chain(command):
        print_deny_reason(capture_calls.CAPTURE_IN_PIPE_OR_CHAIN_PROBLEM)
        return 0
    problem = get_screened_problem(payload, command)
    if problem is not None:
        print_deny(problem, vendor_adapter.vendor_of(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
