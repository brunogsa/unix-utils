#!/usr/bin/env python3
"""Collect GitHub CI evidence attributed to one commit."""

import argparse
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit


def gh_api(endpoint, paginate=False):
    command = ["gh", "api", endpoint]
    if paginate:
        command.extend(["--paginate", "--slurp"])
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise ValueError(f"GitHub request failed (exit {result.returncode})")
    return result.stdout


def pages(endpoint, key, errors, revision=None):
    try:
        responses = json.loads(gh_api(endpoint, paginate=True))
        if not isinstance(responses, list) or not responses:
            raise ValueError("no response pages")
        records = []
        for page in responses:
            if revision and page["sha"] != revision:
                raise ValueError("response names a different commit")
            if not isinstance(page[key], list):
                raise ValueError("invalid record list")
            for record in page[key]:
                if isinstance(record, dict):
                    records.append(record)
                else:
                    errors.append(f"{key}: dropped a malformed record")
        return records
    except (KeyError, TypeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        errors.append(f"{key}: {error}")
        return []


def job_id(repo, url):
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    pattern = rf"/{re.escape(repo)}/actions/runs/[0-9]+/job/([0-9]+)"
    if parsed.scheme == "https" and parsed.netloc.lower() == "github.com":
        match = re.fullmatch(pattern, parsed.path, re.IGNORECASE)
        if match:
            return match[1]
    return None


def collect(repo, revision, log_dir):
    root = f"repos/{repo}"
    commit = f"{root}/commits/{revision}"
    unavailable = []
    checks = pages(f"{commit}/check-runs?filter=latest&per_page=100", "check_runs", unavailable)
    statuses = pages(f"{commit}/status?per_page=100", "statuses", unavailable, revision)
    workflow_rows = []
    if any((check.get("app") or {}).get("slug") == "github-actions" for check in checks):
        workflow_rows = pages(
            f"{root}/actions/runs?head_sha={revision}&per_page=100", "workflow_runs", unavailable
        )
    workflows = {
        row.get("check_suite_id"): row.get("path")
        for row in workflow_rows
        if row.get("head_sha") == revision and row.get("check_suite_id") and row.get("path")
    }
    check_runs = []
    logs = {}
    for check in checks:
        if check.get("head_sha") != revision:
            unavailable.append("check_runs: dropped a result attributed to a different commit")
            continue
        name = check.get("name")
        app = (check.get("app") or {}).get("slug")
        workflow = workflows.get((check.get("check_suite") or {}).get("id"))
        link = check.get("details_url") or check.get("html_url") or ""
        result = check.get("conclusion") or check.get("status")
        if not name or not result or not check.get("id"):
            unavailable.append("check_runs: dropped a result missing its identity or state")
            continue
        record = {
            "check_id": check["id"], "name": name, "app": app, "workflow": workflow,
            "result": result, "head_sha": revision, "url": link,
        }
        failed = result in {"failure", "timed_out", "startup_failure", "action_required"}
        job = job_id(repo, link) if app == "github-actions" and failed else None
        if job and job not in logs:
            try:
                log_path = log_dir / f"{revision}-job-{job}.log"
                raw_log = gh_api(f"{root}/actions/jobs/{job}/logs")
                if not raw_log.strip():
                    raise ValueError("empty log")
                log_path.write_text(raw_log, encoding="utf-8")
                logs[job] = str(log_path.resolve())
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                unavailable.append(f"job {job} log: {error}")
                logs[job] = None
        if job and logs[job]:
            record["log_path"] = logs[job]
        check_runs.append(record)
    status_records = []
    for row in statuses:
        context, state = row.get("context"), row.get("state")
        if not context or not state:
            unavailable.append("statuses: dropped a result missing its context or state")
            continue
        status_records.append({
            "context": context, "result": state, "head_sha": revision,
            "url": row.get("target_url"),
        })
    return {
        "repository": repo, "reviewed_commit": revision, "check_runs": check_runs,
        "statuses": status_records, "unavailable": unavailable,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo):
        parser.error("--repo must be OWNER/REPO")
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        parser.error("--commit must be a full lowercase GitHub commit SHA")

    evidence = collect(args.repo, args.commit, args.output.parent)
    args.output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
