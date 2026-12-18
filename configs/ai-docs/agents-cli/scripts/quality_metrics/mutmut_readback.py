import json
import os
import sys
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path


def read_mutants(path, functions, excluded_ids=()):
    data = import_module("mutmut.mutation.data").SourceFileMutationData(path=Path(path))
    status_by_exit_code = import_module("mutmut.stats").status_by_exit_code
    data.load()
    by_function = {function: [] for function in functions}
    for name, code in data.exit_code_by_key.items():
        function = name.rsplit(".", 1)[-1].rsplit("__mutmut_", 1)[0]
        if function in by_function and name not in excluded_ids:
            by_function[function].append((name, status_by_exit_code[code]))
    return by_function


def main(path, functions, diff_statuses, include_ids=False, excluded_ids=()):
    get_diff = import_module("mutmut.mutation.diff_apply").get_diff_for_mutant
    for function, mutants in read_mutants(path, functions, excluded_ids).items():
        for name, status in mutants:
            diff = get_diff(name, path=path) if status in diff_statuses else None
            row = [function, status, diff]
            if include_ids:
                row.append(name)
            print(json.dumps(row), flush=True)
        print(json.dumps([function, None, None]), flush=True)


def run_mutmut(patterns):
    cli = import_module("mutmut.__main__").cli
    cwd = Path.cwd()
    original_stdout = sys.__stdout__
    try:
        sys.__stdout__ = sys.stderr
        with redirect_stdout(sys.stderr):
            exit_code = cli(args=["run", *patterns], prog_name="mutmut", standalone_mode=False)
    finally:
        sys.__stdout__ = original_stdout
        os.chdir(cwd)
    if exit_code:
        raise SystemExit(exit_code)


def readback_command(arguments):
    if arguments[0] == "--run":
        if sys.path[:1] == [str(Path(__file__).resolve().parent)]:
            del sys.path[0]
        run_mutmut(json.loads(arguments[1]))
        arguments = arguments[2:]
    path, functions, diff_statuses, *options = arguments
    include_ids = bool(options and options[0] == "ids")
    excluded_ids = set(json.loads(options[1])) if len(options) > 1 else set()
    main(path, json.loads(functions), json.loads(diff_statuses), include_ids, excluded_ids)


if __name__ == "__main__":
    readback_command(sys.argv[1:])
