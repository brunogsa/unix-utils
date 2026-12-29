"""The checked tree one measuring run shares across files.

type_errors and dead_code run their tools in a temp copy of the
branch with the base ref's configs, so a branch cannot loosen
its own gate. The copy is built on first use and each tool runs
once for every changed file, not once per file.
"""

from contextlib import ExitStack
from pathlib import Path

from quality_metrics import dead_code, type_check
from quality_metrics.checked_trees import checked_tree
from quality_metrics.checkout_sources import is_safe_source
from quality_metrics.repo_paths import repo_relative
from quality_metrics.tools import ToolError
from quality_metrics.touched import Target, WHOLE_FILE

# pyright and tsc read these; the base ref's text wins.
CONFIG_NAMES = ("pyrightconfig.json", "pyproject.toml", "tsconfig*.json")
TYPE_CHECKED_LANGUAGES = ("python", "ts", "go")

# Each dead_code tool runs, and fails, on its own: a knip crash
# must not cost the Python files their vulture records. js and
# ts share one knip run per package.
DEAD_CODE_TOOLS = {"python": "vulture", "js": "knip", "ts": "knip", "go": "deadcode"}
VENV_DIRECTORY = ".venv"


class StaticRun:
    """Shared state for the metrics that read a checked tree.

    `changed_files` maps each changed repo-relative path to its
    language, like CoverageRun's.
    """

    def __init__(self, repo_dir, base_ref, head_ref, changed_files):
        self.repo_dir = Path(repo_dir)
        self.base_ref = base_ref
        self.head_ref = head_ref
        self.changed_files = changed_files
        self._stack = ExitStack()
        self._type_outcome = None
        self._dead_code_outcomes = {}
        self._checked_tree = None

    def close(self):
        self._stack.close()

    def type_error_records_for(self, target):
        """The `type_errors` record of `target`, as one list."""
        outcome = self._type_errors()
        if isinstance(outcome, ToolError):
            raise outcome
        record = outcome.get(repo_relative(self.repo_dir, target.repo_path))
        return [] if record is None else [{**record, "file": str(target.path)}]

    def dead_code_records_for(self, target):
        """The `dead_code` records of `target`'s file; raises
        only the ToolError of the tool reading its language, or
        of the one knip package holding it."""
        tool = DEAD_CODE_TOOLS.get(target.language)
        if tool is None:
            return []
        outcome = self._cached_dead_code_outcome(tool)
        if isinstance(outcome, ToolError):
            raise outcome
        records_by_name, errors_by_name = outcome
        name = repo_relative(self.repo_dir, target.repo_path)
        if name in errors_by_name:
            raise errors_by_name[name]
        return [{**record, "file": str(target.path)} for record in records_by_name.get(name, [])]

    def _cached_dead_code_outcome(self, tool):
        if tool not in self._dead_code_outcomes:
            try:
                self._dead_code_outcomes[tool] = self._find_dead_code(tool)
            except ToolError as error:
                self._dead_code_outcomes[tool] = error
        return self._dead_code_outcomes[tool]

    def _find_dead_code(self, tool):
        tree = self._tree()
        targets = [
            type_check_target(tree / name, language)
            for name, language in self.changed_files.items()
            if DEAD_CODE_TOOLS.get(language) == tool and (tree / name).is_file()
        ]
        package_errors = {}
        records_by_name = {}
        for record in dead_code.dead_code_records(tree, targets, package_errors):
            name = str(Path(record["file"]).relative_to(tree))
            records_by_name.setdefault(name, []).append(record)
        errors_by_name = {
            str(Path(path).relative_to(tree)): error for path, error in package_errors.items()
        }
        return records_by_name, errors_by_name

    def _type_errors(self):
        """Records by repo path, or the ToolError the checkers
        raised, kept so every file reads the same failure."""
        if self._type_outcome is None:
            try:
                self._type_outcome = self._check_changed_files()
            except ToolError as error:
                self._type_outcome = error
        return self._type_outcome

    def _check_changed_files(self):
        tree = self._tree()
        targets = {
            name: type_check_target(tree / name, language)
            for name, language in self.changed_files.items()
            if language in TYPE_CHECKED_LANGUAGES and (tree / name).is_file()
        }
        records = type_check.type_error_records(tree, list(targets.values()))
        return dict(zip(targets, records))

    def tree(self):
        """The checked tree, built on first use."""
        return self._tree()

    def _tree(self):
        if self._checked_tree is None:
            self._checked_tree = self._stack.enter_context(
                checked_tree(self.repo_dir, self.head_ref, self.base_ref, CONFIG_NAMES)
            )
            _link_venv(self.repo_dir, self._checked_tree)
        return self._checked_tree


def type_check_target(path, language):
    return Target(path, language, WHOLE_FILE, repo_path=str(path))


def _link_venv(repo_dir, tree):
    """Link the repo's own interpreter, so pyright resolves
    third-party imports; no tree copy holds it."""
    venv = repo_dir / VENV_DIRECTORY
    link = tree / VENV_DIRECTORY
    if not venv.is_dir() or not is_safe_source(repo_dir, venv, interpreter_bin=venv / "bin"):
        return
    if not link.exists() and not link.is_symlink():
        link.symlink_to(venv)
