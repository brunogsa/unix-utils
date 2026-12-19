import json
import os
import sys
from io import BytesIO, TextIOWrapper
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics import mutmut_readback
from quality_metrics.mutmut_readback import main, readback_command, run_mutmut


@pytest.fixture
def mutmut_results(monkeypatch):
    data = SimpleNamespace(exit_code_by_key={})

    def load():
        data.exit_code_by_key = {
            "shop.checkout.x_total__mutmut_1": 0,
            "shop.checkout.x_total__mutmut_2": None,
            "shop.checkout.x_total__mutmut_tag__mutmut_1": None,
            "shop.checkout.x_tax__mutmut_1": 0,
        }

    data.load = load
    source_data = Mock(return_value=data)
    diff = "@@ -1,2 +1,2 @@\n def total():\n-    return 100\n+    return 101\n"
    diff_reader = Mock(return_value=diff)
    monkeypatch.setitem(sys.modules, "mutmut.mutation.data", SimpleNamespace(SourceFileMutationData=source_data))
    statuses = {0: "survived", None: "not checked"}
    monkeypatch.setitem(sys.modules, "mutmut.stats", SimpleNamespace(status_by_exit_code=statuses))
    monkeypatch.setitem(sys.modules, "mutmut.mutation.diff_apply", SimpleNamespace(get_diff_for_mutant=diff_reader))
    return source_data, diff_reader


def test_reads_only_outcomes_for_requested_functions(mutmut_results, capsys):
    source_data, _ = mutmut_results

    main("shop/checkout.py", ["x_total"], [])

    source_data.assert_called_once_with(path=Path("shop/checkout.py"))
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        ["x_total", "survived", None],
        ["x_total", "not checked", None],
        ["x_total", None, None],
    ]


def test_reads_diffs_only_for_the_requested_statuses(mutmut_results, capsys):
    _, diff_reader = mutmut_results

    main("shop/checkout.py", ["x_total"], ["survived"])

    diff_reader.assert_called_once_with("shop.checkout.x_total__mutmut_1", path="shop/checkout.py")
    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()][:2] == [
        ["x_total", "survived", "@@ -1,2 +1,2 @@\n def total():\n-    return 100\n+    return 101\n"],
        ["x_total", "not checked", None],
    ]


def test_marks_a_requested_function_complete_when_it_has_no_mutants(mutmut_results, capsys):
    main("shop/checkout.py", ["x_discount"], ["survived"])

    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [["x_discount", None, None]]


def test_readback_reports_native_ids_after_excluding_previously_handled_mutants(mutmut_results, capsys):
    main(
        "shop/checkout.py", ["x_total"], [], include_ids=True,
        excluded_ids={"shop.checkout.x_total__mutmut_1"},
    )

    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        ["x_total", "not checked", None, "shop.checkout.x_total__mutmut_2"],
        ["x_total", None, None],
    ]


def test_readback_attributes_each_saved_mutation_to_its_full_function_name(mutmut_results, capsys):
    main("shop/checkout.py", ["x_total", "x_total__mutmut_tag"], [], include_ids=True)

    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == [
        ["x_total", "survived", None, "shop.checkout.x_total__mutmut_1"],
        ["x_total", "not checked", None, "shop.checkout.x_total__mutmut_2"],
        ["x_total", None, None],
        ["x_total__mutmut_tag", "not checked", None, "shop.checkout.x_total__mutmut_tag__mutmut_1"],
        ["x_total__mutmut_tag", None, None],
    ]


@pytest.mark.parametrize(("functions", "diffs", "expected"), [
    (["x_total"], ["first diff", KeyboardInterrupt()], [["x_total", "survived", "first diff"]]),
    (["x_discount", "x_total"], [KeyboardInterrupt()], [["x_discount", None, None]]),
])
def test_readback_publishes_outcomes_and_completion_markers_before_interruption(
    mutmut_results, monkeypatch, functions, diffs, expected,
):
    source_data, diff_reader = mutmut_results
    data = source_data.return_value
    load = data.load

    def load_two_survivors():
        load()
        data.exit_code_by_key["shop.checkout.x_total__mutmut_2"] = 0

    data.load = load_two_survivors
    diff_reader.side_effect = diffs
    buffer = BytesIO()
    with TextIOWrapper(buffer, encoding="utf-8") as output:
        monkeypatch.setattr(sys, "stdout", output)
        with pytest.raises(KeyboardInterrupt):
            main("shop/checkout.py", functions, ["survived"])
        assert [json.loads(line) for line in buffer.getvalue().decode().splitlines()] == expected


