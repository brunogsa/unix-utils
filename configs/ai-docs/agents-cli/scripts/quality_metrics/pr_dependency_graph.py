"""Draws the dependency-cruiser graph of a change's JS and TS
files and their direct neighbours as Mermaid."""


class GraphRefused(Exception):
    """No diagram can stand for this change; the message says
    why."""


class NoDependencyEdges(Exception):
    """The changed files import nothing and nothing imports
    them, so there is no diagram to draw."""


def changed_files_in_range(repo_dir, base_ref, head_ref):
    return []


def render_mermaid(tree, changed_files, layer_map):
    return ""
