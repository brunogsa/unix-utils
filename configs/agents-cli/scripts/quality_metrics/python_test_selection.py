"""The test files that exercise a changed Python file, the
folder they import it from, and the copy mutmut needs to run.

- A test exercises a file when its text names the file's module
  name, the same grep this repo uses to find a file's tests.
- mutmut names a mutant after its path from the folder it runs
  in, so it must run in the folder the tests import the file
  from, or no test ever reaches a mutant.
- mutmut copies into `mutants/` only the code it mutates plus a
  `tests/` folder, so a test beside its code, or one loading a
  sibling folder from its own location, finds nothing there.
"""

import ast
import os
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from quality_metrics.declaration import is_test_file

# The folder mutmut writes its mutated copy of the tree into.
MUTANTS_FOLDER = "mutants"

# Folders no repo test lives in, skipped while walking the tree.
SKIPPED_FOLDER_NAMES = {"node_modules", "__pycache__", MUTANTS_FOLDER}

# The entries mutmut 3.8.1 copies into `mutants/` on its own,
# never linked there, since its copy onto a link fails or writes
# into the tree itself.
MUTMUT_COPIED_NAMES = {
    "tests", "test", "setup.cfg", "pyproject.toml", "uv.lock",
    "poetry.lock", "Pipfile.lock", "pdm.lock", MUTANTS_FOLDER,
}


def checkout_scripts_dir():
    directory = Path(__file__).resolve().parents[1]
    if directory.name == MUTANTS_FOLDER:
        return directory.parent
    return directory


@dataclass(frozen=True)
class ImportedFile:
    """A changed file as its tests reach it: the folder they
    import it from, and the tests naming it, both relative to
    the tree."""

    import_root: Path
    tests: list


def python_test_texts(tree):
    """The text of every test-named `.py` file under `tree`, by
    its path relative to it, skipping hidden and dependency
    folders."""
    tree = Path(tree)
    texts = {}
    for folder, folder_names, file_names in os.walk(tree):
        folder_names[:] = [
            name for name in folder_names
            if not name.startswith(".") and name not in SKIPPED_FOLDER_NAMES
        ]
        relative_folder = Path(folder).relative_to(tree)
        for name in file_names:
            if name.endswith(".py") and is_test_file(name):
                path = relative_folder / name
                texts[path.as_posix()] = (tree / path).read_text(errors="replace")
    return texts


def imported_file(path, test_texts):
    """How the tests in `test_texts` reach `path`, or None when
    none names it.

    The import root is the shallowest folder above `path` whose
    dotted module path down to it a test under that folder
    names as a whole word. A hyphenated script requires an
    explicit canonical name in an in-process load.
    """
    parts = Path(path).with_suffix("").parts
    stem = parts[-1]
    is_hyphenated = "-" in stem and stem.replace("-", "_").isidentifier()
    if not (stem.isidentifier() or is_hyphenated):
        return None
    for depth in range(len(parts)):
        if not all(part.isidentifier() for part in parts[depth:-1]):
            continue
        import_root = Path(*parts[:depth])
        module = ".".join(parts[depth:])
        tests = _tests_naming(module, import_root, test_texts)
        if is_hyphenated:
            tests = [test for test in tests if _loads_script_as(test_texts[test], module)]
        if tests:
            return ImportedFile(import_root, tests)
    return None


def _loads_script_as(text, module):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    return any(_loaded_module_name(node) == module for node in ast.walk(tree))


def _loaded_module_name(node):
    match node:
        case ast.Call(func=ast.Attribute(value=ast.Name(id="runpy"), attr="run_path"), keywords=keywords):
            for keyword in keywords:
                if keyword.arg == "run_name" and isinstance(keyword.value, ast.Constant):
                    return keyword.value.value
        case ast.Call(
            func=ast.Attribute(
                value=ast.Attribute(value=ast.Name(id="importlib"), attr="util"),
                attr="spec_from_file_location",
            ),
            args=[ast.Constant(value=name), *_],
        ):
            return name
    return None


def _tests_naming(module, import_root, test_texts):
    names_module = re.compile(rf"(?<![\w.-]){re.escape(module)}(?![\w-])")
    package, _, name = module.rpartition(".")
    return sorted(
        test for test, text in test_texts.items()
        if (
            (module in text and names_module.search(text))
            or _imports_package_member(text, package, name)
        )
        and Path(test).is_relative_to(import_root)
    )


