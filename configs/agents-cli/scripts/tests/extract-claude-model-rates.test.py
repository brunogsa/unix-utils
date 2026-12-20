#!/usr/bin/env python3
import importlib.util
import json
import mmap
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT_PATH = SCRIPTS / "extract-claude-model-rates.py"

MARKER = b"schema_version:1,pricing_tiers:"


def run_extractor(binary_path):
    return subprocess.run(
        [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT_PATH.name), str(binary_path)],
        capture_output=True,
        text=True,
    )


@pytest.fixture
def extractor():
    spec = importlib.util.spec_from_file_location("extract-claude-model-rates", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run_fixture_catalog(capsys, extractor):

    def run(binary_path):
        arguments = [str(binary_path)]
        returncode = extractor.main(arguments)
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(arguments, returncode, captured.out, captured.err)

    return run


def test_a_pricing_tier_cannot_take_a_colon_from_outside_its_catalog(extractor):
    with pytest.raises(ValueError):
        extractor.parse_pricing_tiers('{broken} trailing:{input:1}')


def test_pricing_tier_requires_an_object_after_the_colon(extractor):
    with pytest.raises(extractor.ExtractError, match='basic value is not an object'):
        extractor.parse_pricing_tiers('{basic:X{input:1}}')


def test_pricing_tier_ignores_non_numeric_fields_inside_the_rate_object(extractor):
    tiers, _ = extractor.parse_pricing_tiers('{basic:{input:1,enabled:true}}')

    assert tiers == {'basic': {'input': 1.0}}


def write_catalog(tmp_path, body_after_marker, filename="claude-fixture.bin"):
    """A fixture file whose bytes are MARKER followed by
    `body_after_marker`, wrapped in unrelated bytes on both
    sides the way a real multi-megabyte binary surrounds its own
    catalog."""
    catalog_path = tmp_path / filename
    catalog_path.write_bytes(b"//! junk before the marker\n" + MARKER + body_after_marker + b"\n//! trailing junk")
    return catalog_path


def test_it_should_price_a_model_whose_pricing_names_a_tier(
    tmp_path, run_fixture_catalog
):
    body = (
        b'{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,'
        b'cache_read:0.3,web_search:10}},'
        b'models:[{id:"model-a",pricing:"tier_a"}]'
    )
    catalog_path = write_catalog(tmp_path, body)

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 0
    rates = json.loads(result.stdout)
    assert rates["model-a"]["input"] == pytest.approx(3e-6)
    assert rates["model-a"]["output"] == pytest.approx(15e-6)


def test_it_should_price_a_model_whose_pricing_is_an_inline_object(
    tmp_path, run_fixture_catalog
):
    body = (
        b"{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,cache_read:0.3}},"
        b'models:[{id:"model-b",pricing:{input:4,output:20,cache_write_5m:5,'
        b"cache_write_1h:8,cache_read:0.2}}]"
    )
    catalog_path = write_catalog(tmp_path, body)

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 0
    rates = json.loads(result.stdout)
    assert rates["model-b"]["input"] == pytest.approx(4e-6)
    assert rates["model-b"]["cache_read"] == pytest.approx(0.2e-6)


def test_it_should_convert_dollars_per_mtok_to_dollars_per_token(
    tmp_path, run_fixture_catalog
):
    body = (
        b'{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,cache_read:0.3}},'
        b'models:[{id:"model-a",pricing:"tier_a"}]'
    )
    catalog_path = write_catalog(tmp_path, body)

    result = run_fixture_catalog(catalog_path)

    rates = json.loads(result.stdout)
    assert rates["model-a"]["cache_write_1h"] == pytest.approx(6e-6)
    assert rates["model-a"]["cache_write_5m"] == pytest.approx(3.75e-6)


def test_it_should_ignore_an_id_nested_inside_a_models_entry(
    tmp_path, run_fixture_catalog
):
    body = (
        b"{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,cache_read:0.3}},"
        b'models:[{id:"model-a",provider_ids:{first_party:"model-a-nested-should-be-ignored"},'
        b'pricing:"tier_a"}]'
    )
    catalog_path = write_catalog(tmp_path, body)

    result = run_fixture_catalog(catalog_path)

    rates = json.loads(result.stdout)
    assert list(rates.keys()) == ["model-a"]


def test_it_should_fail_with_no_stdout_when_the_catalog_marker_is_missing(
    tmp_path, run_fixture_catalog
):
    catalog_path = tmp_path / "no-marker.bin"
    catalog_path.write_bytes(b"//! this file never mentions pricing_tiers at all")

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.strip() != ""


@pytest.mark.parametrize(
    "body",
    [
        b"{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,cache_read:0.3}},"
        b'models:[{id:"model-a",pricing:"tier_that_does_not_exist"}]',
        b"{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,cache_read:0.3}},"
        b'models:[[{id:"nested-model",pricing:"tier_a"}]]',
    ],
    ids=["unknown-pricing-tier", "only-model-nested-in-array"],
)
def test_it_should_fail_with_no_stdout_when_the_catalog_has_no_resolvable_model(
    tmp_path, run_fixture_catalog, body
):
    catalog_path = write_catalog(tmp_path, body)

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.strip() != ""


def test_it_should_fail_with_a_one_line_error_and_no_traceback_for_a_zero_byte_catalog(
    tmp_path, run_fixture_catalog
):
    catalog_path = tmp_path / "empty.bin"
    catalog_path.write_bytes(b"")

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.strip() != ""
    assert "Traceback" not in result.stderr


def test_it_should_not_read_a_model_that_only_appears_inside_a_nested_array(
    tmp_path, run_fixture_catalog
):
    body = (
        b"{tier_a:{input:3,output:15,cache_write_5m:3.75,cache_write_1h:6,cache_read:0.3}},"
        b'models:[[{id:"nested-model",pricing:"tier_a"}],{id:"model-a",pricing:"tier_a"}]'
    )
    catalog_path = write_catalog(tmp_path, body)

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 0
    assert list(json.loads(result.stdout).keys()) == ["model-a"]


def test_prices_a_model_with_an_escaped_quote_and_whitespace_in_its_tier(
    tmp_path, run_fixture_catalog
):
    catalog_path = write_catalog(
        tmp_path,
        rb'{tier_a: {input:3,output:15}},models:[{id:"model-\"quote",pricing:"tier_a"}]',
    )

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['model-"quote']["input"] == pytest.approx(3e-6)


def test_prices_the_model_id_with_a_one_letter_tier_an_underscore_field_and_an_escaped_label(
    tmp_path, run_fixture_catalog
):
    catalog_path = write_catalog(
        tmp_path,
        rb'{X:{input:3}},models:[{id:"model-a",_id:"alias",label:"\"",pricing:"X"}]',
    )

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"model-a": {"input": 3e-6}}


