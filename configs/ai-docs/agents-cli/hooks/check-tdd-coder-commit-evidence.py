#!/usr/bin/env python3
# check-tdd-coder-commit-evidence.py - deny a tdd-coder Bash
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
# Before GREEN, a RED commit of tests plus stubs passes.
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
# Usage (tdd-coder frontmatter PreToolUse Bash hook):
#   check-tdd-coder-commit-evidence.py
#
# stdin: the PreToolUse hook payload, as JSON
# reads: the agent's own JSONL transcript, for the run label,
#   and /tmp/tdd-coder_evidences_<run-label>.txt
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
# tdd-coder's own preflight scripts never count.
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

import fnmatch
import importlib.util
import itertools
import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, NamedTuple, TypeGuard

HOOKS_DIR = Path(__file__).resolve().parent


def load_module(name: str, path: Path) -> ModuleType:
    # Hyphenated filenames cannot be named by a bare import.
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report_files = load_module("check_tdd_coder_report_files", HOOKS_DIR / "check-tdd-coder-report-files.py")
parse_shell_command = load_module("parse_shell_command", HOOKS_DIR / "lib" / "parse-shell-command.py")
suppression_patterns = load_module("suppression_patterns", HOOKS_DIR / "lib" / "suppression_patterns.py")
vendor_adapter = load_module("hook_vendor_adapter", HOOKS_DIR / "lib" / "hook_vendor_adapter.py")
plain_search = load_module("plain_search", HOOKS_DIR / "lib" / "plain_search.py")
stamp_lib = load_module("tdd_evidence_stamp", HOOKS_DIR / "lib" / "tdd_evidence_stamp.py")
staged_file_checks = load_module("staged_file_checks", HOOKS_DIR / "lib" / "staged_file_checks.py")
raw_log_checks = load_module("raw_log_checks", HOOKS_DIR / "lib" / "raw_log_checks.py")
if TYPE_CHECKING:
    from lib import per_layer_red_proof as red_proof
else:
    red_proof = load_module("per_layer_red_proof", HOOKS_DIR / "lib" / "per_layer_red_proof.py")
quoted_message_text = load_module("quoted_message_text", HOOKS_DIR / "lib" / "quoted_message_text.py")

FILE_EDIT_PATH_KEYS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}

# The script is trusted at the install path tdd-coder.md names
# and beside this hook, since a worktree runs its own copy.
CAPTURE_CALL = "~/.claude/scripts/capture-tdd-evidence.py"
CAPTURE_SCRIPTS = (HOOKS_DIR.parent / "scripts" / "capture-tdd-evidence.py", Path(CAPTURE_CALL).expanduser())
CAPTURE_GUIDANCE = (
    f"write each entry by running the test command through `{CAPTURE_CALL} --label <run-label> --kind RED "
    "-- '<command>'`, then `--kind GREEN`, as a Bash call of its own with nothing chained, piped or "
    "redirected after it, and leave the entry it appends unedited"
)
CODEX_CAPTURE_GUIDANCE = (
    ' In Codex, use `text(await tools.exec_command({cmd:"...",yield_time_ms:1000}));` for the capture. '
    'If it returns a process session ID, repeat `text(await tools.write_stdin({session_id:<id>,chars:"",'
    'yield_time_ms:1000}));` by itself until the capture exits and the stamp has printed. '
    'If Codex yields an outer cell ID, restart the evidence run with short polls.'
)
BACKGROUND_CAPTURE_NOTE = (
    f"a `{CAPTURE_CALL}` call in this run used run_in_background, whose result returns before the run "
    "ends, so its evidence-stamp line never reached this transcript; rerun that capture in the foreground, "
    "then "
)
CAPTURE_SCRIPT_NAME = Path(CAPTURE_CALL).name
CAPTURE_CHAIN_OPERATORS = {"|", "|&", "||", "&&", ";", ";;", "&"}
CAPTURE_COMMAND_STARTS = {*CAPTURE_CHAIN_OPERATORS, "(", "{"}
NEWLINE_AS_CHAIN_SEPARATOR = " ; "
CAPTURE_IN_PIPE_OR_CHAIN_PROBLEM = (
    f"this call runs {CAPTURE_SCRIPT_NAME} inside a pipe or a ;, &&, || or & chain, so the exit code and "
    "output you read belong to the pipe or chain, not to the test run, and the entry it appends would "
    f"block every commit on this run label; run {CAPTURE_SCRIPT_NAME} as a Bash call of its own, with "
    f"nothing piped or chained after it: `{CAPTURE_CALL} --label <run-label> --kind RED --log "
    "/absolute/red.txt -- '<command>'`. It already prints only the output tail, so it needs no "
    "`| tail`; read the full output from its --log file afterwards. A redirect such as `> file 2>&1` "
    "is not denied, but it hides the evidence-stamp line the commit check reads from this transcript"
)
SHELL_OPERATOR = re.compile(r"^[();<>|&]+$")
PLAIN_WORD = r"(?:[A-Za-z0-9_./=:,@%+~-]|'[^'\n]*')+"
PLAIN_CAPTURE_CALL = re.compile(rf"(?:cd +{PLAIN_WORD} +&& +)?{PLAIN_WORD}(?: +{PLAIN_WORD})*")
CAPTURE_CALL_WORD = re.compile(rf"&&|{PLAIN_WORD}")
CAPTURE_FREE_TEXT_OPTIONS = ("--reason", "--note")
CAPTURE_ATTACHED_FREE_TEXT_PREFIXES = tuple(f"{option}=" for option in CAPTURE_FREE_TEXT_OPTIONS)
HIDDEN_FREE_TEXT = "''"
STAMP_LINE = re.compile(r"^evidence-stamp: (NEVER-RED|RED|GREEN) ([0-9a-f]{64})$")

EVIDENCE_PATH = "/tmp/tdd-coder_evidences_{label}.txt"
RED_HEADER = "=== RED <timestamp> ==="
NEVER_RED_HEADER = "=== NEVER-RED <timestamp> <reason> ==="
GREEN_HEADER = "=== GREEN <timestamp> ==="

# Labels are plain tokens, so a test source's f-string such as
# {RUN_LABEL} or a * glob never reads as a run label.
RUN_FILE_LABEL = re.compile(r"/tmp/tdd-coder_(?:substeps|evidences)_([A-Za-z0-9._-]+?)\.(?:md|txt)\b")
ENTRY_HEADER = re.compile(r"^=== (NEVER-RED|RED|GREEN)\b[^\n]*", re.MULTILINE)
PROOF_KINDS = ("RED", "NEVER-RED")

# A failing run is the only proof a RED entry records, so its
# body must carry the exit code the run returned.
EXIT_LINE = re.compile(r"^exit(?: code)?:[ \t]*(-?\d+)[ \t]*$", re.MULTILINE | re.IGNORECASE)

LOG_OPTION = "--log"
ATTACHED_LOG_PREFIX = "--log="

# The capture script dates its header in whole seconds and
# writes the log just after, so the log can read up to a
# second newer than the header.
HEADER_CLOCK_SLACK_SECONDS = 2


class RedOutputRunner(NamedTuple):
    # Patterns are searched line by line (re.MULTILINE).
    name: str
    signature: str
    intent: str
    disqualifiers: tuple[tuple[str, str], ...]


IMPORT_ERROR = "import or module-not-found error"
SYNTAX_ERROR = "syntax error"
COMPILE_ERROR = "compile or typecheck error"
NOT_IMPLEMENTED_THROW = "not-implemented throw"
NOT_IMPLEMENTED_LINE = r"^\s*(?:[\w.]*(?:Error|Exception): )?not implemented\b"
PYTEST_ERROR_LINE = r"^(?:E\s+|(?:ERROR|FAILED) \S+ - )"

# A shell names the script and line before its own error, which
# keeps a test's quoted expectation text from matching.
SHELL_ERROR_LINE = r"^\s*\S+: line \d+: "

RED_OUTPUT_RUNNERS = (
    RedOutputRunner(
        name="pytest",
        signature=r"^=+ .*\b(?:failed|passed|errors?)\b.* in [\d.]+s\b.*=+$",
        intent=r"^E\s+(?:AssertionError\b|assert\s)|^FAILED \S+ - (?:AssertionError\b|assert\s)",
        disqualifiers=(
            (IMPORT_ERROR, PYTEST_ERROR_LINE + r"(?:ModuleNotFoundError|ImportError)\b"),
            (SYNTAX_ERROR, PYTEST_ERROR_LINE + r"(?:SyntaxError|IndentationError)\b"),
            (NOT_IMPLEMENTED_THROW, PYTEST_ERROR_LINE + r"NotImplementedError\b"),
            ("test collection or setup error", r"^_+ ERROR (?:collecting|at (?:setup|teardown) of) "),
        ),
    ),
    RedOutputRunner(
        name="vitest",
        signature=r"^\s*Test Files\s+\d+",
        intent=r"AssertionError: expected\b|^\s*- Expected\b|^\s*\+ Received\b",
        disqualifiers=(
            (COMPILE_ERROR, r"\berror TS\d+|\bTypeCheckError\b"),
            (IMPORT_ERROR, r"Failed to load url\b|Failed to resolve import\b|Cannot find (?:module|package)\b|ERR_MODULE_NOT_FOUND"),
            (SYNTAX_ERROR, r"\bSyntaxError:|Transform failed\b"),
            (NOT_IMPLEMENTED_THROW, NOT_IMPLEMENTED_LINE),
        ),
    ),
    RedOutputRunner(
        name="jest",
        signature=r"^Tests:\s+(?:\d+ \w+, )*\d+ (?:failed|passed|total)",
        intent=r"^\s*Expected\b.*:|^\s*Received\b.*:|\bexpect\(",
        disqualifiers=(
            (COMPILE_ERROR, r"\berror TS\d+"),
            (IMPORT_ERROR, r"Cannot find module\b|ERR_MODULE_NOT_FOUND"),
            (SYNTAX_ERROR, r"^\s*SyntaxError:"),
            (NOT_IMPLEMENTED_THROW, NOT_IMPLEMENTED_LINE),
            ("test suite that failed to load", r"Test suite failed to run\b"),
        ),
    ),
    RedOutputRunner(
        name="go test",
        signature=r"^--- FAIL: |^FAIL\s+\S+\s+[\d.]+s$|^FAIL\s+\S+ \[(?:build|setup) failed\]$",
        intent=r"^\s+\S+_test\.go:\d+: ",
        disqualifiers=(
            (IMPORT_ERROR, r"no required module provides package\b|cannot find package\b|\[setup failed\]"),
            (SYNTAX_ERROR, r"\bsyntax error\b"),
            (COMPILE_ERROR, r"\[build failed\]|\.go:\d+:\d+: "),
            (f"{NOT_IMPLEMENTED_THROW} or panic", r"^panic: "),
        ),
    ),
    RedOutputRunner(
        name="node:test",
        signature=r"^# fail \d+|^ℹ fail \d+",
        intent=r"\bAssertionError\b|\bERR_ASSERTION\b",
        disqualifiers=(
            (IMPORT_ERROR, r"ERR_MODULE_NOT_FOUND|Cannot find module\b"),
            (SYNTAX_ERROR, r"\bSyntaxError:"),
            (NOT_IMPLEMENTED_THROW, NOT_IMPLEMENTED_LINE),
        ),
    ),
    RedOutputRunner(
        name="bats",
        signature=r"^#?\s+\(in test file \S+\.bats, line \d+\)|^\d+ tests?, \d+ failures?",
        intent=r"`.+' failed$|^\s*-- .+ --$",
        disqualifiers=(
            (IMPORT_ERROR, SHELL_ERROR_LINE + r"(?:.*: )?command not found"),
            (SYNTAX_ERROR, SHELL_ERROR_LINE + r"syntax error"),
        ),
    ),
    RedOutputRunner(
        name="bash suite",
        signature=r"^\d+ passed, \d+ failed$",
        intent=r"^not ok - .+\n\s+expected: .*\n\s+actual:",
        disqualifiers=(
            (IMPORT_ERROR, SHELL_ERROR_LINE + r"(?:.*: )?command not found"),
            (SYNTAX_ERROR, SHELL_ERROR_LINE + r"syntax error"),
        ),
    ),
)

# The `date` default output, e.g. `Mon Nov 16 11:18:55 -03
# 2026`, or an ISO 8601 time such as 2026-11-16T14:10:30Z.
DATE_OUTPUT_STAMP = re.compile(r"\b[A-Z][a-z]{2} ([A-Z][a-z]{2}) +(\d{1,2}) (\d{2}:\d{2}:\d{2}) (\S+) (\d{4})\b")
ISO_STAMP = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}(?::?\d{2})?)?(?![\w:.])")
UTC_ZONE_NAMES = frozenset({"UTC", "GMT", "Z"})
NUMERIC_ZONE = re.compile(r"([+-]\d{2}):?(\d{2})?")
EXAMPLE_DATE_OUTPUT = "Mon Nov 16 11:18:55 -03 2026"

# A NEVER-RED entry covers only test files, named the way the
# common runners discover them.
TEST_DIRECTORY_NAMES = frozenset({"tests", "test", "__tests__"})
TEST_STEM_PREFIXES = ("test_", "test-")
TEST_STEM_SUFFIXES = ("_test", ".test", ".spec")
SAFE_AGENT_ID = re.compile(r"[A-Za-z0-9_-]+")

# A path such as check-tdd-coder-commit-evidence.test.py is
# not the word, so Verification itself is never screened out.
COMMIT_WORD = re.compile(r"(?<![\w./-])commit(?:-tree)?(?![\w./-])", re.IGNORECASE)
GIT_TIMEOUT_SECONDS = 3

# git ignores an alias that hides a built-in, except for a
# deprecated one, so none of these built-ins can be made to
# run commit. Any other subcommand or option, an alias
# included, is a possible commit, as is any GIT_* variable.
NO_COMMIT_GIT_SUBCOMMANDS = frozenset({"status", "diff", "log", "show", "restore", "checkout", "worktree"})
GIT_WORD = re.compile(r"(?<![\w.-])git(?![\w./-])", re.IGNORECASE)

