#!/usr/bin/env python3

import argparse
import json
import re
import sys
from pathlib import Path

LINE_CAP = 128

RISKY_CONSTRUCT_PATTERNS = (
    re.compile(r"\bawk\b"),
    re.compile(r"\bjq\b"),
    re.compile(r"\bsed\s+-E\b"),
    re.compile(r"<<[-~]?\s*['\"]?[A-Za-z_][A-Za-z0-9_]*"),
)

VENDORED_DIR_MARKER = "skill-standards/scripts/"
EVAL_DIR_MARKER = "evaluate-skill/scripts/"
VENDORED_EVAL_SCRIPTS = {
    "aggregate_benchmark.py", "generate_report.py", "generate_review.py",
    "improve_description.py", "run_eval.py", "run_loop.py", "utils.py",
}
STALE_WORKTREE_MARKER = "worktrees/stacked-prs-pr2"

REQUIRES_NPM_HEADER = re.compile(r"^#\s*Requires-npm:[ \t]*(.*)$", re.MULTILINE)
REQUIRES_NPM_SEPARATOR = " - "


def is_excluded(path: Path) -> bool:
    posix = path.as_posix()
    if path.name == "install.sh":
        return True
    if EVAL_DIR_MARKER in posix and path.name in VENDORED_EVAL_SCRIPTS:
        return True
    if VENDORED_DIR_MARKER in posix:
        return True
    if "node_modules" in path.parts:
        return True
    if STALE_WORKTREE_MARKER in posix:
        return True
    return False


def has_risky_construct(text: str) -> bool:
    executable = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    return any(pattern.search(executable) for pattern in RISKY_CONSTRUCT_PATTERNS)


def compute_verdict(text: str) -> str:
    if has_risky_construct(text):
        return "convert"
    if len(text.splitlines()) > LINE_CAP:
        return "convert"
    return "stays-sh"


def get_target_language(text: str) -> str:
    match = REQUIRES_NPM_HEADER.search(text)
    if match is None:
        return "py"

    content = match.group(1)
    if REQUIRES_NPM_SEPARATOR not in content:
        raise ValueError(
            "Requires-npm header must separate the npm package "
            f"from the stdlib gap with a spaced hyphen ({REQUIRES_NPM_SEPARATOR!r}): "
            f"{content!r}"
        )

    package, gap = content.split(REQUIRES_NPM_SEPARATOR, 1)
    package = package.strip()
    gap = gap.strip()
    if not package or not gap:
        raise ValueError(
            "Requires-npm header needs both a non-empty npm package "
            f"name and a non-empty stdlib gap: {content!r}"
        )
    return "js"


def classify_file(path: Path, tree_root: Path | None = None) -> dict:
    result: dict[str, str | None] = {"path": str(path)}
    if tree_root is not None:
        result["tree_root"] = str(tree_root)

    if is_excluded(path):
        result["verdict"] = "excluded"
        result["target_language"] = None
        return result

    text = path.read_text(encoding="utf-8")
    verdict = compute_verdict(text)
    result["verdict"] = verdict

    target_language = get_target_language(text)
    result["target_language"] = target_language if verdict == "convert" else None
    return result


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Classify a script (or a tree of scripts) under "
                     "the excluded/convert/stays-sh conversion bar, "
                     "plus its py/js target language."
    )
    parser.add_argument(
        "path", nargs="?",
        help="a single script file to classify",
    )
    parser.add_argument(
        "--tree", action="append", default=[], metavar="DIR",
        help="a repo root to sweep for .sh scripts; repeat to sweep "
             "several roots in one invocation",
    )
    return parser


def main(argv):
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        return 1 if error.code else 0

    if bool(args.path) == bool(args.tree):
        print(
            "error: pass exactly one of a single script path or "
            "one or more --tree DIR flags",
            file=sys.stderr,
        )
        return 1

    if args.tree:
        tree_results = _classify_trees(args.tree)
        if tree_results is None:
            return 1
        results, errors = tree_results
    else:
        result = _classify_path(args.path)
        if result is None:
            return 1
        results = [result]
        errors = []

    for result in results:
        print(json.dumps(result))
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


def _classify_path(path_arg):
    target = Path(path_arg).expanduser()
    if not target.is_file():
        print(f"error: no such file: {target}", file=sys.stderr)
        return None
    try:
        return classify_file(target)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return None


def _classify_trees(tree_args):
    results = []
    errors = []
    for tree_arg in tree_args:
        root = Path(tree_arg).expanduser()
        if not root.is_dir():
            print(f"error: no such directory: {root}", file=sys.stderr)
            return None
        for path in sorted(root.rglob("*.sh")):
            try:
                results.append(classify_file(path, tree_root=root))
            except ValueError as exc:
                errors.append(f"error: {path}: {exc}")
    return results, errors


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
