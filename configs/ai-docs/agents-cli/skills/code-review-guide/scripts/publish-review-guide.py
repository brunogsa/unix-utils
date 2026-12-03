#!/usr/bin/env python3

import argparse
import hashlib
import json
import re
import runpy
import subprocess
import sys
from pathlib import Path


COMMENT_CONTENT = runpy.run_path(str(Path(__file__).resolve().parents[3] / "scripts/check-evidence-section.py"))[
    "comment_content"
]
SNAPSHOT_CHECK = runpy.run_path(str(
    Path(__file__).resolve().parents[3] / "scripts" / "pin-pr-snapshot.py"
))["check_snapshot"]
FORMAT_PROBLEMS = runpy.run_path(str(
    Path(__file__).resolve().parents[3] / "tools/doc-format/review-markdown.py"
))["format_problems"]


def publication_marker(basis):
    digest = hashlib.sha256(f"wrapped-evidence-v2\n{basis}".encode("ascii")).hexdigest()
    return f"<!-- review-guide-inputs: {digest} -->"


def github(*args):
    response = subprocess.check_output(["gh", "api", *args], text=True)
    return json.loads(response)


def require_open_snapshot(api, sha, base_sha):
    pr = github(api)
    if pr["state"] != "open" or pr["head"]["sha"] != sha:
        raise ValueError(f"PR is {pr['state']} at {pr['head']['sha']}; expected open at {sha}")
    if base_sha is not None and pr["base"]["sha"] != base_sha:
        raise ValueError(f"PR base is {pr['base']['sha']}; expected {base_sha}")


def publication_snapshot(args, pr_api):
    if args.snapshot is None:
        return lambda: require_open_snapshot(pr_api, args.head, args.base)
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    expected = (args.repo, args.number, args.head)
    actual = (snapshot["repository"], snapshot["number"], snapshot["head_sha"])
    if expected != actual:
        raise ValueError("saved snapshot identifies a different PR or head")
    return lambda: SNAPSHOT_CHECK(snapshot, github)


def published_comment(api, marker, snapshot):
    viewer = github("user")["id"]
    pages = github("--paginate", "--slurp", f"{api}?per_page=100")
    comments = [comment for page in pages for comment in page]
    for comment in comments:
        body = comment["body"] or ""
        if comment["user"]["id"] != viewer:
            continue
        if not body.endswith("\n" + marker):
            continue
        try:
            COMMENT_CONTENT(body, snapshot)
        except ValueError:
            continue
        return comment["id"]
    return None


def publish(args, body):
    repo_api = f"repos/{args.repo}"
    pr_api = f"{repo_api}/pulls/{args.number}"
    comments_api = f"{repo_api}/issues/{args.number}/comments"
    COMMENT_CONTENT(body, args.head)
    problems = FORMAT_PROBLEMS(body)
    if problems:
        raise ValueError("review guide formatting: " + " | ".join(problems))
    marker = publication_marker(args.basis)
    check_snapshot = publication_snapshot(args, pr_api)
    check_snapshot()
    comment_id = published_comment(comments_api, marker, args.head)
    if comment_id is None:
        check_snapshot()
        sent_body = f"{body.rstrip()}\n\n{marker}"
        command = ["gh", "api", "--method", "POST", comments_api, "--input", "-"]
        payload = json.dumps({"body": sent_body})
        result = subprocess.check_output(command, input=payload, text=True)
        comment_id = json.loads(result)["id"]
    else:
        sent_body = None
    saved = github(f"{repo_api}/issues/comments/{comment_id}")
    COMMENT_CONTENT(saved["body"], args.head)
    if not saved["body"].endswith("\n" + marker):
        raise ValueError("saved guide has a different input marker")
    if sent_body is not None and saved["body"] != sent_body:
        raise ValueError("saved guide differs from the verified body")
    check_snapshot()
    return {"url": saved["html_url"], "body": saved["body"]}


def main():
    parser = argparse.ArgumentParser(description="Publish a checked guide while holding the PR lock.")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--number", required=True, type=int)
    parser.add_argument("--head", required=True)
    base = parser.add_mutually_exclusive_group()
    base.add_argument("--base")
    base.add_argument("--snapshot", type=Path)
    parser.add_argument("--basis", required=True)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo) or args.number < 1:
        parser.error("expected an owner/repo and a positive PR number")
    if not re.fullmatch("[0-9a-f]{40}", args.head) or not re.fullmatch("[0-9a-f]{64}", args.basis):
        parser.error("expected a full head SHA and SHA-256 input digest")
    if args.base is not None and not re.fullmatch("[0-9a-f]{40}", args.base):
        parser.error("--base must be a full commit SHA")
    try:
        print(json.dumps(publish(args, args.file.read_text(encoding="utf-8")), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"{args.file}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
