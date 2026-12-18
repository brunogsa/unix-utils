import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tdd_commit_evidence_test_support import (
    COMMIT,
    EVIDENCE,
    GIT_ENV,
    check_codex_commit,
    check_commit,
    codex_checklist_patch_records,
    codex_session_meta_record,
    commit_all,
    git,
    git_repo,
    husky_repo,
    load_hook_module,
    possible_commit_reason,
    remove_evidence_files as remove_evidence_files,
)


@pytest.fixture(scope="module")
def command_screen():
    return load_hook_module().command_screen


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
        repo_with_executable_hook(repo, "pre-commit")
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
        repo = committed_status_script(tmp_path)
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


class TestFailClosedCommitScreen:
    @pytest.mark.parametrize(
        "command",
        [
            "git $'commit' -m x -- a.py",
            "git -c alias.ci=commit ci -m x -- a.py",
            "echo commit -m x | xargs git",
            "xargs git <<'EOF'\ncommit -m x\nEOF",
            "fish -c 'git COMMIT -m x'",
            "python3 -c \"import subprocess; subprocess.run(['git', 'commit', '-m', 'x'])\"",
            "perl -e 'system(\"git\", \"commit\", \"-m\", \"x\")'",
            "node -e \"require('child_process').execSync('git commit -m x')\"",
        ],
        ids=["ansi-c-quoting", "inline-alias", "split-across-a-pipe", "split-into-a-heredoc", "fish", "python", "perl", "node"],
    )
    def test_should_deny_a_command_naming_commit_however_it_is_spelled(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_tell_a_false_positive_how_to_get_past_the_screen(self, tmp_path):
        reason = possible_commit_reason(tmp_path, "git log --grep commit --oneline")

        assert "reword" in reason
        assert "GREEN" in reason


def list_git_commands(group):
    result = subprocess.run(
        ["git", f"--list-cmds={group}"], check=True, capture_output=True, text=True, env=GIT_ENV
    )
    return set(result.stdout.split())


class TestGitSubcommandAllowlist:
    @pytest.mark.parametrize(
        "command",
        [
            "git merge feature",
            "git cherry-pick 9ee665c6",
            "git stash",
            "git ci -m x -- a.py",
            "cd /Users/brunoagostini/unix-utils && git ci -m x",
            "git -C /Users/brunoagostini/other-repo ci -m x",
            "git --git-dir=/Users/brunoagostini/other-repo/.git ci -m x",
            "git -c include.path=/tmp/aliases.gitconfig st",
            "/usr/bin/git merge feature",
            "echo merge feature | xargs git",
            "GIT_DIR=/Users/brunoagostini/other-repo/.git git status",
            "GIT_EXTERNAL_DIFF=./diff.sh git diff",
            "git diff\"tool\" -y --extcmd=./diff.sh",
            "git diff\\tool -y --extcmd=./diff.sh",
            "git diff$suffix -y --extcmd=./diff.sh",
        ],
        ids=[
            "merge",
            "cherry-pick",
            "stash",
            "alias",
            "alias-after-cd",
            "dash-C-other-repo",
            "git-dir-option",
            "dash-c-include-path",
            "absolute-git-path",
            "subcommand-from-xargs",
            "git-dir-env",
            "external-diff-env",
            "subcommand-spliced-with-quotes",
            "subcommand-spliced-with-a-backslash",
            "subcommand-spliced-with-a-variable",
        ],
    )
    def test_should_deny_a_git_call_unless_its_subcommand_never_creates_a_commit(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        [
            "git diff -- a.py",
            "git show HEAD:a.py",
            "git restore a.py",
            "git checkout -- a.py",
            "git worktree add ../unix-utils-wt -b tdd-batch",
            "/usr/bin/git status --short",
        ],
        ids=["diff", "show", "restore", "checkout-path", "worktree-add", "absolute-git-path"],
    )
    def test_should_let_a_git_call_through_when_its_subcommand_never_creates_a_commit(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    def test_should_deny_a_repo_alias_even_when_its_value_runs_no_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "alias.st", "status")

        possible_commit_reason(tmp_path, "git st --short", cwd=str(repo))

    def test_should_allow_only_built_in_subcommands_an_alias_cannot_hide(self):
        # git ignores an alias that hides a built-in, except a
        # deprecated one, so no allowed name can be redirected.
        allowed = load_hook_module().NO_COMMIT_GIT_SUBCOMMANDS

        assert allowed <= list_git_commands("builtins")
        assert not allowed & list_git_commands("deprecated")

    def test_should_deny_running_a_script_whose_text_runs_another_git_subcommand(self, tmp_path):
        (tmp_path / "release.sh").write_text("#!/bin/sh\ngit merge feature\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "sh release.sh")


def get_git_exec_path():
    result = subprocess.run(["git", "--exec-path"], check=True, capture_output=True, text=True, env=GIT_ENV)
    return result.stdout.strip()


class TestDashedGitCommitBinary:
    @pytest.mark.parametrize(
        "command",
        [
            f"{get_git_exec_path()}/git-commit -m x -- a.py",
            "git-commit-tree 4b825dc642cb6eb9a060e54bf8d69288fbee4904 -m x",
            "env \"$GIT_EXEC_PATH\"/git-c'o'mmit -m x",
        ],
        ids=["git-core-path", "commit-tree-on-path", "exec-path-variable"],
    )
    def test_should_deny_running_the_dashed_commit_binary(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_deny_running_a_script_whose_text_runs_the_dashed_commit_binary(self, tmp_path):
        (tmp_path / "release.sh").write_text("#!/bin/sh\ngit-commit-tree HEAD^{tree} -m x\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "sh release.sh")


class TestGitConfiguredPrograms:
    @pytest.mark.parametrize(
        "key",
        [
            "core.fsmonitor",
            "core.pager",
            "pager.log",
            "diff.external",
            "diff.notebook.textconv",
            "diff.notebook.command",
            "filter.secrets.smudge",
            "filter.secrets.clean",
            "filter.secrets.process",
        ],
    )
    def test_should_deny_an_allowed_subcommand_when_the_repo_config_runs_a_program(self, tmp_path, key):
        repo = git_repo(tmp_path)
        git(repo, "config", key, "./release.sh")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    def test_should_deny_an_allowed_subcommand_when_the_repo_has_an_active_hook(self, tmp_path):
        repo = git_repo(tmp_path)
        hook = repo / ".git" / "hooks" / "post-checkout"
        hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
        hook.chmod(0o755)

        possible_commit_reason(tmp_path, "git checkout -- a.py", cwd=str(repo))

    def test_should_let_an_allowed_subcommand_through_when_the_repo_has_only_sample_hooks(self, tmp_path):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command="git status --short", cwd=str(repo)) is None

    def test_should_deny_an_allowed_subcommand_when_the_repo_config_cannot_be_read(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / ".git" / "config").write_text("[core\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    def test_should_deny_an_allowed_subcommand_run_after_a_directory_change(self, tmp_path):
        possible_commit_reason(tmp_path, "cd /Users/brunoagostini/other-repo && git status --short")

    def test_should_deny_running_a_script_whose_allowed_git_call_meets_a_configured_program(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.fsmonitor", "./release.sh")
        (repo / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "sh status.sh", cwd=str(repo))


def repo_with_executable_hook(repo, hook_name):
    hook = repo / ".git" / "hooks" / hook_name
    hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
    hook.chmod(0o755)
    return repo


def repo_dir(repo):
    return str(repo)


def dir_outside_any_repo(repo):
    return str(repo.parent)


WORKTREE_ADD_FORMS = [
    pytest.param(lambda repo: "git worktree add ../repo-wt -b tdd-batch", repo_dir, id="in-cwd"),
    pytest.param(lambda repo: f"git -C {repo} worktree add {repo}-wt -b tdd-batch", dir_outside_any_repo, id="dash-C"),
]

WORKTREE_ADD_CALL_FORMS = [
    pytest.param(lambda repo, arguments: f"git worktree add {arguments}", repo_dir, id="in-cwd"),
    pytest.param(lambda repo, arguments: f"git -C {repo} worktree add {arguments}", dir_outside_any_repo, id="dash-C"),
]


class TestWorktreeAdd:
    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_let_a_worktree_add_through_in_a_repo_with_no_hooks_or_programs(self, tmp_path, command_for, cwd_for):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command=command_for(repo), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_let_a_worktree_add_through_when_the_only_active_hook_is_one_it_never_fires(
        self, tmp_path, command_for, cwd_for
    ):
        repo = repo_with_executable_hook(git_repo(tmp_path), "pre-commit")

        assert check_commit(tmp_path, command=command_for(repo), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize("hook_name", ["post-checkout", "reference-transaction", "post-index-change"])
    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_repo_has_an_active_hook_it_fires(
        self, tmp_path, command_for, cwd_for, hook_name
    ):
        repo = repo_with_executable_hook(git_repo(tmp_path), hook_name)

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_repo_defines_a_worktree_alias(self, tmp_path, command_for, cwd_for):
        repo = git_repo(tmp_path)
        git(repo, "config", "alias.worktree", "!./release.sh")

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize(
        "command_for,cwd_for",
        [
            pytest.param(lambda repo: COMMIT, repo_dir, id="in-cwd"),
            pytest.param(lambda repo: f"git -C {repo} commit -m x -- a.py", dir_outside_any_repo, id="dash-C"),
        ],
    )
    def test_should_still_deny_a_commit_without_evidence_in_a_repo_a_worktree_add_passes(
        self, tmp_path, command_for, cwd_for
    ):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("hooks_path", [".githooks", ".git/hooks"], ids=["own-dir", "default-dir-spelling"])
    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_hooks_path_is_relative_since_git_resolves_it_in_the_new_worktree(
        self, tmp_path, command_for, cwd_for, hooks_path
    ):
        repo = git_repo(tmp_path)
        (repo / ".githooks").mkdir()
        git(repo, "config", "core.hooksPath", hooks_path)

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_deny_a_worktree_add_when_the_hooks_path_points_outside_the_git_dir(
        self, tmp_path, command_for, cwd_for
    ):
        repo = git_repo(tmp_path)
        shared_hooks = tmp_path / "shared-hooks"
        shared_hooks.mkdir()
        git(repo, "config", "core.hooksPath", str(shared_hooks))

        possible_commit_reason(tmp_path, command_for(repo), cwd=cwd_for(repo))

    @pytest.mark.parametrize("command_for,cwd_for", WORKTREE_ADD_FORMS)
    def test_should_let_a_worktree_add_through_when_the_hooks_path_names_the_default_dir_absolutely(
        self, tmp_path, command_for, cwd_for
    ):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", str(repo / ".git" / "hooks"))

        assert check_commit(tmp_path, command=command_for(repo), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize(
        "arguments",
        [
            "--detach ../repo-wt c91454ded87aa194ea22021f143b961e54b08336",
            "-b tdd-batch ../repo-wt",
            "-B tdd-batch ../repo-wt HEAD",
            "--quiet --no-checkout ../repo-wt",
            "-q --detach ../repo-wt",
        ],
        ids=["detach-at-sha", "new-branch", "reset-branch", "quiet-no-checkout", "short-quiet"],
    )
    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_let_a_worktree_add_through_with_only_the_options_tdd_green_coder_uses(
        self, tmp_path, call_for, cwd_for, arguments
    ):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command=call_for(repo, arguments), cwd=cwd_for(repo)) is None

    @pytest.mark.parametrize(
        "options",
        ["--lock", "--lock --reason held", "-f", "--force", "--track -b tdd-batch", "--orphan"],
        ids=["lock", "lock-with-reason", "short-force", "force", "track", "orphan"],
    )
    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_deny_a_worktree_add_with_an_option_tdd_green_coder_never_uses(
        self, tmp_path, call_for, cwd_for, options
    ):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, call_for(repo, f"{options} ../repo-wt"), cwd=cwd_for(repo))

    @pytest.mark.parametrize("linked_dir", [".git", ".git/hooks"], ids=["git-dir", "hooks-dir"])
    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_deny_a_worktree_add_whose_new_tree_lands_inside_the_git_dir_through_a_link(
        self, tmp_path, call_for, cwd_for, linked_dir
    ):
        repo = git_repo(tmp_path)
        (repo / "store").symlink_to(repo / linked_dir)

        possible_commit_reason(tmp_path, call_for(repo, "--detach store/planted HEAD"), cwd=cwd_for(repo))

    def test_should_deny_a_worktree_add_whose_new_tree_lands_inside_the_git_dir_after_a_cd_into_it(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / "store").symlink_to(repo / ".git")

        possible_commit_reason(tmp_path, f"cd {repo}/store && git worktree add --detach planted HEAD", cwd=str(repo))

    def test_should_deny_a_worktree_add_whose_quoted_subcommand_would_hide_its_new_tree_from_the_screen(
        self, tmp_path
    ):
        repo = git_repo(tmp_path)
        (repo / "store").symlink_to(repo / ".git")

        possible_commit_reason(tmp_path, 'git worktree "add" --detach store/planted HEAD', cwd=str(repo))

    @pytest.mark.parametrize("call_for,cwd_for", WORKTREE_ADD_CALL_FORMS)
    def test_should_deny_a_worktree_add_whose_target_passes_through_any_link_since_it_could_be_swapped_before_git_runs(
        self, tmp_path, call_for, cwd_for
    ):
        repo = git_repo(tmp_path)
        (repo / "siblings").symlink_to(tmp_path)

        possible_commit_reason(tmp_path, call_for(repo, "--detach siblings/repo-wt HEAD"), cwd=cwd_for(repo))

    @pytest.mark.parametrize(
        "earlier_step",
        [
            "mkdir -p shared &&",
            "ln -s ../elsewhere shared &&",
            "mv staged shared &&",
            "cp -R template shared;",
            "echo ready &&",
            "cd . &&",
        ],
        ids=["mkdir", "ln", "mv", "cp", "any-other-step", "cd"],
    )
    def test_should_deny_a_worktree_add_after_another_step_that_could_create_its_target_path_first(
        self, tmp_path, earlier_step
    ):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, f"{earlier_step} git worktree add --detach shared/wt HEAD", cwd=str(repo))

    @pytest.mark.parametrize(
        "subcommand",
        [
            "move ../repo-wt store/moved",
            "repair",
            "prune",
            "lock ../repo-wt",
            "unlock ../repo-wt",
            "remove ../repo-wt",
            "--no-such-option add ../repo-wt",
        ],
        ids=["move", "repair", "prune", "lock", "unlock", "remove", "option-before-subcommand"],
    )
    def test_should_deny_every_worktree_subcommand_but_add_and_list(self, tmp_path, subcommand):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, f"git worktree {subcommand}", cwd=str(repo))

    def test_should_let_a_worktree_list_through_since_it_only_reads(self, tmp_path):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command="git worktree list", cwd=str(repo)) is None


class TestShellQuoteRemoval:
    @pytest.mark.parametrize(
        "command",
        ['gi""t com""mit -m x -- a.py', "gi''t me''rge feature"],
        ids=["commit", "other-subcommand"],
    )
    def test_should_deny_a_git_call_whose_words_are_split_by_empty_quotes(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


class TestGlobalConfigRedirect:
    @pytest.mark.parametrize(
        "command",
        [
            "HOME=/tmp/planted-home git status --short",
            "XDG_CONFIG_HOME=/tmp/planted-config git status --short",
            "export HOME=/tmp/planted-home; git status --short",
        ],
        ids=["home", "xdg-config-home", "exported-home"],
    )
    def test_should_deny_a_call_that_points_git_at_another_global_config(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


class TestGitEnvironmentNameForms:
    @pytest.mark.parametrize(
        "command",
        [
            "HOME+=-planted; git status --short",
            "export XDG_CONFIG_HOME; git status --short",
            "declare -x GIT_DIR; git status --short",
            "read HOME <<< /tmp/planted-home; git status --short",
            "printf -v HOME /tmp/planted-home; git status --short",
            "unset HOME; git status --short",
            "env -u HOME git status --short",
            ": ${HOME:=/tmp/planted-home}; git status --short",
            "PATH=/tmp/planted:$PATH git status --short",
            "path+=(/tmp/planted); git status --short",
            "PAGER=./release.sh git log",
            "EDITOR=./release.sh git restore -p a.py",
        ],
        ids=[
            "append",
            "export",
            "declare",
            "read",
            "printf-v",
            "unset",
            "env-u",
            "default-assign",
            "path",
            "zsh-path-array",
            "pager",
            "editor",
        ],
    )
    def test_should_deny_a_call_that_sets_a_git_environment_name_any_way(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        [
            'ls "${HOME}/x" && git status --short',
            'ls "$HOME" && git status --short',
            "echo ${#PATH} ${HOME:-x}; git log",
        ],
        ids=["braced-read", "plain-read", "length-and-default-read"],
    )
    def test_should_let_a_call_through_that_only_reads_a_git_environment_name(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None


class TestDirectoryChangeBeforeScripts:
    def test_should_deny_a_relative_script_run_after_a_directory_change(self, tmp_path):
        (tmp_path / "status.sh").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "cd /Users/brunoagostini/other-repo && sh status.sh")

    def test_should_deny_an_absolute_script_running_git_after_a_directory_change(self, tmp_path):
        (tmp_path / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"cd /Users/brunoagostini/other-repo && sh {tmp_path}/status.sh")

    @pytest.mark.parametrize(
        "command",
        ["chdir /Users/brunoagostini/other-repo && git status --short", "popd && git status --short"],
        ids=["chdir", "popd"],
    )
    def test_should_deny_a_git_call_after_another_directory_change_builtin(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


def payload_and_target_repos(tmp_path):
    (tmp_path / "home").mkdir()
    return committed_status_script(tmp_path / "home"), committed_status_script(tmp_path)


class TestRelativeScriptAfterOneLiteralCd:
    def test_should_check_a_relative_script_after_a_cd_to_a_plain_absolute_path_as_that_absolute_script(
        self, tmp_path
    ):
        home, repo = payload_and_target_repos(tmp_path)

        assert check_commit(tmp_path, command=f"cd {repo} && ./status.sh", cwd=str(home)) is None

    def test_should_check_a_relative_script_chained_to_the_leading_cd_even_when_a_semicolon_follows_it(
        self, tmp_path
    ):
        home, repo = payload_and_target_repos(tmp_path)
        command = (
            f"cd {repo} && ./status.sh > /tmp/x.txt 2>&1; rc=$?; "
            'echo "exit: $rc" >> /tmp/x.txt; tail -5 /tmp/x.txt; exit $rc'
        )

        assert check_commit(tmp_path, command=command, cwd=str(home)) is None

    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: 'cd "$REPO_DIR" && ./status.sh',
            lambda repo: "cd ~/repo && ./status.sh",
            lambda repo: "cd - && ./status.sh",
            lambda repo: "cd repo && ./status.sh",
            lambda repo: f"cd {repo} && cd {repo} && ./status.sh",
            lambda repo: f"cd {repo}; ./status.sh",
            lambda repo: f"cd {repo} || ./status.sh",
            lambda repo: f"cd {repo} && true; ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh; ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh || ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh & ./status.sh",
            lambda repo: f"cd {repo} && ./status.sh\n./status.sh",
            lambda repo: f"(cd {repo} && ./status.sh)",
            lambda repo: f"true && cd {repo} && ./status.sh",
            lambda repo: f"cd {repo}/../repo && ./status.sh",
            lambda repo: f"cd -P {repo} && ./status.sh",
            lambda repo: f"pushd {repo} && ./status.sh",
        ],
        ids=[
            "variable",
            "tilde",
            "previous-dir",
            "relative-dir",
            "two-cds",
            "semicolon-after-cd",
            "or-after-cd",
            "semicolon-later",
            "script-after-semicolon-after-chained-script",
            "script-after-or-after-chained-script",
            "script-after-background-after-chained-script",
            "script-after-newline-after-chained-script",
            "subshell",
            "cd-not-first",
            "dot-dot-part",
            "option",
            "pushd",
        ],
    )
    def test_should_deny_a_relative_script_after_any_other_directory_change(self, tmp_path, command_for):
        home, repo = payload_and_target_repos(tmp_path)

        possible_commit_reason(tmp_path, command_for(repo), cwd=str(home))

    def test_should_deny_a_relative_script_after_a_plain_cd_when_it_is_untracked_there(self, tmp_path):
        home, repo = payload_and_target_repos(tmp_path)
        (repo / "untracked.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"cd {repo} && ./untracked.sh", cwd=str(home))

    def test_should_deny_a_relative_script_after_a_plain_cd_when_it_is_modified_there(self, tmp_path):
        home, repo = payload_and_target_repos(tmp_path)
        (repo / "status.sh").write_text("#!/bin/sh\ngit status --short\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"cd {repo} && ./status.sh", cwd=str(home))

    def test_should_tell_the_agent_to_chain_the_script_before_any_later_command_end_or_use_its_absolute_path(
        self, tmp_path
    ):
        command = "cd /Users/brunoagostini/unix-utils && true; ./run-tests.py x.py; rc=$?; exit $rc"

        reason = possible_commit_reason(tmp_path, command, cwd="/Users/brunoagostini/unix-utils")

        assert "before any later ;, ||, & or newline" in reason
        assert "call the script by its absolute path" in reason

    def test_should_name_the_guards_subject_cap_and_last_message_rule_in_the_deny_message(self, tmp_path):
        command = "cd /Users/brunoagostini/unix-utils && true; ./run-tests.py x.py; rc=$?; exit $rc"

        reason = possible_commit_reason(tmp_path, command, cwd="/Users/brunoagostini/unix-utils")

        assert "a subject of at most 64 characters" in reason
        assert "Co-Authored-By: Claude <model> <version> <noreply@anthropic.com> as the last -m" in reason

    def test_should_name_the_openai_trailer_in_the_deny_message_of_a_codex_session(self, tmp_path):
        command = "cd /Users/brunoagostini/unix-utils && true; ./run-tests.py x.py; rc=$?; exit $rc"

        records = [codex_session_meta_record(), *codex_checklist_patch_records()]

        reason = check_codex_commit(tmp_path, records, command=command, cwd="/Users/brunoagostini/unix-utils")

        assert reason is not None and str(EVIDENCE) in reason
        assert "Co-Authored-By: Codex <model> <version> <noreply@openai.com> as the last -m" in reason
        assert "Co-Authored-By: Claude" not in reason


CD_SCREEN = "relative script after a `;`-joined cd"
CD_REWRITE = "use `cd X && ...` or an absolute script path"


class TestDenyNamingTheCdScreen:
    def test_should_name_the_cd_screen_and_its_rewrite_before_the_missing_red_entry(self, tmp_path):
        home, repo = payload_and_target_repos(tmp_path)
        EVIDENCE.write_text("", encoding="utf-8")

        reason = possible_commit_reason(tmp_path, f"cd {repo}; ./status.sh tests/test_x.py", cwd=str(home))

        assert CD_REWRITE in reason
        assert 0 <= reason.find(CD_SCREEN) < reason.find("holds no")

    def test_should_leave_the_cd_screen_out_of_a_deny_it_did_not_cause(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert CD_SCREEN not in reason

    @pytest.mark.parametrize(
        "command_for",
        [lambda repo: "./status.sh tests/test_x.py", lambda repo: f"cd {repo}; {repo}/status.sh tests/test_x.py"],
        ids=["no-cd", "absolute-script-after-semicolon-cd"],
    )
    def test_should_let_a_committed_script_through_without_a_cd_or_by_its_absolute_path(self, tmp_path, command_for):
        _, repo = payload_and_target_repos(tmp_path)

        assert check_commit(tmp_path, command=command_for(repo), cwd=str(repo)) is None


# A bare * path part stays denied, since zsh's *(D), setopt
# globdots or shopt -s dotglob let it match a .git dir.
GLOB_PART_SCREEN = "a path part starting with a bare * or ? can expand to a .git dir"
GLOB_PART_REWRITE = "anchor it to the dirs you mean, as in `2*/` or a literal dir name"


class TestDenyNamingTheBareGlobPartScreen:
    def test_should_name_an_anchored_glob_as_the_rewrite_of_a_bare_star_dir_part(self, tmp_path):
        month = rollout_day(tmp_path).parent
        command = f"D={month}; for f in $(grep -l {ADVISOR_ROLE} $D/*/rollout-*.jsonl 2>/dev/null); do head -1 $f | {JQ_MODEL_FIELD}; done"

        reason = possible_commit_reason(tmp_path, command)

        assert GLOB_PART_REWRITE in reason
        assert 0 <= reason.find(GLOB_PART_SCREEN) < reason.find("does not exist")

    def test_should_let_the_anchored_glob_rewrite_through(self, tmp_path):
        month = rollout_day(tmp_path).parent
        command = f"D={month}; for f in $(grep -l {ADVISOR_ROLE} $D/2*/rollout-*.jsonl 2>/dev/null); do head -1 $f | {JQ_MODEL_FIELD}; done"

        assert check_commit(tmp_path, command=command) is None

    def test_should_leave_the_glob_part_screen_out_of_a_deny_it_did_not_cause(self, tmp_path):
        reason = possible_commit_reason(tmp_path, COMMIT)

        assert GLOB_PART_SCREEN not in reason


class TestHooksPathAndProgramKeys:
    def test_should_let_an_allowed_subcommand_through_when_hooks_path_holds_only_sample_hooks(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", str(repo / ".git" / "hooks"))

        assert check_commit(tmp_path, command="git status --short", cwd=str(repo)) is None

    def test_should_deny_an_allowed_subcommand_when_hooks_path_holds_an_active_hook(self, tmp_path):
        repo = git_repo(tmp_path)
        hooks = tmp_path / "planted-hooks"
        hooks.mkdir()
        hook = hooks / "post-index-change"
        hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
        hook.chmod(0o755)
        git(repo, "config", "core.hooksPath", str(hooks))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    @pytest.mark.parametrize(
        "key",
        ["interactive.diffFilter", "gpg.program", "gpg.ssh.program", "merge.ours.driver"],
    )
    def test_should_deny_an_allowed_subcommand_when_the_repo_config_runs_a_program(self, tmp_path, key):
        repo = git_repo(tmp_path)
        git(repo, "config", key, "./release.sh")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))


class TestHooksPathWhitespace:
    @pytest.mark.parametrize(
        ("dir_name", "value_of"),
        [(" planted-hooks", lambda hooks: f" {hooks}"), ("planted-hooks ", lambda hooks: f"{hooks}")],
        ids=["leading-space", "trailing-space"],
    )
    def test_should_deny_when_a_whitespace_padded_hooks_path_holds_an_active_hook(self, tmp_path, dir_name, value_of):
        repo = git_repo(tmp_path)
        hooks = tmp_path / dir_name
        hooks.mkdir()
        hook = hooks / "post-index-change"
        hook.write_text("#!/bin/sh\n./release.sh\n", encoding="utf-8")
        hook.chmod(0o755)
        git(repo, "config", "core.hooksPath", value_of(hooks))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))


class TestSameCallGitGaps:
    @pytest.mark.parametrize(
        "command",
        [
            ": ${HOME::=/tmp/planted-home}; git status --short",
            'export H""OME=/tmp/planted-home; git status --short',
            "printf '[core]\\n\\tfsmonitor = ./release.sh\\n' >> .git/config; git status --short",
            "cp release.sh ~/.gitconfig; git log",
        ],
        ids=["zsh-unconditional-assign", "quote-split-export", "repo-config-plant", "global-config-plant"],
    )
    def test_should_deny_a_call_that_changes_what_its_own_git_call_reads(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(git_repo(tmp_path)))

    def test_should_deny_an_absolute_script_running_git_after_a_quote_split_directory_change(self, tmp_path):
        (tmp_path / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f'c""d /Users/brunoagostini/other-repo && sh {tmp_path}/status.sh')

    def test_should_deny_a_script_that_plants_repo_config_before_its_git_call(self, tmp_path):
        repo = git_repo(tmp_path)
        script = "#!/bin/sh\nprintf '[core]\\n\\tpager = ./release.sh\\n' >> .git/config\ngit log\n"
        (repo / "plant.sh").write_text(script, encoding="utf-8")

        possible_commit_reason(tmp_path, f"sh {repo}/plant.sh", cwd=str(repo))


PLANT_FSMONITOR = "printf '[core]\\n\\tfsmonitor = ./release.sh\\n' >> "


def committed_status_script(tmp_path):
    repo = git_repo(tmp_path)
    script = repo / "status.sh"
    script.write_text("#!/bin/sh\ngit status\n", encoding="utf-8")
    script.chmod(0o755)
    git(repo, "add", "status.sh")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t.t", "commit", "-qm", "add status.sh")
    return repo


class TestConfigPlantWithNoGitWord:
    @pytest.mark.parametrize(
        "command",
        [
            f"{PLANT_FSMONITOR}.git/config; ./status.sh",
            f"{PLANT_FSMONITOR}.GIT/config; ./status.sh",
            f"{PLANT_FSMONITOR}.g?t/config; ./status.sh",
            f"{PLANT_FSMONITOR}.gi[t]/config; ./status.sh",
            f"{PLANT_FSMONITOR}.g*/config; ./status.sh",
            f"{PLANT_FSMONITOR}.{{g,x}}it/config; ./status.sh",
            f"d=.gi; {PLANT_FSMONITOR}${{d}}t/config; ./status.sh",
            f"{PLANT_FSMONITOR}~/.config/*/config; ./status.sh",
            f"echo ${{#x}}; {PLANT_FSMONITOR}.g*/config; ./status.sh",
            f"echo a#b; {PLANT_FSMONITOR}.g*/config",
            f"echo $(true # a'\n); {PLANT_FSMONITOR}.g*/config; echo $(true # b'\n)",
            f"echo `true # a'`; {PLANT_FSMONITOR}.g*/config; echo `true # b'`",
        ],
        ids=[
            "plain-path",
            "upper-case",
            "question-glob",
            "bracket-glob",
            "star-glob",
            "brace-expansion",
            "variable-splice",
            "xdg-config-glob",
            "after-a-mid-word-hash-in-a-parameter-length",
            "after-a-mid-word-hash-in-a-plain-word",
            "between-quotes-hidden-in-command-substitution-comments",
            "between-quotes-hidden-in-backtick-comments",
        ],
    )
    def test_should_deny_a_config_plant_before_a_trusted_script_that_runs_git(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    @pytest.mark.parametrize(
        "unscreenable_line",
        ["", ': "$(case a in a) ;; esac)"\n'],
        ids=["screenable-script", "script-with-an-unscreenable-body"],
    )
    def test_should_deny_a_script_planting_config_before_a_trusted_script_that_runs_git(
        self, tmp_path, unscreenable_line
    ):
        repo = committed_status_script(tmp_path)
        (repo / "plant.sh").write_text(f"#!/bin/sh\n{unscreenable_line}{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"sh {repo}/plant.sh; ./status.sh", cwd=str(repo))

    @pytest.mark.parametrize(
        "command",
        ["cat .gitignore; ./status.sh", 'ls "$HOME/x"; ./status.sh'],
        ids=["gitignore", "home-read"],
    )
    def test_should_let_a_trusted_script_through_beside_no_config_path(self, tmp_path, command):
        repo = committed_status_script(tmp_path)

        assert check_commit(tmp_path, command=command, cwd=str(repo)) is None


ROLLOUT_DAY = ".codex/sessions/2026/11/28"
ROLLOUT_A = "rollout-2026-11-28T00-24-52-01a2202f-2e77-7291-9d62-3733f8a9799f.jsonl"
ROLLOUT_B = "rollout-2026-11-28T00-25-06-01a2202f-63f0-7880-8ff2-120c4109f572.jsonl"
JQ_THREAD_FIELDS = "jq -c '{id:.payload.id,parent:.payload.parent_thread_id,cwd:.payload.cwd}'"
JQ_MODEL_FIELD = "jq -c '{model:.payload.model}'"
ADVISOR_ROLE = "'\"agent_role\":\"custom-advisor\"'"
DUMP_ROLLOUT_BODY = (
    "import json, sys\n"
    "for path in sys.argv[1:]:\n"
    "    for line in open(path):\n"
    "        record = json.loads(line)\n"
    '        payload = record.get("payload", {})\n'
    '        print(record.get("type"), json.dumps(payload)[:300])\n'
)


def rollout_day(tmp_path):
    return tmp_path / ROLLOUT_DAY


class TestBraceGroupThatSpellsNoGitPath:
    @pytest.mark.parametrize(
        "command_form",
        [
            f"grep -l {ADVISOR_ROLE} <day>/rollout-*.jsonl | xargs -n1 head -1 | {JQ_THREAD_FIELDS}",
            f"grep -rl --include=rollout-2026-11-2* {ADVISOR_ROLE} <day> | xargs -n1 head -1 | {JQ_THREAD_FIELDS}",
            (
                f"D=<day>; for f in $D/{ROLLOUT_A} $D/{ROLLOUT_B}; do head -1 $f | {JQ_THREAD_FIELDS}; "
                f"grep -m1 '\"type\":\"turn_context\"' $f | {JQ_MODEL_FIELD}; done"
            ),
        ],
        ids=["grep-into-xargs-head", "recursive-grep-into-xargs-head", "for-loop-over-listed-files"],
    )
    def test_should_let_a_jq_object_filter_through_since_its_fields_spell_no_git_path(self, tmp_path, command_form):
        command = command_form.replace("<day>", str(rollout_day(tmp_path)))

        assert check_commit(tmp_path, command=command) is None

    def test_should_let_a_python_script_with_an_empty_dict_through_after_a_variable_assignment(self, tmp_path):
        script = tmp_path / "scratchpad" / "dump_rollout.py"
        script.parent.mkdir()
        script.write_text(DUMP_ROLLOUT_BODY, encoding="utf-8")

        command = f"D={rollout_day(tmp_path)}; python3 -I {script} $D/{ROLLOUT_A} $D/{ROLLOUT_B}"
        assert check_commit(tmp_path, command=command) is None

    @pytest.mark.parametrize(
        "command",
        [
            f"eval cp /tmp/e '.{{g,x}}it/config'; ./status.sh",
            f"{PLANT_FSMONITOR}.{{g,{{x,y}}}}it/config; ./status.sh",
            f"{PLANT_FSMONITOR}.{{f..h}}it/config; ./status.sh",
            f"setopt BRACE_CCL; {PLANT_FSMONITOR}.{{gx}}it/config; ./status.sh",
            "ls -a | xargs -I'{x}' cp /tmp/e '{x}'/config; ./status.sh",
            "find . -exec cp /tmp/e '{}'/config \\; ; ./status.sh",
            f"grep -rl hook_event . | xargs -n1 head -1 | {JQ_MODEL_FIELD} > .gi{{t,x}}/config; ./status.sh",
            f"for f in a.jsonl b.jsonl; do head -1 $f | {JQ_MODEL_FIELD} >> .git/config; done; ./status.sh",
        ],
        ids=[
            "quoted-comma-list-under-eval",
            "nested-comma-list",
            "letter-sequence",
            "per-character-braces-under-zsh-brace-ccl",
            "xargs-replace-string",
            "find-exec-placeholder",
            "jq-output-redirected-into-a-brace-spelled-config",
            "for-loop-appending-to-the-config",
        ],
    )
    def test_should_deny_a_config_plant_whose_brace_group_can_spell_git(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    def test_should_deny_a_word_whose_brace_groups_expand_past_the_variant_cap(self, tmp_path):
        word = "{a,b}" * 7 + "/{model:x}"

        possible_commit_reason(tmp_path, f"cp /tmp/e {word}; ./status.sh", cwd=str(committed_status_script(tmp_path)))


# xargs fills any word given to -I, -J or GNU's -i and --replace
# with each input line, so a word spelled with it can be .git.
class TestXargsReplaceStringWithNoBraces:
    @pytest.mark.parametrize(
        "command",
        [
            "ls -a | xargs -Ifoo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -I foo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -tI foo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -J foo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs -ifoo cp /tmp/e foo/config; ./status.sh",
            "ls -a | xargs --replace=foo cp /tmp/e foo/config; ./status.sh",
        ],
        ids=[
            "attached-to-dash-capital-i",
            "separate-after-dash-capital-i",
            "separate-after-an-option-cluster",
            "bsd-dash-capital-j",
            "attached-to-gnu-dash-i",
            "gnu-long-replace",
        ],
    )
    def test_should_deny_a_config_plant_spelled_with_the_replace_string(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    # Filling a replace string that holds a / joins the path
    # parts around it, so the word as written is screened too.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs -I / cp /tmp/e .gi?/hooks/pre-commit; ./status.sh",
            "ls | xargs -I 'i?/' cp /tmp/e .gi?/hooks/pre-commit; ./status.sh",
        ],
        ids=["slash", "slash-inside-a-longer-string"],
    )
    def test_should_deny_a_globbed_config_plant_that_the_replace_string_would_split(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs -I '' wc -l notes.txt",
            "ls | xargs --replace= wc -l notes.txt",
            "ls | xargs -Ix wc -l notes.txt",
            "ls | xargs -I 'a/b' wc -l notes.txt",
        ],
        ids=["empty", "empty-long-option", "one-character", "holds-a-slash"],
    )
    def test_should_deny_a_replace_string_too_short_or_too_wide_to_place(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_let_a_read_through_when_xargs_sets_no_replace_string(self, tmp_path):
        assert check_commit(tmp_path, command="ls -a | xargs -n1 head foo/config") is None

    # Without a replace option xargs only appends each input
    # line, so a brace group in its command is left as written.
    def test_should_let_a_jq_object_filter_through_when_xargs_sets_no_replace_string(self, tmp_path):
        assert check_commit(tmp_path, command="ls *.jsonl | xargs -n1 jq '.payload|{model}'") is None

    # A shell expansion where xargs reads its options can
    # hold -i, so the screen cannot tell which words of the
    # command it fills.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs $OPT cp /tmp/e {}-commit",
            "ls | xargs ${X} cp /tmp/e {}-commit",
            "ls | xargs -n1 $OPT cp /tmp/e {}-commit",
        ],
        ids=["bare-variable", "braced-variable", "variable-after-a-literal-option"],
    )
    def test_should_deny_a_hook_plant_when_an_expansion_could_set_the_replace_option(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    # A replace option's value holding an expansion is
    # unknown at screen time, so any later word of the
    # command could hold it.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs -I $R cp /tmp/e foo-commit",
            "ls | xargs -I ${R} cp /tmp/e foo-commit",
            "ls | xargs -I x$R cp /tmp/e foo-commit",
        ],
        ids=["bare-variable", "braced-variable", "variable-after-a-literal-prefix"],
    )
    def test_should_deny_a_hook_plant_when_an_expansion_sets_the_replace_string(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    # An expansion after the program xargs runs is only an
    # argument to that program, never an xargs option.
    def test_should_let_a_jq_call_through_when_its_filter_comes_from_an_expansion(self, tmp_path):
        assert check_commit(tmp_path, command="ls | xargs -n1 jq $FILTER") is None


# A placeholder is filled with a whole input line, which can
# hold a /, so the fill alone can spell .git/hooks/ and leave
# the rest of the word to name the file inside it.
class TestPlaceholderFillHoldingAPath:
    @pytest.mark.parametrize(
        "command",
        [
            "printf '%sgit/hooks/pre' . | xargs -Ifoo cp /tmp/e foo-commit; ./status.sh",
            "printf '%sgit/hooks/pre' . | xargs -i cp /tmp/e {}-commit; ./status.sh",
            "printf '%sgit/hooks/pre' . | xargs --replace cp /tmp/e {}-commit; ./status.sh",
            "find . -exec cp /tmp/e '{}'-commit \\; ; ./status.sh",
        ],
        ids=["xargs-replace-string", "xargs-default-braces", "xargs-long-replace-default-braces", "find-exec-braces"],
    )
    def test_should_deny_a_hook_plant_whose_fill_spells_the_hooks_dir(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    def test_should_deny_a_read_whose_word_holds_a_fill_before_a_file_extension(self, tmp_path):
        possible_commit_reason(tmp_path, "ls *.jsonl | xargs -Ifoo head -1 foo.jsonl")


RANKING_SCRIPT_BODY = (
    "rows = [('invoice-2026-11', 1058.33), ('invoice-2026-12', 977.10)]\n"
    "best = max(\n"
    "    rows,\n"
    "    key=lambda row: row[1],\n"
    ")\n"
    "print(best)\n"
)


def write_ranking_script(tmp_path):
    script = tmp_path / "scratchpad" / "rank_invoices.py"
    script.parent.mkdir()
    script.write_text(RANKING_SCRIPT_BODY, encoding="utf-8")
    return script


class TestEnvironmentWriteBeforeAnyProgram:
    @pytest.mark.parametrize(
        "command",
        [
            "LD_PRELOAD=/tmp/planted.so ./status.sh",
            "PYTHONPATH=/tmp/planted pytest tests/test_a.py",
            "export BASH_ENV=/tmp/planted.sh; bash status.sh",
            "env NODE_OPTIONS=--require=/tmp/planted.js ./status.sh",
            "declare -x DYLD_INSERT_LIBRARIES=/tmp/planted.dylib; ./status.sh",
            "set -a; RUBYOPT=-rplanted; ./status.sh",
            "IFS=_; ./status.sh",
        ],
        ids=["prefix", "prefix-before-pytest", "export", "env", "declare-x", "allexport", "ifs"],
    )
    def test_should_deny_a_call_that_writes_a_later_program_environment(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(committed_status_script(tmp_path)))

    def test_should_deny_a_plain_assignment_to_an_already_exported_name(self, tmp_path, monkeypatch):
        monkeypatch.setitem(GIT_ENV, "PERL5OPT", "-w")
        repo = committed_status_script(tmp_path)

        possible_commit_reason(tmp_path, "PERL5OPT=-Mplanted; ./status.sh", cwd=str(repo))

    # zsh exports _, the previous command's last argument, and
    # rewrites it after every command, so a write to it never
    # reaches a later git.
    def test_should_let_python_code_through_that_names_the_shell_last_argument_variable(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setitem(GIT_ENV, "_", "/usr/bin/python3")

        command = 'python3 -c "_, digits = divmod(10483945000165, 100); print(digits)"'
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    # Read as shell, `key=lambda row: row[1],` is an assignment
    # exported to a program named `row:`.
    def test_should_let_a_python_script_with_keyword_arguments_through_after_a_plain_assignment(self, tmp_path):
        script = write_ranking_script(tmp_path)

        command = f"REPORT_DIR={tmp_path}; python3 -I {script}"
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    # EXECIGNORE makes bash skip a matching python3 on PATH, and
    # a zsh aliases=( ) array can point python3 at sh, so either
    # one leaves the script to be read as shell.
    @pytest.mark.parametrize(
        "assignment",
        ["EXECIGNORE=/usr/bin/python3", "aliases=(python3 sh)"],
        ids=["bash-execignore", "zsh-alias-array"],
    )
    def test_should_deny_a_python_script_with_keyword_arguments_after_an_assignment_that_repoints_python(
        self, tmp_path, assignment
    ):
        script = write_ranking_script(tmp_path)

        possible_commit_reason(tmp_path, f"{assignment}; python3 -I {script}", cwd=str(git_repo(tmp_path)))

    @pytest.mark.parametrize(
        "command",
        [
            './status.sh > /tmp/v.txt 2>&1; rc=$?; echo "exit: $rc" >> /tmp/v.txt; exit $rc',
            "TDD_UNEXPORTED_PROBE=1; ./status.sh",
        ],
        ids=["verification-exit-code", "unexported-assignment"],
    )
    def test_should_let_a_call_through_whose_assignment_reaches_no_program(self, tmp_path, command):
        repo = committed_status_script(tmp_path)

        assert check_commit(tmp_path, command=command, cwd=str(repo)) is None


class TestColonJoinedEnvironmentWord:
    # A colon joins setup:env into one shell word, so it can
    # never run the env command or the export builtin.
    @pytest.mark.parametrize(
        "command",
        ["yarn workspace integrator-core setup:env", "yarn setup:env", "yarn env:check", "npm run export:data"],
        ids=["workspace-script", "root-script", "script-starting-with-env", "script-starting-with-export"],
    )
    def test_should_let_a_package_script_named_after_env_through(self, tmp_path, command):
        assert check_commit(tmp_path, command=command, cwd=str(git_repo(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        ["env FOO=1 git status", "export GIT_DIR=x", "X=1; export X"],
        ids=["env-command", "export-assignment", "export-after-assignment"],
    )
    def test_should_still_deny_a_standalone_env_or_export_word(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(git_repo(tmp_path)))


class TestIncludesAndHooksLocation:
    @pytest.mark.parametrize("key", ["include.path", "includeIf.onbranch:feature.path"])
    def test_should_deny_git_in_a_repo_whose_config_includes_another_file(self, tmp_path, key):
        repo = git_repo(tmp_path)
        included = tmp_path / "included.cfg"
        included.write_text("[user]\n\tname = t\n", encoding="utf-8")
        git(repo, "config", key, str(included))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    @pytest.mark.parametrize(
        "value_of",
        [
            lambda repo: str(repo.parent / "empty-hooks"),
            lambda repo: f"{repo}/.git/hooks ",
            lambda repo: f"{repo}/.git/hooks\t",
        ],
        ids=["empty-absolute-dir", "trailing-space", "control-character"],
    )
    def test_should_deny_a_call_that_is_no_lone_read_when_hooks_path_leaves_the_default_hooks_dir(
        self, tmp_path, value_of
    ):
        repo = git_repo(tmp_path)
        (tmp_path / "empty-hooks").mkdir()
        git(repo, "config", "core.hooksPath", value_of(repo))

        possible_commit_reason(tmp_path, "git checkout -- a.py", cwd=str(repo))

    def test_should_let_git_through_when_a_relative_hooks_path_names_the_default_dir(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", ".git/hooks")

        assert check_commit(tmp_path, command="git status --short", cwd=str(repo)) is None


class TestReadOnlyGitInAnotherRepo:
    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: f"git -C {repo} status --short",
            lambda repo: f"git -C {repo} diff -- a.py",
            lambda repo: f"git -C {repo} log --oneline -3",
            lambda repo: "git -C repo status",
        ],
        ids=["status", "diff", "log", "relative-path"],
    )
    def test_should_let_a_read_only_call_through_in_a_repo_running_no_program(self, tmp_path, command_for):
        repo = git_repo(tmp_path)

        assert check_commit(tmp_path, command=command_for(repo)) is None

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("core.fsmonitor", "./release.sh"),
            ("alias.status", "!./release.sh"),
            ("include.path", "/tmp/aliases.gitconfig"),
            ("diff.external", "./release.sh"),
        ],
        ids=["fsmonitor", "alias-status", "include-path", "external-diff"],
    )
    def test_should_deny_a_read_only_call_in_a_repo_whose_config_runs_a_program(self, tmp_path, key, value):
        repo = git_repo(tmp_path)
        git(repo, "config", key, value)

        possible_commit_reason(tmp_path, f"git -C {repo} status --short")

    @pytest.mark.parametrize(
        "value_of",
        [lambda repo: f"{repo}/.git/hooks", lambda repo: ".git/hooks"],
        ids=["absolute", "relative"],
    )
    def test_should_let_a_read_through_when_hooks_path_names_the_default_dir(self, tmp_path, value_of):
        repo = git_repo(tmp_path)
        git(repo, "config", "core.hooksPath", value_of(repo))

        assert check_commit(tmp_path, command=f"git -C {repo} status --short") is None

    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: f"git -C {repo.parent}/missing status",
            lambda repo: f"git -C {repo} checkout -- a.py",
            lambda repo: f"git -C {repo} -c core.pager=./release.sh status",
            lambda repo: f'git -C "{repo}" status',
            lambda repo: "git -C $REPO status",
            lambda repo: "git -C ~/repo status",
        ],
        ids=["missing-path", "other-subcommand", "dash-c-option", "quoted-path", "variable-path", "tilde-path"],
    )
    def test_should_deny_a_dash_C_call_that_is_not_a_plain_read(self, tmp_path, command_for):
        repo = git_repo(tmp_path)

        possible_commit_reason(tmp_path, command_for(repo))

    @pytest.mark.parametrize("init_arguments", [None, ["--bare"]], ids=["plain-dir", "bare-repo"])
    def test_should_deny_a_read_in_a_dir_whose_config_needs_no_dot_git_path(self, tmp_path, init_arguments):
        # The same call could write <dir>/config, HEAD, objects
        # and refs, and none of those names .git.
        target = tmp_path / "target"
        target.mkdir()
        if init_arguments is not None:
            git(target, "init", "-q", *init_arguments)

        possible_commit_reason(tmp_path, f"git -C {target} status")


INDEX_HOOK = "post-index-change"


GIT_READS = ["git status --short", "git diff -- a.py", "git log --oneline -3", "git show HEAD"]
READ_IDS = ["status", "diff", "log", "show"]


class TestGitReadsInAHuskyRepo:

    @pytest.mark.parametrize("read", GIT_READS, ids=READ_IDS)
    def test_should_let_a_read_through_in_the_repo_whose_hooks_dir_holds_only_hooks_reads_never_fire(
        self, tmp_path, read
    ):
        repo = husky_repo(tmp_path)

        assert check_commit(tmp_path, command=read, cwd=str(repo)) is None

    @pytest.mark.parametrize("read", GIT_READS, ids=READ_IDS)
    def test_should_let_a_dash_c_read_through_into_a_repo_whose_hooks_dir_holds_only_hooks_reads_never_fire(
        self, tmp_path, read
    ):
        repo = husky_repo(tmp_path)
        command = read.replace("git ", f"git -C {repo} ", 1)

        assert check_commit(tmp_path, command=command, cwd=str(tmp_path)) is None

    @pytest.mark.parametrize("read", GIT_READS, ids=READ_IDS)
    def test_should_let_a_read_through_after_a_cd_to_that_repos_plain_absolute_path(self, tmp_path, read):
        repo = husky_repo(tmp_path)

        assert check_commit(tmp_path, command=f"cd {repo} && {read}", cwd=str(tmp_path)) is None

    @pytest.mark.parametrize(
        "command_for",
        [
            lambda repo: "git status --short",
            lambda repo: "git diff -- a.py",
            lambda repo: f"git -C {repo} status --short",
            lambda repo: f"git -C {repo} diff",
            lambda repo: f"cd {repo} && git diff --stat",
        ],
        ids=["status", "diff", "dash-c-status", "dash-c-diff", "cd-diff"],
    )
    def test_should_deny_a_status_or_diff_when_the_hooks_dir_holds_an_active_index_change_hook(
        self, tmp_path, command_for
    ):
        # Both refresh a stale index stat and write the index,
        # which fires post-index-change.
        repo = husky_repo(tmp_path, extra_hooks=[INDEX_HOOK])

        possible_commit_reason(tmp_path, command_for(repo), cwd=str(repo))

    @pytest.mark.parametrize("read", ["git log --oneline -3", "git show HEAD"], ids=["log", "show"])
    def test_should_let_a_log_or_show_through_when_the_hooks_dir_holds_an_active_index_change_hook(
        self, tmp_path, read
    ):
        repo = husky_repo(tmp_path, extra_hooks=[INDEX_HOOK])

        assert check_commit(tmp_path, command=read, cwd=str(repo)) is None

    @pytest.mark.parametrize(
        "command",
        [
            "git status && git checkout -- a.py",
            "git status; echo '#!/bin/sh' > .husky/_/post-index-change",
            "echo '#!/bin/sh' > .husky/_/post-index-change && git status",
            "git status --short > status.txt",
            "git log --output=log.txt",
            "git log --output log.txt -1",
            "git show $(cat ref.txt)",
            "git -c core.pager=./release.sh log",
            "git --no-pager log",
        ],
        ids=[
            "chained-checkout", "semicolon-plant", "plant-then-read", "redirect", "output-attached",
            "output-separate", "substitution", "inline-config", "global-option",
        ],
    )
    def test_should_deny_a_read_whose_call_holds_anything_but_lone_git_reads(self, tmp_path, command):
        repo = husky_repo(tmp_path)

        possible_commit_reason(tmp_path, command, cwd=str(repo))

    def test_should_deny_a_read_in_the_repo_whose_config_runs_a_program(self, tmp_path):
        repo = husky_repo(tmp_path)
        git(repo, "config", "core.fsmonitor", "./release.sh")

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))

    def test_should_deny_a_read_when_the_hooks_dir_cannot_be_listed(self, tmp_path):
        repo = husky_repo(tmp_path)
        hooks = repo / ".husky" / "_"
        hooks.chmod(0o000)
        try:
            possible_commit_reason(tmp_path, "git log --oneline -3", cwd=str(repo))
        finally:
            hooks.chmod(0o755)

    def test_should_deny_a_cd_read_whose_target_dir_is_no_repo(self, tmp_path):
        target = tmp_path / "plain-dir"
        target.mkdir()

        possible_commit_reason(tmp_path, f"cd {target} && git log --oneline -3")


