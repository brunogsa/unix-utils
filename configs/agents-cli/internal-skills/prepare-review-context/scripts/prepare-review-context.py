#!/usr/bin/env python3

import argparse
import json
import os
import re
import subprocess
import sys
from collections import deque
from pathlib import Path


def arguments():
    parser = argparse.ArgumentParser(
        description="Prepare pinned review inputs and publish context.json when ready."
    )
    parser.add_argument("--repo", type=Path, required=True, help="Review checkout")
    parser.add_argument("--base-sha", required=True, help="Full merge-base commit SHA")
    parser.add_argument("--start-sha", required=True, help="Full comparison start commit SHA")
    parser.add_argument("--reviewed-sha", required=True, help="Full reviewed HEAD commit SHA")
    parser.add_argument("--out-dir", type=Path, required=True, help="New or empty context directory")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--working-tree", action="store_true", help="Include tracked local edits")
    scope.add_argument("--exclude-through", help="Full base tip SHA to exclude during re-review")
    scope.add_argument("--diff-file", type=Path, help="Full PR patch already pinned by the caller")
    return parser.parse_args()


def git(repo, *args):
    command = [
        "git", "--no-pager", "--no-replace-objects", "--no-optional-locks", "-C", str(repo),
        "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *args,
    ]
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"git {args[0]} exited {result.returncode}: {detail}")
    return result.stdout


def require_commit(repo, sha):
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", sha):
        raise ValueError(f"Expected a full commit SHA: {sha}")
    resolved = git(repo, "rev-parse", "--verify", f"{sha}^{{commit}}").decode().strip()
    if resolved != sha:
        raise ValueError(f"Expected a commit object at {sha}")


def require_head(repo, reviewed):
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    if head != reviewed:
        raise ValueError(f"HEAD is {head}, expected reviewed commit {reviewed}")


def changed_entries(raw, *, raw_diff=False):
    fields = iter(raw.split(b"\0"))
    for status in fields:
        status = status.strip()
        if not status:
            continue
        if raw_diff:
            status = status.split()[-1]
        first = os.fsdecode(next(fields))
        paths = (first,)
        if status.startswith((b"C", b"R")) and status[1:].isdigit():
            paths = (first, os.fsdecode(next(fields)))
        yield status.decode("ascii"), paths


def comparison(repo, args):
    readable_diff = (
        "--no-ext-diff", "--no-textconv", "--no-color", "--submodule=short",
        "--src-prefix=a/", "--dst-prefix=b/", "-M", "-U20",
    )
    revisions = (args.start_sha,) if args.working_tree else (args.start_sha, args.reviewed_sha)
    log_range = [f"{args.start_sha}..{args.reviewed_sha}"]
    if args.exclude_through:
        log_range += ["--not", args.exclude_through]
        scope = ("log", "--format=", "--cc", "--reverse", *readable_diff)
        patch = git(repo, *scope, "--patch", *log_range)
        changes = git(repo, *scope, "--name-status", "-z", *log_range)
        return patch, list(changed_entries(changes)), log_range

    if args.diff_file:
        changes = git(repo, "diff", "--name-status", "-z", *readable_diff, *revisions, "--")
        patch = args.diff_file.read_bytes()
        if changes and not contains_patch(patch):
            raise ValueError(f"Supplied PR diff contains no patch for the changed paths: {args.diff_file}")
        return patch, list(changed_entries(changes)), log_range

    raw = git(repo, "diff", "--raw", "--patch", "-z", *readable_diff, *revisions, "--")
    changes, _, patch = raw.partition(b"\0\0")
    return patch, list(changed_entries(changes, raw_diff=True)), log_range


def base_tree(repo, sha):
    tree = {}
    for record in git(repo, "ls-tree", "-r", "-t", "-z", sha).split(b"\0"):
        if record:
            metadata, path = record.split(b"\t", 1)
            mode, kind, sha = metadata.decode().split()
            tree[os.fsdecode(path)] = (mode, kind, sha)
    return tree


def link_components(path, candidate, raw_target, visited):
    target = os.fsdecode(raw_target)
    if target.startswith("/") or candidate in visited:
        raise ValueError(f"Invalid base instruction link: {path} → {target}")
    visited.add(candidate)
    return target.split("/")


