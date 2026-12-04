#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics.declaration import DeclarationError
from quality_metrics.dependency_trees import head_tree
from quality_metrics.layer_map import load_layer_map
from quality_metrics.pr_dependency_graph import (
    GraphRefused,
    NoDependencyEdges,
    changed_files_in_range,
    render_mermaid,
)
from quality_metrics.tools import ToolError

EXIT_DRAWN = 0
EXIT_REFUSED = 1
EXIT_BAD_INPUT = 2
EXIT_NO_EDGES = 3
RANGE_SEPARATOR = ".."


def print_help():
    print("""render-pr-dependency-graph.py - draw the dependency-cruiser graph of a
  change's JS/TS files and their direct importers and imports, as Mermaid

Usage:
  render-pr-dependency-graph.py --range <base>..<head> [--layers <layer-map.yaml>]
  render-pr-dependency-graph.py --files <path>... [--layers <layer-map.yaml>]
  render-pr-dependency-graph.py --help

Run it from the repo root. --range draws the head commit's tree, so an
uncommitted edit never changes the graph; --files draws the working tree.
Changed files get the `changed` class. An edge in an import cycle is
labelled `cycle`, and an edge breaking a layer of --layers is labelled
with that layer's rule; both are drawn in red.

stdin: none
stdout: the Mermaid flowchart, only on exit 0
exit: 0 drawn; 1 refused, with the reason on stderr: no changed JS/TS
  file, more than 500 edges, or depcruise missing or crashing; 2 bad
  input; 3 no changed file imports or is imported by anything, so omit
  the diagram""")


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(f"render-pr-dependency-graph: {message}; see --help", file=sys.stderr)
        sys.exit(EXIT_BAD_INPUT)


def _parse(arguments):
    parser = _ArgumentParser(add_help=False)
    change = parser.add_mutually_exclusive_group(required=True)
    change.add_argument("--range")
    change.add_argument("--files", nargs="+")
    parser.add_argument("--layers")
    options = parser.parse_args(arguments)
    if options.range is not None:
        base_ref, _, head_ref = options.range.partition(RANGE_SEPARATOR)
        if not base_ref or not head_ref:
            parser.error(f"--range must be <base>..<head>; got {options.range!r}")
        options.refs = (base_ref, head_ref)
    return options


def _draw(options, layer_map):
    repo_dir = Path.cwd()
    if options.range is None:
        return render_mermaid(repo_dir, options.files, layer_map)
    base_ref, head_ref = options.refs
    changed_files = changed_files_in_range(repo_dir, base_ref, head_ref)
    with head_tree(repo_dir, head_ref) as tree:
        return render_mermaid(tree, changed_files, layer_map)


def main(arguments):
    if "--help" in arguments:
        print_help()
        return EXIT_DRAWN
    options = _parse(arguments)
    try:
        layer_map = load_layer_map(options.layers) if options.layers else None
    except DeclarationError as error:
        print(f"render-pr-dependency-graph: {error}", file=sys.stderr)
        return EXIT_BAD_INPUT
    try:
        diagram = _draw(options, layer_map)
    except NoDependencyEdges as error:
        print(f"render-pr-dependency-graph: {error}", file=sys.stderr)
        return EXIT_NO_EDGES
    except (GraphRefused, ToolError) as error:
        print(f"render-pr-dependency-graph: {error}", file=sys.stderr)
        return EXIT_REFUSED
    sys.stdout.write(diagram)
    return EXIT_DRAWN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