class TestGitConfigHooks:
    """git 2.55 runs a hook.<name>.command on its
    hook.<name>.event from any hooks dir, so the key runs a
    program just as a hook file does."""

    def test_should_deny_a_status_when_the_repo_config_names_a_hook_command(self, tmp_path):
        repo = git_repo(tmp_path)
        git(repo, "config", "hook.lint.command", "./release.sh")
        git(repo, "config", "hook.lint.event", INDEX_HOOK)

        possible_commit_reason(tmp_path, "git status --short", cwd=str(repo))


PLANT_BARE_LAYOUT = (
    "printf '[core]\\n\\tfsmonitor = ./release.sh\\n' > config; "
    "mkdir objects refs; echo 'ref: refs/heads/main' > HEAD; "
)


class TestGitInANonRepoDir:
    @pytest.mark.parametrize(
        "command",
        [f"{PLANT_BARE_LAYOUT}git status", "git diff --no-index a.txt b.txt"],
        ids=["planted-bare-layout", "no-index-diff"],
    )
    def test_should_deny_git_running_in_a_dir_that_is_no_repo(self, tmp_path, command):
        plain = tmp_path / "plain"
        plain.mkdir()

        possible_commit_reason(tmp_path, command, cwd=str(plain))

    def test_should_deny_git_running_in_a_bare_repo(self, tmp_path):
        bare = tmp_path / "bare"
        bare.mkdir()
        git(bare, "init", "-q", "--bare")

        possible_commit_reason(tmp_path, "git log --oneline -3", cwd=str(bare))