def test_reports_an_unterminated_catalog_when_a_quoted_value_never_closes(
    tmp_path, run_fixture_catalog
):
    catalog_path = write_catalog(tmp_path, b'{tier_a:{input:3,label:"incomplete}}')

    result = run_fixture_catalog(catalog_path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert "unterminated '{' starting at offset 0" in result.stderr


def resolve_installed_claude_binary():
    """The realpath of the installed `claude` binary this dev
    machine runs, or None when no such binary can be found -
    mirrors statusline_tier.paths.claude_binary's fallback
    order."""
    if "STATUSLINE_CLAUDE_BINARY" in os.environ:
        candidate = os.environ["STATUSLINE_CLAUDE_BINARY"]
        assert os.path.isfile(candidate), f"configured Claude binary does not exist: {candidate}"
        return os.path.realpath(candidate)
    candidate = shutil.which("claude")
    if not candidate:
        fallback = Path.home() / ".local" / "bin" / "claude"
        candidate = str(fallback) if fallback.exists() else None
    return os.path.realpath(candidate) if candidate else None


def test_it_should_extract_the_installed_claude_catalog_or_report_its_absence():
    binary_path = resolve_installed_claude_binary()
    if binary_path is None:
        pytest.skip("no installed `claude` binary found on this machine")

    with open(binary_path, "rb") as handle:
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as binary:
            has_catalog = binary.find(MARKER) >= 0

    result = run_extractor(binary_path)

    if has_catalog:
        assert result.returncode == 0, result.stderr
        rates = json.loads(result.stdout)
        assert "claude-opus-5-5" in rates
    else:
        assert result.returncode == 1
        assert result.stdout == ""
        assert result.stderr == f"extract-claude-model-rates.py: catalog marker not found in {binary_path}\n"
