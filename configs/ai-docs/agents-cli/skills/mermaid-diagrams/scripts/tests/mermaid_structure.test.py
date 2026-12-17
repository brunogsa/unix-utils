import importlib.util
import json
from importlib import import_module
from io import StringIO
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

import pytest


SCRIPTS = Path(__file__).resolve().parents[1]
CHECKER = SCRIPTS / "check-mermaid-complexity.py"
NOTE_MESSAGE_TYPE = 2


@pytest.fixture
def diagram_parser(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return import_module("mermaid_structure")


@pytest.fixture
def install_parser_process(monkeypatch, diagram_parser):
    def install(run, *, missing=None):
        executables = {"node": "/bin/node", "mmdc": "/bin/mmdc"}
        if missing is not None:
            executables.pop(missing, None)
        monkeypatch.setattr(diagram_parser, "shutil", SimpleNamespace(which=executables.get))
        monkeypatch.setattr(diagram_parser, "subprocess", SimpleNamespace(run=run))

    return install


@pytest.fixture
def check_diagrams(monkeypatch, capsys, diagram_parser, install_parser_process):
    spec = importlib.util.spec_from_file_location("check-mermaid-complexity", CHECKER)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)

    def check(*, blocks, databases):
        def read_database(command, *, input, **options):
            assert command == ["/bin/node", "--eval", diagram_parser.MERMAID_DATABASE_BRIDGE, "/bin/mmdc"]
            assert [diagram["source"] for diagram in json.loads(input)] == [block["source"] for block in blocks]
            assert options["text"] and options["capture_output"]
            assert options["timeout"] > 0
            return CompletedProcess(command, 0, stdout=json.dumps(databases))

        install_parser_process(read_database)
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
            "groups": [["Storage", "Storage services"], ["Warehouse", "Offsite warehouse collection"]],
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
                {"from": "Store", "type": 17, "message": None},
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


@pytest.mark.parametrize("destination", [{}, {"to": "Buyer"}], ids=["implicit", "explicit"])
def test_uses_one_actor_name_for_a_single_actor_note(diagram_parser, destination):
    database = {
        "actors": [["Buyer", "Buyer"]],
        "messages": [{"from": "Buyer", "type": NOTE_MESSAGE_TYPE, "message": "Ready", **destination}],
        "note_type": NOTE_MESSAGE_TYPE,
    }

    assert diagram_parser.sequence_structure(database)["notes"] == [("Buyer", "Ready")]


@pytest.mark.parametrize("missing", ["node", "mmdc"])
def test_requires_both_executables_before_starting_mermaid(diagram_parser, install_parser_process, missing):
    def unexpected_launch(*args, **options):
        pytest.fail("the parser process started with an executable missing")

    install_parser_process(unexpected_launch, missing=missing)

    with pytest.raises(ValueError, match="^checking Mermaid complexity requires node and mmdc on PATH$"):
        diagram_parser.parse_diagrams([{"kind": "flowchart", "source": "flowchart LR"}])


@pytest.mark.parametrize(
    ("stderr", "detail"),
    [("  Browser failed to start \n", "Browser failed to start"), (" \n", "exited 7")],
    ids=["stderr", "exit status"],
)
def test_reports_mermaid_process_failure(diagram_parser, install_parser_process, stderr, detail):
    def fail_to_start(command, *, check=False, **options):
        result = CompletedProcess(command, 7, stdout="", stderr=stderr)
        if check:
            result.check_returncode()
        return result

    install_parser_process(fail_to_start)

    with pytest.raises(ValueError, match=f"^cannot start the Mermaid parser: {detail}$"):
        diagram_parser.parse_diagrams([{"kind": "flowchart", "source": "flowchart LR"}])


@pytest.mark.parametrize("databases", [[], [{"error": "first"}, {"error": "extra"}]], ids=["short", "long"])
def test_rejects_a_parser_response_with_the_wrong_diagram_count(diagram_parser, install_parser_process, databases):
    def respond(command, **options):
        return CompletedProcess(command, 0, stdout=json.dumps(databases))

    install_parser_process(respond)

    with pytest.raises(ValueError, match="zip"):
        diagram_parser.parse_diagrams([{"kind": "flowchart", "source": "flowchart LR"}])
