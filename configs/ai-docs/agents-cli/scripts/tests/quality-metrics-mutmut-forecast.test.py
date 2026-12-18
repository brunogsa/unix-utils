import ast
import json
import multiprocessing
import subprocess
import sys
from collections import defaultdict
from contextlib import nullcontext
from fnmatch import fnmatch
from io import StringIO
from pathlib import Path
from textwrap import dedent
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics.mutmut_forecast import (
    collect_selected_mutants, exact_owners, generate_mutants, install_owner_filter, main,
)
from quality_metrics.mutation_workload import (
    FORECAST_LAUNCHER, MUTMUT_COMMAND, MUTMUT_FORECAST, MUTMUT_VARIANT_SEPARATOR,
)
from quality_metrics.python_test_selection import checkout_scripts_dir


def test_returns_distinct_owners_from_exact_variant_selectors():
    total = "shop.checkout.x_totalX__mutmut_*"
    tax = "shop.checkout.x_tax__mutmut_*"

    assert exact_owners([total, tax, total]) == {"shop.checkout.x_totalX", "shop.checkout.x_tax"}


@pytest.mark.parametrize("invalid_selector", [
    pytest.param("shop.checkout.x_tax", id="missing-variant-suffix"),
    pytest.param("shop.checkout.*__mutmut_*", id="wildcard-owner"),
    pytest.param("shop.checkout.x_t?x__mutmut_*", id="single-character-wildcard"),
    pytest.param("shop.checkout.x_t[ao]x__mutmut_*", id="character-class"),
])
def test_disables_exact_selection_if_any_selector_is_inexact(invalid_selector):
    assert exact_owners(["shop.checkout.x_total__mutmut_*", invalid_selector]) == set()


@pytest.fixture
def mutmut_inventory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def install(*, mutant_ids, tests_by_function, duration_by_test, diffs=None):
        state = SimpleNamespace(tests_by_mangled_function_name={}, duration_by_test=defaultdict(float))
        data = SimpleNamespace(path=Path("shop/checkout.py"), exit_code_by_key={})

        def create_mutants(max_children):
            data.exit_code_by_key.update(dict.fromkeys(mutant_ids))
            return SimpleNamespace(mutated=1, ignored=0, unmodified=0)

        def collect_stats(runner, **options):
            state.tests_by_mangled_function_name.update(tests_by_function)
            state.duration_by_test.update(duration_by_test)

        def collect_variants(*, mutant_names):
            selected = [
                (data, key, status)
                for key, status in data.exit_code_by_key.items()
                if not mutant_names or any(fnmatch(key, pattern) for pattern in mutant_names)
            ]
            return selected, {"shop/checkout.py": data}

        def get_diff_for_mutant(mutant, *, path):
            assert Path(path) == data.path
            return (diffs or {}).get(mutant, "")

        vendor = SimpleNamespace(
            CatchOutput=lambda **kwargs: nullcontext(),
            collect_or_load_stats=collect_stats,
            collect_source_file_mutation_data=collect_variants,
            config=lambda: SimpleNamespace(type_check_command=None),
            copy_also_copy_files=lambda: None,
            copy_src_dir=lambda: None,
            create_mutants=create_mutants,
            get_mutant_runner=lambda *args: object(),
            mangled_name_from_mutant_name=lambda key: key.partition("__mutmut_")[0],
            set_mutant_under_test=lambda name: None,
            setup_source_paths=lambda: None,
            state=lambda: state,
            store_lines_covered_by_tests=lambda: None,
            _check_test_to_mutant_associations=lambda data_by_path: None,
        )
        monkeypatch.setitem(sys.modules, "mutmut", SimpleNamespace(__main__=vendor, __path__=[]))
        monkeypatch.setitem(sys.modules, "mutmut.__main__", vendor)
        diff_api = SimpleNamespace(get_diff_for_mutant=get_diff_for_mutant)
        monkeypatch.setitem(sys.modules, "mutmut.mutation.diff_apply", diff_api)
        return diff_api

    return install


