"""Check what one staging step of the guarded commit chain
stages.

The git guard (check-git-commands.py) loads this module and
blocks with the rule a check returns; each check returns None
when the step may run.
"""

import os
import stat
import subprocess
from pathlib import Path

# git-hunk stage options that pick lines inside one hunk.
LINE_SELECTION_OPTIONS = {"-l", "--include-matching", "--exclude-matching"}

# Gitignored folders holding work-repo data; a public commit
# must never carry them.
GITIGNORED_FOLDERS = ("/skills/improve-from-user/learning-store",
                      "/skills/improve-from-user/run-values",
                      "/skills/usage-audit/review-pointers",
                      "/skills/quality-gate/task-review-locks",
                      "/skills/watch-pr/watch-locks",
                      "/skills/watch-pr/watch-state",
                      "/skills/watch-pr/clones")

# The first bytes that mark a file as a script meant to run.
SHEBANG = b"#!"


def get_hunk_stage_operands(args):
    """Return the hunk ids or paths git-hunk stage gets.

    Drop one line-selection option and its value when it follows
    exactly one operand; any other option stays, for the caller
    to refuse."""
    if len(args) != 3:
        return args
    operand, option, value = args
    if option in LINE_SELECTION_OPTIONS and not value.startswith("-"):
        return [operand]
    return args


def get_staging_step_rule(*, staged, is_git_add, cwd, chain_dir):
    """Return the rule a staging step breaks, or None.

    staged holds the step's paths or hunk ids; a git add step's
    scripts need the execute bit, and a git-hunk step must run
    in the repo the chain commits."""
    rule = get_gitignored_operand_rule(staged, chain_dir)
    if rule is None and is_git_add:
        rule = get_non_executable_script_rule(staged, chain_dir)
    if rule is None and not is_git_add:
        rule = get_git_hunk_repo_rule(cwd, chain_dir)
    return rule


def is_gitignored_runtime_path(path):
    return any(folder + "/" in f"{path}/" for folder in GITIGNORED_FOLDERS)


def get_staged_gitignored_path(base_dir):
    staged = subprocess.run(["git", "-C", base_dir, "diff", "--cached", "--name-only", "-z"],
                            capture_output=True, text=True)
    if staged.returncode != 0:
        return None
    for path in filter(None, staged.stdout.split("\0")):
        if is_gitignored_runtime_path(f"/{path}"):
            return path
    return None


def get_gitignored_operand_rule(staged, base_dir):
    for operand in staged:
        full_path = os.path.normpath(os.path.join(base_dir, operand))
        if is_gitignored_runtime_path(full_path):
            return (f"{operand} is inside a gitignored runtime folder"
                    " that holds work-repo data; never stage it")
    return None


def is_non_executable_script(path):
    """True for a regular file that starts with a #! shebang but
    lacks the owner-execute bit. A missing path, a directory or
    a symlink is never one: git add reports the first two, and
    git records no mode bits for a symlink."""
    try:
        mode = os.lstat(path).st_mode
        if not stat.S_ISREG(mode) or mode & stat.S_IXUSR:
            return False
        with open(path, "rb") as file:
            return file.read(len(SHEBANG)) == SHEBANG
    except OSError:
        return False


def list_files_git_add_stages(full_path, repo_root):
    """The file itself, or every changed or untracked,
    non-ignored file under a directory operand, since those are
    the ones git add stages. An unchanged tracked file stays
    out. A symlinked directory is one entry git records without
    following it.

    Git runs from the chain's repository with fsmonitor off and
    the operand as a pathspec, since a nested repository inside
    the operand brings its own config, which can name a command
    to run."""
    if not os.path.isdir(full_path) or os.path.islink(full_path):
        return [full_path]
    listed = subprocess.run(
        ["git", "-C", repo_root, "-c", "core.fsmonitor=false", "ls-files", "-z",
         "--modified", "--others", "--exclude-standard", "--", full_path],
        capture_output=True, text=True, check=False,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"}).stdout
    return [os.path.join(repo_root, name) for name in listed.split("\0") if name]


def get_non_executable_script_rule(staged, base_dir):
    """A shebang script git would record as 100644 gives every
    caller of it permission denied."""
    repo_root = find_repo_root(base_dir)
    for operand in staged:
        full_path = os.path.normpath(os.path.join(base_dir, operand))
        for path in list_files_git_add_stages(full_path, repo_root):
            if is_non_executable_script(path):
                return (f"{os.path.relpath(path, base_dir)} starts with a #! shebang but lacks"
                        f" the execute bit; run chmod +x {path}, then re-run the chain")
    return None


def find_repo_root(base_dir):
    for directory in (base_dir, *Path(base_dir).parents):
        if (Path(directory) / ".git").exists():
            return os.path.normpath(directory)
    return base_dir


def get_real_repo_root(directory):
    """Return the root of the repo holding an existing
    directory, or None.

    Symlinks resolve first, so a linked path still walks up to
    its repo's .git. A missing directory never falls back to a
    parent, since git -C on it fails instead of using that
    parent."""
    resolved = Path(os.path.realpath(directory))
    if not resolved.is_dir():
        return None
    for parent in (resolved, *resolved.parents):
        if (parent / ".git").exists():
            return str(parent)
    return None


def get_git_hunk_repo_rule(cwd, chain_dir):
    """git-hunk stages in the cwd's repo, so a cwd outside the
    repo the chain commits leaves those lines staged there."""
    chain_root = get_real_repo_root(chain_dir)
    if chain_root is None:
        return (f"{chain_dir} is not an existing directory inside a repository:"
                " name the repository the chain commits after -C")
    if get_real_repo_root(cwd) != chain_root:
        return (f"git-hunk has no -C and stages in the repository of the shell's cwd, not in {chain_dir}:"
                " run the chain from that repository with no -C, or stage with git add")
    return None
