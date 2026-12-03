"""Shared duplicate-label, dangling-reference and cycle checks
for the plan's dependency graphs.

check-pr-dag.py and check-tasks-dag.py load this module with
runpy and pass (label, comma-separated deps) edges plus a kind
noun ("PR" or "task") used only in the diagnostics.

All three checks run, so one bad edit cannot hide a second.
"""

import sys


def check_dag(edges, *, kind):
    """Write the verdict and return the exit status: 0 for a
    clean graph, 1 when any check failed."""
    failures = find_dag_failures(edges, kind=kind)
    if failures:
        # Labels come from the plan, which the readers decode as
        # latin-1, so encoding back gives the plan's own bytes.
        sys.stderr.buffer.write("".join(line + "\n" for line in failures).encode("latin-1"))
        return 1

    label_count = len({label for label, _ in edges})
    print(f"OK: {label_count} {kind} label(s), no cycle, dangling reference, or duplicate label.")
    return 0


def find_dag_failures(edges, *, kind):
    failures = []
    duplicates = duplicate_labels(edges)
    if duplicates:
        failures.append(f"FAIL (duplicate {kind} label): appears on more than one entry:")
        failures.extend(f"  - {label}" for label in duplicates)

    dangling = dangling_references(edges)
    if dangling:
        failures.append(
            f"FAIL (dangling {kind} reference): dependency names a label absent from the breakdown:"
        )
        failures.extend(f"  - {label} -> {dependency}" for label, dependency in dangling)

    cycle = first_cycle(edges)
    if cycle:
        failures.append(f"FAIL (cyclic {kind} dependency): a dependency chain returns to its own start:")
        failures.append("  - " + " -> ".join(cycle))
    return failures


def dependency_labels(deps):
    stripped = (dependency.strip(" \t") for dependency in deps.split(","))
    return [dependency for dependency in stripped if dependency]


def duplicate_labels(edges):
    seen, duplicates = set(), set()
    for label, _ in edges:
        if label in seen:
            duplicates.add(label)
        seen.add(label)
    return sorted(duplicates)


def dangling_references(edges):
    labels = {label for label, _ in edges}
    return [
        (label, dependency)
        for label, deps in edges
        for dependency in dependency_labels(deps)
        if dependency not in labels
    ]


def first_cycle(edges):
    """Return the first dependency path that revisits a label on
    itself, walking labels in plan order, or None.

    A later entry with a repeated label replaces the earlier
    one's dependencies. Dangling dependencies are reported
    separately, so the walk skips them.
    """
    graph = {}
    for label, deps in edges:
        graph[label] = dependency_labels(deps)

    finished = set()
    for root in graph:
        if root not in finished:
            cycle = cycle_from(root, graph=graph, finished=finished)
            if cycle:
                return cycle
    return None


def cycle_from(root, *, graph, finished):
    # An explicit stack, so a long dependency chain cannot hit
    # Python's recursion limit.
    path = [root]
    pending = [iter(graph[root])]
    while pending:
        dependency = next(pending[-1], None)
        if dependency is None:
            finished.add(path.pop())
            pending.pop()
        elif dependency in path:
            return [*path, dependency]
        elif dependency in graph and dependency not in finished:
            path.append(dependency)
            pending.append(iter(graph[dependency]))
    return None
