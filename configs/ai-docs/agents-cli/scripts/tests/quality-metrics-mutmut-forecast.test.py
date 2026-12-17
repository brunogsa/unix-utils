import json
import sys
from collections import defaultdict
from contextlib import nullcontext
from fnmatch import fnmatch
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics.mutmut_forecast import main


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
        monkeypatch.setitem(
            sys.modules, "mutmut.mutation.diff_apply", SimpleNamespace(get_diff_for_mutant=get_diff_for_mutant),
        )

    return install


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
