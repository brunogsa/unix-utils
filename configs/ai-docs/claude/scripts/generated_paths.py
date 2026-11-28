"""Which changed files count as generated or lockfile noise.

Importable module, not a CLI: get-repo-preflight.py reads the
lockfile table, and a line counter drops excluded files from a
run's total.

A path is excluded when any of these holds:
- its file name is a known lockfile
- it sits under a prefix listed as `excluded_paths` in
  quality-metrics.yaml
- the repo's .gitattributes marks it `linguist-generated`

A generated-looking file on none of those lists still counts.
"""
import subprocess
from pathlib import Path

# Lockfile name -> the package manager that writes it. Other
# lockfile names stay out on purpose: only these four are known
# to this harness.
PACKAGE_MANAGER_BY_LOCKFILE = {
    "pnpm-lock.yaml": "pnpm",
    "yarn.lock": "yarn",
    "bun.lockb": "bun",
    "package-lock.json": "npm",
}

DECLARATION_PATH = Path(__file__).resolve().parent / "quality-metrics.yaml"

# `git check-attr` reports a bare `linguist-generated` as
# `set` and `linguist-generated=true` as `true`.
#
# `unset`, `unspecified` and `false` mean the path is not
# generated.
# https://git-scm.com/docs/git-check-attr
GENERATED_ATTRIBUTE = "linguist-generated"
GENERATED_ATTRIBUTE_VALUES = frozenset({"set", "true"})


def read_excluded_prefixes() -> list[str]:
    """Return the `excluded_paths` prefixes the declaration
    lists. Fails loudly when pyyaml is missing, since an empty
    list would silently count generated files."""
    try:
        import yaml
    except ImportError as error:
        raise RuntimeError(
            "pyyaml is required to read the excluded_paths declaration; "
            "run install.sh, or: python3 -m pip install --user pyyaml"
        ) from error
    declaration = yaml.safe_load(DECLARATION_PATH.read_text())
    return list(declaration.get("excluded_paths") or [])


def read_marked_generated(paths: list[str], repo_root: Path) -> set[str]:
    """Return the paths the repo's .gitattributes marks
    `linguist-generated`, using one `git check-attr` call.

    `--stdin -z` reads NUL-separated paths and prints
    `<path> NUL <attribute> NUL <info> NUL`, so a path with a
    newline or a colon parses safely. GitHub treats the same
    attribute as "generated file":
    https://docs.github.com/en/repositories/working-with-files/managing-files/customizing-how-changed-files-appear-on-github
    """
    if not paths:
        return set()
    result = subprocess.run(
        ["git", "check-attr", "-z", "--stdin", GENERATED_ATTRIBUTE],
        cwd=repo_root,
        input="\0".join(paths) + "\0",
        capture_output=True,
        text=True,
        check=True,
    )
    fields = result.stdout.split("\0")
    triples = zip(fields[0::3], fields[1::3], fields[2::3])
    return {path for path, _, info in triples if info in GENERATED_ATTRIBUTE_VALUES}


def is_listed(path: str, prefixes: list[str]) -> bool:
    """Return whether the path is a lockfile or sits under a
    declared generated-directory prefix."""
    if Path(path).name in PACKAGE_MANAGER_BY_LOCKFILE:
        return True
    return any(path.startswith(prefix) for prefix in prefixes)


def filter_included(paths: list[str], repo_root: Path) -> list[str]:
    """Return the repo-relative paths a line count keeps, in
    their given order."""
    prefixes = read_excluded_prefixes()
    unlisted = [path for path in paths if not is_listed(path, prefixes)]
    marked_generated = read_marked_generated(unlisted, repo_root)
    return [path for path in unlisted if path not in marked_generated]


def is_excluded(path: str, repo_root: Path) -> bool:
    """Return whether one repo-relative path is left out of a
    line count."""
    return not filter_included([path], repo_root)