def install_index(monkeypatch, diff_api, sources, error=None):
    path = Path("mutants/shop/checkout.py.spans")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    is_file = Path.is_file

    def index_exists(candidate):
        if candidate.suffix.lower() == ".spans":
            return candidate.as_posix() == path.as_posix()
        return is_file(candidate)

    monkeypatch.setattr(Path, "is_file", index_exists)
    read = Mock(side_effect=error or (lambda names: [sources[name] for name in names]))
    load = Mock(return_value=SimpleNamespace(read_function_sources=read))
    monkeypatch.setitem(
        sys.modules, "mutmut.mutation.data", SimpleNamespace(MutantLineSpans=SimpleNamespace(load=load)),
    )

    def generated_names(mutant):
        name = mutant.rsplit(".", 1)[-1]
        return name.partition("__mutmut_")[0] + "__mutmut_orig", name

    def parse_function(source, *, name, is_method):
        if source is None:
            return None
        try:
            tree = ast.parse("class GeneratedOwner:\n" + source if is_method else source)
        except SyntaxError:
            return None
        if not any(isinstance(node, ast.FunctionDef) and node.name == name for node in ast.walk(tree)):
            return None
        return SimpleNamespace(with_changes=lambda **changes: dedent(source).replace(name, changes["name"], 1))

    diff_api.generated_function_names = generated_names
    diff_api.orig_function_and_class_names_from_key = lambda mutant: ("total", None)
    diff_api.parse_generated_function = Mock(side_effect=parse_function)
    diff_api.cst = SimpleNamespace(Name=str, Module=lambda functions: SimpleNamespace(code=functions[0]))
    return load, read


def test_forecasts_selected_variants_using_only_the_tests_mutmut_assigns_to_them(
    mutmut_inventory, capsys
):
    diff = "\n".join([
        "--- shop/checkout.py", "+++ shop/checkout.py", "@@ -1,2 +1,2 @@",
        " def total(value):", "-    return value + 1", "+    return value - 1",
    ])
    mutmut_inventory(
        mutant_ids=[
            "shop.checkout.x_total__mutmut_4",
            "shop.checkout.x_tax__mutmut_1",
            "shop.checkout.x_total__mutmut_1",
        ],
        tests_by_function={
            "shop.checkout.x_total": {"tests/test_checkout.py::test_discounts", "tests/test_checkout.py::test_totals"},
            "shop.checkout.x_tax": {"tests/test_checkout.py::test_tax"},
        },
        duration_by_test={
            "tests/test_checkout.py::test_discounts": 0.375,
            "tests/test_checkout.py::test_totals": 1.25,
            "tests/test_checkout.py::test_tax": 25.0,
        },
        diffs={"shop.checkout.x_total__mutmut_1": diff},
    )

    assert main(["shop.checkout.x_total__mutmut_*"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"mutant": "shop.checkout.x_total__mutmut_1", "test_seconds": 1.625, "path": "shop/checkout.py", "diff": diff},
        {"mutant": "shop.checkout.x_total__mutmut_4", "test_seconds": 1.625, "path": "shop/checkout.py", "diff": ""},
    ]


def test_distinguishes_uncovered_variants_from_variants_with_zero_measured_test_time(
    mutmut_inventory, capsys
):
    mutmut_inventory(
        mutant_ids=["shop.checkout.x_tax__mutmut_1", "shop.checkout.x_total__mutmut_1"],
        tests_by_function={"shop.checkout.x_total": {"tests/test_checkout.py::test_totals"}},
        duration_by_test={"tests/test_checkout.py::test_totals": 0.0},
    )

    assert main(["shop.checkout.*__mutmut_*"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"mutant": "shop.checkout.x_tax__mutmut_1", "test_seconds": None, "path": "shop/checkout.py", "diff": ""},
        {"mutant": "shop.checkout.x_total__mutmut_1", "test_seconds": 0.0, "path": "shop/checkout.py", "diff": ""},
    ]