@pytest.fixture
def mutmut_cli(monkeypatch, tmp_path):
    def invoke(**_):
        os.chdir(tmp_path)
        print("worker progress")
        assert sys.__stdout__ is not None
        sys.__stdout__.write("native output\n")
        return cli.return_value

    cli = Mock(return_value=0, side_effect=invoke)
    monkeypatch.setitem(sys.modules, "mutmut.__main__", SimpleNamespace(cli=cli))
    return cli


def test_native_run_sends_progress_to_stderr_and_restores_process_state(mutmut_cli, capsys):
    original_directory = Path.cwd()
    original_stdout = sys.__stdout__

    run_mutmut(["shop.checkout.x_total__mutmut_1"])

    mutmut_cli.assert_called_once_with(
        args=["run", "shop.checkout.x_total__mutmut_1"], prog_name="mutmut", standalone_mode=False,
    )
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "worker progress\nnative output\n"
    assert Path.cwd() == original_directory
    assert sys.__stdout__ is original_stdout


def test_native_run_propagates_failed_exit_status_after_restoring_process_state(mutmut_cli):
    original_directory = Path.cwd()
    original_stdout = sys.__stdout__
    mutmut_cli.return_value = 7

    with pytest.raises(SystemExit) as failure:
        run_mutmut(["shop.checkout.x_total__mutmut_1"])

    assert failure.value.code == 7
    assert Path.cwd() == original_directory
    assert sys.__stdout__ is original_stdout


@pytest.mark.parametrize(("options", "expected"), [
    ([], [["x_total", "survived", None], ["x_total", "not checked", None], ["x_total", None, None]]),
    (["ids"], [
        ["x_total", "survived", None, "shop.checkout.x_total__mutmut_1"],
        ["x_total", "not checked", None, "shop.checkout.x_total__mutmut_2"],
        ["x_total", None, None],
    ]),
    (["ids", '["shop.checkout.x_total__mutmut_1"]'], [
        ["x_total", "not checked", None, "shop.checkout.x_total__mutmut_2"], ["x_total", None, None],
    ]),
])
def test_readback_command_parses_optional_native_ids_and_exclusions(mutmut_results, capsys, options, expected):
    readback_command(["shop/checkout.py", '["x_total"]', "[]", *options])

    assert [json.loads(line) for line in capsys.readouterr().out.splitlines()] == expected


@pytest.mark.parametrize("script_search_path", [True, False])
def test_combined_command_runs_native_mutants_before_readback(
    mutmut_results, mutmut_cli, monkeypatch, capsys, script_search_path,
):
    original_path = ["unrelated-import-root", *sys.path]
    script_directory = str(Path(mutmut_readback.__file__).resolve().parent)
    search_path = [script_directory, *original_path] if script_search_path else list(original_path)
    monkeypatch.setattr(sys, "path", search_path)
    source_data, diff_reader = mutmut_results
    vendor_calls = Mock()
    vendor_calls.attach_mock(mutmut_cli, "run")
    vendor_calls.attach_mock(source_data, "read_results")

    readback_command([
        "--run", '["shop.checkout.x_total__mutmut_1"]', "shop/checkout.py", '["x_total"]', '["survived"]',
    ])

    assert vendor_calls.mock_calls == [
        call.run(args=["run", "shop.checkout.x_total__mutmut_1"], prog_name="mutmut", standalone_mode=False),
        call.read_results(path=Path("shop/checkout.py")),
    ]
    diff_reader.assert_called_once_with("shop.checkout.x_total__mutmut_1", path="shop/checkout.py")
    assert sys.path == original_path
    output = capsys.readouterr()
    assert [json.loads(line) for line in output.out.splitlines()][0][:2] == ["x_total", "survived"]
    assert output.err == "worker progress\nnative output\n"