# The name must end its shell word: a quote, backslash or $
# after it splices on more, so diff"tool" runs difftool.
NO_COMMIT_GIT_CALL = re.compile(rf"[ \t]+(?:{'|'.join(sorted(NO_COMMIT_GIT_SUBCOMMANDS))})(?=[\s;&|()<>]|$)")

# A read in another repo runs that repo's config, so only a
# plain path - no quote, $ or ~ - is read and screened, and
# its aliases count as programs there.
#
# Its hooksPath is judged like any repo's: only the default
# dir passes, unless the call holds lone reads only (below).
PLAIN_DIRECTORY = r"[\w.+/][\w.+/-]*"
READ_ONLY_DIR_CALL = re.compile(rf"[ \t]+-C[ \t]+({PLAIN_DIRECTORY})[ \t]+(?:status|diff|log|show)(?=[\s;&|()<>]|$)")
DIR_CALL_PROGRAM_KEY = re.compile(r"alias\.(?:status|diff|log|show|worktree)", re.IGNORECASE)

WORKTREE_CALL_WITH_ARGUMENTS = re.compile(rf"[ \t]+(?:-C[ \t]+({PLAIN_DIRECTORY})[ \t]+)?worktree(?=[\s;&|()<>]|$)([^;&|()<>\n]*)")
WORKTREE_UNSCANNABLE_CHARACTERS = "'\"\\$`~#*?[{"
WORKTREE_ADD_SUBCOMMAND = "add"
WORKTREE_ADD_WORDS = ["worktree", WORKTREE_ADD_SUBCOMMAND]
WORKTREE_LIST_SUBCOMMAND = "list"
GIT_PROGRAM = "git"
PARENT_DIRECTORY = ".."

ALLOWED_WORKTREE_ADD_FLAGS = frozenset({"--detach", "--no-checkout", "--quiet", "-q"})
ALLOWED_WORKTREE_ADD_BRANCH_OPTIONS = frozenset({"-b", "-B"})
MAX_WORKTREE_ADD_OPERANDS = 2
DEFAULT_WORKTREE_DIRECTORY = "."
HOOKS_PATH_KEY = "core.hookspath"

# A call made only of git reads plants no hook, so its repo
# needs no default hooks dir: it runs only the hooks a read
# can fire.
#
# git 2.55 showed status and diff refresh a stale index stat,
# writing the index and firing post-index-change; log and
# show fired no hook.
#
# worktree add checks out the new tree, writes its index and
# updates refs, per githooks(5).
LONE_READ_SUBCOMMANDS = frozenset({"status", "diff", "log", "show"})
INDEX_CHANGE_HOOK = "post-index-change"
WORKTREE_SUBCOMMAND = "worktree"
FIRED_HOOKS = {
    "status": frozenset({INDEX_CHANGE_HOOK}),
    "diff": frozenset({INDEX_CHANGE_HOOK}),
    "restore": frozenset({INDEX_CHANGE_HOOK}),
    WORKTREE_SUBCOMMAND: frozenset({"post-checkout", "reference-transaction", INDEX_CHANGE_HOOK}),
}

# --output names a file the read writes; git rejects a
# shortened --outp, so this prefix covers every spelling.
OUTPUT_OPTION_PREFIX = "--output"
LONE_READ_UNREADABLE_CHARACTERS = "#\\\n"

# A name already exported hands any new value to every later
# program, as GIT_* names do to git and IFS does to the
# shell's own word splitting.
#
# So any write to one - NAME=, +=, read, unset - is a
# possible commit. Only a $NAME or ${NAME...} read passes.
#
# zsh exports _ too, but the shell rewrites it after every
# command, so a write to it never reaches a later git. Left
# in, it would deny any Python that unpacks into _.
SHELL_REWRITTEN_NAMES = frozenset({"_"})
EXPORTED_NAMES = sorted(
    (
        name
        for name in os.environ
        if re.fullmatch(r"[A-Za-z_]\w*", name) and name not in SHELL_REWRITTEN_NAMES
    ),
    key=len,
    reverse=True,
)
GIT_ENVIRONMENT_NAMES = "|".join([r"GIT_\w*", "IFS", *EXPORTED_NAMES])
GIT_ENVIRONMENT_READ = re.compile(
    rf"\$(?:{GIT_ENVIRONMENT_NAMES})(?!\w)|\$\{{[#!]?(?:{GIT_ENVIRONMENT_NAMES})(?!\w)(?!:{{0,2}}=)"
)

# zsh ties its path array to PATH, so path+=(dir) sets PATH.
GIT_ENVIRONMENT_NAME = re.compile(
    rf"(?<!\w)(?:{GIT_ENVIRONMENT_NAMES})(?!\w)|(?<![\w.$-])path(?:\[[^\]]*\])?\+?="
)

# These export a value to every later program, whatever name
# they write, so a planted LD_PRELOAD or PYTHONPATH reaches a
# trusted script. zsh ignores case and _ in option names.
EXPORTER_COMMAND_WORD = r"(?<![\w./:-])(?:env|export)(?![\w./:-])"
ENVIRONMENT_EXPORTER = re.compile(
    EXPORTER_COMMAND_WORD
    + r"|(?<![\w./-])(?:declare|typeset|local|readonly)[ \t][^;&|\n]*?(?<=[ \t])-\w*x"
    r"|(?<![\w./-])set[ \t]+-\w*a|allexport",
    re.IGNORECASE,
)

# Words a plain grep reads as its pattern, never as a call.
GREP_DATA_WORD = re.compile(rf"{COMMIT_WORD.pattern}|{EXPORTER_COMMAND_WORD}", re.IGNORECASE)

# git-commit and git-commit-tree also run as dashed binaries
# in git's exec path, so any name reaching for them counts.
DASHED_COMMIT_BINARY = re.compile(r"git-commit|git-core|exec[-_]path", re.IGNORECASE)

# Each key names a program git runs by itself, even under a
# listed subcommand, so a planted one can run commit.
CONFIG_PROGRAM_KEY = re.compile(
    r"core\.fsmonitor|core\.pager|pager\..+|diff\.external"
    r"|diff\..+\.(?:textconv|command)|filter\..+\.(?:smudge|clean|process)"
    r"|gpg\.(?:.+\.)?program|merge\..+\.driver|interactive\.difffilter"
    r"|include\.path|includeif\..+\.path|trailer\..+\.(?:cmd|command)|hook\..+\.command",
    re.IGNORECASE,
)
SAMPLE_HOOK_SUFFIX = ".sample"

# The program check reads the payload's cwd, so a git call
# after a directory change runs where it never looked.
DIRECTORY_CHANGE = re.compile(r"(?<![\w./-])(?:cd|pushd|popd|chdir)(?![\w./-])")

# Only a plain absolute path - no quote, $, ~ or .. part,
# since zsh's cd reads .. by name, not through links - lets a
# relative script after it resolve where it really runs.
LITERAL_CD = re.compile(r"cd[ \t]+(/[\w.+/-]*)[ \t]+&&[ \t]")
CD_TARGET_ENDS = {"&&", "|"}

# The program check runs before the call, so a call that
# writes git's config or hooks files plants a program its own
# git call, or a trusted script's, then runs.
GIT_CONFIG_FILE = re.compile(
    r"(?<![\w-])\.git(?![\w-])|gitconfig|gitattributes|/git/(?:config|attributes)", re.IGNORECASE
)

# A glob, a brace list, or an expansion spliced onto literal
# text can still spell one of these path parts when it runs.
GIT_CONFIG_PARTS = (".git", ".gitconfig", ".gitattributes", "gitconfig", "gitattributes")
GIT_CONFIG_PART_PAIRS = (("git", "config"), ("git", "attributes"))
EXPANSION = re.compile(r"\$\{[^}]*\}|\$\w+|\$.?|`")
BRACE_LIST = re.compile(r"\{[^}]*\}")

# The shell expands a brace group with a comma into its
# alternatives and one with .. into a sequence, which can run
# from f to h through g, so it reads as a wildcard.
#
# A group with neither stays literal text, as a jq object
# filter {field:.path} does, unless the call fills it in at
# run time.
#
# Past the variant cap every group reads as a wildcard again,
# so a word built to outgrow the expansion fails closed.
INNERMOST_BRACE_GROUP = re.compile(r"(?<!\$)\{([^{}]*)\}")
BRACE_VARIANT_LIMIT = 64
LITERAL_BRACE_GROUP = "\x02{body}\x03"
WILDCARD_BRACE_GROUP = "*"

# These fill a {} or {name} placeholder with a whole input
# line, which can hold a /, so with any of them in the call a
# literal group is a fill that can spell a .git path alone.
#
# xargs joins them only when it sets a replace string, since
# without one it appends each line and leaves {} as written.
#
# zsh's BRACE_CCL option expands {gx} letter by letter, so
# under it a literal group is a wildcard.
PLACEHOLDER_FILL = "\x01"
PLACEHOLDER_PROGRAMS = frozenset({"parallel", "fd", "fdfind"})
PLACEHOLDER_OPTIONS = frozenset({"-exec", "-execdir", "-ok", "-okdir"})
PER_CHARACTER_BRACE_OPTION = "braceccl"

# Globs skip dot names by default, but zsh's *(D) qualifier
# and the globdots or dotglob options let them match .git.
BARE_GLOB_PART_START = ("*", "?")
BARE_GLOB_PART_NOTE = (
    "in this call, a path part starting with a bare * or ? can expand to a .git dir under zsh's "
    "*(D) qualifier or a dot-glob shell option, which the screen counts as a possible commit; "
    "anchor it to the dirs you mean, as in `2*/` or a literal dir name"
)

# A newline ends a command just as ; does, so a heredoc's
# closing delimiter line reads as its own command.
SHELL_PUNCTUATION = "();<>|&\n"
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")

# These names only pick a locale, time zone or color, and a
# value without quotes, $, ` or globs cannot run code. Any
# other name is a hazard: PERL5OPT=-M<module> runs code in
# shasum, a perl script.
HARMLESS_ASSIGNMENT = r"(?:LC_[A-Z]+|LANG|LANGUAGE|TZ|NO_COLOR|COLUMNS)=[\w.@:+/-]*"
HARMLESS_ASSIGNMENT_WORD = re.compile(HARMLESS_ASSIGNMENT)
HARMLESS_ASSIGNMENT_TEXT = re.compile(rf"(?<![\w$]){HARMLESS_ASSIGNMENT}(?=[ \t\n;&|)]|$)")

UPPERCASE_PLAIN_ASSIGNMENT_WORD = re.compile(r"[A-Z_][A-Z0-9_]*=[\w.@:+/-]*")
SHELL_COMMAND_LOOKUP_VARIABLE_NAMES = {"PATH", "EXECIGNORE", "BASH_ALIASES", "BASH_CMDS", "FPATH"}

# Backslash-escaped forms inside a backtick body run as the
# plain ones once the outer backticks are read.
BACKTICK_ESCAPE = re.compile(r"\\([\\`$])")
COMMAND_SUBSTITUTION_START = "$("
ANSI_C_QUOTE_START = "$'"

# $$ is the shell's process id. bash reads a ' after it as a
# plain single quote, zsh as a $'...' string, so the scan fails
# closed on $$'.
PROCESS_ID_EXPANSION = "$$"
PROCESS_ID_BEFORE_QUOTE = "$$'"

# A # after the ) of $( ) sits mid-word, while one after the )
# of a subshell starts a comment, so the scan fails closed on
# any )#.
PAREN_BEFORE_HASH = ")#"

# A # inside ${ } after a blank starts no comment, but the
# comment check would read one, so the scan fails closed there.
PARAMETER_EXPANSION_START = "${"

# A ) inside ${...}, a here-document or a case pattern does not
# close $( ), but the paren count reads it as the close, so a
# body holding one is never screened as split.
UNCOUNTED_PAREN_CONSTRUCT = re.compile(r"\$\{|<<|(?<![\w-])case(?![\w-])")
WORD_START_PRECEDERS = " \t" + "();<>|&\n"

# An interpreter runs its first operand as a script; . and
# source only do so where a command starts.
INTERPRETER = re.compile(r"(sh|bash|zsh|dash|ksh|fish|csh|tcsh|mksh|yash|busybox|python|perl|ruby|node)[0-9.]*")
SOURCING_COMMANDS = {".", "source"}
INLINE_CODE_LETTERS = {"python": "cm", "perl": "eE", "ruby": "e", "node": "ep", "busybox": ""}
SHELL_CODE_LETTERS = "c"
INLINE_CODE_OPTIONS = ("--eval", "--print", "--command")

# These never shell-split or glob their own source, so a
# script they run gets only the raw-text screen: its {} dict
# or * product is no wildcard. A path-qualified name may be a
# wrapper that hands the file to sh, so only a bare name counts.
#
# perl is left out: it hands a script whose #! line does not
# name perl to that line's program, sh included
# (https://perldoc.perl.org/perlrun).
#
# ruby stays: on a #! line without "ruby" it searches for a
# later ruby one or fails, and never runs that program
# (load_file_internal in
# https://github.com/ruby/ruby/blob/master/ruby.c).
NON_SHELL_INTERPRETERS = frozenset({"python", "ruby", "node"})


class NonShellScript(str):
    """A script operand a bare non-shell interpreter runs."""

# Reading a value as the script only over-denies, while
# skipping a script as a value lets it pass unread, so each
# interpreter skips only the values it really takes.
OPTIONS_TAKING_A_VALUE = {
    "python": {"-W", "-X"},
    "ruby": {"-I", "-r"},
    "node": {"-r", "--require"},
    "perl": set(),
    "busybox": set(),
}
SHELL_OPTIONS_TAKING_A_VALUE = {"-o", "+o", "-O", "+O"}
HEREDOC = "<<"
SCRIPT_FROM_STDIN = object()

