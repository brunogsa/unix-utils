import re
import sys
from importlib import import_module
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tdd_commit_evidence_test_support import commit_all, git, git_repo


@pytest.fixture
def command_screen(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.tdd_commit_evidence.command_screen")


class TestCommandScreenRepositoryContext:
    def test_should_resolve_a_relative_git_read_from_the_payload_dir(self, command_screen, tmp_path, monkeypatch):
        payload_dir = tmp_path / "payload"
        payload_dir.mkdir()
        git_repo(payload_dir)
        monkeypatch.chdir(tmp_path)

        assert command_screen.may_commit("git -C repo status", str(payload_dir)) is False
        assert command_screen.may_commit("git -C repo status", str(tmp_path)) is True

    def test_should_allow_a_hook_free_read_in_the_payload_repo(self, command_screen, tmp_path, monkeypatch):
        repo = git_repo(tmp_path)
        (repo / ".git" / "hooks" / "pre-commit").touch(mode=0o755)
        monkeypatch.chdir(tmp_path)

        assert command_screen.may_commit("git status", str(repo)) is False

    def test_should_require_repository_context_for_a_piped_read(self, command_screen, tmp_path, monkeypatch):
        repo = git_repo(tmp_path)
        monkeypatch.chdir(repo)

        assert command_screen.may_commit("git status | cat", str(repo)) is False
        assert command_screen.may_commit("git status | cat", str(tmp_path)) is True

    def test_should_screen_a_piped_read_when_the_payload_repo_configures_a_program(
        self, command_screen, tmp_path, monkeypatch
    ):
        repo = git_repo(tmp_path)
        git(repo, "config", "gpg.program", "unused-signer")
        monkeypatch.chdir(tmp_path)

        assert command_screen.may_commit("git status | cat", str(repo)) is True

    @pytest.mark.parametrize(
        ("command", "has_moved"),
        [("git status", True), ("cd workspace; git status", False)],
        ids=["prior-directory-change", "directory-change-in-the-command"],
    )
    def test_should_screen_a_read_after_directory_changes(self, command_screen, tmp_path, command, has_moved):
        repo = git_repo(tmp_path)

        assert command_screen.may_commit(command, str(repo), has_moved) is True

    @pytest.mark.parametrize("has_moved", [False, True], ids=["original-cwd", "after-movement"])
    def test_should_screen_a_script_read_with_the_callers_repository_context(
        self, command_screen, tmp_path, monkeypatch, has_moved
    ):
        repo = git_repo(tmp_path)
        script = repo / "status.sh"
        script.write_text("git status\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)

        assert command_screen.names_commit_in_script(str(script), str(repo), has_moved, None) is has_moved


class TestCommandScreenTextNormalization:
    def test_should_treat_uppercase_letters_as_search_data(self, command_screen):
        assert command_screen.is_plain_search("grep X report.txt") is True

    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("LC_ALL=C sort report.txt", None),
            ('printf "%s" "$XXXX"', None),
            ("XXXX=value", "XXXX"),
        ],
        ids=["harmless-locale", "exported-variable-read", "exported-variable-write"],
    )
    def test_should_distinguish_harmless_uses_from_assigning_an_exported_name(
        self, command_screen, monkeypatch, command, expected
    ):
        monkeypatch.setattr(command_screen, "GIT_ENVIRONMENT_NAME", re.compile(r"\bXXXX\b"))
        monkeypatch.setattr(command_screen, "GIT_ENVIRONMENT_READ", re.compile(r"\$XXXX\b"))

        assert command_screen.get_environment_screen_word(command) == expected

    def test_should_recognize_an_export_option_spelled_with_underscores(self, command_screen):
        assert command_screen.get_environment_screen_word("setopt ALL_EXPORT") == "ALLEXPORT"

    def test_should_normalize_an_expansion_embedded_in_a_filename(self, command_screen):
        assert command_screen.get_glob_form("START${part}END") == "start*end"