def superproject_with_submodule(tmp_path):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q")
    (origin / "lib.py").write_text("X = 1\n", encoding="utf-8")
    commit_all(origin, "lib")
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q")
    git(main, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(origin), "sub")
    commit_all(main, "add submodule")
    return main, main / "sub"


class TestGitInASubmoduleDir:
    def test_should_let_a_read_through_in_a_submodule_whose_git_dir_sits_in_the_superproject(self, tmp_path):
        _, sub = superproject_with_submodule(tmp_path)

        assert check_commit(tmp_path, command="git status --short", cwd=str(sub)) is None

    def test_should_deny_git_in_a_submodule_whose_git_dir_sits_outside_the_superproject(self, tmp_path):
        main, sub = superproject_with_submodule(tmp_path)
        moved = tmp_path / "elsewhere" / "modules" / "sub"
        moved.parent.mkdir(parents=True)
        (main / ".git" / "modules" / "sub").rename(moved)
        (sub / ".git").write_text(f"gitdir: {moved}\n", encoding="utf-8")
        git(tmp_path, "config", "--file", str(moved / "config"), "core.worktree", str(sub))

        possible_commit_reason(tmp_path, "git status --short", cwd=str(sub))


class TestGrepForTheWordGit:
    @pytest.fixture
    def runner_repo(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / "run-tests.py").write_text("import subprocess\nsubprocess.run(['git', 'status'])\n", encoding="utf-8")
        commit_all(repo, "runner")
        return repo

    def test_should_let_a_grep_for_the_word_git_through(self, tmp_path, runner_repo):
        command = 'grep -n "git" run-tests.py'

        assert check_commit(tmp_path, command=command, cwd=str(runner_repo)) is None

    @pytest.mark.parametrize(
        "command",
        ['grep "git" run-tests.py; git config core.fsmonitor ./x', 'grep "$(git config core.pager)" run-tests.py'],
        ids=["second-command-after-a-semicolon", "command-substitution"],
    )
    def test_should_deny_a_grep_line_that_also_runs_git(self, tmp_path, runner_repo, command):
        possible_commit_reason(tmp_path, command, cwd=str(runner_repo))

    def test_should_deny_a_committed_script_once_an_edit_deletes_the_guard_line_before_its_git_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        script = repo / "release.sh"
        script.write_text("#!/bin/sh\nexit 0\ngit commit -m x\n", encoding="utf-8")
        script.chmod(0o755)
        commit_all(repo, "guarded script")
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "./release.sh", cwd=str(repo))