def instruction_target(path, tree, read_blob):
    remaining = deque(path.split("/"))
    directory = []
    visited = set()
    while remaining:
        name = remaining.popleft()
        if name in ("", "."):
            continue
        if name == "..":
            if not directory:
                raise ValueError(f"Base instruction link leaves the repository: {path}")
            directory.pop()
            continue
        candidate = "/".join([*directory, name])
        mode, kind, sha = tree.get(candidate, ("", "", ""))
        if mode == "120000":
            components = link_components(path, candidate, read_blob(sha), visited)
            remaining.extendleft(reversed(components))
        elif kind == "tree":
            directory.append(name)
        elif kind == "blob" and not remaining:
            return candidate, sha
        else:
            break
    raise ValueError(f"Base instruction is unavailable in the base tree: {path}")


def scoped_rule_paths(path, tree):
    parents = path.split("/")[:-1]
    for depth in range(len(parents) + 1):
        for filename in ("AGENTS.md", "CLAUDE.md"):
            candidate = "/".join([*parents[:depth], filename])
            if candidate in tree:
                yield candidate


def render_base_rules(repo, base_sha, changed_paths):
    tree = base_tree(repo, base_sha)
    blobs = {}
    targets = {}
    rules = {}

    def read_blob(sha):
        if sha not in blobs:
            blobs[sha] = git(repo, "cat-file", "blob", sha)
        return blobs[sha]

    lines = [f"# Applicable base instructions at {base_sha}", ""]
    for path in sorted(changed_paths):
        pointers = []
        for instruction in scoped_rule_paths(path, tree):
            if instruction not in targets:
                targets[instruction] = instruction_target(instruction, tree, read_blob)
            target, sha = targets[instruction]
            rules.setdefault(sha, target)
            pointers.append(f"- \x60{instruction}\x60 → \x60{target}\x60 ({sha})")
        lines.extend([f"## \x60{path}\x60", "", *(pointers or ["No applicable base instructions."]), ""])
    if not changed_paths:
        lines.extend(["No changed paths. No applicable base instructions.", ""])

    for sha, target in rules.items():
        content = read_blob(sha).decode("utf-8").rstrip("\n")
        lines.extend([f"## Instruction content: \x60{target}\x60 ({sha})", "", content, ""])
    return "\n".join(lines)


def printable_path(path):
    if any(ord(char) < 32 or 0xDC80 <= ord(char) <= 0xDCFF for char in path):
        return json.dumps(path)
    return path


def contains_patch(patch):
    return bool(re.search(rb"^diff --", patch, re.MULTILINE))


def publish(out_dir, artifacts, context):
    out_dir.mkdir(parents=True, exist_ok=True)
    marker = out_dir / ".preparing"
    stream = marker.open("x", encoding="utf-8")
    try:
        with stream:
            if any(entry != marker for entry in out_dir.iterdir()):
                raise ValueError(f"Context directory is not empty: {out_dir}")
            for name, content in artifacts.items():
                (out_dir / name).write_bytes(content)
            json.dump(context, stream, indent=2)
            stream.write("\n")
        marker.rename(out_dir / "context.json")
    except (OSError, ValueError):
        marker.unlink(missing_ok=True)
        raise


def prepare(args):
    if args.diff_file and args.start_sha != args.base_sha:
        raise ValueError("--diff-file requires the comparison to start at the merge base")
    repo = Path(os.fsdecode(git(args.repo, "rev-parse", "--show-toplevel").rstrip(b"\n")))
    for sha in (args.base_sha, args.start_sha, args.reviewed_sha, args.exclude_through):
        if sha is not None:
            require_commit(repo, sha)
    require_head(repo, args.reviewed_sha)

    patch, changes, log_range = comparison(repo, args)
    change_lines = ["\t".join([status, *map(printable_path, paths)]) for status, paths in changes]
    changed_paths = {path for _, paths in changes for path in paths}
    artifacts = {
        "diff.patch": patch,
        "changed-paths.txt": "\n".join([*change_lines, ""]).encode(),
        "commit-messages.txt": git(repo, "log", "--format=%B%n---%n", *log_range, "--"),
        "base-rules.md": render_base_rules(repo, args.base_sha, changed_paths).encode("utf-8", errors="backslashreplace"),
    }
    require_head(repo, args.reviewed_sha)
    scope = "committed range and tracked working-tree changes" if args.working_tree else "committed range"
    if args.exclude_through:
        scope = "new commits and merge resolutions, excluding the base history"
    context = {
        "repo": str(repo),
        "base_sha": args.base_sha,
        "start_sha": args.start_sha,
        "reviewed_sha": args.reviewed_sha,
        "exclude_through": args.exclude_through,
        "working_tree": args.working_tree,
        "supplied_diff": args.diff_file is not None,
        "scope": scope,
        "has_changes": contains_patch(patch),
    }
    publish(args.out_dir, artifacts, context)


def main():
    try:
        prepare(arguments())
    except (OSError, StopIteration, ValueError) as error:
        print(f"prepare-review-context: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
