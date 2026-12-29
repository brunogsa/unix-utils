import time

START = time.monotonic()

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fast_check_git import DOCS, changed_files, frozen_sources, git_path, install, review_pair, staged_pair
import fast_check_hook
from python_diagnostics import corresponding_lines
from quality_metrics.atomic_write import write_text_atomically
from quality_metrics.deadline import run_until
from quality_metrics.declaration import is_test_file
from quality_metrics.size import FILE_LINES_LIMIT, LIZARD_FILE_NCSS, TEST_FILE_LINES_LIMIT
from quality_metrics.tools import ToolError

CHECKS = ("python", "size", "ruff", "bash", "density", "bullet-structure")
SUFFIXES = {
    "python": {".py", ".pyi"},
    "size": {".py", ".pyi"},
    "ruff": {".py", ".pyi"},
    "bash": {".sh", ".bash"},
    "density": {".md"},
    "bullet-structure": {".md"},
}


def arguments():
    parser = argparse.ArgumentParser(
        description="Check changed Git blobs and print a JSON receipt. "
        "Exit 1 for new violations, 2 for incomplete review or tool errors.",
    )
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--install", action="store_true", help="Install the local pre-commit hook")
    modes.add_argument("--staged", action="store_true", help="Compare the index with HEAD")
    modes.add_argument("--review", nargs=2, metavar=("BASE", "HEAD"), help="Compare two commits")
    parser.add_argument("--single-core", action="store_true", help="Serialize checks")
    parser.add_argument("--hook-worker", nargs=2, help=argparse.SUPPRESS)
    return parser.parse_args()


def workers(single_core):
    if single_core:
        return 1
    available = (os.cpu_count() or 1) - int(os.getloadavg()[0])
    return max(1, min(available, len(CHECKS)))


def elapsed(start):
    return (time.monotonic() - start) * 1000


def command_for(name, path):
    if name == "python":
        return [sys.executable, "-I", "-S", "-m", "py_compile", str(path)]
    if name == "size":
        return ["lizard", "--xml", str(path)]
    if name == "ruff":
        return [
            "ruff", "check", "--isolated", "--no-cache", "--select", "E9,F",
            "--output-format", "json", str(path),
        ]
    if name == "bash":
        return ["bash", "--noprofile", "--norc", "-n", str(path)]
    return [sys.executable, "-I", str(DOCS / f"check-{name}.py"), str(path)]


def execute(name, path, deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "RAYON_NUM_THREADS": "1"}
    command = command_for(name, path)
    if fast_check_hook.failure_fd is not None:
        return fast_check_hook.staged_command(
            command, deadline=deadline, cwd=path.parent, env=env,
            text=True, encoding="utf-8", errors="replace",
        )
    result = run_until(command, deadline, path.parent, env)
    if result.killed:
        raise TimeoutError
    return result


def findings(name, path, deadline):
    result = execute(name, path, deadline)
    if name == "python" and result.returncode == 1:
        if any(kind in result.stderr for kind in ("SyntaxError:", "IndentationError:", "TabError:")):
            return [result.stderr.strip().splitlines()[-1]]
    if name == "bash" and result.returncode in (0, 2):
        return [result.stderr.splitlines()[0].split(": ", 2)[-1]] if result.returncode else []
    if result.returncode not in (0, 1) or (result.returncode and not result.stdout):
        raise ToolError(result.stderr or f"{name} exited {result.returncode}")
    if name == "python":
        return []
    return markdown_findings(name, path, result.stdout)


def markdown_findings(name, path, output):
    lines = path.read_bytes().splitlines()
    hits = []
    for row in output.splitlines()[1:]:
        number, detail = row.split(":", 1)
        signature = hashlib.sha256(lines[int(number) - 1]).hexdigest()
        category = name if name == "density" else detail.partition(":")[0]
        hits.append(f"{category} ({signature})")
    return hits


def code_lines(path, deadline):
    result = execute("size", path, deadline)
    match = LIZARD_FILE_NCSS.search(result.stdout)
    if result.returncode or not match:
        raise ToolError(result.stderr or f"lizard reported no file length for {path}")
    return int(match.group(1))


def growth(change, deadline):
    limit = TEST_FILE_LINES_LIMIT if is_test_file(change.path) else FILE_LINES_LIMIT
    if change.new.read_bytes().count(b"\n") + 1 <= limit:
        return []
    current = code_lines(change.new, deadline)
    if current <= limit:
        return []
    baseline = code_lines(change.old, deadline) if change.old else 0
    if current > baseline:
        return [f"{current} code lines exceed {limit} (previously {baseline})"]
    return []


