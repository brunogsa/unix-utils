#!/usr/bin/env python3
# check-rename-references.py - name every dangling .sh/.py/.js
# path reference.
#
# It resolves every .sh/.py/.js full path referenced across
# settings.json, every covered install.sh, and every markdown
# file in the two covered repos (unix-utils, oh-my-zsh).
#
# It names any reference that does not resolve to a real
# in-scope file.
#
# Also lints permissions.allow for the single-leading-slash
# absolute-glob defect documented in this repo's CLAUDE.md
# ("Permission-glob caveat").
#
# Manually-run checker: a later task wires this in as a
# blocking Stop hook.
#
# Run directly:
#   check-rename-references.py [--repo DIR]...
#       [--settings PATH] [--native-home DIR]
#       [--foreign-home DIR]
#
# --repo may repeat; defaults to the unix-utils checkout
# this script lives in, plus ~/oh-my-zsh when that checkout
# exists.
#
# --settings defaults to this repo's own settings.json.
#
# --native-home/--foreign-home exist for test isolation
# and for substituting the OTHER personal machine's
# home-directory form before resolving a reference.
#
# A settings entry commonly appears once per platform,
#   e.g. /Users/<mac-user>/... and /home/<linux-user>/...
#
# stdin: none.
#
# stdout: one "FAIL: ..." or "WARN: ..." line per
#   dangling/defective reference; nothing at all for a
#   fully clean scan.
#
# exit: 0 nothing failed (WARN-only findings still
#   allowed), 1 one or more FAIL findings, 2 on a usage
#   error.
import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
UNIX_UTILS_ROOT = SCRIPT_PATH.parents[3]
DEFAULT_SETTINGS_PATH = SCRIPT_PATH.parent.parent / "settings.json"

MAC_HOME = "/Users/brunoagostini"
LINUX_HOME = "/home/brunogsa"

# Standing exclusions: node_modules plus .git. Nested
# checkout roots are skipped too, by is_nested_checkout_root
# below.
#
# A source-scanning walk has no reason to read
# version-control internals and skipping it is what keeps
# the 2-second budget comfortable on a 500-file
# .git directory.
SCRIPT_EXTENSIONS = (".sh", ".py", ".js")

# Extracts a whole path-like run ending in one of the
# three script extensions.
#
# The negative lookbehind/lookahead anchor both ends of the
# token to a non-path-char boundary.
#
# The lookbehind keeps 'perf-check.sh' from ever yielding a
# spurious 'check.sh' match: it rejects starting mid-token,
# since '-' is itself a path-char.
#
# The lookahead keeps 'config.json' from ever matching
# '.js': it rejects an extension immediately followed by a
# word char, i.e. '...js' immediately followed by 'on'.
#
# No special-case post-filtering is needed for either
# boundary.
#
# The mandatory non-dot start char (word/~/$//, or a
# leading './'/'../' relative-path prefix) exists because
# the real corpus surfaced a second class of false
# positive the lookbehind/lookahead alone don't stop.
#
# A bare extension mention ('.py', '*.py', glob patterns)
# or an ellipsis run before a filename ('...check.sh') both
# satisfy '[\w./~$-]*' with zero or dot-only content.
# That extracts a garbage token that names no real file.
#
# Requiring the run to open on an actual path-shaped
# character closes both without narrowing any of the
# legitimate absolute/tilde/$HOME/relative forms above.
#
# The optional '${name}/' prefix keeps a braced shell
# variable in the token, since '{' and '}' are not
# path-chars and the match would otherwise start after '}'.
TOKEN_RE = re.compile(
    r"(?<![\w./~$-])(?:\.{1,2}/|\$\{\w+\}/)?[\w~$/][\w./~$-]*\.(?:sh|py|js)(?![\w])"
)

# A token opening on a shell variable: '$name/...' or
# '${name}/...'. Group 1 is the braced name, group 2 the
# bare one.
SHELL_VARIABLE_PREFIX_RE = re.compile(r"^\$(?:\{(\w+)\}|(\w+))/")

# A shell assignment such as 'codex_scripts=~/repo/scripts',
# optionally behind export/local/readonly. Group 2 is the
# value's first shell word: a quoted string or an unquoted
# run.
SHELL_ASSIGNMENT_RE = re.compile(
    r"^[ \t]*(?:(?:export|local|readonly)[ \t]+)?([A-Za-z_]\w*)="
    r"(\"[^\"\n]*\"|'[^'\n]*'|[^\s;#]*)",
    re.MULTILINE,
)
HOME_VARIABLE_PREFIXES = ("${HOME}", "$HOME")
QUOTE_CHARS = ("'", '"')

PERMISSION_ENTRY_RE = re.compile(r"^(Edit|Write|Read)\((.+)\)$")


def is_excluded(path: Path) -> bool:
    """Return True when path falls under a standing exclusion
    (node_modules or .git), so callers skip it entirely --
    never scanned as a source, never counted."""
    parts = path.parts
    return "node_modules" in parts or ".git" in parts