class TestCommandScreenPathClassification:
    def test_should_keep_the_full_cartesian_product_at_the_brace_limit(self, command_screen):
        letters = "abcdefgh"
        numbers = "01234567"
        word = "out-{%s}{%s}.txt" % (",".join(letters), ",".join(numbers))

        assert sorted(command_screen.get_brace_variants(word, command_screen.LITERAL_BRACE_GROUP)) == [
            f"out-{letter}{number}.txt" for letter in letters for number in numbers
        ]

    @pytest.mark.parametrize("fills_placeholders", [False, True], ids=["shell-expansion", "placeholder-fill"])
    def test_should_fall_back_when_completed_and_pending_brace_variants_exceed_the_limit(
        self, command_screen, fills_placeholders
    ):
        alternatives = ",".join(str(number) for number in range(40))
        word = f"out-{{{alternatives}}}{{red,blue}}.txt"
        marker = command_screen.PLACEHOLDER_FILL if fills_placeholders else "*"
        mode = command_screen.PLACEHOLDER_FILL if fills_placeholders else command_screen.LITERAL_BRACE_GROUP

        assert command_screen.get_brace_variants(word, mode) == [f"out-{marker}{marker}.txt"]

    @pytest.mark.parametrize(
        "words",
        [["/usr/local/bin/parallel"], ["find", ".", "-exec"], ["xargs", "-I", "TOKEN", "printf"]],
        ids=["qualified-placeholder-program", "find-option", "explicit-replacement"],
    )
    def test_should_select_placeholder_form_for_each_supported_fill(self, command_screen, words):
        assert command_screen.get_literal_brace_group_form(words) == command_screen.PLACEHOLDER_FILL

    def test_should_recognize_the_per_character_option_from_normalized_words(self, command_screen):
        words = ["setopt", "BRACE_${variant}", "_CCL"]

        assert command_screen.get_literal_brace_group_form(words) == "*"

    @pytest.mark.parametrize(
        ("path", "expected"),
        [("settings/git/conf?g", True), ("settings/git/other/conf?g", False)],
        ids=["adjacent-components", "components-separated-by-a-directory"],
    )
    def test_should_screen_only_adjacent_config_path_components(self, command_screen, path, expected):
        assert command_screen.names_config_variant(path) is expected

    def test_should_screen_a_fill_that_can_hold_an_entire_path(self, command_screen):
        assert command_screen.names_config_variant(f"outer/{command_screen.PLACEHOLDER_FILL}/details") is True

    @pytest.mark.parametrize(
        ("path", "expected"),
        [("outer/?git/details", True), ("outer/*report/details", False)],
        ids=["wildcard-can-name-a-config-part", "wildcard-only-matches-unrelated-parts"],
    )
    def test_should_find_bare_globs_in_slash_delimited_components(self, command_screen, path, expected):
        assert command_screen.names_bare_glob_part(["ls", path]) is expected

    def test_should_replace_tokens_only_in_the_path_qualified_xargs_command(self, command_screen):
        words = ["/usr/local/bin/xargs", "-I", "TOKEN", "TOKEN-tool", "file-TOKEN", ";", "echo", "TOKEN"]
        fill = command_screen.PLACEHOLDER_FILL

        assert command_screen.get_replace_string_filled_words(words) == [
            "/usr/local/bin/xargs", "-I", "TOKEN", f"{fill}-tool", f"file-{fill}", ";", "echo", "TOKEN"
        ]

    def test_should_preserve_the_separator_when_it_is_the_replacement_string(self, command_screen):
        words = command_screen.get_command_words("xargs '-I;' printf 'before;after'; echo done")

        assert command_screen.get_replace_string_filled_words(words) == [
            "xargs", "-I;", "printf", f"before{command_screen.PLACEHOLDER_FILL}after", ";", "echo", "done"
        ]


class TestCommandScreenScriptPlacement:
    @pytest.mark.parametrize("sentinel_name", ["SCRIPT_FROM_STDIN", "UNRESOLVED_PROGRAM"])
    def test_should_screen_a_script_that_cannot_be_resolved_to_a_file(
        self, command_screen, tmp_path, monkeypatch, sentinel_name
    ):
        sentinel = getattr(command_screen, sentinel_name)
        monkeypatch.setattr(command_screen, "read_script_text", lambda _: pytest.fail("unexpected file read"))

        assert command_screen.names_commit_in_script(sentinel, str(tmp_path), False, None) is True

    def test_should_skip_contents_of_an_unchanged_committed_script(self, command_screen, tmp_path, monkeypatch):
        repo = git_repo(tmp_path)
        (repo / "status.sh").write_text("git status\n", encoding="utf-8")
        commit_all(repo, "Track status script")
        monkeypatch.setattr(command_screen, "read_script_text", lambda _: pytest.fail("unexpected file read"))
        monkeypatch.setattr(command_screen, "GIT_ENVIRONMENT_NAME", re.compile(r"\bXXXX\b"))

        assert command_screen.names_commit_in_script("status.sh", str(repo), False, None) is False

    def test_should_allow_a_non_shell_script_with_a_python_dictionary(self, command_screen, tmp_path):
        script = tmp_path / "data.py"
        script.write_text('print({"kind": "report"})\n', encoding="utf-8")

        operand = command_screen.NonShellScript(str(script))
        assert command_screen.names_commit_in_script(operand, str(tmp_path), False, None) is False

    def test_should_keep_non_shell_placement_for_a_sequence_of_python_calls(self, command_screen):
        command = "python3 -I first.py report; python3 -I second.py"
        words = command_screen.get_command_words(command)
        placements = command_screen.get_script_placements(command, words, False)

        assert placements == [("first.py", None), ("second.py", None)]
        assert isinstance(placements[1][0], command_screen.NonShellScript)

    def test_should_preserve_script_paths_and_unknown_sources_after_a_cd_chain(self, command_screen):
        command = "cd /workspace && printf report; python3 output.py; cat report | sh -"
        words = command_screen.get_command_words(command)
        placements = command_screen.get_script_placements(command, words, True)

        assert placements == [("output.py", None), (command_screen.SCRIPT_FROM_STDIN, None)]
        assert type(placements[0][0]) is str

    @pytest.mark.parametrize(
        "command",
        ["sh relative.sh # cd workspace", 'c""d /workspace && sh relative.sh'],
        ids=["raw-text-directory-word", "normalized-directory-word"],
    )
    def test_should_screen_a_relative_script_without_a_known_directory(self, command_screen, command):
        assert command_screen.runs_unplaced_script(command) is True

    def test_should_stop_at_a_group_opening_immediately_after_the_literal_cd_prefix(self, command_screen):
        words = command_screen.get_command_words("cd /workspace && (sh relative.sh)")

        assert command_screen.get_cd_chain_end(words) == 3