# A lone - is no option: it names stdin as the script, so the
# words after it are that script's arguments.
STDIN_SCRIPT_OPERAND = "-"
NO_SCRIPT = object()
BINARY_PROBE_BYTES = 8192

# find runs the word after these actions as a program, xargs
# its first operand, and rg the value of
# plain_search.RG_PROGRAM_OPTION.
#
# The -dir actions run it in each found dir, so a relative
# path there resolves nowhere the screen can read.
FIND_PROGRAM_ACTIONS = frozenset({"-exec", "-ok", "-execdir", "-okdir"})
FIND_DIR_ACTIONS = frozenset({"-execdir", "-okdir"})
UNRESOLVED_PROGRAM = object()

# Skipping a word that is the program lets it pass unread, so
# only options that always take a value skip one: never GNU's
# -e, -i or -l, whose value can only be attached.
XARGS_VALUE_LETTERS = "EIJLnPRSsad"

# xargs fills these replace strings with each input line: -I
# and -J take theirs attached or as the next word, GNU's -i and
# --replace only attached, and with none they mean {}.
XARGS_REPLACE_LETTERS = "IJ"
XARGS_ATTACHED_REPLACE_LETTER = "i"
XARGS_REPLACE_LONG_OPTION = "--replace"
XARGS_DEFAULT_REPLACE_STRING = "{}"
MIN_PLACEABLE_REPLACE_STRING_LENGTH = 2

# An expansion where xargs reads its options can set any
# replace string, so it stands for one too short to place.
XARGS_EXPANDED_REPLACE_STRING = ""

# GNU xargs' longopts table: --eof, --replace and --max-lines
# take a value only after =, like their short -e, -i and -l.
XARGS_LONG_OPTIONS_TAKING_A_VALUE = frozenset(
    {"--arg-file", "--delimiter", "--max-args", "--max-chars", "--max-procs", "--process-slot-var"}
)
XARGS_LONG_OPTIONS_WITHOUT_A_SEPARATE_VALUE = frozenset(
    {
        "--null",
        "--eof",
        "--replace",
        "--max-lines",
        "--open-tty",
        "--interactive",
        "--no-run-if-empty",
        "--verbose",
        "--show-limits",
        "--exit",
        "--version",
        "--help",
    }
)
END_OF_OPTIONS = "--"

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

# A prose-only call skips the evidence check, so it allows
# only words whose meaning the screen can read off the text,
# in a shape check-git-commands.py also lets run.
PROSE_MESSAGE_OPTIONS = frozenset({"-m", "--message"})
ATTACHED_MESSAGE_PREFIX = "--message="
PROSE_COMMIT_FLAGS = frozenset({"-q"})
END_OF_OPTIONS = "--"
CHAIN_TEXT = " && "

# git diff --cached --quiet exits 1 when anything is staged,
# which stops the chain, so its commit holds only the paths
# its git add names.
EMPTY_INDEX_CHECK = ["git", "diff", "--cached", "--quiet"]
DIRECTORY_OPTION = "-C"

# git restore's two spellings of "write only the index".
UNSTAGE_OPTIONS = frozenset({"--staged", "-S"})

# A glob, brace list, tilde or expansion can turn into other
# paths when the shell runs it, and a # can hide the rest of
# a line from the word split but not from the shell.
UNREADABLE_WORD = re.compile(r"[*?\[\]{}~$`\\]")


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


def remove_comments(text: str) -> str | None:
    # shlex reads a # inside a word, as in a#b or ${#x}, as a
    # comment and drops the words after it, so only the comments
    # the shell scan finds are cut.
    comments: list[int] = []
    if scan_shell_text(text, 0, [], closes_paren=False, comments=comments) is None:
        return None
    pieces, start = [], 0
    for comment in comments:
        pieces.append(text[start:comment])
        newline = text.find("\n", comment)
        start = len(text) if newline == -1 else newline
    return "".join(pieces) + text[start:]


def get_shell_words(text: str) -> list[str] | None:
    uncommented = remove_comments(text)
    if uncommented is None:
        return None
    lexer = shlex.shlex(uncommented, posix=True, punctuation_chars=SHELL_PUNCTUATION)
    lexer.commenters = ""
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return None


