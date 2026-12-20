import json
import runpy
import subprocess
import sys
from pathlib import Path


CHECKER = Path(__file__).resolve().parents[1] / "check-mermaid-complexity.py"


def test_help_describes_file_and_changed_block_inputs(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(CHECKER.parent))
    checker = runpy.run_path(str(CHECKER), run_name="check-mermaid-complexity")

    assert checker["main"](["--help"]) == 0
    output = capsys.readouterr()
    assert "Usage: check-mermaid-complexity.py FILE" in output.out
    assert "--changed-blocks-json" in output.out
    assert "from stdin" in output.out
    assert output.err == ""


def run_checker(*arguments, source=None):
    return subprocess.run(
        [sys.executable, str(CHECKER), *map(str, arguments)],
        input=source,
        text=True,
        capture_output=True,
        timeout=40,
        check=False,
    )


def words(count):
    return " ".join(["word"] * count)


def flow_nodes(count, header="flowchart LR"):
    return header + "\n" + "\n".join(f"n{index}[Node]" for index in range(count))


def sequence(nodes=4, edges=32, actor_words=16, edge_words=32, note_words=64):
    declarations = [f"actor A as {words(actor_words)}", "activate A"]
    arrows = [f"A->>B: {words(edge_words)}", "deactivate A"]
    arrows += [f"A->>{name}: message" for name in "CDE"[:nodes - 2]]
    arrows += ["A->>A: self message"] * (edges - nodes + 1)
    return "\n".join([
        "sequenceDiagram", *declarations, "alt Example", *arrows, "end",
        f"Note over A,B: {words(note_words)}",
    ])


def test_enforces_inclusive_limits_for_each_supported_diagram_metric():
    flow_edge = f'graph LR\nA["{words(16)}"] -->|{words(32)}| B'
    diagrams = {
        "flow-at-node-cap": flow_nodes(16),
        "flow-over-node-cap": flow_nodes(17),
        "c4-at-node-cap": flow_nodes(32, "%% complexity: c4\nflowchart LR"),
        "c4-over-node-cap": flow_nodes(33, "%% complexity: c4\nflowchart LR"),
        "c4-marker-in-body": flow_nodes(17) + "\n%% complexity: c4",
        "flow-at-edge-cap": "graph LR\n" + "A --> B\n" * 32,
        "flow-over-edge-cap": "graph LR\n" + "A --> B\n" * 33,
        "flow-at-label-caps": flow_edge,
        "flow-over-label-caps": f'graph LR\nA["{words(17)}"] -->|{words(33)}| B',
        "c4-over-label-cap": f'%% complexity: c4\nflowchart LR\nA["{words(17)}"]',
        "sequence-at-caps": sequence(),
        "sequence-over-caps": sequence(5, 33, 17, 33, 65),
    }
    blocks = [
        {"path": name, "line": 9, "source": source} for name, source in diagrams.items()
    ]

    result = run_checker("--changed-blocks-json", source=json.dumps(blocks))

    assert result.returncode == 1, result.stderr
    assert "flow-at-node-cap:9: flowchart: 16 nodes, 0 edges" in result.stdout
    assert "c4-at-node-cap:9: C4 flowchart: 32 nodes, 0 edges" in result.stdout
    assert "flow-at-edge-cap:9: flowchart: 2 nodes, 32 edges" in result.stdout
    assert "flow-at-label-caps:9: flowchart: 2 nodes, 1 edge, 49 words" in result.stdout
    assert "sequence-at-caps:9: sequence: 4 nodes, 32 edges, 1 note" in result.stdout
    for name in diagrams:
        if "-at-" in name:
            assert f"{name}:9:" not in result.stderr
    for name, violation in [
        ("flow-over-node-cap", "17 nodes exceeds 16"),
        ("c4-over-node-cap", "33 nodes exceeds 32"),
        ("c4-marker-in-body", "17 nodes exceeds 16"),
        ("flow-over-edge-cap", "33 edges exceeds 32"),
        ("flow-over-label-caps", 'node label "A": 17 words exceeds 16'),
        ("flow-over-label-caps", 'edge label "A → B": 33 words exceeds 32'),
        ("c4-over-label-cap", 'node label "A": 17 words exceeds 16'),
        ("sequence-over-caps", "5 nodes exceeds 4"),
        ("sequence-over-caps", "33 edges exceeds 32"),
        ("sequence-over-caps", 'node label "A": 17 words exceeds 16'),
        ("sequence-over-caps", 'edge label "A → B": 33 words exceeds 32'),
        ("sequence-over-caps", 'note "A, B": 65 words exceeds 64'),
    ]:
        assert f"{name}:9: {violation}" in result.stderr


def test_counts_diagram_links_and_labels_while_ignoring_nested_fence_examples(tmp_path):
    page = tmp_path / "architecture.md"
    page.write_text(
        '~~~~md\n```mermaid\nflowchart LR\nA --> B\n```\n~~~~\n\n'
        '  ~~~mermaid\nflowchart LR\nsubgraph Region[Staging region]\n'
        'A["**Clean**<br/>super<b>market</b>"] & B -->|go| C --> D\nend\n'
        'subgraph Wrapper[Another region]\nE\nend\n'
        'style Wrapper fill:#fff\nRegion --> F\n  ~~~\n',
        encoding="utf-8",
    )
    raw = tmp_path / "data.mmd"
    raw.write_text("erDiagram\nA ||--|{ B : owns\n", encoding="utf-8")

    result = run_checker(page, raw)

    assert result.returncode == 0, result.stderr
    assert f"{page}:8: flowchart: 7 nodes, 4 edges, 11 words" in result.stdout
    assert f"{page}:2:" not in result.stdout
    assert f"{raw}:1: complexity unchecked for erDiagram" in result.stdout


def test_reports_malformed_supported_diagrams_at_their_source_location(tmp_path):
    diagram = tmp_path / "broken.mmd"
    diagram.write_text("flowchart LR\nA[Broken --> B\n", encoding="utf-8")

    result = run_checker(diagram)

    assert result.returncode == 2
    assert f"{diagram}:1: cannot parse Mermaid" in result.stderr
