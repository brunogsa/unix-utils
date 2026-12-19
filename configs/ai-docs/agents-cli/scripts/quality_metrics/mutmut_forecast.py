import json
import multiprocessing
import sys
from collections import defaultdict
from contextlib import redirect_stdout
from difflib import unified_diff
from functools import partial
from importlib import import_module
from pathlib import Path

VARIANT_PATTERN_SUFFIX = "__mutmut_*"
MUTMUT_STATS_CACHE = Path("mutants") / "mutmut-stats.json"


def exact_owners(patterns):
    owners = set()
    for pattern in patterns:
        owner = pattern.removesuffix(VARIANT_PATTERN_SUFFIX)
        if owner == pattern or any(marker in owner for marker in "*?["):
            return set()
        owners.add(owner)
    return owners


def function_owners(file_mutation, module):
    cst = file_mutation.cst
    for statement in module.body:
        if isinstance(statement, cst.FunctionDef):
            yield statement, None
            continue
        if not isinstance(statement, cst.ClassDef) or not isinstance(statement.body, cst.IndentedBlock):
            continue
        methods = (method for method in statement.body.body if isinstance(method, cst.FunctionDef))
        yield from ((method, statement.name.value) for method in methods)


def install_owner_filter(owners):
    file_mutation = import_module("mutmut.mutation.file_mutation")
    get_mutant_name = import_module("mutmut.utils.format_utils").get_mutant_name
    create_mutations = file_mutation.create_mutations

    def create_selected(filename, *args, **kwargs):
        module, mutations, ignored_classes, ignored_functions = create_mutations(filename, *args, **kwargs)
        mutated_owners = {item.contained_by_top_level_function for item in mutations}
        unselected = set()
        for node, class_name in function_owners(file_mutation, module):
            if node not in mutated_owners:
                continue
            name = file_mutation.mangle_function_name(name=node.name.value, class_name=class_name)
            if get_mutant_name(Path(filename), name) not in owners:
                unselected.add(node)
        kept = []
        represented_unselected_owners = set()
        for mutation in mutations:
            owner = mutation.contained_by_top_level_function
            if owner in represented_unselected_owners:
                continue
            if owner in unselected:
                represented_unselected_owners.add(owner)
            kept.append(mutation)
        return module, kept, ignored_classes, ignored_functions

    vars(file_mutation)["create_mutations"] = create_selected


def generate_mutants(vendor, owners):
    can_filter = owners and not MUTMUT_STATS_CACHE.exists() and "fork" in multiprocessing.get_all_start_methods()
    if not can_filter:
        vendor.create_mutants(max_children=1)
        return

    original_pool = vendor.Pool
    vendor.Pool = partial(multiprocessing.get_context("fork").Pool, initializer=install_owner_filter, initargs=(owners,))
    try:
        vendor.create_mutants(max_children=1)
    finally:
        vendor.Pool = original_pool


def collect_selected_mutants(vendor, patterns, *, cache_scope=None):
    vendor.set_mutant_under_test("mutant_generation")
    try:
        owners = exact_owners(patterns) if cache_scope == "disposable_archive" else set()
        Path("mutants").mkdir(exist_ok=True)
        vendor.copy_src_dir()
        vendor.copy_also_copy_files()
        vendor.setup_source_paths()
        vendor.store_lines_covered_by_tests()
        generate_mutants(vendor, owners)

        runner = vendor.get_mutant_runner()
        vendor.collect_or_load_stats(runner, apply_config_invalidation=True)
        mutants, files = vendor.collect_source_file_mutation_data(mutant_names=patterns)
        vendor._check_test_to_mutant_associations(files)
    finally:
        vendor.set_mutant_under_test("")
    return sorted(mutants, key=lambda row: row[1])


def read_indexed_sources(diff_api, path, mutants):
    if not (Path("mutants") / (str(path) + ".spans")).is_file():
        return {}
    spans = import_module("mutmut.mutation.data").MutantLineSpans.load(path)
    if spans is None:
        return {}
    names = list(dict.fromkeys(name for mutant in mutants for name in diff_api.generated_function_names(mutant)))
    try:
        return dict(zip(names, spans.read_function_sources(names), strict=True))
    except (KeyError, ValueError):
        return {}


def normalized_function_code(diff_api, name, source, original, is_method):
    function = diff_api.parse_generated_function(source, name=name, is_method=is_method)
    if function is None:
        return None
    function = function.with_changes(name=diff_api.cst.Name(original))
    return diff_api.cst.Module([function]).code.strip()


def indexed_diff(diff_api, path, mutant, sources, normalized):
    if not sources:
        return diff_api.get_diff_for_mutant(mutant, path=path)
    original, class_name = diff_api.orig_function_and_class_names_from_key(mutant)
    names = diff_api.generated_function_names(mutant)
    for name in names:
        if name not in normalized:
            normalized[name] = normalized_function_code(diff_api, name, sources[name], original, class_name is not None)
    original_code, mutant_code = (normalized[name] for name in names)
    if original_code is None or mutant_code is None:
        return diff_api.get_diff_for_mutant(mutant, path=path)
    return "\n".join(unified_diff(
        original_code.split("\n"), mutant_code.split("\n"), fromfile=str(path), tofile=str(path), lineterm="",
    ))


def batch_diff_reader(diff_api, mutants):
    mutants_by_path = defaultdict(list)
    for data, mutant, _ in mutants:
        mutants_by_path[data.path].append(mutant)
    sources_by_path = {}
    normalized_by_path = defaultdict(dict)

    def get_diff(mutant, *, path):
        if path not in sources_by_path:
            sources_by_path[path] = read_indexed_sources(diff_api, path, mutants_by_path[path])
        return indexed_diff(diff_api, path, mutant, sources_by_path[path], normalized_by_path[path])

    return get_diff


def measured_work(vendor, mutants):
    diff_api = import_module("mutmut.mutation.diff_apply")
    get_diff = batch_diff_reader(diff_api, mutants)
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


def main(patterns: list[str], *, cache_scope=None) -> int:
    if not isinstance(patterns, list) or not patterns:
        print("expected a nonempty list of Mutmut patterns", file=sys.stderr)
        return 1

    vendor = import_module("mutmut.__main__")
    original_stdout = sys.__stdout__
    with redirect_stdout(sys.stderr):
        # Mutmut's stats output capture restores sys.stdout
        # from sys.__stdout__.
        sys.__stdout__ = sys.stderr
        try:
            mutants = collect_selected_mutants(vendor, patterns, cache_scope=cache_scope)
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
    sys.exit(main(json.loads(sys.argv[1]), cache_scope=globals().get("cache_scope")))
