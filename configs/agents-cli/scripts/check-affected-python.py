import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from python_diagnostics import corresponding_lines
from quality_metrics import touched
from quality_metrics.dependency_trees import head_tree
from quality_metrics.tools import ToolError, run_tool
from quality_metrics.type_check import type_error_records

HARNESS = Path("configs/agents-cli")
SCRIPTS = HARNESS / "scripts"
RUNNER = HARNESS / "run-tests.py"
ORPHANS = SCRIPTS / "tests/quality-metrics-orphan-functions.test.py"


def print_help():
    print("""Usage: python3 -I check-affected-python.py BASE HEAD
Run from a trusted repository root at HEAD with clean tracked files.
Supply full commit IDs. Compare Python type errors against the merge
base and run affected runner logic and quality metrics orphan tests.
Print inherited and new diagnostics and suite results.
Exit 0 on success, 1 for new errors or failing tests, 2 for incomplete checks.""")


def checkout_changes(args):
    has_full_ids = len(args) == 2 and all(touched.FULL_COMMIT_ID.fullmatch(ref) for ref in args)
    if not has_full_ids:
        raise ValueError("Expected two full commit IDs. See --help.")
    base, head = args
    checkout = touched.repo_root_and_pinned_refs((base, "HEAD"))
    if not checkout or checkout[1] != {"base": base, "head": head}:
        raise ValueError("Run from the repository root at the requested HEAD.")
    if run_tool(["git", "status", "--porcelain", "--untracked-files=no"]):
        raise ValueError("Tracked changes must be clean before running checks.")
    start = touched.merge_base(base, head)
    changes = touched.all_changes_between(start, head)
    return PythonChanges(
        start=start,
        paths={Path(name) for change in changes for name in (change.old_path, change.new_path)
               if name and name.endswith(".py")},
        previous={Path(change.new_path): Path(change.old_path) if change.old_path else None
                  for change in changes if change.new_path and change.new_path.endswith(".py")},
    )


def affected_suites(paths):
    for runner in (Path("run-tests.py"), RUNNER):
        logic = runner.parent / "tests/test_run_tests_logic.py"
        if runner in paths or logic in paths:
            yield runner, logic
    if ORPHANS in paths or any(path.parent in (SCRIPTS, SCRIPTS / "quality_metrics") for path in paths):
        has_runner = run_tool(["git", "ls-files", "--", str(RUNNER)])
        yield RUNNER if has_runner else Path("run-tests.py"), ORPHANS


def run_suites(paths):
    status = 0
    for runner, suite in affected_suites(paths):
        tracked = run_tool(["git", "ls-files", "--", str(runner), str(suite)]).splitlines()
        missing = [path for path in (runner, suite) if str(path) not in tracked or not path.is_file()]
        if missing:
            print("Missing required files:", *missing, file=sys.stderr)
            status = 2
            continue
        print(f"Running {runner} {suite}", flush=True)
        result = subprocess.run([sys.executable, runner, suite])
        if result.returncode:
            status = max(status, 1 if result.returncode == 1 else 2)
    return status


@dataclass(frozen=True)
class PythonFiles:
    tree: Path
    paths: set[Path]

    def type_errors(self):
        targets = [touched.Target(self.tree / path, "python", touched.WHOLE_FILE) for path in sorted(self.paths)]
        records = type_error_records(self.tree, targets)
        return {
            Path(record["file"]).relative_to(self.tree): record["errors"]
            for record in records if record["errors"]
        }


def baseline_at_current_lines(*, before, after, diagnostics):
    lines = corresponding_lines(before=before.read_bytes(), after=after.read_bytes())
    new_lines = {previous: current for current, previous in lines.items()}
    return Counter(
        (new_lines[error["line"]], error["rule"], error["message"])
        for error in diagnostics if error["line"] in new_lines
    )


@dataclass(frozen=True)
class PythonChanges:
    start: str
    paths: set[Path]
    previous: dict[Path, Path | None]

    def baseline_errors(self, affected):
        paths = {old for path in affected if (old := self.previous[path]) and old.suffix == ".py"}
        if not paths:
            return {}
        with head_tree(Path.cwd(), self.start) as tree:
            errors = PythonFiles(tree=tree, paths=paths).type_errors()
            return {
                path: baseline_at_current_lines(before=tree / old, after=path, diagnostics=errors[old])
                for path in affected if (old := self.previous[path]) and old in errors
            }


def check_types(changes):
    errors = PythonFiles(tree=Path.cwd(), paths=set(changes.previous)).type_errors()
    baseline = changes.baseline_errors(errors)
    has_new_errors = False
    for path, diagnostics in errors.items():
        inherited = baseline.get(path, Counter())
        for error in diagnostics:
            key = error["line"], error["rule"], error["message"]
            is_inherited = inherited[key] > 0
            inherited[key] -= 1
            label = "inherited" if is_inherited else "new"
            print(f"{path}:{error['line']} ({label}) {error['message']}")
            has_new_errors |= not is_inherited
    return int(has_new_errors)


def main():
    args = sys.argv[1:]
    if args == ["--help"]:
        print_help()
        return 0
    try:
        changes = checkout_changes(args)
        suites_status = run_suites(changes.paths)
        return max(suites_status, check_types(changes))
    except (OSError, ValueError, touched.GitError, ToolError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
