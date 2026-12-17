import json
import sys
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


if __name__ == "__main__":
    include_ids = len(sys.argv) > 4 and sys.argv[4] == "ids"
    excluded_ids = set(json.loads(sys.argv[5])) if len(sys.argv) > 5 else set()
    main(sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3]), include_ids, excluded_ids)