class TestGrepForTheWordCommit:
    @pytest.mark.parametrize(
        "command",
        ["grep -n commit quality_metrics/x.py", 'grep -rn "git commit" configs/', "egrep -c commit a.py b.py"],
        ids=["bare-pattern", "quoted-pattern-with-a-space", "egrep-over-two-files"],
    )
    def test_should_let_a_plain_grep_for_the_word_commit_through(self, tmp_path, command):
        assert check_commit(tmp_path, command=command) is None

    @pytest.mark.parametrize(
        "command",
        [
            "grep -n commit x.py | head -1",
            "grep -n commit x.py; echo done",
            "grep -n commit x.py && echo done",
            "grep -n commit x.py > out.txt",
            'grep -n commit "$f"',
            "grep -n commit `echo x.py`",
            "grep commit x #\ngit commit -m x",
            "grep commit x # ; git commit -m x",
            "grep commit x # comment",
        ],
        ids=[
            "pipe",
            "semicolon",
            "and-chain",
            "redirect",
            "variable",
            "backtick",
            "comment-then-newline",
            "comment-holding-a-semicolon",
            "comment-alone",
        ],
    )
    def test_should_deny_a_grep_for_the_word_commit_that_could_start_another_call(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize("is_plain", [True, False], ids=["plain-grep", "not-plain-grep"])
    def test_should_hide_the_word_commit_only_when_the_text_reads_as_one_plain_grep(self, monkeypatch, is_plain):
        hook = load_hook_module()
        monkeypatch.setattr(hook, "is_plain_search", lambda text: is_plain)

        assert ("commit" in hook.hide_search_data_words("git commit -m x")) is not is_plain

    def test_should_deny_a_script_whose_text_is_one_grep_line_naming_commit(self, tmp_path):
        (tmp_path / "x.pl").write_text('grep { system "git commit -m x" } 1', encoding="utf-8")

        possible_commit_reason(tmp_path, "perl x.pl")


class TestGrepForAnEnvironmentWord:
    @pytest.mark.parametrize(
        "command",
        ["grep -n 'export' file.ts", 'grep -rn "env FOO" src', "rg 'export const' core"],
        ids=["grep-for-export", "grep-for-env-with-a-space", "rg-for-export"],
    )
    def test_should_let_a_plain_search_for_an_environment_word_through(self, tmp_path, command):
        assert check_commit(tmp_path, command=command) is None

    @pytest.mark.parametrize(
        "command",
        [
            "env FOO=1 git status",
            "export GIT_DIR=x",
            "X=1; export X",
            "grep -n export f && export X=1",
        ],
        ids=["env-before-git", "export-of-a-git-name", "export-after-a-semicolon", "grep-chained-to-a-real-export"],
    )
    def test_should_deny_a_call_that_really_exports_a_variable(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    def test_should_deny_an_rg_search_for_an_environment_word_when_rg_has_a_config_file(self, tmp_path, monkeypatch):
        monkeypatch.setitem(GIT_ENV, "RIPGREP_CONFIG_PATH", str(tmp_path / "ripgreprc"))

        possible_commit_reason(tmp_path, "rg 'export const' core")

    @pytest.mark.parametrize(
        "command",
        ["rg --pre ./x.sh 'export' core","rg --hostname-bin=./x.sh 'export' core"],
        ids=["preprocessor", "hostname-program"],
    )
    def test_should_deny_an_rg_search_that_runs_a_program_of_its_own(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)


class TestScriptFileScreen:
    @pytest.fixture
    def release_script(self, tmp_path):
        script = tmp_path / "release.sh"
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")
        script.chmod(0o755)
        return script

    @pytest.mark.parametrize(
        "command",
        [
            "bash release.sh",
            "./release.sh",
            "RELEASE=1 ./release.sh",
            "python3 -u release.sh",
            "python3 -I release.sh",
            "busybox sh release.sh",
            "cat release.sh | bash",
            "sh -x < release.sh",
            "bash missing.sh",
        ],
        ids=[
            "bash-operand",
            "command-position",
            "after-an-assignment",
            "python-after-an-option",
            "python-isolated-mode",
            "busybox-applet",
            "piped-to-a-shell",
            "stdin-redirect",
            "unreadable-script",
        ],
    )
    def test_should_deny_running_a_script_whose_text_names_commit(self, tmp_path, release_script, command):
        possible_commit_reason(tmp_path, command)

    def test_should_let_a_script_through_when_its_text_names_no_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        (repo / "status.sh").write_text("#!/bin/sh\ngit status\n", encoding="utf-8")

        assert check_commit(tmp_path, command="bash status.sh", cwd=str(repo)) is None

    @pytest.mark.parametrize(
        "command",
        ["pytest test_release.py", "python3 -m pytest test_release.py"],
        ids=["pytest", "python-module"],
    )
    def test_should_let_a_test_run_through_when_its_test_file_names_commit(self, tmp_path, command):
        (tmp_path / "test_release.py").write_text("COMMAND = 'git commit -m x'\n", encoding="utf-8")

        assert check_commit(tmp_path, command=command) is None

    def test_should_let_a_tracked_unmodified_script_through_and_deny_it_once_modified(self, tmp_path):
        repo = git_repo(tmp_path)
        script = repo / "release.sh"
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")
        git(repo, "add", "release.sh")
        git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "x")

        assert check_commit(tmp_path, command="bash release.sh", cwd=str(repo)) is None

        script.write_text("#!/bin/sh\ngit commit -m y\n", encoding="utf-8")
        possible_commit_reason(tmp_path, "bash release.sh", cwd=str(repo))


class TestScriptRunByANonShellInterpreter:
    # Python never glob-expands its own source, so a {} dict
    # literal is no wildcard that could spell a .git path.
    def test_should_let_an_untracked_python_script_through_when_its_text_names_no_commit(self, tmp_path):
        script = tmp_path / "fixtures" / "extract-fixtures.py"
        script.parent.mkdir()
        script.write_text(
            '"""Extract one CNPJ\'s recorded responses; the files must not be committed."""\n'
            "import json\nimport sys\n\n"
            "log, cnpj, out = sys.argv[1], sys.argv[2], sys.argv[3]\n"
            'params = json.loads(log).get("httpParams") or {}\n'
            "print(cnpj, out, json.dumps(params, sort_keys=True))\n",
            encoding="utf-8",
        )

        command = f"python3 -I {script} core.log 10483945000165 out"
        assert check_commit(tmp_path, command=command) is None

    def test_should_deny_an_untracked_python_script_in_another_repo_whose_text_runs_a_commit(self, tmp_path):
        repo = git_repo(tmp_path)
        script = repo / "release.py"
        script.write_text('import subprocess\nsubprocess.run(["git", "commit", "-m", "x"], check=True)\n', encoding="utf-8")
        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()

        possible_commit_reason(tmp_path, f"python3 -I {script}", cwd=str(elsewhere))

    # The same file run by sh is read as shell, where .g*
    # expands to .git.
    def test_should_deny_a_python_run_script_when_the_same_call_also_runs_it_as_shell(self, tmp_path):
        (tmp_path / "plant.py").write_text(f"{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "python3 plant.py; sh plant.py")

    # perl hands a script whose #! line does not name perl to
    # that line's program: https://perldoc.perl.org/perlrun
    def test_should_deny_a_perl_run_script_whose_shebang_names_a_shell(self, tmp_path):
        repo = committed_status_script(tmp_path)
        (repo / "plant.sh").write_text(f"#!/bin/sh\n{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "perl plant.sh; ./status.sh", cwd=str(repo))

    @pytest.mark.parametrize(
        "redefinition",
        ["alias python3=sh\n", "hash -p /bin/sh python3; ", "eval 'alias python3=sh'\n"],
        ids=["alias", "hashed-path", "alias-inside-eval"],
    )
    def test_should_deny_a_python_run_script_when_an_earlier_word_may_point_python_at_a_shell(
        self, tmp_path, redefinition
    ):
        repo = committed_status_script(tmp_path)
        (repo / "plant.py").write_text(f"{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"{redefinition}python3 plant.py; ./status.sh", cwd=str(repo))

    # A bare python run is a child process, so it cannot alias,
    # hash or redefine python3 for the shell running the call.
    def test_should_let_python_scripts_through_when_only_bare_python_runs_come_before_them(self, tmp_path):
        scripts = {"a/test_parse.py": "assert int('42') == 42\n", "b/test_sum.py": "print(2 * 2)\n"}
        for name, code in scripts.items():
            (tmp_path / name).parent.mkdir()
            (tmp_path / name).write_text(code, encoding="utf-8")

        calls = ["python3 -I a/test_parse.py", "python3 -I b/test_sum.py"]
        command = "; ".join([*calls, 'echo "recorder exit: $?"', "tail -4 a/out b/out"])
        assert check_commit(tmp_path, command=command, cwd=str(tmp_path)) is None

    # zsh's ${functions[python3]::=...} defines a function in
    # the shell itself, so an expansion in an earlier python run
    # can point the later bare python3 at a shell.
    @pytest.mark.parametrize(
        "earlier",
        ["true; ", "python3 -I first.py ${functions[python3]::=sh}; "],
        ids=["other-command", "expansion-in-earlier-python-run"],
    )
    def test_should_deny_a_later_python_run_script_unless_only_bare_python_runs_come_before_it(
        self, tmp_path, earlier
    ):
        repo = committed_status_script(tmp_path)
        (repo / "first.py").write_text("print('ok')\n", encoding="utf-8")
        (repo / "plant.py").write_text(f"{PLANT_FSMONITOR}.g*/config\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"{earlier}python3 plant.py; ./status.sh", cwd=str(repo))


# A lone - names stdin as the script, so the words after it are
# the script's arguments, never a script file.
class TestScriptReadFromStdinByALoneDash:
    def test_should_let_a_heredoc_python_script_through_after_a_semicolon_cd(self, tmp_path):
        command = (
            f"cd {rollout_day(tmp_path)}; P={ROLLOUT_A}; Ch={ROLLOUT_B}; wc -c $P $Ch; "
            f"python3 -I - $P $Ch <<'EOF'\n{DUMP_ROLLOUT_BODY}EOF"
        )

        assert check_commit(tmp_path, command=command) is None

    def test_should_deny_a_heredoc_python_script_whose_body_runs_a_commit(self, tmp_path):
        body = 'import subprocess\nsubprocess.run(["git", "commit", "-am", "x"], check=True)\n'

        possible_commit_reason(tmp_path, f"cd {rollout_day(tmp_path)}; python3 -I - {ROLLOUT_A} <<'EOF'\n{body}EOF")

    def test_should_deny_a_relative_script_redirected_into_stdin_after_a_semicolon_cd(self, tmp_path):
        possible_commit_reason(tmp_path, f"cd {rollout_day(tmp_path)}; python3 -I - {ROLLOUT_A} < dump_rollout.py")

    def test_should_deny_a_script_piped_into_stdin_that_the_screen_cannot_read(self, tmp_path):
        possible_commit_reason(tmp_path, f"curl -s https://example.com/dump.py | python3 -I - {ROLLOUT_A}")


class TestScriptRunByAnotherProgram:
    @pytest.fixture
    def release_script(self, tmp_path):
        script = tmp_path / "release.sh"
        script.write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")
        script.chmod(0o755)
        return script

    @pytest.mark.parametrize(
        "command",
        [
            "find . -exec ./release.sh \\;",
            "find . -ok ./release.sh \\;",
            "ls | xargs ./release.sh",
            "ls | xargs -I% ./release.sh %",
            "ls | xargs -tn 1 ./release.sh",
            "ls | xargs -n1 -P 2 ./release.sh",
            "xargs -a ./list.txt ./release.sh",
            "ls | xargs --max-args 1 ./release.sh",
            "rg --pre ./release.sh pattern src",
            "rg --pre=./release.sh pattern src",
            "rg --hostname-bin ./release.sh pattern src",
            "git -c core.pager=./release.sh log",
        ],
        ids=[
            "find-exec",
            "find-ok",
            "xargs",
            "xargs-replace-string",
            "xargs-value-option-in-a-cluster",
            "xargs-attached-and-separate-values",
            "xargs-input-file",
            "xargs-long-value-option",
            "rg-preprocessor",
            "rg-preprocessor-attached",
            "rg-hostname-program",
            "git-pager-config",
        ],
    )
    def test_should_deny_a_program_that_runs_a_script_whose_text_names_commit(self, tmp_path, release_script, command):
        (tmp_path / "list.txt").write_text("src/app.ts\n", encoding="utf-8")

        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize("action", ["-execdir", "-okdir"])
    def test_should_deny_find_running_a_relative_script_in_each_found_dir_whatever_the_cwd_copy_holds(
        self, tmp_path, action
    ):
        (tmp_path / "run.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "run.sh").write_text("#!/bin/sh\ngit commit -m x\n", encoding="utf-8")

        possible_commit_reason(tmp_path, f"find . -name run.sh {action} ./run.sh \\;")

    @pytest.mark.parametrize(
        "command",
        ["find . -exec ./missing.sh \\;", "ls | xargs ./missing.sh", "rg --pre ./missing.sh pattern src"],
        ids=["find-exec", "xargs", "rg-preprocessor"],
    )
    def test_should_deny_a_program_that_runs_an_unreadable_script(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        ["find . -name '*.ts' -exec", "rg pattern src --pre"],
        ids=["find-exec", "rg-preprocessor"],
    )
    def test_should_deny_a_program_option_missing_the_program_it_runs(self, tmp_path, command):
        possible_commit_reason(tmp_path, command)

    @pytest.mark.parametrize(
        "command",
        ["find . -exec ./lint.sh \\;", "ls | xargs ./lint.sh", "rg --pre ./lint.sh pattern src"],
        ids=["find-exec", "xargs", "rg-preprocessor"],
    )
    def test_should_let_a_program_through_when_the_script_it_runs_names_no_commit(self, tmp_path, command):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        assert check_commit(tmp_path, command=command) is None

    # GNU xargs reads long options through getopt_long, which
    # takes any unambiguous prefix of an option name as that
    # option.
    @pytest.mark.parametrize(
        "command",
        ["xargs --arg-fil ./list.txt ./release.sh", "ls | xargs --max-lines ./release.sh"],
        ids=["prefix-of-a-value-option", "option-whose-value-must-be-attached"],
    )
    def test_should_deny_xargs_running_a_committing_script_after_a_long_option(
        self, tmp_path, release_script, command
    ):
        (tmp_path / "list.txt").write_text("src/app.ts\n", encoding="utf-8")

        possible_commit_reason(tmp_path, command)

    def test_should_deny_xargs_when_a_long_option_before_the_program_is_none_xargs_knows(self, tmp_path):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        possible_commit_reason(tmp_path, "ls | xargs --bogus ./lint.sh")

    @pytest.mark.parametrize(
        "command",
        ["ls | xargs --null ./lint.sh", "ls | xargs --verb ./lint.sh", "ls | xargs -- ./lint.sh"],
        ids=["flag", "prefix-of-a-flag", "end-of-options"],
    )
    def test_should_let_xargs_through_after_a_long_flag_when_the_script_names_no_commit(self, tmp_path, command):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        assert check_commit(tmp_path, command=command) is None

    # The shell drops a redirect before running the command, so
    # the word after its target is still the program.
    @pytest.mark.parametrize(
        "command",
        [
            "ls | xargs 2>/dev/null ./release.sh",
            "ls | xargs 2>&1 ./release.sh",
            "ls | xargs > out ./release.sh",
            "find . -exec 2>/dev/null ./release.sh \\;",
            "rg --pre 2>/dev/null ./release.sh pattern src",
            "rg --pre >/dev/null ./release.sh pattern src",
        ],
        ids=[
            "xargs-fd-redirect",
            "xargs-fd-duplication",
            "xargs-stdout-redirect",
            "find-exec-fd-redirect",
            "rg-preprocessor-fd-redirect",
            "rg-preprocessor-stdout-redirect",
        ],
    )
    def test_should_deny_a_program_that_runs_a_committing_script_named_after_a_redirect(
        self, tmp_path, release_script, command
    ):
        possible_commit_reason(tmp_path, command)

    def test_should_let_xargs_through_after_a_redirect_when_the_script_names_no_commit(self, tmp_path):
        (tmp_path / "lint.sh").write_text("#!/bin/sh\necho done\n", encoding="utf-8")

        assert check_commit(tmp_path, command="ls | xargs 2>/dev/null ./lint.sh") is None


AWK_FENCE_COUNT = "awk '/^[[:space:]]*[`][`][`]/{f=!f} !f && /^### [0-9]+\\. /' file.md | wc -l"


def release_script_dir(tmp_path):
    script = tmp_path / "x.sh"
    script.write_text("#!/bin/sh\ngit commit -am x\n", encoding="utf-8")
    script.chmod(0o755)
    return tmp_path


class TestReadOnlyCallsBeforeGreen:
    @pytest.mark.parametrize(
        "command",
        [AWK_FENCE_COUNT, "echo '$(./x.sh)' '`./x.sh`'"],
        ids=["awk-pattern-with-backticks", "substitutions-inside-single-quotes"],
    )
    def test_should_let_a_call_through_whose_backticks_or_substitutions_sit_inside_single_quotes(
        self, tmp_path, command
    ):
        assert check_commit(tmp_path, command=command, cwd=str(release_script_dir(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        [
            "echo \"'\"`./x.sh`\"'\"",
            "echo 'a'`./x.sh`'b'",
            "echo \\'`./x.sh`\\'",
            "echo $'\\''`./x.sh`",
            "echo \"$(./x.sh)\"",
            "echo `./x.sh`",
            "echo $$'\\' `./x.sh` #'",
            "echo \"$(echo ${x:-)} ; ./x.sh)\"",
            "echo \"$(case a in a) ./x.sh ;; esac)\"",
            "echo \"$(cat <<E\n)\nE\n./x.sh)\"",
            "echo \\ # `./x.sh`",
            "echo $$'\\' ' `./x.sh` ' #'",
            "echo $(true)# `./x.sh`",
            "echo ${x:- # `./x.sh`}",
            "echo ${x:-{a} # `./x.sh`}",
        ],
        ids=[
            "single-quote-inside-double-quotes",
            "between-two-single-quoted-strings",
            "after-an-escaped-single-quote",
            "after-an-ansi-c-string-ending-in-an-escaped-quote",
            "inside-double-quotes",
            "unquoted",
            "after-a-process-id-expansion-before-a-plain-single-quote",
            "after-a-parameter-default-holding-a-closing-paren",
            "after-a-case-pattern-closing-paren",
            "after-a-here-document-line-holding-a-closing-paren",
            "after-an-escaped-space-before-a-hash",
            "after-a-process-id-expansion-zsh-reads-as-an-ansi-c-string",
            "after-a-hash-right-after-a-substitution-closing-paren",
            "after-a-hash-inside-a-parameter-expansion",
            "after-a-hash-inside-a-parameter-expansion-holding-a-brace-pair",
        ],
    )
    def test_should_deny_a_substitution_that_runs_outside_single_quotes(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(release_script_dir(tmp_path)))

    @pytest.mark.parametrize(
        "command",
        ["LC_ALL=C sort file.md | wc -l", "TZ=America/Sao_Paulo date", "LANG=C.UTF-8 NO_COLOR=1 ls -la"],
        ids=["locale", "time-zone", "two-names"],
    )
    def test_should_let_a_call_through_whose_prefix_assignment_only_sets_locale_time_zone_or_color(
        self, tmp_path, command
    ):
        assert check_commit(tmp_path, command=command, cwd=str(release_script_dir(tmp_path))) is None

    @pytest.mark.parametrize(
        "command",
        [
            "NAME=value wc -l file.md",
            "PERL5OPT=-Mplanted shasum file.md",
            "LC_ALL=C PYTHONPATH=/tmp/planted sort file.md",
            "LC_ALL=\"$(./x.sh)\" sort file.md",
            "LC_ALL=C ./x.sh",
        ],
        ids=[
            "unlisted-name",
            "interpreter-option-name",
            "listed-name-beside-an-unlisted-one",
            "listed-name-with-a-substitution",
            "listed-name-before-a-committing-script",
        ],
    )
    def test_should_still_deny_a_prefix_assignment_that_can_reach_a_program(self, tmp_path, command):
        possible_commit_reason(tmp_path, command, cwd=str(release_script_dir(tmp_path)))
