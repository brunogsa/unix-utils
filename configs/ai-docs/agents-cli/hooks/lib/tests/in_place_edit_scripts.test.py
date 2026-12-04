import importlib.util
from pathlib import Path

import pytest

LIB_PATH = Path(__file__).resolve().parent.parent / "in_place_edit_scripts.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("in_place_edit_scripts", LIB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {LIB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scripts = _load_module()


class TestSed:
    @pytest.mark.parametrize("arguments", [
        ["-i", "", "s/old-name/new-name/g", "config.json"],
        ["-i.bak", "s/old-name/new-name/g", "config.json"],
        ["-Ei", ".bak", "s/old-name/new-name/g", "config.json"],
        ["-i", "", "-e", "s/old-name/new-name/g", "config.json"],
        ["-i", "", "--expression=s/old-name/new-name/g", "config.json"],
        ["-i", "", "--posix", "s/old-name/new-name/g", "config.json"],
        ["-i", "", "s|src/a|src/b|g", "config.json"],
        ["-i", "", "s/a\\.b/a\\/c/g", "config.json"],
    ])
    def test_passes_one_literal_replace_all_however_its_flags_and_script_are_spelled(self, arguments):
        assert scripts.is_plain_replace_all("sed", arguments) is True

    @pytest.mark.parametrize("arguments", [
        ["-i", "", "s/old-name/new-name/", "config.json"],
        ["-i", "", "s//new-name/g", "config.json"],
        ["-i", "", "s/old.name/new-name/g", "config.json"],
        ["-i", "", "s/old\\(name\\)/new/g", "config.json"],
        ["-i", "", "s/old-name/& more/g", "config.json"],
        ["-i", "", "1,5s/old-name/new-name/g", "config.json"],
        ["-i", "", "y/abc/xyz/", "config.json"],
        ["-i", "", "s/old-name/new-name", "config.json"],
        ["-i", "", "sxoldxnewxg", "config.json"],
        ["-i", "", "-e", "s/a/b/g", "-e", "s/c/d/g", "config.json"],
        ["-i", "", "-e"],
        ["-n", "-i", "", "s/a/b/g", "config.json"],
        ["-ni", "s/a/b/g", "config.json"],
        ["-i", "", "-f", "edit.sed", "config.json"],
        ["-i", "", "--file=edit.sed", "config.json"],
        ["-i", "", "--quiet", "s/a/b/g", "config.json"],
        ["-i", ""],
    ])
    def test_fails_a_script_that_is_not_one_literal_replace_all_or_cannot_be_read(self, arguments):
        assert scripts.is_plain_replace_all("sed", arguments) is False


class TestPerl:
    @pytest.mark.parametrize("arguments", [
        ["-pi", "-e", "s/old-name/new-name/g", "config.json"],
        ["-i", "-pe", "s/old-name/new-name/g;", "config.json"],
        ["-0777pi", "-e", "s/old-name/new-name/g", "config.json"],
        ["-l", "-pi", "-es/old-name/new-name/g", "config.json"],
        ["-pMstrict", "-i", "-e", "s/old-name/new-name/g", "config.json"],
    ])
    def test_passes_one_literal_replace_all_printed_for_every_line(self, arguments):
        assert scripts.is_plain_replace_all("perl", arguments) is True

    @pytest.mark.parametrize("arguments", [
        ["-i", "-e", "s/old-name/new-name/g", "config.json"],
        ["-pi", "edit.pl", "config.json"],
        ["-pi", "-e"],
        ["-pi", "-e", "s/(\\d+)/$1+1/ge", "config.json"],
        ["-pi", "-e", "s/old-name/$new/g", "config.json"],
        ["-pi", "-e", "s/a/b/g; s/c/d/g", "config.json"],
        ["-pi", "-e", "s/a/b/g", "-e", "s/c/d/g", "config.json"],
        ["-i", "-Mstrict", "-e", "s/a/b/g", "config.json"],
        ["--", "-pi", "-e", "s/a/b/g", "config.json"],
    ])
    def test_fails_a_script_that_drops_lines_reads_a_file_or_is_not_one_literal_replace_all(self, arguments):
        assert scripts.is_plain_replace_all("perl", arguments) is False

    def test_reads_a_cluster_switch_that_takes_the_rest_of_the_cluster_as_its_argument(self):
        assert scripts.is_plain_replace_all("perl", ["-Mstrict", "-pi", "-e", "s/a/b/g", "config.json"]) is True
