import os
import re
import subprocess

GITHUB_CLONE_URL = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
REVIEW_CLONE_OPTIONS = [
    "--no-checkout", "--template=", "--no-recurse-submodules",
    "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
]
GITHUB_CREDENTIAL_OPTIONS = ["-c", "credential.helper=!gh auth git-credential"]
REVIEW_FETCH_REFS = (
    re.compile(r"refs/pull/[1-9][0-9]*/head:refs/pinned/head"),
    re.compile(r"refs/heads/[A-Za-z0-9_./-]+:refs/pinned/base"),
)
INSPECTION_COMMANDS = {
    "status", "diff", "log", "show", "rev-parse", "rev-list", "ls-files", "cat-file",
    "merge-base", "describe", "ls-tree", "for-each-ref", "show-ref", "ls-remote",
    "check-ref-format", "blame",
}
WRITING_OPTIONS = {
    "--output", "--ext-diff", "--textconv", "--exec", "--exec-path", "--filters",
    "--stdin", "--upload-pack", "--exclude-hidden",
}


def _get_review_clone_violation(*, args, git_dir):
    remaining = args[len(REVIEW_CLONE_OPTIONS):]
    if remaining[:2] == GITHUB_CREDENTIAL_OPTIONS:
        remaining = remaining[2:]
    has_review_options = args[:len(REVIEW_CLONE_OPTIONS)] == REVIEW_CLONE_OPTIONS
    if git_dir is not None or not has_review_options or len(remaining) != 2:
        return "isolated git clone requires the PR review options and an explicit destination", "clone"
    url, destination = remaining
    if not GITHUB_CLONE_URL.fullmatch(url) or not os.path.isabs(destination):
        return "isolated git clone requires a GitHub HTTPS URL and an absolute destination", "clone"
    return None


def _has_review_clone_config(git_dir):
    environment = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    try:
        result = subprocess.run(
            ["git", "-C", git_dir, "config", "--local", "--no-includes", "--null", "--list"],
            env=environment, capture_output=True, text=True, timeout=2,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return False
    if result.returncode:
        return False
    entries = [entry.partition("\n") for entry in result.stdout.split("\0") if entry]
    hooks_paths = [value for key, _, value in entries if key == "core.hookspath"]
    fsmonitors = [value for key, _, value in entries if key == "core.fsmonitor"]
    origin_urls = [value for key, _, value in entries if key == "remote.origin.url"]
    has_config_includes = any(key.startswith(("include.", "includeif.")) for key, _, _ in entries)
    has_disabled_hooks = hooks_paths == ["/dev/null"] and fsmonitors == ["false"]
    has_github_origin = len(origin_urls) == 1 and GITHUB_CLONE_URL.fullmatch(origin_urls[0])
    return has_disabled_hooks and bool(has_github_origin) and not has_config_includes


def _get_review_fetch_violation(args):
    if args[:2] != ["--no-recurse-submodules", "origin"] or len(args) != 4:
        return "isolated git fetch takes only the two PR review refspecs from origin", None
    if not all(pattern.fullmatch(ref) for pattern, ref in zip(REVIEW_FETCH_REFS, args[2:])):
        return "isolated git fetch writes only the pinned PR head and base refs", None
    return None


def check_inspection_options(args):
    for arg in args:
        if arg == "--":
            return None
        option, _, _ = arg.partition("=")
        if option.startswith("--") and any(disallowed.startswith(option) for disallowed in WRITING_OPTIONS):
            return f"option {option} is not allowed"
    return None


def get_review_git_violation(*, subcommand, args, git_dir) -> tuple[str, str | None] | None:
    if subcommand == "clone":
        return _get_review_clone_violation(args=args, git_dir=git_dir)
    if not git_dir or not os.path.isabs(git_dir) or not _has_review_clone_config(git_dir):
        return "isolated Git commands after clone require an absolute review clone path", None
    if subcommand == "fetch":
        return _get_review_fetch_violation(args)
    if subcommand in INSPECTION_COMMANDS:
        rule = check_inspection_options(args)
        return (rule, subcommand) if rule else None
    is_pinned_branch = len(args) == 3 and args[0] == "-c" and args[2] == "refs/pinned/head"
    if subcommand == "switch" and is_pinned_branch and re.fullmatch(r"pr-[1-9][0-9]*", args[1]):
        return None
    return "isolated Git configuration is limited to PR review commands", None