def test_refuses_a_forecast_when_an_assigned_test_has_no_measured_duration(mutmut_inventory, capsys):
    mutmut_inventory(
        mutant_ids=["shop.checkout.x_total__mutmut_1"],
        tests_by_function={"shop.checkout.x_total": {"tests/test_checkout.py::test_totals"}},
        duration_by_test={},
    )

    assert main(["shop.checkout.x_total__mutmut_*"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert "tests/test_checkout.py::test_totals" in output.err


def test_reads_indexed_functions_once_and_preserves_the_exact_diffs(mutmut_inventory, monkeypatch, capsys):
    first = "shop.checkout.x_total__mutmut_1"
    second = "shop.checkout.x_total__mutmut_2"
    diff_api = mutmut_inventory(mutant_ids=[second, first], tests_by_function={}, duration_by_test={})
    load, read = install_index(monkeypatch, diff_api, {
        "x_total__mutmut_orig": "def x_total__mutmut_orig(value):\n    return value + 1\n",
        "x_total__mutmut_1": "def x_total__mutmut_1(value):\n    return value - 1\n",
        "x_total__mutmut_2": "def x_total__mutmut_2(value):\n    return value + 2\n",
    })

    assert main(["shop.checkout.x_total__mutmut_*"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"mutant": first, "test_seconds": None, "path": "shop/checkout.py", "diff": "\n".join([
            "--- shop/checkout.py", "+++ shop/checkout.py", "@@ -1,2 +1,2 @@",
            " def total(value):", "-    return value + 1", "+    return value - 1",
        ])},
        {"mutant": second, "test_seconds": None, "path": "shop/checkout.py", "diff": "\n".join([
            "--- shop/checkout.py", "+++ shop/checkout.py", "@@ -1,2 +1,2 @@",
            " def total(value):", "-    return value + 1", "+    return value + 2",
        ])},
    ]
    load.assert_called_once_with(Path("shop/checkout.py"))
    read.assert_called_once_with(["x_total__mutmut_orig", "x_total__mutmut_1", "x_total__mutmut_2"])
    assert diff_api.parse_generated_function.call_count == 3


def test_returns_indexed_method_diff_with_original_method_name(mutmut_inventory, monkeypatch, capsys):
    owner = "xǁRetailǁtotal"
    mutant = f"shop.checkout.{owner}__mutmut_1"
    diff_api = mutmut_inventory(mutant_ids=[mutant], tests_by_function={}, duration_by_test={})
    install_index(monkeypatch, diff_api, {
        f"{owner}__mutmut_orig": f"    def {owner}__mutmut_orig(self, value):\n        return value + 1\n",
        f"{owner}__mutmut_1": f"    def {owner}__mutmut_1(self, value):\n        return value - 1\n",
    })
    diff_api.orig_function_and_class_names_from_key = {mutant: ("total", "Retail")}.__getitem__

    assert main([f"shop.checkout.{owner}__mutmut_*"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"mutant": mutant, "test_seconds": None, "path": "shop/checkout.py", "diff": "\n".join([
            "--- shop/checkout.py", "+++ shop/checkout.py", "@@ -1,2 +1,2 @@",
            " def total(self, value):", "-    return value + 1", "+    return value - 1",
        ])},
    ]


@pytest.mark.parametrize("index_error, available", [
    (KeyError("missing"), True), (ValueError("overlap"), True), (None, True), (None, False),
], ids=["missing-function", "overlapping-spans", "unparseable-function", "unknown-index-version"])
def test_uses_vendor_diff_when_indexed_functions_cannot_be_read(
    mutmut_inventory, monkeypatch, capsys, index_error, available,
):
    mutant = "shop.checkout.x_total__mutmut_1"
    diff = "--- shop/checkout.py\n+++ shop/checkout.py\n@@ -1 +1 @@\n-return value\n+return None"
    diff_api = mutmut_inventory(mutant_ids=[mutant], tests_by_function={}, duration_by_test={}, diffs={mutant: diff})
    load, _ = install_index(
        monkeypatch, diff_api, {
            "x_total__mutmut_orig": "def x_total__mutmut_orig(value):\n    return value\n",
            "x_total__mutmut_1": "def x_total__mutmut_1(value):\n    return (\n",
        }, index_error,
    )
    if not available:
        load.return_value = None

    assert main(["shop.checkout.x_total__mutmut_*"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"mutant": mutant, "test_seconds": None, "path": "shop/checkout.py", "diff": diff},
    ]


@pytest.mark.parametrize("payload", [
    pytest.param("[]", id="empty-list"),
    pytest.param('"shop.checkout.*"', id="string-instead-of-list"),
])
def test_reports_invalid_forecast_patterns_on_stderr(payload, capsys):
    assert main(json.loads(payload)) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err == "expected a nonempty list of Mutmut patterns\n"


@pytest.mark.parametrize("copy_error", [
    pytest.param(None, id="forecast-completes"),
    pytest.param(RuntimeError("copy failed"), id="forecast-raises"),
])
def test_sends_vendor_diagnostics_to_stderr_and_restores_stdout(
    mutmut_inventory, monkeypatch, capsys, copy_error,
):
    mutmut_inventory(mutant_ids=[], tests_by_function={}, duration_by_test={})
    capture_stdout = sys.stdout
    original_stdout = StringIO()
    monkeypatch.setattr(sys, "__stdout__", original_stdout)

    def copy_sources():
        print("Copying source")
        sys.stdout = sys.__stdout__
        print("Vendor stdout restored")
        if copy_error is not None:
            raise copy_error

    vendor = sys.modules["mutmut.__main__"]
    assert isinstance(vendor, SimpleNamespace)
    vendor.copy_src_dir = copy_sources
    if copy_error is None:
        assert main(["shop.checkout.x_total__mutmut_*"]) == 0
    else:
        with pytest.raises(RuntimeError, match="copy failed"):
            main(["shop.checkout.x_total__mutmut_*"])

    output = capsys.readouterr()
    assert sys.stdout is capture_stdout
    assert sys.__stdout__ is original_stdout
    assert original_stdout.getvalue() == ""
    assert output.err == "Copying source\nVendor stdout restored\n"
    assert output.out == ("[]\n" if copy_error is None else "")


@pytest.mark.parametrize("duration", [
    pytest.param(float("nan"), id="not-a-number"),
    pytest.param(float("inf"), id="positive-infinity"),
    pytest.param(float("-inf"), id="negative-infinity"),
])
def test_rejects_nonfinite_test_durations_without_emitting_json(mutmut_inventory, capsys, duration):
    owner = "shop.checkout.x_total"
    test = "tests/test_checkout.py::test_totals"
    mutmut_inventory(
        mutant_ids=[f"{owner}__mutmut_1"],
        tests_by_function={owner: {test}},
        duration_by_test={test: duration},
    )

    with pytest.raises(ValueError, match="Out of range float values"):
        main([f"{owner}__mutmut_*"])
    assert capsys.readouterr().out == ""


class FunctionDef:
    def __init__(self, name):
        self.name = SimpleNamespace(value=name)


class ClassDef(SimpleNamespace):
    pass


class IndentedBlock(SimpleNamespace):
    pass


@pytest.mark.parametrize("selected_owner, expected_labels", [
    pytest.param("checkout.Retail.total", ["total-1", "tax-1", "retail-1", "retail-2"], id="class-method"),
    pytest.param("checkout.total", ["total-1", "tax-1", "retail-1", "total-2"], id="free-function"),
])
def test_keeps_all_selected_variants_and_one_per_unselected_owner(monkeypatch, selected_owner, expected_labels):
    total = FunctionDef("total")
    retail_total = FunctionDef("total")
    tax = FunctionDef("tax")
    retail = ClassDef(name=SimpleNamespace(value="Retail"), body=IndentedBlock(body=[retail_total, object()]))
    module = SimpleNamespace(body=[object(), FunctionDef("unchanged"), total, retail, tax])
    variants = [
        SimpleNamespace(contained_by_top_level_function=owner, label=label)
        for owner, label in [(total, "total-1"), (tax, "tax-1"), (retail_total, "retail-1"),
                             (total, "total-2"), (tax, "tax-2"), (retail_total, "retail-2")]
    ]
    ignored_classes, ignored_functions = ["Wholesale"], ["discount"]
    create_mutations = Mock(return_value=(module, variants, ignored_classes, ignored_functions))
    file_mutation = SimpleNamespace(
        cst=SimpleNamespace(FunctionDef=FunctionDef, ClassDef=ClassDef, IndentedBlock=IndentedBlock),
        mangle_function_name=lambda *, name, class_name: f"{class_name}.{name}" if class_name else name,
        create_mutations=create_mutations,
    )
    monkeypatch.setitem(sys.modules, "mutmut.mutation.file_mutation", file_mutation)
    monkeypatch.setitem(sys.modules, "mutmut.utils.format_utils", SimpleNamespace(
        get_mutant_name=lambda path, name: f"{path.stem}.{name}",
    ))

    install_owner_filter({selected_owner})
    filename = "shop/checkout.py"
    source = "def total():\n    return 10\n"
    covered_lines = {2}
    no_mutation_lines = {1}
    result_module, kept, classes, functions = file_mutation.create_mutations(
        filename, source, covered_lines, no_mutation_lines,
    )

    assert [variant.label for variant in kept] == expected_labels
    assert (result_module, classes, functions) == (module, ignored_classes, ignored_functions)
    create_mutations.assert_called_once_with(filename, source, covered_lines, no_mutation_lines)


@pytest.fixture
def fork_pool(monkeypatch):
    pool = Mock()
    get_context = Mock(return_value=SimpleNamespace(Pool=pool))
    monkeypatch.setattr(multiprocessing, "get_context", get_context)
    return get_context, pool


def test_restores_vendor_pool_when_filtered_generation_fails(monkeypatch, tmp_path, fork_pool):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(multiprocessing, "get_all_start_methods", lambda: ["spawn", "fork"])
    get_context, pool = fork_pool
    original_pool = Mock()
    vendor = SimpleNamespace(Pool=original_pool)
    owners = {"shop.checkout.x_total"}

    def fail_after_starting_pool(**options):
        assert options == {"max_children": 1}
        vendor.Pool()
        raise RuntimeError("generation failed")

    vendor.create_mutants = fail_after_starting_pool
    with pytest.raises(RuntimeError, match="generation failed"):
        generate_mutants(vendor, owners)

    get_context.assert_called_once_with("fork")
    pool.assert_called_once_with(initializer=install_owner_filter, initargs=(owners,))
    assert vendor.Pool is original_pool
    original_pool.assert_not_called()


@pytest.mark.parametrize("has_stats_cache", [True, False], ids=["cached-stats", "fork-unavailable"])
def test_uses_original_vendor_pool_with_cached_stats_or_without_fork(
    monkeypatch, tmp_path, fork_pool, has_stats_cache,
):
    monkeypatch.chdir(tmp_path)
    if has_stats_cache:
        cache_path = tmp_path / "mutants" / "mutmut-stats.json"
        cache_path.parent.mkdir()
        cache_path.write_text("{}", encoding="utf-8")
    methods = ["spawn", "fork"] if has_stats_cache else ["spawn"]
    monkeypatch.setattr(multiprocessing, "get_all_start_methods", lambda: methods)
    get_context, pool = fork_pool
    original_pool = Mock()
    vendor = SimpleNamespace(Pool=original_pool)
    vendor.create_mutants = Mock(side_effect=lambda **options: vendor.Pool())

    generate_mutants(vendor, {"shop.checkout.x_total"})

    vendor.create_mutants.assert_called_once_with(max_children=1)
    original_pool.assert_called_once_with()
    assert vendor.Pool is original_pool
    get_context.assert_not_called()
    pool.assert_not_called()


@pytest.mark.parametrize("cache_scope", [
    pytest.param("disposable_archive", id="disposable-archive"),
    pytest.param(None, id="regular-checkout"),
])
def test_forecasts_sorted_variants_and_filters_generation_only_in_disposable_archives(
    mutmut_inventory, monkeypatch, capsys, fork_pool, cache_scope,
):
    diff_api = mutmut_inventory(mutant_ids=[], tests_by_function={}, duration_by_test={})
    diff_api.get_diff_for_mutant = Mock(return_value="")
    monkeypatch.setattr(multiprocessing, "get_all_start_methods", lambda: ["spawn", "fork"])
    get_context, pool = fork_pool
    vendor = sys.modules["mutmut.__main__"]
    assert isinstance(vendor, SimpleNamespace)
    original_pool = Mock()
    vendor.Pool = original_pool
    vendor.create_mutants = Mock(side_effect=lambda **options: vendor.Pool())
    vendor.set_mutant_under_test = Mock()

    def copy_sources():
        vendor.set_mutant_under_test.assert_called_once_with("mutant_generation")
        assert [entry.name for entry in Path.cwd().iterdir()] == ["mutants"]

    vendor.copy_src_dir = copy_sources
    runner = object()
    vendor.get_mutant_runner = Mock(return_value=runner)
    vendor.collect_or_load_stats = Mock()
    checkout = SimpleNamespace(path=Path("shop/checkout.py"))
    pricing = SimpleNamespace(path=Path("shop/pricing.py"))
    files = {data.path.as_posix(): data for data in [checkout, pricing]}
    first_owner = "shop.checkout.x_total"
    second_owner = "shop.pricing.x_tax"
    patterns = [f"{first_owner}__mutmut_*", f"{second_owner}__mutmut_*"]
    first_mutant = f"{first_owner}__mutmut_1"
    second_mutant = f"{second_owner}__mutmut_1"
    vendor.collect_source_file_mutation_data = Mock(return_value=(
        [(pricing, second_mutant, None), (checkout, first_mutant, None)], files,
    ))
    vendor._check_test_to_mutant_associations = Mock()

    assert main(patterns, cache_scope=cache_scope) == 0

    assert json.loads(capsys.readouterr().out) == [
        {"mutant": first_mutant, "path": "shop/checkout.py", "test_seconds": None, "diff": ""},
        {"mutant": second_mutant, "path": "shop/pricing.py", "test_seconds": None, "diff": ""},
    ]
    vendor.create_mutants.assert_called_once_with(max_children=1)
    vendor.collect_or_load_stats.assert_called_once_with(runner, apply_config_invalidation=True)
    vendor.collect_source_file_mutation_data.assert_called_once_with(mutant_names=patterns)
    vendor._check_test_to_mutant_associations.assert_called_once_with(files)
    vendor.set_mutant_under_test.assert_called_with("")
    assert vendor.Pool is original_pool
    if cache_scope is None:
        original_pool.assert_called_once_with()
        get_context.assert_not_called()
    else:
        original_pool.assert_not_called()
        get_context.assert_called_once_with("fork")
        pool.assert_called_once_with(initializer=install_owner_filter, initargs=({first_owner, second_owner},))


def test_clears_generation_marker_when_source_copy_fails(mutmut_inventory):
    mutmut_inventory(mutant_ids=[], tests_by_function={}, duration_by_test={})
    vendor = sys.modules["mutmut.__main__"]
    assert isinstance(vendor, SimpleNamespace)
    vendor.set_mutant_under_test = Mock()
    vendor.copy_src_dir = Mock(side_effect=RuntimeError("copy failed"))

    with pytest.raises(RuntimeError, match="copy failed"):
        collect_selected_mutants(vendor, ["shop.checkout.x_total__mutmut_*"])

    vendor.set_mutant_under_test.assert_called_with("")


@pytest.fixture
def native_checkout(tmp_path, request):
    shop = tmp_path / "shop"
    shop.mkdir()
    (shop / "__init__.py").touch()
    checkout = shop / "checkout.py"
    checkout.write_text(
        "def total(value):\n"
        "    return value + 2\n\n"
        "class Retail:\n"
        "    def total(self, value):\n"
        "        def surcharge():\n"
        "            return value + 7\n"
        "        return surcharge()\n\n"
        "class Wholesale:\n"
        "    def total(self, value):\n"
        "        return value + 11\n",
        encoding="utf-8",
    )
    (tmp_path / "setup.cfg").write_text("[mutmut]\nsource_paths = shop\n", encoding="utf-8")
    price_check = getattr(
        request, "param", "assert (total(10), Retail().total(10), Wholesale().total(10)) == (12, 17, 21)",
    )
    (tmp_path / "test_checkout.py").write_text(
        "from shop.checkout import Retail, Wholesale, total\n\n"
        "def test_original_prices():\n"
        f"    {price_check}\n",
        encoding="utf-8",
    )
    return checkout


def forecast_native_checkout(checkout, selector):
    selectors = [f"shop.checkout.{selector}{MUTMUT_VARIANT_SEPARATOR}*"]
    result = subprocess.run(
        [*MUTMUT_COMMAND[:-1], "python", "-c", FORECAST_LAUNCHER, str(MUTMUT_FORECAST), json.dumps(selectors)],
        cwd=checkout.parents[1], capture_output=True, text=True, timeout=60, check=False,
    )

    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def variants_by_owner(names):
    variants = defaultdict(set)
    for name in names:
        owner, _, variant = name.rpartition(MUTMUT_VARIANT_SEPARATOR)
        if variant.isdecimal():
            variants[owner].add(variant)
    return variants


def test_mutmut_can_decode_variant_ids_for_mutation_collector_helpers(tmp_path):
    probe = """
import ast
import json
import sys
from pathlib import Path

from mutmut.mutation.trampoline_templates import mangle_function_name
from mutmut.utils.format_utils import get_mutant_name, orig_function_and_class_names_from_key

scripts = Path(sys.argv[1])
separator = sys.argv[2]
failures = {}
for relative in ("quality_metrics/mutation_python.py", "quality_metrics/python_test_selection.py"):
    path = Path(relative)
    source = ast.parse((scripts / path).read_text(encoding="utf-8"))
    for node in source.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        mangled = mangle_function_name(name=node.name, class_name=None)
        key = get_mutant_name(path, f"{mangled}{separator}1")
        try:
            actual = orig_function_and_class_names_from_key(key)
        except AssertionError as error:
            failures[key] = f"invalid function name: {error}"
            continue
        if actual != (node.name, None):
            failures[key] = f"decoded as {actual!r}, expected {(node.name, None)!r}"
print(json.dumps(failures))
"""
    result = subprocess.run(
        [*MUTMUT_COMMAND[:-1], "python", "-c", probe, str(checkout_scripts_dir()), MUTMUT_VARIANT_SEPARATOR],
        cwd=tmp_path, capture_output=True, text=True, timeout=60, check=False,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {}


@pytest.mark.parametrize("wildcard", [False, True], ids=["exact-method", "wildcard"])
def test_limits_unselected_variants_for_exact_selection(native_checkout, wildcard):
    selected = "xǁRetailǁtotal"
    other_owners = {"x_total", "xǁWholesaleǁtotal"}
    owners = {selected, *other_owners} if wildcard else {selected}

    rows = forecast_native_checkout(native_checkout, "*" if wildcard else selected)

    reported = variants_by_owner(row["mutant"].split(".")[-1] for row in rows)
    assert reported.keys() == owners
    assert all(row["test_seconds"] is not None for row in rows)
    assert any(
        line.startswith("-") and line[1:].strip() == "return value + 7"
        for row in rows for line in row["diff"].splitlines()
    )

    root = native_checkout.parents[1]
    generated = (root / "mutants" / native_checkout.relative_to(root)).read_text(encoding="utf-8")
    definitions = variants_by_owner(
        node.name for node in ast.walk(ast.parse(generated)) if isinstance(node, ast.FunctionDef)
    )
    assert definitions.keys() == {selected, *other_owners}
    assert {owner: definitions[owner] for owner in owners} == reported
    assert all(len(definitions[owner]) > 1 for owner in owners)
    assert all(len(definitions[owner]) == 1 for owner in other_owners - owners)


@pytest.mark.parametrize("native_checkout", ["assert total(10) == 12"], ids=["module-total-only"], indirect=True)
def test_reports_uncovered_selected_variants_when_only_unselected_code_runs(native_checkout):
    rows = forecast_native_checkout(native_checkout, "xǁRetailǁtotal")

    reported = variants_by_owner(row["mutant"].split(".")[-1] for row in rows)
    assert reported.keys() == {"xǁRetailǁtotal"}
    assert all(row["test_seconds"] is None for row in rows)
