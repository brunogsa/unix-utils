import importlib.util
import json
from io import StringIO
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

import pytest


SCRIPTS = Path(__file__).resolve().parents[1]
CHECKER = SCRIPTS / "check-mermaid-complexity.py"
NOTE_MESSAGE_TYPE = 2


@pytest.fixture
def check_diagrams(monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import mermaid_structure

    spec = importlib.util.spec_from_file_location("check-mermaid-complexity", CHECKER)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)

    def check(*, blocks, databases):
        def read_database(command, *, input, **options):
            return CompletedProcess(command, 0, stdout=json.dumps(databases))

        monkeypatch.setattr(mermaid_structure, "shutil", SimpleNamespace(which=lambda name: f"/bin/{name}"))
        monkeypatch.setattr(mermaid_structure, "subprocess", SimpleNamespace(run=read_database))
        monkeypatch.setattr("sys.stdin", StringIO(json.dumps(blocks)))
        status = checker.main(["--changed-blocks-json"])
        stdout, stderr = capsys.readouterr()
        return status, stdout, stderr

    return check


def test_counts_linked_flowchart_groups_and_words_in_visible_labels(check_diagrams):
    status, stdout, stderr = check_diagrams(
        blocks=[{"path": "architecture.md", "line": 12, "source": "flowchart LR"}],
        databases=[{
            "vertices": [
                ["Storage", "Storage"],
                ["Warehouse", "Warehouse"],
                ["Queue", "Order<br/>queue"],
                ["Database", "Customer#nbsp;data"],
            ],
            "groups": [["Storage", "Storage services"], ["Warehouse", "Warehouse collection"]],
            "links": [{"start": "Queue", "end": "Storage", "text": "<b>Write</b> orders"}],
        }],
    )

    assert status == 0
    assert stdout == "architecture.md:12: flowchart: 3 nodes, 1 edge, 8 words\n"
    assert stderr == ""


def test_counts_sequence_messages_and_reports_an_overlong_note_for_both_actors(check_diagrams):
    note = " ".join(["approved"] * 65)
    status, stdout, stderr = check_diagrams(
        blocks=[{"path": "orders.md", "line": 8, "source": "sequenceDiagram"}],
        databases=[{
            "actors": [["Buyer", "Buyer"], ["Store", "Storefront"]],
            "messages": [
                {"from": "Buyer", "to": "Store", "type": 0, "message": "Place order"},
                {"from": "Store", "to": "Store", "type": 0, "message": "Reserve stock"},
                {"type": 17, "message": None},
                {"from": "Buyer", "to": "Store", "type": NOTE_MESSAGE_TYPE, "message": note},
            ],
            "note_type": NOTE_MESSAGE_TYPE,
        }],
    )

    assert status == 1
    assert stdout == "orders.md:8: sequence: 2 nodes, 2 edges, 1 note, 71 words\n"
    assert 'orders.md:8: note "Buyer, Store": 65 words exceeds 64.' in stderr


def test_reports_parser_error_at_its_source_and_still_checks_the_next_diagram(check_diagrams):
    status, stdout, stderr = check_diagrams(
        blocks=[
            {"path": "architecture.md", "line": 12, "source": "flowchart LR\nStorage["},
            {"path": "architecture.md", "line": 29, "source": "graph LR"},
        ],
        databases=[
            {"error": "Unclosed node label"},
            {"vertices": [["Storage", "Object storage"]], "groups": [], "links": []},
        ],
    )

    assert status == 2
    assert stdout == "architecture.md:29: flowchart: 1 node, 0 edges, 2 words\n"
    assert stderr == "architecture.md:12: cannot parse Mermaid: Unclosed node label\n"
