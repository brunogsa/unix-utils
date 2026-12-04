import importlib.util
from pathlib import Path

import pytest

LIB_PATH = Path(__file__).resolve().parent.parent / "shell_write_tokens.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("shell_write_tokens", LIB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {LIB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tokens = _load_module()


class TestParseSegment:
    def test_names_the_command_after_assignments_and_wrappers_by_its_basename(self):
        assert tokens.parse_segment("  FOO=1 sudo nice /usr/bin/tee notes.md ") == (
            "tee", ["FOO=1", "sudo", "nice", "/usr/bin/tee", "notes.md"])

    @pytest.mark.parametrize("segment", ["", "   ", "echo 'unclosed", "# only a comment"])
    def test_reads_no_command_from_an_empty_unparsable_or_comment_only_segment(self, segment):
        assert tokens.parse_segment(segment) == (None, [])

    def test_reads_no_command_from_a_segment_of_only_assignments_and_wrappers(self):
        assert tokens.parse_segment("FOO=1 sudo") == (None, ["FOO=1", "sudo"])


class TestRedirectTargets:
    @pytest.mark.parametrize(("words", "targets"), [
        (["echo", ">notes.md"], ["notes.md"]),
        (["echo", "2>>err.log"], ["err.log"]),
        (["echo", "&>all.log"], ["all.log"]),
        (["echo", ">", "notes.md"], ["notes.md"]),
        (["echo", ">>", "notes.md", "x"], ["notes.md"]),
    ])
    def test_reads_the_file_an_attached_or_separate_redirect_opens(self, words, targets):
        assert tokens.redirect_targets(words) == targets

    @pytest.mark.parametrize("words", [
        ["echo", "2>&1"],
        ["echo", ">", "&2"],
        ["echo", ">"],
        ["echo", "a=b"],
    ])
    def test_reads_no_file_from_a_descriptor_duplication_or_a_redirect_missing_its_target(self, words):
        assert tokens.redirect_targets(words) == []


class TestArgumentReaders:
    def test_keeps_positional_words_and_a_bare_dash_while_dropping_flags_and_redirects(self):
        words = ["-n", "a.md", "-", ">", "out.md", "2>err.log", "b.md"]

        assert tokens.positional_arguments(words) == ["a.md", "-", "b.md"]

    def test_drops_only_redirects_and_their_targets(self):
        words = ["-n", "a.md", ">", "out.md", "2>err.log", "b.md"]

        assert tokens.without_redirects(words) == ["-n", "a.md", "b.md"]

    def test_reads_the_arguments_after_a_command_named_by_its_bare_name(self):
        assert tokens.arguments_after("tee", ["sudo", "tee", "a.md"]) == ["a.md"]

    def test_keeps_every_word_when_the_command_was_named_by_a_path(self):
        assert tokens.arguments_after("tee", ["/usr/bin/tee", "a.md"]) == ["/usr/bin/tee", "a.md"]

    def test_reads_the_words_after_the_first_word_whose_basename_is_the_command(self):
        words = ["sudo", "/opt/bin/write-atomically.py", "a.md", "write-atomically.py"]

        assert tokens.tokens_after_executable("write-atomically.py", words) == ["a.md", "write-atomically.py"]


class TestInPlaceFlag:
    @pytest.mark.parametrize("words", [["-i"], ["-Ei", ""], ["-0pi"], ["-0777pi"], ["--in-place=.bak"]])
    def test_finds_an_in_place_switch_alone_in_a_cluster_or_spelled_long(self, words):
        assert tokens.has_in_place_flag(words) is True

    @pytest.mark.parametrize("words", [["-n", "1,5p"], ["-E"], ["s/i/j/"]])
    def test_finds_no_in_place_switch_in_other_flags_or_a_script(self, words):
        assert tokens.has_in_place_flag(words) is False
