"""gen-shard-manifest builds one shard per skill dir plus a
claude-md shard, and hard-fails rather than emit an empty
manifest."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gen_shard_manifest_support import (
    SKILLS,
    claude_root,
    ignore_in_fixture,
    new_fixture,
    run_gen,
    run_gen_process,
    run_on_fixture,
    shard_files,
    write_file,
    write_skill,
    write_skill_file,
    write_synced_skill_file,
)


class TestShardContents:
    def test_should_list_every_file_of_a_skill_dir_in_that_skills_shard(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        write_skill_file(repo, "demo-skill", "references/notes.md", "Notes.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        root = claude_root(repo)
        files = [f for f in shard_files(output, "demo-skill") if "AGENTS.md" not in f]
        assert sorted(files) == [
            f"{root}/skills/demo-skill/SKILL.md",
            f"{root}/skills/demo-skill/references/notes.md",
        ]

    def test_should_leave_files_under_a_node_modules_dir_out_of_the_skills_shard(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        write_skill_file(
            repo, "demo-skill", "node_modules/some-dep/index.js",
            "module.exports = function noop() {};\n",
        )

        output = run_on_fixture(tmp_path, repo).stdout

        assert [f for f in shard_files(output, "demo-skill") if "node_modules" in f] == []

    def test_should_leave_files_under_a_python_bytecode_cache_dir_out_of_the_skills_shard(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        write_skill_file(
            repo, "demo-skill", "scripts/__pycache__/helper.cpython-314.pyc",
            "placeholder bytecode-cache content\n",
        )

        output = run_on_fixture(tmp_path, repo).stdout

        assert [f for f in shard_files(output, "demo-skill") if "__pycache__" in f] == []

    def test_should_leave_machine_written_json_data_out_of_the_skills_shard_and_keep_its_prose(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        write_skill_file(
            repo, "demo-skill", "usage-history/2026-01-01.json",
            '{"date": "2026-01-01", "skill": "demo-skill", "invocations": 14}\n',
        )

        output = run_on_fixture(tmp_path, repo).stdout

        files = [f for f in shard_files(output, "demo-skill") if "AGENTS.md" not in f]
        assert files == [f"{claude_root(repo)}/skills/demo-skill/SKILL.md"]

    def test_should_keep_a_hand_written_commented_jsonc_example_in_the_skills_shard(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        write_skill_file(
            repo, "demo-skill", "references/example-good-schema.jsonc",
            '{\n  // The order id the ERP assigns.\n  "orderId": "ORD-20260101-0042"\n}\n',
        )

        output = run_on_fixture(tmp_path, repo).stdout

        assert [f for f in shard_files(output, "demo-skill") if f.endswith(".jsonc")] == [
            f"{claude_root(repo)}/skills/demo-skill/references/example-good-schema.jsonc",
        ]


class TestClaudeMdShard:
    def test_should_emit_a_dedicated_shard_holding_only_the_principles_file(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert shard_files(output, "claude-md") == [f"{claude_root(repo)}/AGENTS.md"]

    def test_should_add_the_principles_file_once_to_every_skills_shard(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert shard_files(output, "demo-skill").count(f"{claude_root(repo)}/AGENTS.md") == 1


class TestManifestShape:
    def test_should_give_every_shard_at_least_one_file(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        root = claude_root(repo)
        assert output == (
            "[SHARD] demo-skill\n"
            f"{root}/AGENTS.md\n"
            f"{root}/skills/demo-skill/SKILL.md\n"
            "\n"
            "[SHARD] claude-md\n"
            f"{root}/AGENTS.md\n"
            "\n"
        )

    def test_should_print_the_same_manifest_on_a_repeated_run(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Demo.\n")
        write_skill(repo, "another-skill", "Demo.\n")

        first = run_on_fixture(tmp_path, repo).stdout
        second = run_on_fixture(tmp_path, repo).stdout

        headers = [line for line in first.splitlines() if line.startswith("[SHARD] ")]
        assert headers == ["[SHARD] another-skill", "[SHARD] demo-skill", "[SHARD] claude-md"]
        assert first == second


class TestRepoPathArgument:
    def _nested_and_sibling_skill_dirs(self, tmp_path):
        repo = tmp_path / "repo"
        write_file(repo / "AGENTS.md", "# Principles\n")
        write_file(repo / ".claude" / "skills" / "demo-skill" / "SKILL.md", "Demo.\n")
        write_file(repo / "skills" / "decoy-skill" / "SKILL.md", "Decoy.\n")
        return repo

    def test_should_shard_the_nested_claude_skills_dir_when_both_layouts_exist(self, tmp_path):
        repo = self._nested_and_sibling_skill_dirs(tmp_path)

        output = run_gen(tmp_path / "home", repo).stdout

        assert output.count("[SHARD] demo-skill\n") == 1

    def test_should_ignore_the_sibling_skills_dir_when_both_layouts_exist(self, tmp_path):
        repo = self._nested_and_sibling_skill_dirs(tmp_path)

        output = run_gen(tmp_path / "home", repo).stdout

        assert "[SHARD] decoy-skill" not in output


class TestHardFailures:
    def test_should_exit_1_when_the_skills_directory_is_missing(self, tmp_path):
        repo = tmp_path / "repo"
        write_file(repo / "AGENTS.md", "# Principles\n")

        result = run_gen(tmp_path / "home", repo)

        assert result.returncode == 1

    def test_should_name_both_tried_skills_dirs_on_stderr_when_none_exists(self, tmp_path):
        repo = tmp_path / "repo"
        write_file(repo / "AGENTS.md", "# Principles\n")

        result = run_gen(tmp_path / "home", repo)

        assert result.stderr == (
            f"ERROR: no skills directory found (tried {repo}/.claude/skills, {repo}/skills)\n"
        )

    def test_should_exit_1_with_an_error_when_the_principles_file_is_missing(self, tmp_path):
        repo = tmp_path / "repo"
        (repo / "skills" / "demo-skill").mkdir(parents=True)

        result = run_gen(tmp_path / "home", repo)

        assert (result.returncode, result.stderr) == (
            1, f"ERROR: no CLAUDE.md found ({repo}/AGENTS.md)\n",
        )


class TestSyncedBucket:
    def test_should_emit_no_shard_for_the_synced_bucket_dir(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "real-skill", "Real skill body.\n")
        write_synced_skill_file(repo, "bucket-abc123", "fake-upstream", "Upstream skill body.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert "[SHARD] synced\n" not in output

    def test_should_still_shard_an_ordinary_skill_beside_the_synced_bucket(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "real-skill", "Real skill body.\n")
        write_synced_skill_file(repo, "bucket-abc123", "fake-upstream", "Upstream skill body.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert output.count("[SHARD] real-skill\n") == 1

    def test_should_exit_1_with_an_error_when_synced_is_the_only_skills_entry(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_synced_skill_file(repo, "bucket-abc123", "fake-upstream", "Upstream skill body.\n")

        result = run_on_fixture(tmp_path, repo)

        skills_dir = repo / SKILLS
        assert (result.returncode, result.stderr) == (
            1, f"ERROR: no skill directories found under {skills_dir}\n",
        )


class TestGitIgnoredFolders:
    def test_should_list_only_files_git_does_not_ignore_in_a_skills_shard(self, tmp_path):
        repo = new_fixture(tmp_path)
        ignore_in_fixture(repo, tmp_path, [f"{SKILLS}/demo-skill/learning-store/"])
        write_skill_file(repo, "demo-skill", "SKILL.md", "Demo skill body.\n")
        write_skill_file(repo, "demo-skill", "learning-store/x.test.py", "def test_x(): pass\n")

        output = run_on_fixture(tmp_path, repo).stdout

        files = [f for f in shard_files(output, "demo-skill") if "AGENTS.md" not in f]
        assert files == [f"{claude_root(repo)}/skills/demo-skill/SKILL.md"]

    def test_should_emit_no_shard_for_a_skill_dir_holding_only_ignored_files(self, tmp_path):
        repo = new_fixture(tmp_path)
        ignore_in_fixture(repo, tmp_path, [f"{SKILLS}/runtime-only/clones/"])
        write_skill_file(repo, "demo-skill", "SKILL.md", "Demo skill body.\n")
        write_skill_file(repo, "runtime-only", "clones/x.test.py", "def test_x(): pass\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert "[SHARD] runtime-only" not in output

    def test_should_exit_1_when_the_only_skill_dir_is_ignored(self, tmp_path):
        repo = new_fixture(tmp_path)
        ignore_in_fixture(repo, tmp_path, [f"{SKILLS}/ignored-skill/"])
        write_skill_file(repo, "ignored-skill", "SKILL.md", "Ignored skill body.\n")

        result = run_on_fixture(tmp_path, repo)

        assert result.returncode == 1


class TestUserConfigDefault:
    def test_should_shard_the_home_claude_dir_when_given_no_path(self, tmp_path):
        home = tmp_path / "home"
        write_file(home / ".claude" / "CLAUDE.md", "# Principles\n")
        write_file(home / ".claude" / "skills" / "demo-skill" / "SKILL.md", "Demo.\n")

        output = run_gen_process(home).stdout

        physical_home = os.path.realpath(home)
        assert shard_files(output, "demo-skill") == [
            f"{physical_home}/.claude/CLAUDE.md",
            f"{physical_home}/.claude/skills/demo-skill/SKILL.md",
        ]


class TestHelp:
    def test_should_print_the_usage_and_exit_codes_on_help(self, tmp_path):
        result = run_gen(tmp_path / "home", "--help")

        assert result.returncode == 0
        assert "gen-shard-manifest.py [path]" in result.stdout
        assert "never an empty manifest." in result.stdout

    def test_should_treat_dash_h_as_help(self, tmp_path):
        result = run_gen(tmp_path / "home", "-h")

        assert (result.returncode, result.stdout) == (0, run_gen(tmp_path / "home", "--help").stdout)