def run_git(cwd: str | None, *arguments: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            ["git", *arguments], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def sits_in_superproject_git_dir(repo: str | None, common_dir: Path) -> bool:
    # A submodule keeps its git dir at
    # <super>/.git/modules/<name>, so only a git dir under
    # the superproject's own .git passes.
    superproject = run_git(repo, "rev-parse", "--show-superproject-working-tree")
    if superproject is None or superproject.returncode != 0 or superproject.stdout.strip() == "":
        return False
    super_root = superproject.stdout.removesuffix("\n")
    super_common = run_git(super_root, "rev-parse", "--git-common-dir")
    if super_common is None or super_common.returncode != 0:
        return False
    super_git_dir = (Path(super_root) / super_common.stdout.removesuffix("\n")).resolve()
    return super_git_dir.name == ".git" and common_dir.is_relative_to(super_git_dir / "modules")


def has_dot_git_dir(repo: str | None) -> bool:
    # A non-repo or bare dir turns into a repo when a call
    # writes config, HEAD, objects and refs, none named .git.
    common = run_git(repo, "rev-parse", "--git-common-dir")
    if common is None or common.returncode != 0:
        return False
    common_dir = (Path(repo or Path.cwd()) / common.stdout.removesuffix("\n")).resolve()
    return common_dir.name == ".git" or sits_in_superproject_git_dir(repo, common_dir)


def reads_in_safe_repo(text: str, end: int, cwd: str | None) -> bool:
    match = READ_ONLY_DIR_CALL.match(text, end)
    if match is None:
        return False
    repo = str(Path(cwd or Path.cwd()) / match.group(1))
    entries = get_config_entries(repo)
    if entries is None or not has_dot_git_dir(repo):
        return False
    elif runs_configured_program(repo) and not runs_only_hook_free_reads(text, cwd):
        return False
    return not any(DIR_CALL_PROGRAM_KEY.fullmatch(key) for key, _ in entries)


def is_no_commit_call(text: str, end: int, cwd: str | None) -> bool:
    worktree = WORKTREE_CALL_WITH_ARGUMENTS.match(text, end)
    if worktree is None:
        return NO_COMMIT_GIT_CALL.match(text, end) is not None or reads_in_safe_repo(text, end, cwd)
    words = get_scannable_worktree_words(worktree.group(2))
    if words is None:
        return False
    elif words[:1] == [WORKTREE_LIST_SUBCOMMAND]:
        return NO_COMMIT_GIT_CALL.match(text, end) is not None or reads_in_safe_repo(text, end, cwd)
    elif words[:1] != [WORKTREE_ADD_SUBCOMMAND] or not has_no_earlier_step_before_git(text, end):
        return False
    repo = Path(cwd or Path.cwd()) / (worktree.group(1) or DEFAULT_WORKTREE_DIRECTORY)
    return adds_worktree_safely(str(repo), words[1:])


def has_no_earlier_step_before_git(text: str, git_end_offset: int) -> bool:
    return text[:git_end_offset].strip().lower() == GIT_PROGRAM


def get_scannable_worktree_words(arguments: str) -> list[str] | None:
    has_unscannable = any(character in arguments for character in WORKTREE_UNSCANNABLE_CHARACTERS)
    return None if has_unscannable else arguments.split()


def get_allowed_worktree_add_target_or_none(arguments: list[str]) -> str | None:
    operands = []
    words = iter(arguments)
    for word in words:
        if word in ALLOWED_WORKTREE_ADD_BRANCH_OPTIONS:
            branch = next(words, None)
            if branch is None or branch.startswith("-"):
                return None
        elif word in ALLOWED_WORKTREE_ADD_FLAGS:
            continue
        elif word.startswith("-"):
            return None
        else:
            operands.append(word)
    has_operands = 0 < len(operands) <= MAX_WORKTREE_ADD_OPERANDS
    return operands[0] if has_operands and re.fullmatch(PLAIN_DIRECTORY, operands[0]) else None


def has_unreadable_git_answer(*answers: subprocess.CompletedProcess | None) -> bool:
    return any(answer is None or answer.returncode != 0 for answer in answers)


def places_tree_in_git_or_hooks_dir_or_unreadable(repo: str, target: str) -> bool:
    common = run_git(repo, "rev-parse", "--git-common-dir")
    hooks = run_git(repo, "rev-parse", "--git-path", "hooks")
    if common is None or hooks is None or has_unreadable_git_answer(common, hooks):
        return True
    tree = (Path(repo) / target).resolve()
    git_dirs = [(Path(repo) / answer.stdout.removesuffix("\n")).resolve() for answer in (common, hooks)]
    return any(tree.is_relative_to(git_dir) for git_dir in git_dirs)


def passes_through_link(repo: str, target: str) -> bool:
    path = Path(repo).resolve()
    for part in Path(target).parts:
        path = path.parent if part == PARENT_DIRECTORY else path / part
        if path.is_symlink():
            return True
    return False


def adds_worktree_safely(repo: str, arguments: list[str]) -> bool:
    target = get_allowed_worktree_add_target_or_none(arguments)
    if target is None or passes_through_link(repo, target) or fires_program_in_repo(repo, WORKTREE_SUBCOMMAND):
        return False
    return not places_tree_in_git_or_hooks_dir_or_unreadable(repo, target)


def runs_other_git_subcommand(text: str, cwd: str | None) -> bool:
    # A git word followed by anything but blanks and a listed
    # subcommand - an option, a quote, nothing - may commit.
    git_ends = (match.end() for match in GIT_WORD.finditer(text))
    has_other_call = not all(is_no_commit_call(text, end, cwd) for end in git_ends)
    return (has_other_call and not is_plain_search(text)) or sets_git_environment(text)


def is_plain_search(text: str) -> bool:
    # grep, and rg without a program option, runs no program,
    # so a git word in its arguments is data.
    #
    # One simple command only: no separator, redirect,
    # substitution, variable or comment that could start another
    # call.
    #
    # The raw text is read, since the words drop a comment and
    # its newline; a quoted # or ; in a pattern is denied.
    words = get_command_words(text)
    if not plain_search.is_plain_search(words):
        return False
    return not any(character in SHELL_PUNCTUATION + "#$`" for character in text)


def get_environment_screen_word(text: str) -> str | None:
    unread = HARMLESS_ASSIGNMENT_TEXT.sub("", GIT_ENVIRONMENT_READ.sub("", text))
    match = ENVIRONMENT_EXPORTER.search(text.replace("_", "")) or GIT_ENVIRONMENT_NAME.search(unread)
    return match.group() if match is not None else None


def sets_git_environment(text: str) -> bool:
    return get_environment_screen_word(text) is not None


def names_commit(text: str, cwd: str | None) -> bool:
    has_commit_name = COMMIT_WORD.search(text) or DASHED_COMMIT_BINARY.search(text)
    return has_commit_name is not None or runs_other_git_subcommand(text, cwd)


def get_active_hook_names(hooks_dir: Path) -> set[str] | None:
    # Lowercased, since macOS finds post-index-change under any
    # case. None when the dir cannot be listed: unknown hooks.
    try:
        entries = list(hooks_dir.iterdir())
    except FileNotFoundError:
        return set()
    except OSError:
        return None
    return {
        entry.name.lower()
        for entry in entries
        if entry.is_file() and not entry.name.endswith(SAMPLE_HOOK_SUFFIX) and os.access(entry, os.X_OK)
    }


def has_active_hook(hooks_dir: Path) -> bool:
    hook_names = get_active_hook_names(hooks_dir)
    return hook_names is None or len(hook_names) > 0


def get_config_entries(cwd: str | None) -> list[tuple[str, str]] | None:
    # -z splits a value from its key by a newline, so a value
    # holding newlines cannot pass for another key.
    listed = run_git(cwd, "config", "-z", "--get-regexp", ".")
    if listed is None or listed.returncode not in (0, 1):
        return None
    entries = []
    for entry in filter(None, listed.stdout.split("\0")):
        key, _, value = entry.partition("\n")
        entries.append((key, value))
    return entries


def runs_hooks_elsewhere(cwd: str | None, hooks_dir: Path) -> bool:
    # A call can plant hooks in a dir outside .git without
    # naming .git, so only the default hooks dir is screened.
    common = run_git(cwd, "rev-parse", "--git-common-dir")
    if common is None or common.returncode != 0:
        return True
    default_dir = Path(cwd or Path.cwd()) / common.stdout.removesuffix("\n") / "hooks"
    return hooks_dir.resolve() != default_dir.resolve()


@lru_cache(maxsize=None)
def runs_configured_program(cwd: str | None) -> bool:
    # git config and rev-parse run no configured program; an
    # unreadable answer counts as one, and a non-repo has no
    # hooks to run.
    entries = get_config_entries(cwd)
    hooks = run_git(cwd, "rev-parse", "--git-path", "hooks")
    if entries is None or hooks is None:
        return True
    elif any(CONFIG_PROGRAM_KEY.fullmatch(key) for key, _ in entries):
        return True
    elif hooks.returncode != 0:
        return False

    # git ends the path with one newline; any other blank is
    # part of the path git runs hooks from.
    hooks_dir = Path(cwd or Path.cwd()) / hooks.stdout.removesuffix("\n")
    return runs_hooks_elsewhere(cwd, hooks_dir) or has_active_hook(hooks_dir)


def names_program_key(entries: list[tuple[str, str]]) -> bool:
    return any(CONFIG_PROGRAM_KEY.fullmatch(key) or DIR_CALL_PROGRAM_KEY.fullmatch(key) for key, _ in entries)


@lru_cache(maxsize=None)
def fires_program_in_repo(repo: str, subcommand: str) -> bool:
    # Only the hooks this subcommand can fire count, so a
    # husky or lefthook dir outside .git passes. A non-repo, an
    # unreadable answer or an unlistable hooks dir fails closed.
    entries = get_config_entries(repo)
    hooks = run_git(repo, "rev-parse", "--git-path", "hooks")
    if entries is None or hooks is None or hooks.returncode != 0:
        return True
    elif names_program_key(entries) or not has_dot_git_dir(repo):
        return True
    hooks_dir = Path(repo) / hooks.stdout.removesuffix("\n")
    if subcommand == WORKTREE_SUBCOMMAND and runs_worktree_hooks_elsewhere(repo, entries, hooks_dir):
        return True

    # A missing dir outside .git may be one git finds by another
    # path than this join, as a padded or ~ value can be.
    if not hooks_dir.is_dir() and runs_hooks_elsewhere(repo, hooks_dir):
        return True
    hook_names = get_active_hook_names(hooks_dir)
    if hook_names is None:
        return True
    return not hook_names.isdisjoint(FIRED_HOOKS.get(subcommand, frozenset()))


def runs_worktree_hooks_elsewhere(repo: str, entries: list[tuple[str, str]], hooks_dir: Path) -> bool:
    # git resolves a relative core.hooksPath in the new
    # worktree, whose checkout may hold hooks this repo's
    # screen never sees, so only the default hooks dir passes.
    has_relative_path = any(
        key.lower() == HOOKS_PATH_KEY and not Path(value).is_absolute() for key, value in entries
    )
    return has_relative_path or runs_hooks_elsewhere(repo, hooks_dir)


def get_git_arguments(words: list[str]) -> list[str]:
    return words[3:] if get_directory_option_value(words) is not None else words[1:]


def get_lone_read_or_worktree_add(words: list[str]) -> tuple[str, str] | None:
    directory = get_directory_option_value(words)
    rest = get_git_arguments(words)
    is_plain_directory = directory is None or re.fullmatch(PLAIN_DIRECTORY, directory) is not None
    if words[:1] != ["git"] or not is_plain_directory:
        return None
    elif rest[:2] == WORKTREE_ADD_WORDS:
        return directory or ".", WORKTREE_SUBCOMMAND
    elif not rest or rest[0] not in LONE_READ_SUBCOMMANDS:
        return None
    writes_output = any(word.startswith(OUTPUT_OPTION_PREFIX) for word in rest[1:])
    return None if writes_output else (directory or ".", rest[0])


def get_lone_reads(text: str, cwd: str | None) -> list[tuple[str, str]] | None:
    # Each step's repo and subcommand, for a call that is only
    # git reads joined by &&, after at most one leading literal
    # cd. None for any other call.
    words = get_shell_words(text)
    segments = get_chain_segments(text)
    has_unreadable_text = any(character in text for character in LONE_READ_UNREADABLE_CHARACTERS)
    if has_unreadable_text or words is None or segments is None or not segments[0]:
        return None
    moved_to = get_literal_cd_target(text, words) if segments[0][0] == "cd" else None
    if segments[0][0] == "cd" and moved_to is None:
        return None
    steps = segments[1:] if moved_to is not None else segments
    reads = [get_lone_read_or_worktree_add(step) for step in steps]
    known_reads = [read for read in reads if read is not None]
    if not reads or len(known_reads) < len(reads):
        return None
    base = Path(moved_to or cwd or Path.cwd())
    return [(str(base / directory), subcommand) for directory, subcommand in known_reads]


def runs_only_hook_free_reads(text: str, cwd: str | None) -> bool:
    reads = get_lone_reads(text, cwd)
    return reads is not None and not any(fires_program_in_repo(repo, subcommand) for repo, subcommand in reads)


def may_commit(text: str, cwd: str | None, has_moved: bool = False) -> bool:
    if names_commit(text, cwd) or GIT_CONFIG_FILE.search(text):
        return True
    elif GIT_WORD.search(text) is None or is_plain_search(text):
        return False
    elif not has_moved and runs_only_hook_free_reads(text, cwd):
        return False
    has_changed_directory = has_moved or DIRECTORY_CHANGE.search(text) is not None
    runs_in_unsafe_cwd = runs_git_in_cwd(text) and not has_dot_git_dir(cwd)
    return has_changed_directory or runs_in_unsafe_cwd or runs_configured_program(cwd)


def runs_git_in_cwd(text: str) -> bool:
    # A git -C read runs in its own repo, screened above.
    git_ends = (match.end() for match in GIT_WORD.finditer(text))
    return any(READ_ONLY_DIR_CALL.match(text, end) is None for end in git_ends)


def get_glob_form(part: str) -> str:
    # A lone expansion is a value set elsewhere in the text,
    # which the raw screen reads; spliced, it is a wildcard.
    if EXPANSION.fullmatch(part):
        return part
    return EXPANSION.sub("*", part).lower()


def get_brace_choices(body: str, literal_group_form: str) -> list[str]:
    if "," in body:
        return body.split(",")
    elif ".." in body:
        return [WILDCARD_BRACE_GROUP]
    return [literal_group_form.format(body=body)]


def get_brace_variants(word: str, literal_group_form: str) -> list[str]:
    # Expanding the innermost group first leaves each later
    # group with no braces inside, so its commas are its own.
    pending, variants = [word], []
    while pending:
        if len(pending) + len(variants) > BRACE_VARIANT_LIMIT:
            overflow_form = PLACEHOLDER_FILL if literal_group_form == PLACEHOLDER_FILL else WILDCARD_BRACE_GROUP
            return [BRACE_LIST.sub(overflow_form, word)]
        current = pending.pop()
        group = INNERMOST_BRACE_GROUP.search(current)
        if group is None:
            variants.append(current)
            continue
        head, tail = current[: group.start()], current[group.end() :]
        pending += [head + choice + tail for choice in get_brace_choices(group.group(1), literal_group_form)]
    return variants


def get_literal_brace_group_form(words: list[str]) -> str:
    names = {word.rsplit("/", 1)[-1] for word in words}
    has_placeholder_program = not names.isdisjoint(PLACEHOLDER_PROGRAMS | PLACEHOLDER_OPTIONS)
    fills_placeholders = has_placeholder_program or bool(get_xargs_replace_strings(words))
    option_text = EXPANSION.sub("", "".join(words)).lower().replace("_", "")
    is_per_character = PER_CHARACTER_BRACE_OPTION in option_text
    if fills_placeholders:
        return PLACEHOLDER_FILL
    return WILDCARD_BRACE_GROUP if is_per_character else LITERAL_BRACE_GROUP


def matches_config_part(part: str) -> bool:
    return any(fnmatch.fnmatchcase(name, part) for name in GIT_CONFIG_PARTS)


def matches_config_pair(first: str, second: str) -> bool:
    return any(
        fnmatch.fnmatchcase(parent, first) and fnmatch.fnmatchcase(child, second)
        for parent, child in GIT_CONFIG_PART_PAIRS
    )


def names_config_variant(variant: str) -> bool:
    # A fill can hold a whole path such as x/.git/hooks/pre, so
    # the parts around it cannot rule a .git path out.
    if PLACEHOLDER_FILL in variant:
        return True
    parts = list(map(get_glob_form, variant.split("/")))
    pairs = zip(parts, parts[1:])
    return any(map(matches_config_part, parts)) or any(itertools.starmap(matches_config_pair, pairs))


def names_config_word(word: str, literal_group_form: str = LITERAL_BRACE_GROUP) -> bool:
    return any(map(names_config_variant, get_brace_variants(word, literal_group_form)))


def names_config_path(words: list[str]) -> bool:
    # A fill can join the path parts of a word, so the word as
    # written is screened beside its filled form.
    if any(map(is_unplaceable_replace_string, get_xargs_replace_strings(words))):
        return True
    literal_group_form = get_literal_brace_group_form(words)
    screened_words = [*words, *get_replace_string_filled_words(words)]
    return any(names_config_word(word, literal_group_form) for word in screened_words)


def is_unplaceable_replace_string(replace_string: str) -> bool:
    # A replace string this short matches inside nearly any
    # word, and one holding a / joins the path parts around it,
    # so the screen cannot tell what its fill spells.
    return len(replace_string) < MIN_PLACEABLE_REPLACE_STRING_LENGTH or "/" in replace_string


def get_xargs_indices(words: list[str]) -> list[int]:
    return [index for index, word in enumerate(words) if word.rsplit("/", 1)[-1] == "xargs"]


def get_xargs_replace_strings(words: list[str]) -> list[str]:
    option_splits = (split_xargs_options(get_arguments(words, index)) for index in get_xargs_indices(words))
    return [replace_string for replace_strings, _ in option_splits for replace_string in replace_strings]


def get_placeholder_filled_word(word: str, replace_strings: list[str]) -> str:
    for replace_string in replace_strings:
        word = word.replace(replace_string, PLACEHOLDER_FILL)
    return word


def get_replace_string_filled_words(words: list[str]) -> list[str]:
    # An xargs replace string reads as a fill only in the
    # command xargs runs, never in its own options or the rest
    # of the call.
    filled_words = list(words)
    for index in get_xargs_indices(words):
        arguments = get_arguments(words, index)
        replace_strings, command_offset = split_xargs_options(arguments)
        start, end = index + 1 + command_offset, index + 1 + len(arguments)
        filled_words[start:end] = [get_placeholder_filled_word(word, replace_strings) for word in filled_words[start:end]]
    return filled_words


def names_bare_glob_part(words: list[str]) -> bool:
    parts = (get_glob_form(part) for word in words for part in word.split("/"))
    return any(part.startswith(BARE_GLOB_PART_START) and matches_config_part(part) for part in parts)


def has_prefix_assignment(words: list[str]) -> bool:
    # NAME=value before a command exports it to that command.
    is_command_start = True
    has_assignment = False
    for word in words:
        if is_command_end(word):
            is_command_start, has_assignment = True, False
        elif is_command_start and HARMLESS_ASSIGNMENT_WORD.fullmatch(word):
            continue
        elif is_command_start and ASSIGNMENT.match(word):
            has_assignment = True
        elif is_command_start:
            if has_assignment:
                return True
            is_command_start = False
    return False


def writes_program_input(words: list[str]) -> bool:
    return names_config_path(words) or has_prefix_assignment(words)


def is_separator(word: str) -> bool:
    return word != "" and set(word) <= set(SHELL_PUNCTUATION)


def is_redirect(word: str) -> bool:
    return is_separator(word) and word.startswith(("<", ">"))


def is_command_end(word: str) -> bool:
    return is_separator(word) and not is_redirect(word)


def skip_single_quoted(text: str, index: int, is_ansi_c: bool) -> int | None:
    # Only a $'...' string lets a backslash escape its quote.
    while index < len(text):
        if is_ansi_c and text[index] == "\\":
            index += 2
        elif text[index] == "'":
            return index + 1
        else:
            index += 1
    return None


def read_backtick_body(text: str, index: int, bodies: list[str]) -> int | None:
    end = index
    while end < len(text) and text[end] != "`":
        end += 2 if text[end] == "\\" else 1
    if end >= len(text):
        return None
    body = BACKTICK_ESCAPE.sub(r"\1", text[index:end])
    if has_comment_or_cannot_scan(body):
        return None
    bodies.append(body)
    return end + 1


def has_comment_or_cannot_scan(body: str) -> bool:
    # A comment inside a substitution body is cut only at the
    # top level, so a quote inside it would reach the word split
    # and could pair with a quote in another body, hiding the
    # words between them.
    #
    # Such a comment has no use in a commit
    # call, so the scan fails closed on it instead.
    comments: list[int] = []
    end = scan_shell_text(body, 0, [], closes_paren=False, comments=comments)
    return end is None or bool(comments)


def read_command_substitution_body(text: str, index: int, bodies: list[str]) -> int | None:
    # The body's own substitutions are found when it is split
    # in turn, so this scan keeps none of them. A comment in it
    # fails the scan, as has_comment_or_cannot_scan explains.
    comments: list[int] = []
    end = scan_shell_text(text, index, [], closes_paren=True, comments=comments)
    if end is None or comments or UNCOUNTED_PAREN_CONSTRUCT.search(text, index, end):
        return None
    bodies.append(text[index:end])
    return end + 1


def read_double_quoted(text: str, index: int | None, bodies: list[str]) -> int | None:
    while index is not None and index < len(text) and text[index] != '"':
        index = read_substitution_or_escape(text, index, bodies)
    return None if index is None or index >= len(text) else index + 1


def read_substitution_or_escape(text: str, index: int, bodies: list[str]) -> int | None:
    # A # right after an escaped char sits mid-word, where it
    # starts no comment, so the scan fails closed there.
    is_escaped_hash = text[index] == "\\" and text.startswith("#", index + 2)
    if is_escaped_hash or text.startswith(PROCESS_ID_BEFORE_QUOTE, index):
        return None
    elif text[index] == "\\" or text.startswith(PROCESS_ID_EXPANSION, index):
        return index + 2
    elif text.startswith(COMMAND_SUBSTITUTION_START, index):
        return read_command_substitution_body(text, index + 2, bodies)
    elif text[index] == "`":
        return read_backtick_body(text, index + 1, bodies)
    return index + 1


def is_comment_start(text: str, index: int) -> bool:
    return text[index] == "#" and (index == 0 or text[index - 1] in WORD_START_PRECEDERS)


def read_shell_construct(text: str, index: int, bodies: list[str], comments: list[int]) -> int | None:
    # Returns the index just past the quote, escape,
    # substitution or comment at index; None when it never
    # closes. A comment's start is appended to comments.
    if text[index] == "'":
        return skip_single_quoted(text, index + 1, is_ansi_c=False)
    elif text.startswith(ANSI_C_QUOTE_START, index):
        return skip_single_quoted(text, index + 2, is_ansi_c=True)
    elif text[index] == '"':
        return read_double_quoted(text, index + 1, bodies)
    elif index > 0 and text.startswith(PAREN_BEFORE_HASH, index - 1):
        return None
    elif is_comment_start(text, index):
        comments.append(index)
        newline = text.find("\n", index)
        return len(text) if newline == -1 else newline
    return read_substitution_or_escape(text, index, bodies)


def get_parameter_expansion_depth(text: str, index: int, depth: int) -> int:
    # The } of a { } group outside any ${ closes nothing here.
    # Inside a ${, zsh nests a bare { and bash does not, so
    # counting it as zsh does keeps the expansion open longer,
    # which fails closed when the two shells disagree.
    is_nested_brace = depth > 0 and text[index] == "{"
    if text.startswith(PARAMETER_EXPANSION_START, index) or is_nested_brace:
        return depth + 1
    return depth - 1 if text[index] == "}" and depth > 0 else depth


def scan_shell_text(
    text: str, index: int, bodies: list[str], closes_paren: bool, comments: list[int] | None = None
) -> int | None:
    # With closes_paren, returns the index of the ) that closes
    # the scan's opening $(; otherwise the text's length.
    comments = [] if comments is None else comments
    depth = 0
    expansion_depth = 0
    while index < len(text):
        expansion_depth = get_parameter_expansion_depth(text, index, expansion_depth)
        if expansion_depth > 0 and is_comment_start(text, index):
            return None
        elif closes_paren and text[index] == ")" and depth == 0:
            return index
        elif closes_paren and text[index] in "()":
            depth += 1 if text[index] == "(" else -1
        next_index = read_shell_construct(text, index, bodies, comments)
        if next_index is None:
            return None
        index = next_index
    return None if closes_paren else len(text)


def get_substitution_bodies(text: str) -> list[str] | None:
    # The shell runs a $(...) or backtick body as a command
    # unless single quotes hold it, which a scan of the shell
    # words cannot tell, since quote removal drops them.
    bodies: list[str] = []
    return bodies if scan_shell_text(text, 0, bodies, closes_paren=False) is not None else None


def get_command_positions(words: list[str]) -> set[int]:
    positions: set[int] = set()
    is_expecting_command = True
    previous = ""
    for index, word in enumerate(words):
        if is_redirect(previous) or is_redirect(word):
            previous = word
            continue
        if is_command_end(word):
            is_expecting_command = True
        elif is_expecting_command and not ASSIGNMENT.match(word):
            positions.add(index)
            is_expecting_command = False
        previous = word
    return positions


def get_interpreter(word: str, is_command_position: bool) -> str | None:
    name = word.rsplit("/", 1)[-1]
    if name in SOURCING_COMMANDS:
        return name if is_command_position else None
    match = INTERPRETER.fullmatch(name)
    return match.group(1) if match else None


def is_inline_code_option(word: str, interpreter: str) -> bool:
    if word.startswith(INLINE_CODE_OPTIONS):
        return True
    letters = INLINE_CODE_LETTERS.get(interpreter, SHELL_CODE_LETTERS)
    is_short_cluster = word.startswith("-") and not word.startswith("--")
    return is_short_cluster and any(letter in word for letter in letters)


def get_operand(arguments: list[str], interpreter: str) -> object:
    # Returns the script operand, NO_SCRIPT for inline code
    # (the raw screen already read it), or None for stdin.
    value_options = OPTIONS_TAKING_A_VALUE.get(interpreter, SHELL_OPTIONS_TAKING_A_VALUE)
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if is_redirect(word) or word in value_options:
            index += 2
        elif is_inline_code_option(word, interpreter):
            return NO_SCRIPT
        elif word == STDIN_SCRIPT_OPERAND:
            return None
        elif word.startswith(("-", "+")):
            index += 1
        else:
            return word
    return None


def get_redirect_source(arguments: list[str], position: int) -> object:
    target = arguments[position + 1 : position + 2]
    if arguments[position] == "<" and target:
        return target[0]
    return SCRIPT_FROM_STDIN


def is_piped(words: list[str], index: int) -> bool:
    command_start = next((word for word in reversed(words[:index]) if is_command_end(word)), "")
    return command_start.startswith("|")


def get_stdin_script(words: list[str], index: int, arguments: list[str]) -> object:
    # A heredoc body is raw text the screen already read; any
    # other stdin a script reaches here through is unseen.
    redirect = next((position for position, word in enumerate(arguments) if word.startswith("<") and word != HEREDOC), None)
    if redirect is not None:
        return get_redirect_source(arguments, redirect)
    elif is_piped(words, index):
        return SCRIPT_FROM_STDIN
    return None


def get_arguments(words: list[str], index: int) -> list[str]:
    end = next((position for position in range(index + 1, len(words)) if is_command_end(words[position])), len(words))
    return words[index + 1 : end]


def get_interpreter_script(words: list[str], index: int, interpreter: str) -> object:
    # busybox sh script.sh: the sh word is screened on its own.
    arguments = get_arguments(words, index)
    operand = get_operand(arguments, interpreter)
    if operand is NO_SCRIPT:
        return None
    elif operand is None:
        return get_stdin_script(words, index, arguments)

    # get_operand returns only NO_SCRIPT, None or a word.
    assert isinstance(operand, str)
    if get_interpreter(operand, False) is not None:
        return None

    is_bare_non_shell = interpreter in NON_SHELL_INTERPRETERS and "/" not in words[index]
    is_trusted = is_bare_non_shell and runs_only_bare_non_shell_before(words, index)
    return NonShellScript(operand) if is_trusted else operand


def is_bare_non_shell_run(word: str) -> bool:
    return "/" not in word and get_interpreter(word, True) in NON_SHELL_INTERPRETERS


def is_assignment_inert_to_command_resolution(segment: list[str]) -> bool:
    is_lone_uppercase_assignment = len(segment) == 1 and UPPERCASE_PLAIN_ASSIGNMENT_WORD.fullmatch(segment[0])
    if not is_lone_uppercase_assignment:
        return False
    name = segment[0].split("=", 1)[0]
    is_lookup_variable = name in SHELL_COMMAND_LOOKUP_VARIABLE_NAMES
    is_exported_or_git_variable = GIT_ENVIRONMENT_NAME.search(name) is not None
    return not is_lookup_variable and not is_exported_or_git_variable


def get_segments(words: list[str]) -> list[list[str]]:
    segments: list[list[str]] = [[]]
    for word in words:
        if is_command_end(word):
            segments.append([])
        else:
            segments[-1].append(word)
    return [segment for segment in segments if segment]


def runs_only_bare_non_shell_before(words: list[str], index: int) -> bool:
    # Any other earlier command may be an alias, function, hash
    # -p or PATH change that points the bare name at sh.
    #
    # A bare python, ruby or node run is a child process, so it
    # cannot change the shell, but a $ or backtick in its words
    # still can, as zsh's ${functions[python3]::=sh} does.
    earlier = words[:index]
    is_command_start = index == 0 or is_command_end(words[index - 1])
    has_expansion = any("$" in word or "`" in word for word in earlier)
    are_trusted_segments = all(
        is_bare_non_shell_run(segment[0]) or is_assignment_inert_to_command_resolution(segment)
        for segment in get_segments(earlier)
    )
    return is_command_start and not has_expansion and are_trusted_segments


def get_interpreters(words: list[str], positions: set[int]) -> list[tuple[int, str]]:
    found = [(index, get_interpreter(word, index in positions)) for index, word in enumerate(words)]
    return [(index, interpreter) for index, interpreter in found if interpreter is not None]


def get_interpreter_scripts(words: list[str], positions: set[int]) -> list[object]:
    scripts = [get_interpreter_script(words, *found) for found in get_interpreters(words, positions)]
    return [script for script in scripts if script is not None]


def get_redirect_width(words: list[str], index: int) -> int:
    # The shell words split 2>/dev/null into 2, > and
    # /dev/null, so a digits-only word right before a redirect
    # is its fd. 0 marks a word that starts no redirect.
    word = words[index]
    if is_redirect(word):
        return 2
    is_fd = word.isdigit() and index + 1 < len(words) and is_redirect(words[index + 1])
    return 3 if is_fd else 0


def get_word_after_redirects(words: list[str], index: int) -> str | None:
    # The shell drops redirects before the command runs, so the
    # word after them is the one the command reads.
    index += 1
    while index < len(words) and (width := get_redirect_width(words, index)):
        index += width
    return words[index] if index < len(words) else None


def get_find_program(words: list[str], index: int) -> object:
    program = get_word_after_redirects(words, index)
    if program is None or is_command_end(program):
        return UNRESOLVED_PROGRAM
    is_unplaced = words[index] in FIND_DIR_ACTIONS and "/" in program and not program.startswith("/")
    return UNRESOLVED_PROGRAM if is_unplaced else program


def get_rg_program(words: list[str], index: int) -> object:
    word = words[index]
    if "=" in word:
        return word.split("=", 1)[1]
    program = get_word_after_redirects(words, index)
    return program if program is not None and not is_command_end(program) else UNRESOLVED_PROGRAM


def get_xargs_long_option_width(word: str) -> int | None:
    # getopt_long takes any unambiguous prefix of a name as that
    # option. None marks a word it rejects or finds ambiguous,
    # whose program the screen cannot place.
    if word == END_OF_OPTIONS or "=" in word:
        return 1
    known = XARGS_LONG_OPTIONS_TAKING_A_VALUE | XARGS_LONG_OPTIONS_WITHOUT_A_SEPARATE_VALUE
    widths = {2 if option in XARGS_LONG_OPTIONS_TAKING_A_VALUE else 1 for option in known if option.startswith(word)}
    return widths.pop() if len(widths) == 1 else None


def get_xargs_option_width(word: str) -> int | None:
    # A value letter takes the rest of its word, or the next
    # word when it ends the cluster, as in -tn 1.
    if word.startswith("--"):
        return get_xargs_long_option_width(word)
    value_position = next((position for position, letter in enumerate(word[1:], start=1) if letter in XARGS_VALUE_LETTERS), None)
    return 2 if value_position == len(word) - 1 else 1


def get_xargs_program(arguments: list[str]) -> object:
    index = 0
    while index < len(arguments):
        word = arguments[index]
        width = get_xargs_option_width(word) if word.startswith("-") else 0
        redirect_width = get_redirect_width(arguments, index)
        if redirect_width:
            index += redirect_width
        elif width is None:
            return UNRESOLVED_PROGRAM
        elif width:
            index += width
        else:
            return word
    return None


def get_xargs_long_replace_string(word: str) -> str | None:
    # getopt_long takes any unambiguous prefix, as in --rep=x.
    name, has_value, value = word.partition("=")
    is_replace = len(name) > len(END_OF_OPTIONS) and XARGS_REPLACE_LONG_OPTION.startswith(name)
    if not is_replace:
        return None
    return value if has_value else XARGS_DEFAULT_REPLACE_STRING


def get_xargs_short_replace_string(arguments: list[str], index: int) -> str | None:
    # A value letter takes the rest of its cluster, so only the
    # first one can be the replace option.
    word = arguments[index]
    for position, letter in enumerate(word[1:], start=1):
        rest = word[position + 1 :]
        if letter in XARGS_REPLACE_LETTERS:
            next_word = arguments[index + 1] if index + 1 < len(arguments) else None
            return rest or next_word
        elif letter == XARGS_ATTACHED_REPLACE_LETTER:
            return rest or XARGS_DEFAULT_REPLACE_STRING
        elif letter in XARGS_VALUE_LETTERS:
            return None
    return None


def get_known_replace_string(replace_string: str) -> str:
    # A value holding an expansion is unknown at screen time,
    # so it stands for one too short to place, like an
    # expanded option word.
    is_expanded = EXPANSION.search(replace_string) is not None
    return XARGS_EXPANDED_REPLACE_STRING if is_expanded else replace_string


def split_xargs_options(arguments: list[str]) -> tuple[list[str], int]:
    # Returns the replace strings the options set and the offset
    # of the first word of the command xargs runs.
    replace_strings, index = [], 0
    while index < len(arguments):
        word = arguments[index]
        redirect_width = get_redirect_width(arguments, index)
        width = get_xargs_option_width(word) if word.startswith("-") else 0
        if redirect_width:
            index += redirect_width
            continue
        elif EXPANSION.search(word):
            return [*replace_strings, XARGS_EXPANDED_REPLACE_STRING], index
        elif not width:
            break
        is_long = word.startswith("--")
        replace_string = get_xargs_long_replace_string(word) if is_long else get_xargs_short_replace_string(arguments, index)
        replace_strings += [get_known_replace_string(replace_string)] if replace_string is not None else []
        index += width
    return replace_strings, index


def get_option_program(words: list[str], index: int) -> object:
    word = words[index]
    if word in FIND_PROGRAM_ACTIONS:
        return get_find_program(words, index)
    elif plain_search.RG_PROGRAM_OPTION.match(word):
        return get_rg_program(words, index)
    elif word.rsplit("/", 1)[-1] == "xargs":
        return get_xargs_program(get_arguments(words, index))
    return None


def get_option_program_scripts(words: list[str]) -> list[object]:
    # A bare name is looked up on PATH, as in command position.
    programs = [get_option_program(words, index) for index in range(len(words))]
    return [program for program in programs if program is UNRESOLVED_PROGRAM or "/" in str(program or "")]


def get_scripts(words: list[str]) -> list[object]:
    positions = get_command_positions(words)
    path_scripts: list[object] = [words[index] for index in sorted(positions) if "/" in words[index]]
    return path_scripts + get_interpreter_scripts(words, positions) + get_option_program_scripts(words)


def is_committed_unchanged(path: Path) -> bool:
    # rev-parse and hash-object run no fsmonitor or filter
    # command, so a planted git config cannot act through them.
    committed = run_git(str(path.parent), "rev-parse", "--verify", "--quiet", f"HEAD:./{path.name}")
    current = run_git(str(path.parent), "hash-object", "--no-filters", "--", path.name)
    if committed is None or current is None:
        return False
    is_known = committed.returncode == 0 and current.returncode == 0
    return is_known and committed.stdout.strip() == current.stdout.strip()


def read_script_text(path: Path) -> str | None:
    # None means unreadable; a binary reads as empty text.
    try:
        content = path.read_bytes()
    except OSError:
        return None
    return "" if b"\0" in content[:BINARY_PROBE_BYTES] else content.decode("utf-8", errors="replace")


def is_unplaced_script(script: object, has_moved: bool, moved_to: str | None) -> bool:
    # Outside the && or | chain of one leading literal cd, a
    # relative script after a directory change resolves
    # somewhere the screen cannot know, and its git calls run
    # where no check looked.
    is_relative = isinstance(script, str) and not Path(script).expanduser().is_absolute()
    return has_moved and moved_to is None and is_relative


def names_commit_in_script(script: object, cwd: str | None, has_moved: bool, moved_to: str | None) -> bool:
    is_unplaced = is_unplaced_script(script, has_moved, moved_to)
    if script is SCRIPT_FROM_STDIN or script is UNRESOLVED_PROGRAM or is_unplaced:
        return True

    # Joining an absolute path keeps it as it is.
    script_path = Path(str(script)).expanduser()
    path = (Path(moved_to or cwd or Path.cwd()) / script_path).resolve()
    text = "" if is_committed_unchanged(path) else read_script_text(path)
    if text is None or may_commit(text, cwd, has_moved):
        return True
    elif isinstance(script, NonShellScript):
        return False

    # Words the scan cannot split are unknown, never empty, so a
    # script whose text does not split is denied.
    words = get_command_words(text)
    return words is None or writes_program_input(words)


def get_command_words(command: str) -> list[str] | None:
    # A quoted $(...) stays one shell word, so its commands are
    # split back out and appended as commands of their own.
    text = parse_shell_command.strip_heredoc_bodies(command)
    words = get_shell_words(text)
    bodies = get_substitution_bodies(text)
    if words is None or bodies is None:
        return None
    for body in bodies:
        inner = get_command_words(body)
        if inner is None:
            return None
        words += ["\n", *inner]
    return words


def changes_directory(*texts: str) -> bool:
    return any(DIRECTORY_CHANGE.search(text) is not None for text in texts)


def is_possible_commit(command: str, cwd: str | None) -> bool:
    # The raw text includes heredoc bodies and quoted code, so
    # a script fed to any interpreter is screened with it.
    command = hide_capture_free_text(command)
    words = get_command_words(command)
    if may_commit(hide_search_data_words(command), cwd) or words is None or writes_program_input(words):
        return True

    # The words are the text after quote removal, so gi""t
    # com""mit reads as the git commit the shell runs.
    if may_commit(hide_search_data_words(" ".join(words)), cwd):
        return True
    has_moved = changes_directory(command, " ".join(words))
    placements = get_script_placements(command, words, has_moved)
    return any(names_commit_in_script(script, cwd, has_moved, place) for script, place in placements)


def get_script_placements(command: str, words: list[str], has_moved: bool) -> list[tuple[object, str | None]]:
    # Each script paired with the dir it surely runs in, or
    # None when the screen cannot know that dir.
    moved_to = get_literal_cd_target(command, words) if has_moved else None
    chain_end = get_cd_chain_end(words) if moved_to else len(words)
    placements = [(script, moved_to) for script in get_scripts(words[:chain_end])]

    # The first word after the cd chain is not the call's first
    # word, so its script loses the non-shell shortcut.
    after_chain = get_scripts(words[chain_end:])
    placements += [(str(script) if isinstance(script, NonShellScript) else script, None) for script in after_chain]
    return placements


def runs_unplaced_script(command: str) -> bool:
    words = get_command_words(command)
    if words is None:
        return False
    has_moved = changes_directory(command, " ".join(words))
    placements = get_script_placements(command, words, has_moved)
    return any(is_unplaced_script(script, has_moved, place) for script, place in placements)


def hide_search_data_words(command: str) -> str:
    # A plain grep runs no program, so commit, env or export in
    # its words is data. Script text never gets this: perl reads
    # grep as code that can run anything.
    return GREP_DATA_WORD.sub(" ", command) if is_plain_search(command) else command


def get_literal_cd_target(command: str, words: list[str]) -> str | None:
    match = LITERAL_CD.match(command)
    moves = DIRECTORY_CHANGE.findall(command) + DIRECTORY_CHANGE.findall(" ".join(words))
    if match is None or len(moves) != 2 or ".." in Path(match.group(1)).parts:
        return None
    target = match.group(1)
    return target if words[:3] == ["cd", target, "&&"] else None


def get_cd_chain_end(words: list[str]) -> int:
    # After a failed cd, a ;, || or & still runs the rest in
    # the payload cwd, so only the && and | chain right after
    # the cd surely runs in its target.
    later = range(3, len(words))
    ends = (index for index in later if is_command_end(words[index]) and words[index] not in CD_TARGET_ENDS)
    return next(ends, len(words))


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


def get_run_start(records: list[dict]) -> float | None:
    starts = []
    for record in records:
        stamp = record.get("timestamp")
        try:
            starts.append(datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp())
        except ValueError:
            continue
    return min(starts) if starts else None


def get_staleness_problem(evidence_path: Path, records: list[dict]) -> str | None:
    # An evidence file this run never wrote to proves another
    # run's attempt, however well-formed its entries are.
    run_start = get_run_start(records)
    if run_start is None:
        return f"{evidence_path} cannot be checked against this run's start: its transcript carries no timestamp"
    if evidence_path.stat().st_mtime < run_start:
        return f"{evidence_path} was last written before this run started, so it records another run's attempt"
    return None


def get_entries(text: str) -> list[tuple[str, str, str]]:
    # Each entry as (kind, header line, body up to the next
    # header), in file order.
    headers = list(ENTRY_HEADER.finditer(text))
    ends = [header.start() for header in headers[1:]] + [len(text)]
    return [(header.group(1), header.group(0), text[header.end() : end]) for header, end in zip(headers, ends)]


def get_latest_attempt(entries: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    # A re-dispatch appends to the same file, so the latest
    # attempt is every RED or NEVER-RED entry after the GREEN
    # that closed the attempt before it.
    proof_indexes = [index for index, entry in enumerate(entries) if entry[0] in PROOF_KINDS]
    latest_proof = proof_indexes[-1]
    prior_greens = [index for index in range(latest_proof) if entries[index][0] == "GREEN"]
    start = prior_greens[-1] + 1 if prior_greens else 0
    return [entry for entry in entries[start : latest_proof + 1] if entry[0] in PROOF_KINDS]


def get_zone_offset(zone: str) -> str | None:
    # strptime's %z reads +0300 but not the -03 `date` prints.
    if zone in UTC_ZONE_NAMES:
        return "+0000"
    match = NUMERIC_ZONE.fullmatch(zone)
    return f"{match.group(1)}{match.group(2) or '00'}" if match else None


def get_date_output_time(header: str) -> datetime | None:
    match = DATE_OUTPUT_STAMP.search(header)
    offset = get_zone_offset(match.group(4)) if match else None
    if match is None or offset is None:
        return None
    month, day, clock, _, year = match.groups()
    try:
        return datetime.strptime(f"{month} {day} {clock} {offset} {year}", "%b %d %H:%M:%S %z %Y")
    except ValueError:
        return None


def get_iso_time(header: str) -> datetime | None:
    match = ISO_STAMP.search(header)
    try:
        stamp = datetime.fromisoformat(match.group(0)) if match else None
    except ValueError:
        return None

    # A time with no offset reads as this machine's local time.
    return stamp.astimezone() if stamp is not None and stamp.tzinfo is None else stamp


def get_entry_time(header: str) -> datetime | None:
    return get_date_output_time(header) or get_iso_time(header)


def get_entry_problem(evidence_path: Path, entry: tuple[str, str, str], now: datetime) -> str | None:
    kind, header, body = entry
    stamp = get_entry_time(header)
    if stamp is None:
        return (
            f"{evidence_path}'s {kind} entry `{header}` carries no readable timestamp; write the `date` "
            f"output (e.g. `{EXAMPLE_DATE_OUTPUT}`) or an ISO 8601 time in its header"
        )
    if stamp > now:
        return (
            f"{evidence_path}'s {kind} entry `{header}` is dated {stamp.isoformat()}, later than this "
            f"call ({now.isoformat(timespec='seconds')}), so it records no run that happened"
        )
    exit_codes = [int(code) for code in EXIT_LINE.findall(body)]
    if kind == "RED" and not any(code != 0 for code in exit_codes):
        return (
            f"{evidence_path}'s RED entry `{header}` holds no non-zero `exit: <code>` line, so it "
            "proves no failing run; record the failing run's exit code under its header"
        )
    return None


def get_output_runners(output: str) -> list[RedOutputRunner]:
    return [runner for runner in RED_OUTPUT_RUNNERS if re.search(runner.signature, output, re.MULTILINE)]


def get_early_failure(output: str) -> tuple[str, str] | None:
    early_failures = (
        (category, match.group(0).strip())
        for runner in get_output_runners(output)
        for category, pattern in runner.disqualifiers
        if (match := re.search(pattern, output, re.MULTILINE)) is not None
    )
    return next(early_failures, None)


def get_red_output_problem(output: str) -> str | None:
    # Only an assertion that ran and failed proves the tests
    # pin behavior the code lacks.
    runners = get_output_runners(output)
    if not runners:
        names = ", ".join(runner.name for runner in RED_OUTPUT_RUNNERS)
        return f"it shows no test runner this hook reads ({names}), so no failed assertion can be read off it"

    early_failure = get_early_failure(output)
    if early_failure is not None:
        category, text = early_failure
        return (
            f"it shows a {category} (`{text}`), so the tests failed before any assertion ran; add stubs "
            "with the real signatures until the run fails on an assertion"
        )
    if not any(re.search(runner.intent, output, re.MULTILINE) for runner in runners):
        names = ", ".join(runner.name for runner in runners)
        return f"it shows no failed assertion in its {names} output, so the run proves no missing behavior"
    return None


def is_passing_green(entry: tuple[str, str, str]) -> bool:
    exit_codes = [int(code) for code in EXIT_LINE.findall(entry[2])]
    return exit_codes[:1] == [0]


def get_closing_green(entries: list[tuple[str, str, str]]) -> tuple[str, str, str] | None:
    latest_proof = max(index for index, entry in enumerate(entries) if entry[0] in PROOF_KINDS)
    greens = [entry for entry in entries[latest_proof + 1 :] if entry[0] == "GREEN"]
    first_green = greens[0] if greens else None
    return next((entry for entry in greens if is_passing_green(entry)), first_green)


def get_failing_green_problem(evidence_path: Path, green: tuple[str, str, str] | None) -> str | None:
    if green is None or is_passing_green(green):
        return None
    exit_codes = EXIT_LINE.findall(green[2])
    recorded = f"exit {int(exit_codes[0])}" if exit_codes else "no `exit:` line"
    return (
        f"{evidence_path}'s GREEN entry `{green[1]}` records {recorded}, so its run did not pass; "
        "fix the failing tests, then capture a passing GREEN run"
    )


def get_evidence_problem(evidence_path: Path, command: str, cwd: str | None) -> str | None:
    try:
        text = evidence_path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return f"{evidence_path} does not exist"
    except OSError as error:
        return f"{evidence_path} cannot be read ({error})"

    entries = get_entries(text)
    if not any(entry[0] in PROOF_KINDS for entry in entries):
        return f"{evidence_path} holds no {RED_HEADER} entry"
    attempt = get_latest_attempt(entries)
    has_red = any(entry[0] == "RED" for entry in attempt)
    closing_green = get_closing_green(entries)
    if closing_green is None and not has_red:
        return f"{evidence_path} holds no GREEN entry after its latest RED or NEVER-RED entry"

    now = datetime.now(timezone.utc)
    problems = (get_entry_problem(evidence_path, entry, now) for entry in attempt)
    proof_problem = next((problem for problem in problems if problem is not None), None)
    entry_problem = proof_problem or get_failing_green_problem(evidence_path, closing_green)
    if entry_problem is not None or has_red:
        return entry_problem
    return get_never_red_problem(evidence_path, command, cwd)


def can_run_other_code(command: str) -> bool:
    # Only plain words and single-quoted strings are read, since
    # bash expands $'', ${}, escapes and the like in ways shlex
    # does not, and any of them could print a stamp line.
    return PLAIN_CAPTURE_CALL.fullmatch(command.strip()) is None


def get_capture_words(command: str) -> list[str] | None:
    # The words after one optional leading `cd <dir> &&`, or
    # None when anything else could print beside the script.
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return None
    if words[:1] == ["cd"] and words[2:3] == ["&&"]:
        words = words[3:]
    return None if any(SHELL_OPERATOR.match(word) for word in words) else words


def runs_capture_in_pipe_or_chain(command: str) -> bool:
    lexer = shlex.shlex(command.replace("\n", NEWLINE_AS_CHAIN_SEPARATOR), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        return False
    if words[:1] == ["cd"] and words[2:3] == ["&&"]:
        words = words[3:]
    previous_words = [None, *words[:-1]]
    runs_capture = any(
        Path(word).name == CAPTURE_SCRIPT_NAME
        and (previous is None or previous in CAPTURE_COMMAND_STARTS or Path(previous).name.startswith("python"))
        for word, previous in zip(words, previous_words)
    )
    return runs_capture and any(word in CAPTURE_CHAIN_OPERATORS for word in words)


def is_trusted_capture_script(word: str) -> bool:
    # A relative path would resolve against this hook's cwd, not
    # the dir the call moved to, so only absolute ones count.
    if not word.startswith(("/", "~/")):
        return False
    script = Path(word).expanduser().resolve()
    stamp_source = script.parent.parent / "hooks" / "lib" / "tdd_evidence_stamp.py"
    is_known_path = script in {path.resolve() for path in CAPTURE_SCRIPTS}
    return is_known_path and is_committed_unchanged(script) and is_committed_unchanged(stamp_source)


def is_lone_capture_call(command: str) -> bool:
    words = None if can_run_other_code(command) else get_capture_words(command)
    return bool(words) and is_trusted_capture_script(words[0])


def hide_capture_free_text(command: str) -> str:
    if not is_lone_capture_call(command):
        return command
    free_text_spans = []
    is_free_text_value = False
    for match in CAPTURE_CALL_WORD.finditer(command):
        word = shlex.split(match.group())[0]
        if word == END_OF_OPTIONS:
            break
        if is_free_text_value or word.startswith(CAPTURE_ATTACHED_FREE_TEXT_PREFIXES):
            free_text_spans.append(match.span())
        is_free_text_value = word in CAPTURE_FREE_TEXT_OPTIONS
    for start, end in reversed(free_text_spans):
        command = command[:start] + HIDDEN_FREE_TEXT + command[end:]
    return command


def get_result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ""


def iter_content_blocks(records: list[dict]) -> Iterator[tuple[object, dict, object]]:
    # (record type, block, record timestamp) for every content
    # block, in order.
    for record in records:
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict):
                yield record.get("type"), block, record.get("timestamp")


def is_capture_call_block(record_type: object, block: dict) -> bool:
    tool_input = block.get("input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    is_bash_call = record_type == "assistant" and block.get("name") == "Bash"
    return is_bash_call and isinstance(command, str) and is_lone_capture_call(command)


def has_backgrounded_capture_call(records: list[dict]) -> bool:
    return any(
        is_capture_call_block(record_type, block) and block["input"].get("run_in_background") is True
        for record_type, block, _ in iter_content_blocks(records)
    )


def get_capture_guidance(records: list[dict], vendor: str) -> str:
    background_note = BACKGROUND_CAPTURE_NOTE if has_backgrounded_capture_call(records) else ""
    codex_guidance = CODEX_CAPTURE_GUIDANCE if vendor == vendor_adapter.VENDOR_CODEX else ""
    return background_note + CAPTURE_GUIDANCE + codex_guidance


def get_final_stamp(output: str) -> tuple[str, str] | None:
    # The script prints its stamp last, so a stamp-shaped line
    # anywhere earlier came from something else in that call.
    lines = output.strip().splitlines()
    match = STAMP_LINE.match(lines[-1]) if lines else None
    return (match.group(1), match.group(2)) if match else None


class CaptureWindow(NamedTuple):
    launched: int
    finished: int
    command: str
    launched_at: object


def get_capture_windows(records: list[dict]) -> dict[tuple[str, str], CaptureWindow]:
    launches = {}
    windows = {}
    for position, (record_type, block, timestamp) in enumerate(iter_content_blocks(records)):
        if is_capture_call_block(record_type, block):
            launches[block.get("id")] = (position, block["input"]["command"], timestamp)
        elif record_type == "user" and (launch := launches.pop(block.get("tool_use_id"), None)) is not None:
            stamp = get_final_stamp(get_result_text(block))
            if stamp is not None:
                windows.setdefault(stamp, CaptureWindow(launch[0], position, launch[1], launch[2]))
    return windows


def get_checked_entries(entries: list[tuple[str, str, str]], records: list[dict]) -> list[tuple[str, str, str]]:
    # The latest attempt's RED or NEVER-RED entries, then the
    # GREEN entry that closes it, when one does.
    green = get_closing_green(entries)
    return [*get_live_attempt(entries, records), *([green] if green is not None else [])]


def get_stamp_problem(
    evidence_path: Path, records: list[dict], *, vendor: str, vouched_logs: dict[str, red_proof.RedVouch]
) -> str | None:
    # A typed entry can carry any time and exit code, so only an
    # entry the capture script printed a stamp for counts, or a
    # RED entry a RED commit pinned the sha256 of.
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows_by_stamp = get_capture_windows(records)
    windows = []
    checked_entries = get_checked_entries(entries, records)
    vouches = [vouched_logs[header + body] for _, header, body in checked_entries if header + body in vouched_logs]
    for kind, header, body in checked_entries:
        stamp = (kind, stamp_lib.get_entry_digest(header + body))
        if header + body in vouched_logs:
            continue
        if stamp not in windows_by_stamp:
            return (
                f"{evidence_path}'s {kind} entry `{header}` matches no evidence-stamp line a lone `{CAPTURE_CALL}` "
                f"call printed in this run, so no run of that script wrote it as it reads now; "
                f"{get_capture_guidance(records, vendor)}"
            )
        windows.append(windows_by_stamp[stamp])
    is_closed = checked_entries[-1][0] == "GREEN"
    if is_closed and len(windows) > 1 and windows[-1].launched <= max(window.finished for window in windows[:-1]):
        return (
            f"{evidence_path}'s GREEN capture started before its RED or NEVER-RED capture finished; "
            "let the RED or NEVER-RED capture finish before launching its GREEN capture"
        )

    # A vouched RED ran in tdd-red-verifier's transcript, so its
    # finish is the later of its header time and its RED commit.
    red_finished_at = max((vouch.red_finished_at for vouch in vouches), default=None)
    if is_closed and red_finished_at is not None and not red_proof.is_launched_after(windows[-1].launched_at, red_finished_at):
        return (
            f"{evidence_path}'s GREEN capture started before its RED run finished at {red_finished_at.isoformat()}, "
            "the later of the RED entry's header time and the RED commit date of the run tdd-red-verifier "
            "captured; launch the GREEN capture after both"
        )
    return None


def get_raw_log_path(command: str) -> str | None:
    # The capture script's own options end at its `--`.
    words = get_capture_words(command) or []
    options = words[1 : words.index(END_OF_OPTIONS)] if END_OF_OPTIONS in words else words[1:]
    paths = [
        option.removeprefix(ATTACHED_LOG_PREFIX) if option.startswith(ATTACHED_LOG_PREFIX) else value
        for option, value in zip(options, [*options[1:], None])
        if option == LOG_OPTION or option.startswith(ATTACHED_LOG_PREFIX)
    ]
    return paths[-1] if paths else None


def get_red_captures(
    evidence_path: Path, records: list[dict], vouched_logs: dict[str, red_proof.RedVouch]
) -> list[tuple[str, str, str | None]]:
    # (header, body, raw log path) for each RED entry of the
    # latest attempt.
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows = get_capture_windows(records)
    captures = []
    for kind, header, body in get_live_attempt(entries, records):
        window = windows.get((kind, stamp_lib.get_entry_digest(header + body)))
        vouch = vouched_logs.get(header + body)
        log_path = get_raw_log_path(window.command) if window is not None else vouch.log_path if vouch else None
        if kind == "RED":
            captures.append((header, body, log_path))
    return captures


def get_recorded_log_digest(body: str) -> str | None:
    matches = [match for line in get_entry_parts(body)[0] if (match := stamp_lib.LOG_DIGEST_LINE.match(line))]
    return matches[-1].group(1) if matches else None


def get_unstamped_red_entries(evidence_path: Path, records: list[dict]) -> list[red_proof.RedEntry]:
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows = get_capture_windows(records)
    red_entries = []
    for kind, header, body in get_latest_attempt(entries):
        digest = get_recorded_log_digest(body)
        finished_at = get_entry_time(header)
        is_stamped = (kind, stamp_lib.get_entry_digest(header + body)) in windows
        if kind == "RED" and not is_stamped and digest is not None and finished_at is not None:
            red_entries.append(red_proof.RedEntry(header + body, digest, finished_at))
    return red_entries


def get_vouched_red_logs(
    evidence_path: Path, records: list[dict], command: str, cwd: str | None
) -> dict[str, red_proof.RedVouch]:
    # A per-layer tdd-coder's RED entry was captured by
    # tdd-red-verifier, whose stamp this run's transcript lacks.
    if cwd is None:
        return {}
    committed = get_committed_paths(command)
    repo = str(Path(cwd, committed[0] or ".")) if committed is not None else cwd
    history = run_git(
        repo, "log", "--first-parent", "--name-only", red_proof.RED_COMMIT_FORMAT, red_proof.RED_DIGEST_LINE_GREP, "HEAD"
    )
    stored_pins = red_proof.read_trusted_red_pins_or_empty()
    return red_proof.get_vouched_red_logs(
        red_entries=get_unstamped_red_entries(evidence_path, records),
        red_commits=red_proof.get_red_commits(history.stdout if history is not None and history.returncode == 0 else ""),
        is_test_path=lambda path: is_test_path(path, repo),
        is_trusted_pin=lambda digest, log_path: (
            red_proof.is_raw_log_path(log_path, Path(repo)) and (digest, log_path) in stored_pins
        ),
        clock_slack=timedelta(seconds=HEADER_CLOCK_SLACK_SECONDS),
    )


def record_verifier_stamped_red_pins(evidence_path: Path, records: list[dict]) -> None:
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    windows = get_capture_windows(records)
    pins = []
    for kind, header, body in get_live_attempt(entries, records):
        window = windows.get((kind, stamp_lib.get_entry_digest(header + body)))
        digest = get_recorded_log_digest(body)
        log_path = get_raw_log_path(window.command) if window is not None else None
        if kind == "RED" and digest is not None and log_path is not None:
            pins.append((digest, log_path))
    if pins:
        red_proof.append_red_pins_or_raise(pins)


def get_entry_parts(body: str) -> tuple[list[str], list[str]]:
    # The lines above `exit:`, then the output lines the capture
    # script copied under it.
    lines = body.splitlines()
    exit_index = next((index for index, line in enumerate(lines) if EXIT_LINE.fullmatch(line)), len(lines))
    return lines[:exit_index], lines[exit_index + 1 :]


class RawLogRead(NamedTuple):
    output: str | None
    problem: str | None


def read_entry_raw_log(header: str, body: str, log_path: str | None) -> RawLogRead:
    if log_path is None or not log_path.startswith(("/", "~/")):
        return RawLogRead(None, (
            "was captured with no absolute `--log <path>`, so no full raw output of its run is saved; rerun "
            "its capture with `--log /absolute/path.txt`"
        ))
    try:
        log, written_at = red_proof.read_regular_file(Path(log_path).expanduser())
    except OSError as error:
        return RawLogRead(None, f"saved its raw output to {log_path}, which cannot be read ({error})")

    head, tail = get_entry_parts(body)
    match_problem = raw_log_checks.get_log_match_problem(
        tail_lines=tail,
        recorded_digest_lines=[line for line in head if stamp_lib.LOG_DIGEST_LINE.match(line)],
        log=log,
        log_path=log_path,
        log_digest_line=stamp_lib.format_log_digest_line(log),
    )
    if match_problem is not None:
        return RawLogRead(None, match_problem)
    finished_at = get_entry_time(header)
    if finished_at is None or written_at > finished_at.timestamp() + HEADER_CLOCK_SLACK_SECONDS:
        return RawLogRead(None, (
            f"names the raw log {log_path}, which was written after its RED run finished, so that run did not save it"
        ))
    return RawLogRead(log.decode("utf-8", errors="replace"), None)


def get_raw_log_copy_problem(header: str, body: str, log_path: str | None) -> str | None:
    raw_log = read_entry_raw_log(header, body, log_path)
    if raw_log.output is None:
        return raw_log.problem
    output_problem = get_red_output_problem(raw_log.output)
    return f"names the raw log {log_path}, but {output_problem}" if output_problem is not None else None


def shows_early_failure(header: str, body: str, log_path: str | None) -> bool:
    output = read_entry_raw_log(header, body, log_path).output
    return output is not None and get_early_failure(output) is not None


def get_captured_run(command: str) -> tuple[str, ...] | None:
    words = get_capture_words(command)
    if words is None or END_OF_OPTIONS not in words:
        return None
    leading_cd = command.split("&&", 1)[0].strip() if command.lstrip().startswith("cd ") else ""
    return (leading_cd, *words[words.index(END_OF_OPTIONS) + 1 :])


class CapturedRedEntry(NamedTuple):
    position: int
    header: str
    body: str
    log_path: str | None
    run: tuple[str, ...] | None


def get_captured_red_entries(attempt: list[tuple[str, str, str]], records: list[dict]) -> list[CapturedRedEntry]:
    windows = get_capture_windows(records)
    captured = []
    for position, (kind, header, body) in enumerate(attempt):
        window = windows.get((kind, stamp_lib.get_entry_digest(header + body)))
        if kind == "RED" and window is not None:
            run = get_captured_run(window.command)
            captured.append(CapturedRedEntry(position, header, body, get_raw_log_path(window.command), run))
    return captured


def get_superseded_red_entries(attempt: list[tuple[str, str, str]], records: list[dict]) -> set[str]:
    reds = get_captured_red_entries(attempt, records)
    passing_reds = [red for red in reds if get_raw_log_copy_problem(red.header, red.body, red.log_path) is None]
    superseded = set()
    for red in reds:
        has_later_passing_run = any(
            passing.position > red.position and red.run is not None and passing.run == red.run for passing in passing_reds
        )
        if has_later_passing_run and shows_early_failure(red.header, red.body, red.log_path):
            superseded.add(red.header + red.body)
    return superseded


def get_live_attempt(entries: list[tuple[str, str, str]], records: list[dict]) -> list[tuple[str, str, str]]:
    attempt = get_latest_attempt(entries)
    superseded = get_superseded_red_entries(attempt, records)
    return [entry for entry in attempt if entry[1] + entry[2] not in superseded]


def get_raw_log_problem(
    evidence_path: Path, records: list[dict], vouched_logs: dict[str, red_proof.RedVouch]
) -> str | None:
    # A tail of 40 lines or a typed summary can hide why a run
    # failed, so each RED entry's verdict comes from its full
    # log.
    for header, body, log_path in get_red_captures(evidence_path, records, vouched_logs):
        problem = get_raw_log_copy_problem(header, body, log_path)
        if problem is not None:
            return f"{evidence_path}'s RED entry `{header}` {problem}"
    return None


def get_directory_option_value(segment: list[str]) -> str | None:
    has_directory = segment[1:2] == [DIRECTORY_OPTION] and len(segment) > 2
    return segment[2] if has_directory else None


def get_chain_without_directory(segments: list[list[str]]) -> tuple[list[list[str]], str | None] | None:
    # The git guard runs every git step of its chain in one
    # -C dir or in none, so the paths resolve against that dir.
    # A chain whose steps disagree shows no single dir: None.
    directories = {get_directory_option_value(segment) for segment in segments}
    if len(directories) != 1:
        return None
    directory = directories.pop()
    if directory is None:
        return segments, None
    return [[segment[0], *segment[3:]] for segment in segments], directory


def get_committed_paths(command: str) -> tuple[str | None, list[str]] | None:
    # The git guard's chain starts on an empty index, so its git
    # add steps name every path the commit holds.
    #
    # Returns the chain's -C dir (None when it names none) and
    # those paths, or None for any other shape, whose staged
    # paths the text cannot show.
    text = quoted_message_text.get_command_with_masked_messages(command)
    segments = get_chain_segments(text) if "#" not in text and "\\" not in text else None
    chain = get_chain_without_directory(segments) if segments is not None else None
    if chain is None or len(chain[0]) < 3:
        return None
    (check, *steps, commit), directory = chain
    is_guard_chain = check == EMPTY_INDEX_CHECK and commit[:2] == ["git", "commit"]
    if not is_guard_chain or not is_message_only_commit(commit[2:]):
        return None
    if any(step[:2] != ["git", "add"] for step in steps):
        return None
    return directory, [path for step in steps for path in get_add_paths(step[2:])]


def is_literal_file_path(path: str, cwd: str) -> bool:
    # A dir pathspec reaches every file under it, and a .. part
    # can step out of the dir the path names.
    is_literal = not path.startswith(("-", ":")) and UNREADABLE_WORD.search(path) is None
    parts = Path(path).parts
    return is_literal and len(parts) > 0 and ".." not in parts and not (Path(cwd) / path).is_dir()


def is_test_path(path: str, cwd: str) -> bool:
    if not is_literal_file_path(path, cwd):
        return False
    stem = Path(path).stem
    is_test_stem = stem.startswith(TEST_STEM_PREFIXES) or stem.endswith(TEST_STEM_SUFFIXES)
    return is_test_stem or any(part in TEST_DIRECTORY_NAMES for part in Path(path).parts[:-1])


def get_unstaged_paths(command: str) -> tuple[str | None, list[str]] | None:
    # One `git [-C <dir>] restore --staged|-S [--] <paths>`:
    # its -C dir (None when it names none) and its paths, or
    # None for any other call.
    has_unreadable_text = any(character in command for character in LONE_READ_UNREADABLE_CHARACTERS)
    segments = None if has_unreadable_text else get_chain_segments(command)
    chain = get_chain_without_directory(segments) if segments is not None and len(segments) == 1 else None
    if chain is None:
        return None
    (step,), directory = chain
    option = step[2] if len(step) > 2 else None
    if step[:2] != ["git", "restore"] or option not in UNSTAGE_OPTIONS:
        return None
    paths = step[3:]
    return directory, paths[1:] if paths[:1] == [END_OF_OPTIONS] else paths


def is_lone_unstage(command: str, cwd: str) -> bool:
    # Unstaging writes only the index, so it commits nothing
    # while the repo fires no hook on that index write.
    unstaged = get_unstaged_paths(command)
    if unstaged is None or not unstaged[1]:
        return False
    directory, paths = unstaged
    repo = str(Path(cwd, directory or "."))
    if not all(is_literal_file_path(path, repo) for path in paths):
        return False
    return not fires_program_in_repo(repo, "restore")


def get_never_red_problem(evidence_path: Path, command: str, cwd: str | None) -> str | None:
    # A NEVER-RED entry proves no failure, so it stands in for
    # RED only where no production behavior changes.
    intro = f"{evidence_path}'s latest attempt holds only NEVER-RED entries, which cover a commit of test files only"
    if cwd is not None and is_lone_unstage(command, cwd):
        return None
    committed = get_committed_paths(command) if cwd is not None else None
    if not committed or not committed[1]:
        return (
            f"{intro}, and this call's staged paths cannot be read off its text; commit them as "
            "`git diff --cached --quiet && git add <test paths> && git commit -m ...`, or unstage "
            "named files with one `git [-C <dir>] restore --staged <files>`"
        )
    directory, paths = committed
    chain_dir = str(Path(str(cwd), directory or "."))
    production_path = next((path for path in paths if not is_test_path(path, chain_dir)), None)
    if production_path is not None:
        return (
            f"{intro}, but this call stages {production_path}, which is no test file; record a RED "
            "entry for the unit that changes it"
        )
    return None


def is_changed_since(path: Path, moment: datetime) -> bool:
    try:
        return path.stat().st_mtime > moment.timestamp() + HEADER_CLOCK_SLACK_SECONDS
    except OSError:
        return True


def get_red_commit_paths_problem(command: str, cwd: str | None, red_finished_at: datetime) -> str | None:
    committed = get_committed_paths(command) if cwd is not None else None
    if not committed or not committed[1]:
        return (
            "and this call's staged paths cannot be read off its text; commit them as "
            "`git diff --cached --quiet && git add <test and stub paths> && git commit -m ...`"
        )
    directory, paths = committed
    chain_dir = Path(str(cwd), directory or ".")

    # git add reads a dir, an option or pathspec magic as more
    # than the one file whose mtime this check reads.
    unprovable = next(
        (
            path
            for path in paths
            if not is_literal_file_path(path, str(chain_dir))
            or not staged_file_checks.is_file_inside(chain_dir / path, chain_dir)
        ),
        None,
    )
    if unprovable is not None:
        return f"but {unprovable} is no literal file inside {chain_dir}, so no mtime check can date what it stages"
    if not any(is_test_path(path, str(chain_dir)) for path in paths):
        return "but this call stages no test file"
    changed = next((path for path in paths if is_changed_since(chain_dir / path, red_finished_at)), None)
    if changed is not None:
        return f"but {changed} changed after its RED run, so that run does not prove the code this commit holds"
    return None


def get_unnamed_log_problem(command: str, log_paths: list[str | None]) -> str | None:
    unnamed = [str(log_path) for log_path in log_paths if log_path is None or log_path not in command]
    if not unnamed:
        return None
    return f"but its message names no raw log of its RED run ({', '.join(unnamed)}); name each log path in a -m paragraph"


def get_unpinned_digest_problem(command: str, captures: list[tuple[str, str, str | None]]) -> str | None:
    digests = [digest for _, body, _ in captures if (digest := get_recorded_log_digest(body)) is not None]
    unpinned = red_proof.get_unpinned_digest_lines(command, digests)
    if not unpinned:
        return None
    return (
        f"but its message pins no sha256 of its raw log ({', '.join(unpinned)}); put each such line in a -m "
        "paragraph right after its `RED output:` line, since the GREEN step trusts this RED entry only through it"
    )


def get_red_commit_problem(
    evidence_path: Path,
    captures: list[tuple[str, str, str | None]],
    command: str,
    cwd: str | None,
    agent_type: object,
) -> str | None:
    # Before GREEN, only a commit of the tests and stubs the RED
    # run proved may land, and it must point at that run's log.
    entries = get_entries(evidence_path.read_text(encoding="utf-8", errors="replace"))
    if get_closing_green(entries) is not None:
        return None
    red_finished_at = max(stamp for header, _, _ in captures if (stamp := get_entry_time(header)) is not None)
    log_paths = [log_path for _, _, log_path in captures]
    is_verifier = agent_type == red_proof.RED_VERIFIER_AGENT_TYPE
    problem = (
        get_red_commit_paths_problem(command, cwd, red_finished_at)
        or get_unnamed_log_problem(command, log_paths)
        or (get_unpinned_digest_problem(command, captures) if is_verifier else None)
    )
    if problem is None:
        return None
    return (
        f"{evidence_path} holds no GREEN entry after its latest RED or NEVER-RED entry, so only a RED "
        f"commit of tests and stubs may land, {problem}"
    )


def print_deny(problem: str, vendor: str) -> None:
    reason = (
        f"{problem}. tdd-coder commits only after its evidence file holds a confirmed {RED_HEADER} entry, "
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


def is_message_only_commit(arguments: list[str]) -> bool:
    # Any pathspec, any other option, or no message at all
    # (git then opens an editor, a program of its own) fails.
    message_count = 0
    index = 0
    while index < len(arguments):
        word = arguments[index]
        if word in PROSE_MESSAGE_OPTIONS and index + 1 < len(arguments):
            message_count += 1
            index += 2
        elif word.startswith(ATTACHED_MESSAGE_PREFIX):
            message_count += 1
            index += 1
        elif word in PROSE_COMMIT_FLAGS:
            index += 1
        else:
            return False
    return message_count > 0


def get_chain_segments(command: str) -> list[list[str]] | None:
    # The raw text is split, since the word split reads a quoted
    # or escaped && as the same word as the operator. Such an &&
    # stays inside its piece, where it fails as a separator.
    segments = []
    for piece in command.split(CHAIN_TEXT):
        words = get_shell_words(piece)
        if words is None or any(is_separator(word) or UNREADABLE_WORD.search(word) for word in words):
            return None
        segments.append(words)
    return segments


def get_prose_call_paths(segments: list[list[str]]) -> list[str] | None:
    # The paths a lone git add or the guard's commit chain
    # stages, or None for any other call.
    if len(segments) == 1 and segments[0][:2] == ["git", "add"]:
        return get_add_paths(segments[0][2:])
    if len(segments) != 3:
        return None
    check, add, commit = segments
    is_guard_chain = check == EMPTY_INDEX_CHECK and add[:2] == ["git", "add"] and commit[:2] == ["git", "commit"]
    return add[2:] if is_guard_chain and is_message_only_commit(commit[2:]) else None


def get_add_paths(arguments: list[str]) -> list[str]:
    # Any option, a later -- included, fails the path check.
    return arguments[1:] if arguments[:1] == [END_OF_OPTIONS] else arguments


def is_prose_path(path: str, cwd: str) -> bool:
    # A pathspec naming a dir reaches every file under it, and
    # a leading : turns on pathspec magic such as (glob).
    is_literal = not path.startswith(("-", ":")) and UNREADABLE_WORD.search(path) is None
    is_prose = path.lower().endswith(suppression_patterns.PROSE_SUFFIXES)
    return is_literal and is_prose and not (Path(cwd) / path).is_dir()


def is_prose_only_call(command: str, cwd: str | None) -> bool:
    # The raw text is split, not the heredoc-stripped one, so
    # every word the shell reads is checked here.
    #
    # A -C call stages and commits in its own dir, so that
    # repo's paths, .git and config decide, not the cwd's.
    if cwd is None or "#" in command or "\\" in command:
        return False
    segments = get_chain_segments(command)
    chain = get_chain_without_directory(segments) if segments is not None else None
    if chain is None:
        return False
    chain_segments, directory = chain
    chain_dir = str(Path(cwd, directory or "."))
    paths = get_prose_call_paths(chain_segments)
    has_only_prose = bool(paths) and all(is_prose_path(path, chain_dir) for path in paths)
    return has_only_prose and has_dot_git_dir(chain_dir) and not runs_configured_program(chain_dir)


def get_commit_problem(payload: dict, command: str) -> str | None:
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    if not is_possible_commit(command, cwd):
        return None
    if is_prose_only_call(command, cwd):
        return None
    problem = get_run_problem(payload, command, cwd)
    if problem is None:
        return None

    # A read-only call can trip a screen that reads as a commit,
    # so the deny names that screen first, before the evidence
    # it lacks.
    words = get_command_words(command)
    has_bare_glob_part = words is not None and names_bare_glob_part(words)
    note_checks = [(BARE_GLOB_PART_NOTE, has_bare_glob_part), (CD_SCREEN_NOTE, runs_unplaced_script(command))]
    notes = [note for note, applies in note_checks if applies]
    export_word = get_environment_screen_word(hide_search_data_words(hide_capture_free_text(command)))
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
    capture_words = [get_capture_words(window.command) or [] for window in get_capture_windows(records).values()]
    labels = {red_proof.get_capture_label(words) for words in capture_words}
    return sorted(label for label in labels if label is not None)


def get_run_problem(payload: dict, command: str, cwd: str | None) -> str | None:
    records = get_run_records(payload)
    labels = get_run_labels(payload, records)
    label_problem = get_label_problem(labels)
    if label_problem is not None:
        return label_problem

    evidence_path = Path(EVIDENCE_PATH.format(label=labels[0]))
    file_problem = get_evidence_problem(evidence_path, command, cwd) or get_staleness_problem(evidence_path, records)
    if file_problem is not None:
        return file_problem
    vouched_logs = get_vouched_red_logs(evidence_path, records, command, cwd)
    problem = (
        get_stamp_problem(evidence_path, records, vendor=vendor_adapter.vendor_of(payload), vouched_logs=vouched_logs)
        or get_raw_log_problem(evidence_path, records, vouched_logs)
        or get_red_commit_problem(
            evidence_path,
            get_red_captures(evidence_path, records, vouched_logs),
            command,
            cwd,
            payload.get("agent_type"),
        )
    )
    if problem is None and payload.get("agent_type") == red_proof.RED_VERIFIER_AGENT_TYPE:
        record_verifier_stamped_red_pins(evidence_path, records)
    return problem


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


def get_tdd_coder_command(payload: dict | None) -> str | None:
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
    command = get_tdd_coder_command(payload)
    if payload is None or command is None:
        return 0

    try:
        names_pin_store = red_proof.names_red_pin_store(command)
    except Exception:
        names_pin_store = True
    if names_pin_store:
        print_deny_reason(red_proof.RED_PIN_STORE_PROBLEM)
        return 0
    if runs_capture_in_pipe_or_chain(command):
        print_deny_reason(CAPTURE_IN_PIPE_OR_CHAIN_PROBLEM)
        return 0
    problem = get_screened_problem(payload, command)
    if problem is not None:
        print_deny(problem, vendor_adapter.vendor_of(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
