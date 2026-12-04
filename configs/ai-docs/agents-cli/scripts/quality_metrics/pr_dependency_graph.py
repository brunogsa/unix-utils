"""Draws the dependency-cruiser graph of a change's JS and TS
files and their direct neighbours as Mermaid."""

import re
from dataclasses import dataclass

from quality_metrics.dependency_cruiser import (
    CYCLE_RULE_NAME,
    dependency_cruiser_config,
    dependency_cruiser_report,
)
from quality_metrics.tools import run_command

DEPENDENCY_CRUISER_JS_TS_EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")
MAX_READABLE_EDGES = 500
DIRECT_NEIGHBOURS_FOCUS_DEPTH = "1"

# depcruise reads `--focus` as a JavaScript regex.
JS_REGEX_SPECIALS = re.compile(r"[.*+?^${}()|[\]\\]")

CYCLE_LABEL = "cycle"
CHANGED_CLASS = "changed"
CHANGED_STYLE = "fill:#fff3b0,stroke:#b58900,stroke-width:3px"
BROKEN_EDGE_STYLE = "stroke:#d33,stroke-width:3px"
NO_EXCLUDED_PATHS = ()


class GraphRefused(Exception):
    """No diagram can stand for this change; the message says
    why."""


class NoDependencyEdges(Exception):
    """The changed files import nothing and nothing imports
    them, so there is no diagram to draw."""


@dataclass(frozen=True)
class Edge:
    importer: str
    imported: str
    broken_rules: tuple


def changed_files_in_range(repo_dir, base_ref, head_ref):
    """The repo-relative files the range adds or modifies;
    deleted files have no node at the head."""
    result = run_command([
        "git", "-C", str(repo_dir), "diff", "--name-only", "--diff-filter=d",
        base_ref, head_ref,
    ])
    if result.returncode != 0:
        raise GraphRefused(
            f"git diff {base_ref} {head_ref} failed: {result.stderr.strip()}"
        )
    return result.stdout.splitlines()


def render_mermaid(tree, changed_files, layer_map):
    """The Mermaid flowchart of the changed JS/TS files in
    `tree` and their direct neighbours.

    Raises GraphRefused, NoDependencyEdges, or the ToolError of
    a missing or crashing depcruise.
    """
    code_files = sorted(
        path for path in changed_files
        if path.endswith(DEPENDENCY_CRUISER_JS_TS_EXTENSIONS)
    )
    if not code_files:
        raise GraphRefused("no changed JS/TS file to draw")
    edges = _edges_of(_focused_report(tree, code_files, layer_map))
    if len(edges) > MAX_READABLE_EDGES:
        raise GraphRefused(
            f"{len(edges)} edges, over the {MAX_READABLE_EDGES}-edge cap: "
            "too large to read; narrow the range"
        )
    if not edges:
        raise NoDependencyEdges(
            "no dependency edge touches the changed JS/TS files; omit the diagram"
        )
    return _mermaid(edges, frozenset(code_files))


def _focused_report(tree, code_files, layer_map):
    escaped_paths = [JS_REGEX_SPECIALS.sub(r"\\\g<0>", path) for path in code_files]
    focus = f"^({'|'.join(escaped_paths)})$"
    return dependency_cruiser_report(
        tree,
        dependency_cruiser_config(NO_EXCLUDED_PATHS, layer_map),
        ("--focus", focus, "--focus-depth", DIRECT_NEIGHBOURS_FOCUS_DEPTH),
    )


def _edges_of(report):
    edges = [
        Edge(module["source"], dependency["resolved"], _broken_rules(dependency))
        for module in report["modules"]
        for dependency in module["dependencies"]
    ]
    return sorted(edges, key=lambda edge: (edge.importer, edge.imported))


def _broken_rules(dependency):
    rule_names = [rule["name"] for rule in dependency.get("rules", ())]
    return tuple(sorted(
        CYCLE_LABEL if name == CYCLE_RULE_NAME else name for name in rule_names
    ))


def _mermaid(edges, changed_files):
    paths = sorted({edge.importer for edge in edges} | {edge.imported for edge in edges})
    node_ids = {path: f"n{index}" for index, path in enumerate(paths)}
    lines = ["flowchart LR"]
    lines += [f'  {node_ids[path]}["{_node_label(path)}"]' for path in paths]
    lines += [_edge_line(edge, node_ids) for edge in edges]
    lines.append(f"  classDef {CHANGED_CLASS} {CHANGED_STYLE}")
    changed_ids = [node_ids[path] for path in paths if path in changed_files]
    if changed_ids:
        lines.append(f"  class {','.join(changed_ids)} {CHANGED_CLASS}")
    broken_indexes = [str(index) for index, edge in enumerate(edges) if edge.broken_rules]
    if broken_indexes:
        lines.append(f"  linkStyle {','.join(broken_indexes)} {BROKEN_EDGE_STYLE}")
    return "\n".join(lines) + "\n"


def _node_label(path):
    return path.replace('"', "#quot;")


def _edge_line(edge, node_ids):
    importer, imported = node_ids[edge.importer], node_ids[edge.imported]
    if not edge.broken_rules:
        return f"  {importer} --> {imported}"
    return f'  {importer} -->|"{", ".join(edge.broken_rules)}"| {imported}'
