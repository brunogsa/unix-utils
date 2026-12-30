#!/usr/bin/env python3
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from git_ignored import drop_ignored  # noqa: E402

PRUNED_DIR_NAMES = frozenset({"node_modules", "__pycache__"})
SYNCED_BUCKET = "synced"
PRINCIPLES_NAMES = ("CLAUDE.md", "AGENTS.md")
AGENT_SUFFIX = ".md"
DATA_SUFFIX = ".json"
CLAUDE_MD_SHARD = "claude-md"
HELP_FLAGS = ("--help", "-h")

CANDIDATE = re.compile(r"[A-Za-z0-9_./~-]+")
FENCE_LINE = re.compile(r"[ \t\v\f\r]*(?:```|~~~)")
LINK_TARGET = re.compile(r"\]\(([^)\n]+)\)")
BACKTICK_SPAN = re.compile(r"`([^`\n]+)`")
AGENT_NAME_END = rb"(?:[^A-Za-z0-9_.:\n-]|$)"


def print_help():
    print("""gen-shard-manifest.py - Emit the file-shard manifest
consistency-check hands to its per-shard ensemble dispatch.

For each skills/*/ directory, emits a shard listing every file
in it, plus any agents/*.md file it dispatches by name, plus
any other in-repo file its own files reference outside its own
directory. Machine-written .json data files are left out, both
as a skill's own files and as referenced files.

Emits one further dedicated shard containing only CLAUDE.md,
and adds CLAUDE.md to every other shard's file list so
every shard carries the principles that govern it.

Usage:
  gen-shard-manifest.py [path]

No arg: shards ~/.claude/CLAUDE.md and ~/.claude/skills/
Path:   shards <path>/AGENTS.md; skills dir tried as
        <path>/.claude/skills/, then <path>/skills/

Examples:
  gen-shard-manifest.py                    # user config
  gen-shard-manifest.py ~/work/my-project  # repo config

Output format (stdout):
  [SHARD] <slug>
  <absolute file path>
  <absolute file path>

  ...
  <blank line>.

  ... one block per skill, sorted by slug, then a final
  [SHARD] claude-md block containing only CLAUDE.md.

Exit codes:
  0 - manifest emitted

  1 - hard failure (missing skills directory, missing
      CLAUDE.md, or a skills directory with zero skill
      subdirectories) - never an empty manifest.""")


@dataclass(frozen=True)
class Targets:
    principles: str
    skills_dir: str
    skills_dirs_tried: str
    agents_dir: str


@dataclass(frozen=True)
class Roots:
    home: str
    claude_root: str
    principles: str


def find_targets(path_argument, home):
    """The nested-then-sibling skills layout check.sh also
    resolves, so a path argument means the same to both."""
    if not path_argument:
        skills_dir = f"{home}/.claude/skills"
        return Targets(f"{home}/.claude/CLAUDE.md", skills_dir, skills_dir, f"{home}/.claude/agents")
    nested = f"{path_argument}/.claude/skills"
    sibling = f"{path_argument}/skills"
    tried = f"{nested}, {sibling}"
    principles = f"{path_argument}/AGENTS.md"
    if os.path.isdir(sibling) and not os.path.isdir(nested):
        return Targets(principles, sibling, tried, f"{path_argument}/agents")
    return Targets(principles, nested, tried, f"{path_argument}/.claude/agents")


def shell_dirname(path):
    stripped = path.rstrip("/")
    if not stripped:
        return "/" if path else "."
    if "/" not in stripped:
        return "."
    return stripped[: stripped.rfind("/")].rstrip("/") or "/"


def shell_basename(path):
    stripped = path.rstrip("/")
    if not stripped:
        return "/" if path else ""
    return stripped.rsplit("/", 1)[-1]


def physical_dir(path):
    """The directory `cd <path> && pwd -P` lands in: `..` drops
    the component before it, unless that lexical path is no
    directory."""
    lexical = os.path.normpath(path)
    return os.path.realpath(lexical if os.path.isdir(lexical) else path)


def byte_sorted(paths):
    return sorted(paths, key=os.fsencode)


def is_loop_back(folder, child):
    folder_real = os.path.realpath(folder)
    child_real = os.path.realpath(child)
    return folder_real == child_real or folder_real.startswith(child_real + "/")


def list_tree_files(root):
    files = []
    for folder, dir_names, file_names in os.walk(root, followlinks=True):
        dir_names[:] = [
            name for name in dir_names
            if name not in PRUNED_DIR_NAMES and not is_loop_back(folder, f"{folder}/{name}")
        ]
        paths = [f"{folder}/{name}" for name in file_names]
        files.extend(path for path in paths if os.path.isfile(path))
    return files


def list_skill_dirs(skills_dir):
    with os.scandir(skills_dir) as entries:
        dirs = [f"{skills_dir}/{entry.name}" for entry in entries if entry.name != SYNCED_BUCKET and entry.is_dir()]
    return byte_sorted(drop_ignored(dirs))


def list_agent_names(agents_dir):
    if not agents_dir:
        return []
    with os.scandir(agents_dir) as entries:
        names = [entry.name for entry in entries if entry.name.endswith(AGENT_SUFFIX) and entry.is_file()]
    return byte_sorted(names)


def read_bytes(path):
    try:
        return Path(path).read_bytes()
    except OSError:
        return b""


