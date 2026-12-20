import os
import re
import subprocess
from pathlib import Path
from runpy import run_path


parse_args = run_path(str(Path(__file__).with_name("git_guard_shell.py")))["parse_args"]
PROTECTED_BRANCHES = {"main", "master", "head"}
HTTPS_CLONE_URL = re.compile(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/[A-Za-z0-9_./~%+-]+")
BRANCH_LISTING = {"-a", "--all", "-r", "--remotes", "-l", "--list", "-v", "-vv", "--verbose",
                  "--show-current", "--merged", "--no-merged", "--contains"}


def is_protected_branch(name):
    """True for main, master or HEAD under any spelling git
    resolves to them, and for any revision expression."""
    short = re.sub(r"^(refs/)?heads/", "", name)
    is_expression = short == "@" or "@{" in short or any(char in short for char in "^~")
    return is_expression or short.startswith("refs/") or short.casefold() in PROTECTED_BRANCHES


def is_full_object_id(source, base_dir):
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", source):
        return False
    object_format = subprocess.run(
        ["git", "-C", base_dir, "rev-parse", "--show-object-format"],
        capture_output=True, text=True, check=False,
    )
    full_length = {"sha1": 40, "sha256": 64}.get(object_format.stdout.strip())
    return object_format.returncode == 0 and len(source) == full_length


def is_ref_name(ref, base_dir):
    result = subprocess.run(
        ["git", "-C", base_dir, "check-ref-format", ref],
        capture_output=True, check=False,
    )
    return result.returncode == 0


def check_push(args, base_dir):
    options = args[:-2]
    if len(args) < 2 or args[-2] != "origin" or len(options) > 1:
        return "git push names exactly origin and one explicit branch refspec"
    source, _, destination = args[-1].partition(":")
    if (not destination.startswith("refs/heads/") or destination.removeprefix("refs/heads/").startswith(("-", "+"))
            or is_protected_branch(destination)
            or not is_ref_name(destination, base_dir)):
        return f"git push may not push {args[-1]}"
    same_branch = source == destination
    pinned = source.endswith("^{commit}") and is_full_object_id(source.removesuffix("^{commit}"), base_dir)
    if not (same_branch or pinned):
        return f"git push may not push {args[-1]}"
    if options:
        option = options[0]
        if same_branch and option in {"-u", "--set-upstream"}:
            return None
        if not option.startswith("--force-with-lease=") or not lease_matches(
            option.removeprefix("--force-with-lease="), destination, base_dir
        ):
            return f"option {option} is not allowed for this refspec"
    return None


def lease_matches(lease, destination, base_dir):
    expected_ref, _, expected_id = lease.partition(":")
    return expected_ref == destination and is_full_object_id(expected_id, base_dir)


def check_reset(args, _base_dir):
    parse_args(args, {"--soft", "--mixed", "-q", "--"})
    return None


def check_clean(args, _base_dir):
    for arg in args:
        is_allowed_short = arg.startswith("-") and not arg.startswith("--") and set(arg[1:]) <= set("ndxXq")
        if arg.startswith("-") and arg != "--dry-run" and not is_allowed_short:
            return f"option {arg} is not allowed"
    is_dry_run = any(arg == "--dry-run" or (arg.startswith("-") and "n" in arg and arg[1] != "-") for arg in args)
    return None if is_dry_run else "git clean must be a dry run (-n or --dry-run)"


def check_branch(args, _base_dir):
    args = [arg for arg in args if not arg.startswith(("--sort=", "--format="))]
    parse_args(args, BRANCH_LISTING | {"-d", "--delete"})
    return None


# Each worktree action: its flags, its options taking a
# value, and the fewest and most positionals it accepts.
WORKTREE_ACTIONS = {
    "add": ({"--detach"}, {"-b"}, 1, 2),
    "list": ({"--porcelain"}, set(), 0, 0),
    "remove": (set(), set(), 1, 1),
    "unlock": (set(), set(), 1, 1),
    "prune": ({"-n", "--dry-run", "-v"}, set(), 0, 0),
}


def check_worktree(args, _base_dir):
    if not args or args[0] not in WORKTREE_ACTIONS:
        return "git worktree runs only add, list, remove, unlock or prune"
    flags, valued, fewest, most = WORKTREE_ACTIONS[args[0]]
    _, positionals, _ = parse_args(args[1:], flags, valued)
    return None if fewest <= len(positionals) <= most else f"wrong number of paths for git worktree {args[0]}"


def check_switch(args, _base_dir):
    options, positionals, _ = parse_args(args, {"--detach"}, {"-c", "--create"})
    if len(options) > 1 or len(positionals) > 1 or not (positionals or options in (["-c"], ["--create"])):
        return "git switch takes a branch, -c <new-branch> [<start>] or --detach <ref>"
    return None


def check_merge(args, _base_dir):
    if args in (["--continue"], ["--abort"]):
        return None
    options, positionals, _ = parse_args(args, {"--ff-only", "--no-edit"}, {"-m", "--message"})
    if len(positionals) != 1 or len(options) > 2:
        return "git merge takes one ref with --ff-only, --no-edit or -m <message>"
    return None


def check_rebase(args, _base_dir):
    if args in (["--continue"], ["--abort"], ["--skip"]):
        return None
    options, positionals, _ = parse_args(args, {"--update-refs"}, {"--onto"})
    if len(positionals) == 1 or (len(positionals) == 2 and "--onto" in options):
        return None
    return "git rebase takes one upstream, or --onto <new-base> <old-base> [<branch>]"


def is_existing_absolute_local_repository(source):
    """A `::` would let git read the path as a transport helper
    (`ext::`)."""
    return os.path.isabs(source) and "::" not in source and os.path.isdir(source)


def check_clone(args, _base_dir):
    options, positionals, _ = parse_args(args, {"--bare", "--no-checkout", "--no-recurse-submodules"})
    is_https_clone = ("--bare" not in options and len(positionals) in (1, 2)
                      and HTTPS_CLONE_URL.fullmatch(positionals[0]))
    is_local_clone = (len(positionals) == 2 and is_existing_absolute_local_repository(positionals[0])
                      and os.path.isabs(positionals[1]))
    if is_https_clone or is_local_clone:
        return None
    return ("git clone takes one HTTPS repository URL and an optional destination directory,"
            " or an existing absolute local repository and an absolute destination directory")


def check_fetch(args, _base_dir):
    args = [word for arg in args for word in (arg.split("=", 1) if arg.startswith("--depth=") else [arg])]
    depth_options = [index for index, arg in enumerate(args) if arg == "--depth"]
    if depth_options and not valid_fetch_depth(args, depth_options):
        return "git fetch takes one positive decimal --depth"
    _, positionals, _ = parse_args(args, {"--prune", "-p", "--tags", "--no-tags"}, {"--depth"})
    if not positionals or positionals[0] != "origin":
        return "git fetch names origin"
    if any(":" in ref or ref.startswith("+") for ref in positionals[1:]):
        return "git fetch takes only source refs from origin"
    return None


def valid_fetch_depth(args, options):
    return (
        len(options) == 1 and options[0] + 1 < len(args)
        and re.fullmatch(r"0*[1-9][0-9]*", args[options[0] + 1]) is not None
    )


def check_cherry_pick(args, _base_dir):
    if args == ["--abort"]:
        return None
    if len(args) == 2 and args[0] == "-n" and re.fullmatch(r"(?![-^])(?!.*\.\.)(?!.*\^[@!-]).+", args[1]):
        return None
    return "git cherry-pick supports --abort or -n <one ref>"


def check_remote(args, _base_dir):
    if args in ([], ["-v"], ["--verbose"]) or (
        len(args) == 2 and args[0] == "get-url" and not args[1].startswith("-")
    ):
        return None
    return "git remote supports -v or get-url <remote>"


def check_init(args, _base_dir):
    args = [word for arg in args for word in (arg.split("=", 1) if arg.startswith("--initial-branch=") else [arg])]
    _, positionals, _ = parse_args(args, {"-q", "--quiet"}, {"-b", "--initial-branch"})
    if len(positionals) <= 1 and all(os.path.isabs(directory) for directory in positionals):
        return None
    return "git init takes [-q] [-b <branch>] and at most one absolute directory"


WRITABLE_CONFIG_KEYS = {"user.name", "user.email"}


def is_identity_config_write(args):
    key_and_value = args[1:] if args[:1] == ["--local"] else args
    if len(key_and_value) != 2:
        return False
    key, value = key_and_value
    return key.lower() in WRITABLE_CONFIG_KEYS and not value.startswith("-")


def check_config(args, _base_dir):
    if is_identity_config_write(args):
        return None
    if args[:1] in (["get"], ["list"]):
        options = {"--get-all", "--show-origin", "--show-scope", "--local", "--global", "--system"}
        _, positionals, _ = parse_args(args[1:], options)
        if len(positionals) == int(args[0] == "get"):
            return None
    else:
        reads = {"--get", "--get-all", "--get-regexp", "--list", "-l"}
        options, positionals, _ = parse_args(args, reads | {"--show-origin", "--show-scope", "--local", "--global", "--system"})
        actions = [option for option in options if option in reads]
        if len(actions) == 1 and len(positionals) == int(actions[0] not in {"--list", "-l"}):
            return None
    return "git config supports read-only get and list forms, and writes only user.name or user.email"


def check_symbolic_ref(args, _base_dir):
    options, positionals, _ = parse_args(args, {"-q", "--quiet", "--short"})
    if positionals != ["HEAD"] or len(options) > 2:
        return "git symbolic-ref supports [-q|--quiet] [--short] HEAD"
    return None


def check_mv(args, _base_dir):
    options = args[:args.index("--")] if "--" in args else args
    is_forced = any(arg == "--force" or (arg[:1] == "-" and arg[1:2] != "-" and "f" in arg) for arg in options)
    if is_forced:
        return ("git mv -f can overwrite an existing destination and lose the untracked file there;"
                " move the destination aside first, then run git mv without -f")
    _, positionals, paths = parse_args(args, {"-n", "--dry-run", "-v", "--verbose", "--"})
    mv_paths = positionals + (paths or [])
    if len(mv_paths) < 2:
        return "git mv takes a source and a destination, or several sources and a destination folder"
    git_dir_path = next((path for path in mv_paths if is_inside_git_dir(path)), None)
    if git_dir_path:
        return f"git mv path {git_dir_path} is inside .git, where git reports an invalid path yet still moves the file"
    return None


def is_inside_git_dir(path):
    """True when a normalized path has a .git component in any
    case, since macOS ignores case."""
    return any(part.lower() == ".git" for part in Path(os.path.normpath(path)).parts)


FORM_CHECKS = {
    "push": check_push, "reset": check_reset, "clean": check_clean,
    "branch": check_branch, "worktree": check_worktree, "switch": check_switch,
    "merge": check_merge, "rebase": check_rebase, "fetch": check_fetch,
    "cherry-pick": check_cherry_pick, "remote": check_remote, "config": check_config,
    "symbolic-ref": check_symbolic_ref, "clone": check_clone, "init": check_init, "mv": check_mv,
}
