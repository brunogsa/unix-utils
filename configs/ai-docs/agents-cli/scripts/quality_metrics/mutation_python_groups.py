from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path

from quality_metrics.python_test_selection import imported_file, python_test_texts


@dataclass(frozen=True)
class MutmutRun:
    folder: Path
    changed: dict
    tests_by_path: dict | None
    locations: dict = field(default_factory=dict)


def import_root_relative_path(tree, folder, path):
    return (tree / path).relative_to(folder).as_posix()


def runs_by_import_root(tree, changed, imported_by_path):
    paths_by_root, tests_by_root = defaultdict(dict), defaultdict(dict)
    for path, ranges in changed.items():
        imported = imported_by_path[path]
        root = imported.import_root
        paths_by_root[root][path] = ranges
        tests_by_root[root][path] = [import_root_relative_path(tree, tree / root, test) for test in imported.tests]
    return [
        MutmutRun(tree / root, root_paths, tests_by_root[root])
        for root, root_paths in sorted(paths_by_root.items())
    ]


def test_imports(tree, changed):
    test_texts = python_test_texts(tree)
    imports = {}
    for path in changed:
        imported = imported_file(path, test_texts)
        if imported is not None:
            imports[path] = imported
    return imports


def ranked_import_runs(runs, changed):
    by_path = {path: run for run in runs for path in run.changed}
    current, selected = None, {}
    for path in changed:
        run = by_path.get(path)
        if current is not None and run is not current:
            yield replace(current, changed=selected)
            selected = {}
        current = run
        if run is not None:
            selected[path] = changed[path]
    if current is not None:
        yield replace(current, changed=selected)