def _imports_package_member(text, package, name):
    return (
        bool(package) and package in text and name in text
        and (package, name) in _from_imports(text)
    )


@lru_cache(maxsize=1024)
def _from_imports(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return frozenset()
    return frozenset(
        (node.module, imported.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.level == 0
        for imported in node.names
    )


def copy_into_mutants(root, paths):
    """Mirror the `root` folder inside `root/mutants/` before
    mutmut runs, for `paths` relative to `root`.

    - A file mutmut finds already copied it leaves in place,
      and still mutates since the copy keeps its mtime.
    """
    root = Path(root).absolute()
    mutants = root / MUTANTS_FOLDER
    if mutants.is_symlink():
        raise NotADirectoryError(mutants)
    copied_paths = _copied_paths(paths)
    on_path_names_by_folder = _on_path_names(copied_paths)
    for folder in on_path_names_by_folder:
        target = mutants / folder
        if target.is_symlink():
            target.unlink()
        target.mkdir(parents=True, exist_ok=True)
    for copied in copied_paths:
        preserve_symlinks = not _root_entry_copied_by_mutmut(copied.parts[0])
        target = mutants / copied
        _copy_entry(
            root / copied, target, preserve_symlinks=preserve_symlinks,
        )
        if preserve_symlinks:
            _preserve_shared_links(copied=target, mutants=mutants)
    for folder, on_path_names in on_path_names_by_folder.items():
        _mirror_other_entries(root / folder, mutants / folder, on_path_names, is_root=folder == Path())


def _preserve_shared_links(*, copied, mutants):
    is_copied_directory = copied.is_dir() and not copied.is_symlink()
    entries = copied.rglob("*") if is_copied_directory else (copied,)
    for entry in entries:
        if entry.is_symlink():
            _repoint_shared_link(link=entry, mutants=mutants)


def _repoint_shared_link(*, link, mutants):
    destination = link.readlink()
    copied_destination = Path(os.path.normpath(link.parent / destination))
    if destination.is_absolute() or copied_destination.is_relative_to(mutants):
        return
    original = mutants.parent / link.relative_to(mutants)
    link.unlink()
    link.symlink_to(original.parent / destination)


def _copied_paths(paths):
    """The deepest folder holding every one of `paths`, or each
    top-level entry they sit under when only `root` does, since
    `root` holds `mutants/` itself."""
    folders = [Path(path).parent.parts for path in paths]
    shared = os.path.commonprefix(folders)
    if shared:
        if _root_entry_copied_by_mutmut(shared[0]):
            return [Path(shared[0])]
        return [Path(*shared)]
    return sorted({Path(Path(path).parts[0]) for path in paths})


def _on_path_names(copied_paths):
    """Each folder above a copied path, with the names inside it
    that lead to a copied path."""
    names = defaultdict(set)
    for copied in copied_paths:
        for depth, name in enumerate(copied.parts):
            names[Path(*copied.parts[:depth])].add(name)
    return names


def _mirror_other_entries(folder, mirror, on_path_names, is_root):
    for entry in folder.iterdir():
        link = mirror / entry.name
        if entry.name in on_path_names or (is_root and _root_entry_copied_by_mutmut(entry.name)):
            continue
        if link.exists() or link.is_symlink():
            continue
        if entry.name == "conftest.py":
            _copy_entry(entry, link)
        else:
            link.symlink_to(entry)


def _root_entry_copied_by_mutmut(name):
    return name in MUTMUT_COPIED_NAMES or (name.startswith("test") and name.endswith(".py"))


def _copy_entry(source, target, *, preserve_symlinks=True):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        target.unlink()
    is_directory = source.is_dir() and (not preserve_symlinks or not source.is_symlink())
    if is_directory:
        _copy_directory(source, target, preserve_symlinks=preserve_symlinks)
        return
    if target.is_dir():
        raise IsADirectoryError(target)
    shutil.copy2(source, target, follow_symlinks=not preserve_symlinks)


def _copy_directory(source, target, *, preserve_symlinks):
    if not target.exists():
        shutil.copytree(source, target, symlinks=preserve_symlinks)
        return
    for entry in source.iterdir():
        _copy_entry(entry, target / entry.name, preserve_symlinks=preserve_symlinks)
    shutil.copystat(source, target)
