import json
import sys
from contextlib import redirect_stdout
from importlib import import_module
from pathlib import Path


def collect_selected_mutants(vendor, patterns):
    vendor.set_mutant_under_test("mutant_generation")
    try:
        Path("mutants").mkdir(exist_ok=True)
        vendor.copy_src_dir()
        vendor.copy_also_copy_files()
        vendor.setup_source_paths()
        vendor.store_lines_covered_by_tests()
        vendor.create_mutants(max_children=1)

        runner = vendor.get_mutant_runner()
        vendor.collect_or_load_stats(runner, apply_config_invalidation=True)
        mutants, files = vendor.collect_source_file_mutation_data(mutant_names=patterns)
        vendor._check_test_to_mutant_associations(files)
    finally:
        vendor.set_mutant_under_test("")
    return sorted(mutants, key=lambda row: row[1])


def measured_work(vendor, mutants):
    get_diff = import_module("mutmut.mutation.diff_apply").get_diff_for_mutant
    stats = vendor.state()
    durations = stats.duration_by_test
    rows = []
    for data, mutant, _ in mutants:
        function = vendor.mangled_name_from_mutant_name(mutant)
        tests = stats.tests_by_mangled_function_name.get(function, set())
        missing = [test for test in tests if test not in durations]
        if missing:
            raise KeyError(min(missing))
        seconds = sum((durations[test] for test in sorted(tests)), 0.0) if tests else None
        rows.append({
            "mutant": mutant, "test_seconds": seconds,
            "path": data.path.as_posix(), "diff": get_diff(mutant, path=data.path),
        })
    return rows


def main(patterns: list[str]) -> int:
    if not isinstance(patterns, list) or not patterns:
        print("expected a nonempty list of Mutmut patterns", file=sys.stderr)
        return 1

    vendor = import_module("mutmut.__main__")
    original_stdout = sys.__stdout__
    with redirect_stdout(sys.stderr):
        # Mutmut's stats output capture restores sys.stdout from sys.__stdout__.
        sys.__stdout__ = sys.stderr
        try:
            mutants = collect_selected_mutants(vendor, patterns)
        finally:
            sys.__stdout__ = original_stdout

    try:
        rows = measured_work(vendor, mutants)
    except KeyError as error:
        print(f"Mutmut did not measure test duration for {error.args[0]}", file=sys.stderr)
        return 1

    print(json.dumps(rows, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(json.loads(sys.argv[1])))