def introduced(name, change, deadline):
    if name == "size":
        return growth(change, deadline)
    if name == "ruff":
        return new_ruff_issues(change, deadline=deadline)
    current = Counter(findings(name, change.new, deadline))
    if current and change.old:
        current -= Counter(findings(name, change.old, deadline))
    return list(current.elements())


def ruff_locations(path, *, deadline):
    result = execute("ruff", path, deadline)
    if result.returncode not in (0, 1) or not result.stdout:
        raise ToolError(result.stderr or f"ruff exited {result.returncode}")
    return [
        (item["location"]["row"], item["location"]["column"], item["code"], item["message"])
        for item in json.loads(result.stdout)
    ]


def new_ruff_issues(change, *, deadline):
    current = ruff_locations(change.new, deadline=deadline)
    previous = Counter()
    rows = {}
    if current and change.old:
        previous.update(ruff_locations(change.old, deadline=deadline))
        if previous:
            rows = corresponding_lines(before=change.old.read_bytes(), after=change.new.read_bytes())
    for row, column, code, message in current:
        key = (rows.get(row), column, code, message)
        if previous[key]:
            previous[key] -= 1
        else:
            yield f"{code} {message}"


def check(name, changes, deadline):
    start = time.monotonic()
    issues = []
    status = "passed"
    for change in changes:
        try:
            if time.monotonic() >= deadline:
                raise TimeoutError
            for message in introduced(name, change, deadline):
                fast_check_hook.record_first_failure(issues)
                issues.append(f"{change.path}: {message}")
        except TimeoutError:
            status = "deferred"
            break
        except (OSError, ToolError, ValueError) as error:
            return {"status": "error", "elapsed_ms": elapsed(start), "error": str(error), "issues": issues}
    if issues and status == "passed":
        status = "failed"
    return {"status": status, "elapsed_ms": elapsed(start), "issues": issues}


def run_checks(changes, count, deadline):
    with ThreadPoolExecutor(max_workers=count) as pool:
        pending = {}
        for name in CHECKS:
            relevant = [change for change in changes if change.path.suffix.lower() in SUFFIXES[name]]
            if relevant:
                pending[name] = pool.submit(check, name, relevant, deadline)
        return {name: future.result() for name, future in pending.items()}


def exit_code(checks, review):
    statuses = {result["status"] for result in checks.values()}
    if "failed" in statuses or any(result["issues"] for result in checks.values()):
        return 1
    if "error" in statuses or (review and "deferred" in statuses):
        return 2
    return 0


def snapshot_checks(base, tree, options, deadline):
    with tempfile.TemporaryDirectory() as directory:
        changes = changed_files(base, tree, Path(directory), deadline, options.staged)
        checks = run_checks(changes, workers(options.single_core), deadline)
    return checks


def tool_identity(name):
    binary = shutil.which(name)
    if not binary:
        return None
    stat = Path(binary).stat()
    return f"{binary}@{stat.st_size}-{stat.st_mtime_ns}"


def verify(options):
    deadline = START + 60 if options.review else START + 3.2
    receipt = None
    base = tree = None
    policy = hashlib.sha256()
    for source in frozen_sources():
        policy.update(source.read_bytes())
    try:
        if options.staged:
            receipt = git_path("--git-dir", deadline) / "fast-checks.json"
            base, tree = staged_pair(deadline)
        else:
            base, tree = review_pair(*options.review, deadline=deadline)
        checks = snapshot_checks(base, tree, options, deadline)
    except (TimeoutError, subprocess.TimeoutExpired):
        checks = {"snapshot": {"status": "deferred", "elapsed_ms": elapsed(START), "issues": []}}
    report = {
        "tree": tree, "base": base, "checkout": str(Path.cwd()),
        "tools": {"python": sys.version.split()[0], "ruff": tool_identity("ruff"),
                  "bash": tool_identity("bash"), "lizard": tool_identity("lizard")},
        "policy": policy.hexdigest(), "elapsed_ms": elapsed(START), "checks": checks,
        "deferred": [name for name, result in checks.items() if result["status"] == "deferred"],
    }
    output = json.dumps(report)
    if receipt:
        write_text_atomically(receipt, output, ".receipt-")
    if receipt and len(output) > 4096:
        output = json.dumps({"receipt": str(receipt), "deferred": report["deferred"]})
    print(output)
    return exit_code(checks, options.review)


def main() -> int:
    global START
    options = arguments()
    try:
        if options.install:
            install()
            return 0
        if options.staged:
            if not options.hook_worker:
                return fast_check_hook.supervise(START)
            fast_check_hook.failure_fd = int(options.hook_worker[0])
            START = float(options.hook_worker[1])
        return verify(options)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(getattr(error, "stderr", None) or str(error), file=sys.stderr)
        return 1 if options.install else 2


if __name__ == "__main__":
    raise SystemExit(main())