def is_nested_checkout_root(directory: Path) -> bool:
    """Return True when directory holds its own .git entry -- a
    file for a git worktree checkout, a directory for a nested
    clone -- so it is a separate repo copy, such as an agent
    worktree under .claude/worktrees/, not part of the covered
    repo. Scanning one would re-read the whole repo per copy
    and report references that only exist in that copy."""
    return (directory / ".git").exists()


def iter_in_scope_files(repo_root: Path):
    """Yield every file under repo_root, never descending into a
    standing exclusion or a nested checkout root."""
    for dirpath, dirnames, filenames in os.walk(repo_root):
        current = Path(dirpath)
        dirnames[:] = [
            name for name in dirnames
            if not is_excluded(current / name)
            and not is_nested_checkout_root(current / name)
        ]
        for name in filenames:
            yield current / name


def default_repos():
    repos = [UNIX_UTILS_ROOT]
    oh_my_zsh = Path.home() / "oh-my-zsh"
    if oh_my_zsh.is_dir():
        repos.append(oh_my_zsh)
    return repos


def default_foreign_home(native_home: str) -> str | None:
    """Return the OTHER personal machine's home prefix, so a
    reference written for the platform this run is NOT on
    still resolves. A machine whose home matches neither
    known personal machine (CI, a third machine) gets no
    substitution -- there is nothing to pair it with."""
    if native_home == MAC_HOME:
        return LINUX_HOME
    if native_home == LINUX_HOME:
        return MAC_HOME
    return None


def find_markdown_files(repo_root: Path):
    return sorted(
        p for p in iter_in_scope_files(repo_root)
        if p.suffix == ".md" and p.is_file()
    )


def find_install_scripts(repo_root: Path):
    return sorted(
        p for p in iter_in_scope_files(repo_root)
        if p.name == "install.sh" and p.is_file()
    )


def build_basename_index(repos):
    """Map every in-scope script's basename to its resolved
    path, one pass over both repos. A bare-basename token is
    looked up here and ONLY here -- a full or repo-relative
    token never falls back to this index, which is what keeps
    a dangling full path reported even when a same-named file
    still exists somewhere else in the repo."""
    index = {}
    for repo_root in repos:
        for path in iter_in_scope_files(repo_root):
            if path.suffix in SCRIPT_EXTENSIONS and path.is_file():
                index.setdefault(path.name, path.resolve())
    return index


def substitute_home(token: str, native_home: str, foreign_home: str | None) -> str:
    if foreign_home and (token == foreign_home or token.startswith(foreign_home + "/")):
        return native_home + token[len(foreign_home):]
    return token


def in_scope(path: Path, repos) -> bool:
    for root in repos:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def get_assigned_value(raw_value: str) -> str | None:
    """Return an assignment's value with its quotes stripped and
    a leading ${HOME} written as $HOME, or None when the value
    reads any other shell variable, whose runtime value this
    checker cannot know."""
    value = raw_value
    if len(value) >= 2 and value[0] in QUOTE_CHARS and value[-1] == value[0]:
        value = value[1:-1]
    for prefix in HOME_VARIABLE_PREFIXES:
        if value.startswith(prefix):
            value = "$HOME" + value[len(prefix):]
            break
    remainder = value[len("$HOME"):] if value.startswith("$HOME") else value
    if "$" in remainder:
        return None
    return value


def get_shell_variables(text: str) -> dict:
    """Map each shell variable the text assigns exactly one
    known value to that value. A variable assigned two
    different values, or a value reading another variable,
    is left out, since which one applies is a runtime fact."""
    values_by_name = {}
    for match in SHELL_ASSIGNMENT_RE.finditer(text):
        values = values_by_name.setdefault(match.group(1), set())
        values.add(get_assigned_value(match.group(2)))
    return {
        name: next(iter(values))
        for name, values in values_by_name.items()
        if len(values) == 1 and None not in values
    }


def expand_shell_variable(token: str, shell_variables: dict, native_home: str) -> str | None:
    """Return the token with a leading '$name/' or '${name}/'
    replaced by the variable's assigned value ($HOME by the home
    directory), the token unchanged when it opens on no
    variable, or None when the variable has no known value."""
    match = SHELL_VARIABLE_PREFIX_RE.match(token)
    if not match:
        return token
    name = match.group(1) or match.group(2)
    value = native_home if name == "HOME" else shell_variables.get(name)
    if value is None:
        return None
    return value + "/" + token[match.end():]


@dataclass(frozen=True)
class ScanContext:
    """The inputs every token resolution in one run shares."""
    repos: list[Path]
    basename_index: dict[str, Path]
    native_home: str
    foreign_home: str | None


def get_expanded_token(token: str, shell_variables: dict, context: ScanContext) -> str | None:
    """Return the token with its leading shell variable, foreign
    home, $HOME or ~ written out, or None when it opens on a
    shell variable with no known value."""
    expanded = expand_shell_variable(token, shell_variables, context.native_home)
    if expanded is None:
        return None
    token = substitute_home(expanded, context.native_home, context.foreign_home)
    if token.startswith("$HOME"):
        return context.native_home + token[len("$HOME"):]
    if token.startswith("~"):
        return context.native_home + token[1:]
    return token


