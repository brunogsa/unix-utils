#!/usr/bin/env python3
"""Prepare and recheck the commits and diff used for a GitHub PR
review."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import quote


DIFF_OPTIONS = (
    "--no-ext-diff", "--no-textconv", "--no-color", "--submodule=short",
    "--src-prefix=a/", "--dst-prefix=b/", "-M",
)
EXTRACTORS = Path(__file__).resolve().parent / "review-diff"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
FILE_STATUSES = {"A": "added", "D": "removed", "M": "modified", "R": "renamed",
                 "C": "copied", "T": "changed"}


def executable(name):
    absolute_path = os.pathsep.join(path for path in os.get_exec_path() if os.path.isabs(path))
    found = shutil.which(name, path=absolute_path)
    if not found:
        raise ValueError(f"trusted {name} executable not found on PATH")
    return found


def github(endpoint, *options):
    command = [executable("gh"), "api", *options, endpoint]
    return subprocess.check_output(command, timeout=60).decode("utf-8")


def git(clone, *args):
    command = [executable("git"), "-C", str(clone), *args]
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return subprocess.check_output(command, env=environment, timeout=60).decode(
        "utf-8", errors="surrogateescape",
    )


def github_json(endpoint):
    return json.loads(github(endpoint))


def full_sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("snapshot requires full GitHub commit SHAs")
    return value


def pr_endpoint(repository, number):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository) or type(number) is not int or number < 1:
        raise ValueError("expected an owner/repo and a positive PR number")
    return f"repos/{repository}/pulls/{number}"


def require_matching(expected, actual, label):
    if expected != actual:
        raise ValueError(f"{label} is {actual}; expected {expected}")


def require_open(pr, head, reported_base, base_ref):
    require_matching("open", pr["state"], "PR state")
    if pr.get("merged"):
        raise ValueError("PR is merged")
    require_matching(head, pr["head"]["sha"], "PR head")
    require_matching(reported_base, pr["base"]["sha"], "PR reported base")
    require_matching(base_ref, pr["base"]["ref"], "PR target branch")


def check_snapshot(snapshot, fetch_json=github_json):
    repository, number = snapshot["repository"], snapshot["number"]
    head = full_sha(snapshot["head_sha"])
    reported_base = full_sha(snapshot["reported_base_sha"])
    live_base = full_sha(snapshot["base_sha"])
    base_ref = snapshot["base_ref"]
    if not isinstance(base_ref, str) or not base_ref:
        raise ValueError("snapshot requires the PR target branch name")
    pr = fetch_json(pr_endpoint(repository, number))
    require_open(pr, head, reported_base, base_ref)
    branch = fetch_json(f"repos/{repository}/git/ref/heads/{quote(base_ref, safe='/')}")
    require_matching(f"refs/heads/{base_ref}", branch["ref"], "live target ref")
    require_matching("commit", branch["object"]["type"], "live target object type")
    require_matching(live_base, branch["object"]["sha"], "live target SHA")


def split_patch(patch):
    files = {}
    current = None
    for line in patch.removesuffix("\n").split("\n"):
        if line.startswith("diff --git "):
            if line in files:
                raise ValueError("duplicate diff files")
            current = files[line] = []
        elif current is not None:
            current.append(line)
        elif line:
            raise ValueError("invalid GitHub unified diff")
    return files


def consume_hunk(lines, match):
    old, removed, new, added = (int(value or "1") for value in match.groups())
    changes = []
    previous = None
    for line in lines:
        kind = line[:1]
        if kind == "\\" and line == "\\ No newline at end of file":
            if changes and previous in ("+", "-"):
                changes[-1] += (line,)
        elif kind == " ":
            old, new = old + 1, new + 1
            removed, added = removed - 1, added - 1
        elif kind == "-":
            changes.append((kind, old, line[1:]))
            old, removed = old + 1, removed - 1
        elif kind == "+":
            changes.append((kind, new, line[1:]))
            new, added = new + 1, added - 1
        else:
            raise ValueError("incomplete or invalid diff hunk")
        previous = kind
    if removed != 0 or added != 0:
        raise ValueError("incomplete or invalid diff hunk")
    return changes


def patch_records(lines):
    records, headers = [], []
    hunk, content = None, []
    for line in lines:
        if line.startswith("@@"):
            if hunk:
                records.extend(consume_hunk(content, hunk))
            hunk, content = HUNK.match(line), []
            if not hunk:
                raise ValueError("invalid diff hunk header")
        elif hunk:
            content.append(line)
        elif not line.startswith("index "):
            headers.append(line)
    if hunk:
        records.extend(consume_hunk(content, hunk))
    return headers, sorted(records)


def changed_files(status_text):
    fields = iter(status_text.removesuffix("\0").split("\0")) if status_text else iter(())
    for status in fields:
        kind = FILE_STATUSES[status[0]]
        first = next(fields)
        if kind in ("renamed", "copied"):
            yield next(fields), kind, first
        else:
            yield first, kind, None


def verify_github_patch(local_patch, local_paths, endpoint, changed_count):
    remote_patch = github(endpoint, "-H", "Accept: application/vnd.github.diff")
    remote_pages = github(f"{endpoint}/files?per_page=100", "--paginate", "--slurp")
    paths = tuple(changed_files(local_paths))
    pages = json.loads(remote_pages)
    metadata = {row["filename"]: row for page in pages for row in page}
    if not (len(paths) == len(metadata) == sum(map(len, pages)) == changed_count):
        raise ValueError("GitHub and local changed file counts differ")
    local, remote = split_patch(local_patch), split_patch(remote_patch)
    if local.keys() != remote.keys() or len(local) != changed_count:
        raise ValueError("GitHub and local diff files differ")
    for (path_header, local_lines), (path, status, previous) in zip(local.items(), paths):
        row = metadata.get(path, {})
        if (row.get("status"), row.get("previous_filename")) != (status, previous):
            raise ValueError(f"GitHub and local files differ at {path!r}")
        headers, records = patch_records(local_lines)
        if (headers, records) != patch_records(remote[path_header]):
            raise ValueError(f"GitHub and local changed lines differ at {path!r}")
        counts = (sum(line[0] == "+" for line in records), sum(line[0] == "-" for line in records))
        if counts != (row["additions"], row["deletions"]):
            raise ValueError(f"GitHub and local change counts differ at {path!r}")
    return remote_patch, remote_pages


def write_text(path, contents):
    with path.open("x", encoding="utf-8", errors="surrogateescape") as stream:
        stream.write(contents)


def prepare(repository, number, directory):
    endpoint = pr_endpoint(repository, number)
    directory = directory.resolve()
    clone = directory / "repo"
    metadata = directory / "pr.json"
    pr = json.loads(metadata.read_text(encoding="utf-8"))
    require_matching(number, pr["number"], "PR number")
    head = full_sha(pr["head"]["sha"])
    reported_base = full_sha(pr["base"]["sha"])
    require_open(pr, head, reported_base, pr["base"]["ref"])
    require_matching(head, git(clone, "rev-parse", "refs/pinned/head").strip(), "fetched PR head")
    base = full_sha(git(clone, "rev-parse", "refs/pinned/base").strip())
    merge_base = full_sha(git(clone, "merge-base", base, head).strip())
    diff = directory / "diff.patch"
    snapshot = {
        "repository": repository,
        "number": number,
        "url": pr["html_url"],
        "head_sha": head,
        "base_sha": base,
        "reported_base_sha": reported_base,
        "merge_base": merge_base,
        "base_ref": pr["base"]["ref"],
        "head_ref": pr["head"]["ref"],
        "default_branch": pr["base"]["repo"]["default_branch"],
        "clone": str(clone),
        "diff": str(diff),
        "pr_metadata": str(metadata),
        "stack_parents": [],
    }
    check_snapshot(snapshot)
    patch = git(clone, "diff", *DIFF_OPTIONS, "-U20", merge_base, head, "--")
    if base != reported_base:
        reported_merge_base = git(clone, "merge-base", reported_base, head).strip()
        require_matching(merge_base, reported_merge_base, "PR merge bases")
        paths = git(clone, "diff", *DIFF_OPTIONS, "--name-status", "-z", merge_base, head, "--")
        remote_patch, remote_files = verify_github_patch(patch, paths, endpoint, pr["changed_files"])
        check_snapshot(snapshot)
        write_text(directory / "github.diff", remote_patch)
        write_text(directory / "github-files.json", remote_files)
    write_text(diff, patch)
    with (directory / "commentable-lines.txt").open("x") as output:
        subprocess.run([sys.executable, EXTRACTORS / "extract-commentable-lines.py", diff], stdout=output, check=True)
    subprocess.run([sys.executable, EXTRACTORS / "extract-skipped-files.py", diff, directory], check=True)
    write_text(directory / "snapshot.json", json.dumps(snapshot, indent=2) + "\n")
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    prepare_mode = modes.add_parser("prepare", help="verify fetched refs and save the review snapshot")
    prepare_mode.add_argument("--repo", required=True)
    prepare_mode.add_argument("--number", required=True, type=int)
    prepare_mode.add_argument("--work-dir", required=True, type=Path)
    check_mode = modes.add_parser("check", help="recheck the saved snapshot against GitHub")
    check_mode.add_argument("--snapshot", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "prepare":
            result = prepare(args.repo, args.number, args.work_dir)
        else:
            result = json.loads(args.snapshot.read_text(encoding="utf-8"))
            check_snapshot(result)
        print(json.dumps(result))
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        print(f"pin-pr-snapshot: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
