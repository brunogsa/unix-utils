#!/usr/bin/env python3
"""Collect GitHub CI evidence attributed to one commit."""

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile


MAX_COVERAGE_BYTES = 32 * 1024 * 1024
COVERAGE_ARTIFACT = re.compile(r"(?:^|[-_. ])(?:coverage|lcov)(?:$|[-_. ])", re.I)


def gh_api(endpoint, paginate=False):
    command = ["gh", "api", endpoint]
    if paginate:
        command.extend(["--paginate", "--slurp"])
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise ValueError(f"GitHub request failed (exit {result.returncode})")
    return result.stdout


def records_from_page(page, *, key, errors, revision):
    if revision and page["sha"] != revision:
        raise ValueError("response names a different commit")
    if not isinstance(page[key], list):
        raise ValueError("invalid record list")
    records = []
    for record in page[key]:
        if isinstance(record, dict):
            records.append(record)
        else:
            errors.append(f"{key}: dropped a malformed record")
    return records


def pages(endpoint, key, errors, revision=None):
    try:
        responses = json.loads(gh_api(endpoint, paginate=True))
        if not isinstance(responses, list) or not responses:
            raise ValueError("no response pages")
        records = []
        for page in responses:
            records.extend(records_from_page(page, key=key, errors=errors, revision=revision))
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


def download_zip(endpoint, destination):
    with destination.open("wb") as output:
        result = subprocess.run(["gh", "api", endpoint], stdout=output,
                                stderr=subprocess.PIPE, timeout=60)
    if result.returncode:
        raise ValueError(f"coverage download failed (exit {result.returncode})")
    if destination.stat().st_size > MAX_COVERAGE_BYTES:
        raise ValueError("coverage archive exceeds size limit")


def coverage_members(archive):
    members = [member for member in archive.infolist()
               if PurePosixPath(member.filename).name == "lcov.info" and not member.is_dir()]
    if not members:
        raise ValueError("archive has no lcov.info")
    if sum(member.file_size for member in members) > MAX_COVERAGE_BYTES:
        raise ValueError("LCOV reports exceed size limit")
    for member in members:
        path = PurePosixPath(member.filename)
        if path.is_absolute() or ".." in path.parts or "\\" in member.filename:
            raise ValueError("unsafe LCOV member path")
    return members


def read_coverage_reports(archive_path):
    reports = []
    with ZipFile(archive_path) as archive:
        for member in coverage_members(archive):
            contents = archive.read(member).decode("utf-8")
            if not contents.strip():
                raise ValueError("empty LCOV report")
            reports.append((member.filename, contents))
    return reports


def download_coverage(root, revision, run, artifact, log_dir):
    run_id, artifact_id = run["id"], artifact["id"]
    with TemporaryDirectory() as scratch:
        archive_path = Path(scratch) / "artifact.zip"
        download_zip(f"{root}/actions/artifacts/{artifact_id}/zip", archive_path)
        reports = read_coverage_reports(archive_path)
    result = []
    for index, (member, contents) in enumerate(reports, 1):
        output = log_dir / f"{revision}-run-{run_id}-artifact-{artifact_id}-{index}.lcov"
        output.write_text(contents, encoding="utf-8")
        result.append({
            "head_sha": revision, "run_id": run_id, "workflow": run.get("path"),
            "artifact_id": artifact_id, "artifact_name": artifact["name"],
            "member": member, "path": str(output.resolve()),
        })
    return result


def validate_coverage_artifact(artifact):
    if artifact.get("expired"):
        raise ValueError("artifact expired")
    size = artifact.get("size_in_bytes")
    if type(artifact.get("id")) is not int or type(size) is not int:
        raise ValueError("artifact identity or size missing")
    if not 0 < size <= MAX_COVERAGE_BYTES:
        raise ValueError("artifact size outside coverage limit")


def collect_coverage(root, revision, workflow_rows, log_dir, unavailable):
    runs = {row["id"]: row for row in workflow_rows
            if row.get("head_sha") == revision and type(row.get("id")) is int}
    reports = []
    for run_id, run in runs.items():
        endpoint = f"{root}/actions/runs/{run_id}/artifacts?per_page=100"
        for artifact in pages(endpoint, "artifacts", unavailable):
            name = artifact.get("name")
            if not isinstance(name, str) or not COVERAGE_ARTIFACT.search(name):
                continue
            try:
                validate_coverage_artifact(artifact)
                reports.extend(download_coverage(root, revision, run, artifact, log_dir))
            except (OSError, ValueError, RuntimeError, BadZipFile, subprocess.TimeoutExpired) as error:
                unavailable.append(f"run {run_id} coverage artifact {name}: {error}")
    return reports


def validated_checks(checks, *, revision, workflows, unavailable):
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
        yield {
            "check_id": check["id"], "name": name, "app": app, "workflow": workflow,
            "result": result, "head_sha": revision, "url": link,
        }


def download_job_log(repo, *, job, log_path, unavailable):
    try:
        raw_log = gh_api(f"repos/{repo}/actions/jobs/{job}/logs")
        if not raw_log.strip():
            raise ValueError("empty log")
        log_path.write_text(raw_log, encoding="utf-8")
        return str(log_path.resolve())
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        unavailable.append(f"job {job} log: {error}")
        return None


def attach_job_logs(check_records, *, repo, log_dir, unavailable):
    check_runs = []
    logs = {}
    for record in check_records:
        is_failed = record["result"] in {"failure", "timed_out", "startup_failure", "action_required"}
        job = job_id(repo, record["url"]) if record["app"] == "github-actions" and is_failed else None
        if job and job not in logs:
            revision = record["head_sha"]
            log_path = log_dir / f"{revision}-job-{job}.log"
            logs[job] = download_job_log(repo, job=job, log_path=log_path, unavailable=unavailable)
        if job and logs[job]:
            record["log_path"] = logs[job]
        check_runs.append(record)
    return check_runs


def collect_statuses(statuses, *, revision, unavailable):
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
    return status_records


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
    coverage_reports = collect_coverage(root, revision, workflow_rows, log_dir, unavailable)
    check_records = validated_checks(checks, revision=revision, workflows=workflows, unavailable=unavailable)
    check_runs = attach_job_logs(check_records, repo=repo, log_dir=log_dir, unavailable=unavailable)
    status_records = collect_statuses(statuses, revision=revision, unavailable=unavailable)
    return {
        "repository": repo, "reviewed_commit": revision, "check_runs": check_runs,
        "statuses": status_records, "coverage_reports": coverage_reports, "unavailable": unavailable,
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