def list_dispatched_agents(skill_dir, agents_dir):
    """The agents/*.md files whose name follows `subAgent=` in
    any file under skill_dir, gitignored files included."""
    contents = [read_bytes(path) for path in list_tree_files(skill_dir)]
    dispatched = []
    for file_name in list_agent_names(agents_dir):
        name = file_name[: -len(AGENT_SUFFIX)] if file_name != AGENT_SUFFIX else file_name
        pattern = re.compile(rb"subAgent=" + re.escape(os.fsencode(name)) + AGENT_NAME_END, re.MULTILINE)
        if any(pattern.search(content) for content in contents):
            dispatched.append(f"{agents_dir}/{file_name}")
    return dispatched


def text_or_none(content):
    """None for content grep in a UTF-8 locale reports as a
    binary file, never printing its matches: a NUL byte or
    invalid UTF-8."""
    if b"\0" in content:
        return None
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return None


def unfenced_text(text):
    kept_lines = []
    is_in_fence = False
    for line in text.split("\n"):
        if FENCE_LINE.match(line):
            is_in_fence = not is_in_fence
        elif not is_in_fence:
            kept_lines.append(line)
    return "\n".join(kept_lines)


def list_ref_candidates(path):
    text = text_or_none(read_bytes(path))
    if text is None:
        return []
    unfenced = unfenced_text(text)
    return LINK_TARGET.findall(unfenced) + BACKTICK_SPAN.findall(unfenced)


def candidate_base(referencing_file, candidate, roots):
    if candidate.startswith("/"):
        return candidate
    if candidate.startswith("~/"):
        return f"{roots.home}/{candidate[2:]}"
    if candidate.startswith("skills/"):
        return f"{roots.claude_root}/{candidate}"
    if candidate in PRINCIPLES_NAMES:
        return roots.principles
    return f"{shell_dirname(referencing_file)}/{candidate}"


def resolve_candidate(referencing_file, candidate, roots):
    """The physical in-repo file a reference names, or None.

    Unlike check-refs.py, which reports a reference that does
    not resolve, this drops it, and returns one canonical
    spelling, since the result becomes a shard's read set.
    """
    candidate = candidate.split("#", 1)[0]
    if not CANDIDATE.fullmatch(candidate):
        return None
    base = candidate_base(referencing_file, candidate, roots)
    folder = shell_dirname(base)
    if not os.path.isdir(folder):
        return None
    path = f"{physical_dir(folder)}/{shell_basename(base)}"
    if not os.path.isfile(path):
        return None
    resolved = os.path.realpath(path)
    return resolved if resolved.startswith(roots.claude_root + "/") else None


def referenced_files(path, roots):
    for candidate in list_ref_candidates(path):
        resolved = resolve_candidate(path, candidate, roots)
        if resolved and not is_data_file(resolved):
            yield resolved


def list_cross_refs(skill_dir, own_files, roots):
    refs = set()
    pending = list(own_files)
    internal = f"{roots.claude_root}/internal-skills/"
    while pending:
        path = pending.pop()
        for resolved in referenced_files(path, roots):
            if resolved in refs or resolved.startswith(skill_dir + "/"):
                continue
            refs.add(resolved)
            if resolved.startswith(internal):
                pending.append(resolved)
    return refs


def is_data_file(path):
    return path.endswith(DATA_SUFFIX)


def format_shard(slug, files):
    lines = "".join(f"{path}\n" for path in byte_sorted(set(files)))
    return f"[SHARD] {slug}\n{lines}\n"


def build_manifest(skill_dirs, kept_files, roots, agents_dir):
    shards = []
    for skill_dir in skill_dirs:
        own_files = [
            path for path in kept_files
            if path.startswith(skill_dir + "/") and not is_data_file(path)
        ]
        if not own_files:
            continue
        files = [
            *own_files,
            *list_dispatched_agents(skill_dir, agents_dir),
            *list_cross_refs(skill_dir, own_files, roots),
            roots.principles,
        ]
        shards.append(format_shard(shell_basename(skill_dir), files))
    shards.append(format_shard(CLAUDE_MD_SHARD, [roots.principles]))
    return "".join(shards)


def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    return 1


def main(arguments):
    path_argument = arguments[0] if arguments else ""
    if path_argument in HELP_FLAGS:
        print_help()
        return 0
    home = os.environ.get("HOME", "")
    targets = find_targets(path_argument, home)
    if not os.path.isdir(targets.skills_dir):
        return fail(f"no skills directory found (tried {targets.skills_dirs_tried})")
    if not os.path.isfile(targets.principles):
        return fail(f"no CLAUDE.md found ({targets.principles})")
    skills_dir = physical_dir(targets.skills_dir)
    skill_dirs = list_skill_dirs(skills_dir)
    if not skill_dirs:
        return fail(f"no skill directories found under {targets.skills_dir}")
    roots = Roots(home, shell_dirname(skills_dir), os.path.realpath(targets.principles))
    agents_dir = physical_dir(targets.agents_dir) if os.path.isdir(targets.agents_dir) else ""
    kept_files = byte_sorted(drop_ignored(list_tree_files(skills_dir)))
    sys.stdout.flush()
    sys.stdout.buffer.write(os.fsencode(build_manifest(skill_dirs, kept_files, roots, agents_dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