def resolve_relative_token(token: str, source_file: Path, repos):
    """Return (report_key, exists) for a relative token, tried
    against the source file's directory and then each repo
    root, or None when it lands outside every covered repo."""
    for base in [source_file.parent, *repos]:
        candidate = (base / token).resolve(strict=False)
        if candidate.exists():
            return (str(candidate), True) if in_scope(candidate, repos) else None
    fallback = (source_file.parent / token).resolve(strict=False)
    if not in_scope(fallback, repos):
        return None
    return (str(fallback), False)


def resolve_token(token: str, source_file: Path, shell_variables: dict,
                   context: ScanContext):
    """Return (report_key, exists) for a dangling/defective
    token, or None when the token is a pass (resolves in
    scope), opens on a shell variable with no known value, or
    is not this checker's concern at all (resolves outside
    every covered repo -- reported as nothing, not even
    a pass line)."""
    expanded = get_expanded_token(token, shell_variables, context)
    if expanded is None:
        return None

    if expanded.startswith("/"):
        resolved = Path(expanded).resolve(strict=False)
        if not in_scope(resolved, context.repos):
            return None
        return (str(resolved), resolved.exists())

    if "/" in expanded:
        return resolve_relative_token(expanded, source_file, context.repos)

    # bare basename: looked up in the repo-wide index only.
    if expanded in context.basename_index:
        return None
    return (expanded, False)


def scan_source(source_file: Path, severity: str, context: ScanContext, findings):
    text = source_file.read_text(encoding="utf-8", errors="replace")
    shell_variables = get_shell_variables(text)
    unique_tokens = set(TOKEN_RE.findall(text))
    for token in unique_tokens:
        result = resolve_token(token, source_file, shell_variables, context)
        if result is None:
            continue
        key, exists = result
        if exists:
            continue
        finding = findings.setdefault(key, {"severity": severity, "sources": set()})
        finding["sources"].add(str(source_file))
        if severity == "FAIL":
            finding["severity"] = "FAIL"


def scan_permission_globs(settings_path: Path, findings):
    """An Edit/Write/Read permissions.allow entry whose
    glob is a filesystem-absolute path needs a DOUBLE leading
    slash to be read as absolute rather than
    project-root-relative (this repo's CLAUDE.md,
    'Permission-glob caveat'). Scoped strictly to
    permissions.allow -- Bash(...) entries are command
    patterns, not path globs, and a single leading slash
    there is legitimate."""
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    for entry in data.get("permissions", {}).get("allow", []):
        match = PERMISSION_ENTRY_RE.match(entry)
        if not match:
            continue
        glob = match.group(2)
        if glob.startswith("/") and not glob.startswith("//"):
            key = f"permissions.allow: {entry}"
            finding = findings.setdefault(
                key, {"severity": "FAIL", "sources": set()}
            )
            finding["sources"].add(str(settings_path))
            finding["severity"] = "FAIL"


def run_scan(repos, settings_path: Path, native_home: str, foreign_home: str | None):
    context = ScanContext(
        repos=repos,
        basename_index=build_basename_index(repos),
        native_home=native_home,
        foreign_home=foreign_home,
    )
    findings = {}

    if settings_path.is_file():
        scan_source(settings_path, "FAIL", context, findings)
        scan_permission_globs(settings_path, findings)

    for repo_root in repos:
        for install_sh in find_install_scripts(repo_root):
            scan_source(install_sh, "FAIL", context, findings)
        for markdown_file in find_markdown_files(repo_root):
            scan_source(markdown_file, "WARN", context, findings)

    return findings


def print_findings(findings) -> bool:
    """Print one line per finding, sorted for deterministic
    output. Returns whether any FAIL-severity finding was
    printed."""
    any_failed = False
    for key in sorted(findings):
        finding = findings[key]
        sources = ", ".join(sorted(finding["sources"]))
        print(f"{finding['severity']}: {key}: referenced from {sources}")
        if finding["severity"] == "FAIL":
            any_failed = True
    return any_failed


def main(argv=None):
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument(
        "--repo", action="append", default=None,
        help="repo root to scan; may repeat (default: unix-utils + oh-my-zsh)",
    )
    parser.add_argument("--settings", default=None)
    parser.add_argument("--native-home", default=None)
    parser.add_argument("--foreign-home", default=None)
    args = parser.parse_args(argv)

    repo_args = args.repo if args.repo is not None else default_repos()
    repos = [Path(r).expanduser().resolve() for r in repo_args if Path(r).is_dir()]

    settings_path = (
        Path(args.settings).expanduser().resolve()
        if args.settings is not None
        else DEFAULT_SETTINGS_PATH
    )

    native_home = args.native_home if args.native_home is not None else str(Path.home())
    foreign_home = (
        args.foreign_home
        if args.foreign_home is not None
        else default_foreign_home(native_home)
    )

    findings = run_scan(repos, settings_path, native_home, foreign_home)
    any_failed = print_findings(findings)
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
