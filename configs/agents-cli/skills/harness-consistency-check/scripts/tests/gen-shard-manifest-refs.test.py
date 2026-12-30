"""gen-shard-manifest pulls into a skill's shard the agents it
dispatches and the in-repo files it references, and nothing
else."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gen_shard_manifest_support import (
    CLAUDE_CONFIG,
    SCRIPT,
    claude_root,
    new_fixture,
    run_gen,
    run_gen_process,
    run_on_fixture,
    run_python_cli,
    shard_files,
    write_agent,
    write_file,
    write_skill,
    write_skill_file,
)

SHARED_REFERENCE = "other-skill/references/shared.md"


def files_matching(output, slug, fragment):
    return [f for f in shard_files(output, slug) if fragment in f]


class TestDispatchedAgents:
    def test_should_include_an_agent_the_skill_dispatches_by_name(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", "Dispatch: agent(subAgent=tdd-green-coder, title=Do it)\n")
        write_agent(repo, "tdd-green-coder")
        write_agent(repo, "unrelated-agent")

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", "agents/") == [
            f"{claude_root(repo)}/agents/tdd-green-coder.md",
        ]

    @staticmethod
    @pytest.mark.parametrize(
        ("skill_body", "agent_names", "cache_body", "fragment"),
        [
            pytest.param(
                "Dispatch: agent(subAgent=tdd-green-coder, title=Do it)\n",
                ("tdd-green-coder", "unrelated-agent"),
                None,
                "agents/unrelated-agent.md",
                id="never-dispatched",
            ),
            pytest.param(
                "Dispatch: subAgent=refactor-helper\n",
                ("refactor",),
                None,
                "agents/",
                id="name-only-prefixes-dispatched-name",
            ),
            pytest.param(
                "Demo skill body.\n",
                ("tdd-green-coder",),
                "agent(subAgent=tdd-green-coder, title=Do it)\n",
                "agents/tdd-green-coder.md",
                id="dispatched-only-in-python-bytecode-cache",
            ),
        ],
    )
    def test_should_leave_out_agents_that_are_not_dispatched(tmp_path, skill_body, agent_names, cache_body, fragment):
        repo = new_fixture(tmp_path)
        write_skill(repo, "demo-skill", skill_body)
        if cache_body is not None:
            write_skill_file(repo, "demo-skill", "scripts/__pycache__/stale.txt", cache_body)
        for agent_name in agent_names:
            write_agent(repo, agent_name)

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", fragment) == []


class TestCrossReferences:
    def test_caller_shard_reports_broken_links_in_nested_helper_references_once_even_with_a_cycle(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill(repo, "read", "[Inspect](../../internal-skills/inspect/SKILL.md)\n")
        write_skill(repo, "other", "Independent workflow.\n")
        helper = repo / CLAUDE_CONFIG / "internal-skills/inspect"
        write_file(helper / "SKILL.md", "[Steps](references/steps.md)\n")
        write_file(helper / "references/steps.md", "[Details](details.md)\n")
        write_file(helper / "references/details.md", "[Steps](steps.md)\n[Missing](../../../formats/missing.md)\n")
        write_file(helper / "references/unused.md", "[Missing](unknown.md)\n")
        (repo / CLAUDE_CONFIG / "formats").mkdir()

        output = run_on_fixture(tmp_path, repo).stdout
        caller = shard_files(output, "read")
        result = run_python_cli(SCRIPT.with_name("check-refs.py"), *caller)

        assert result.returncode == 1, result
        details = helper.resolve() / "references/details.md"
        assert result.stdout.splitlines() == [f"{details}:2 -> ../../../formats/missing.md"]
        assert files_matching(output, "other", "internal-skills/") == []
        assert "[SHARD] inspect" not in output

    def test_should_include_a_backtick_quoted_file_of_another_skill(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill_file(repo, "other-skill", "references/shared.md", "Shared reference content.\n")
        write_skill(repo, "demo-skill", f"See `skills/{SHARED_REFERENCE}` for details.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", SHARED_REFERENCE) == [
            f"{claude_root(repo)}/skills/{SHARED_REFERENCE}",
        ]

    def test_should_include_a_markdown_linked_file_of_another_skill_without_its_anchor(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill_file(repo, "other-skill", "references/shared.md", "Shared reference content.\n")
        write_skill(repo, "demo-skill", f"See [shared](../{SHARED_REFERENCE}#usage).\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", SHARED_REFERENCE) == [
            f"{claude_root(repo)}/skills/{SHARED_REFERENCE}",
        ]

    def test_should_leave_out_a_backtick_quoted_json_data_file_of_another_skill(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill_file(
            repo, "other-skill", "references/run-values.json",
            '{"maxShards": 12, "samplesPerShard": 3}\n',
        )
        write_skill(repo, "demo-skill", "See `skills/other-skill/references/run-values.json` for the limits.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", "run-values.json") == []

    def test_should_leave_out_a_path_shown_only_inside_a_fenced_code_block(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill_file(repo, "other-skill", "references/example-only.md", "Shared reference content.\n")
        write_skill(
            repo, "demo-skill",
            "Example (illustrative only, not a real reference):\n\n"
            "```\nSee `skills/other-skill/references/example-only.md` for details.\n```\n",
        )

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", "example-only.md") == []

    def test_should_still_include_a_reference_outside_the_fence_in_a_file_with_a_fenced_example(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill_file(repo, "other-skill", "references/example-only.md", "Shared reference content.\n")
        write_skill_file(repo, "other-skill", "references/shared.md", "Shared reference content.\n")
        write_skill(
            repo, "demo-skill",
            "Example (illustrative only, not a real reference):\n\n"
            "```\nSee `skills/other-skill/references/example-only.md` for details.\n```\n\n"
            f"See `skills/{SHARED_REFERENCE}` for the real reference.\n",
        )

        output = run_on_fixture(tmp_path, repo).stdout

        assert len(files_matching(output, "demo-skill", SHARED_REFERENCE)) == 1

    def test_should_leave_out_a_reference_found_only_inside_a_node_modules_dir(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_skill_file(repo, "other-skill", "references/shared.md", "Shared reference content.\n")
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        write_skill_file(
            repo, "demo-skill", "node_modules/some-dep/notes.md",
            f"See `skills/{SHARED_REFERENCE}` for details.\n",
        )

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", SHARED_REFERENCE) == []


class TestBinaryFiles:
    def _skill_with_reference_in(self, tmp_path, content):
        repo = new_fixture(tmp_path)
        write_skill_file(repo, "other-skill", "references/shared.md", "Shared reference content.\n")
        write_skill(repo, "demo-skill", "Demo skill body.\n")
        asset = repo / "configs" / "agents-cli" / "skills" / "demo-skill" / "assets" / "diagram.png"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(content)
        return repo

    def test_should_take_no_reference_from_a_file_holding_a_nul_byte(self, tmp_path):
        repo = self._skill_with_reference_in(
            tmp_path, b"\x89PNG\x00\x00 `skills/other-skill/references/shared.md`\n",
        )

        output = run_gen_process(tmp_path / "home", repo / CLAUDE_CONFIG).stdout

        assert files_matching(output, "demo-skill", SHARED_REFERENCE) == []

    def test_should_take_no_reference_from_a_file_that_is_not_valid_utf8(self, tmp_path):
        repo = self._skill_with_reference_in(
            tmp_path, "caf\xe9 `skills/other-skill/references/shared.md`\n".encode("latin-1"),
        )

        output = run_gen_process(tmp_path / "home", repo / CLAUDE_CONFIG).stdout

        assert files_matching(output, "demo-skill", SHARED_REFERENCE) == []


class TestSymlinkedPrinciplesFile:
    def _symlinked_principles_repo(self, tmp_path):
        physical = tmp_path / "real" / "configs" / "claude" / "AGENTS.md"
        write_file(physical, "# Principles\n")
        repo = tmp_path / "link"
        repo.mkdir()
        (repo / "AGENTS.md").symlink_to(physical)
        write_file(
            repo / "skills" / "demo-skill" / "SKILL.md",
            "See `AGENTS.md` for the governing principles.\n",
        )
        return repo, os.path.realpath(physical)

    def test_should_list_the_physical_principles_file_once_in_a_skill_that_references_it(self, tmp_path):
        repo, physical = self._symlinked_principles_repo(tmp_path)

        output = run_gen(tmp_path / "home", repo).stdout

        assert shard_files(output, "demo-skill").count(physical) == 1

    def test_should_never_print_the_symlinked_spelling_of_the_principles_file(self, tmp_path):
        repo, _ = self._symlinked_principles_repo(tmp_path)

        output = run_gen(tmp_path / "home", repo).stdout

        assert str(repo / "AGENTS.md") not in output
        assert os.path.realpath(repo) + "/AGENTS.md" not in output


class TestOutOfRepoReferences:
    def test_should_leave_out_a_home_relative_reference_to_a_file_outside_the_repo(self, tmp_path):
        repo = new_fixture(tmp_path)
        write_file(tmp_path / "home" / "notes.md", "Personal notes.\n")
        write_skill(repo, "demo-skill", "See `~/notes.md` for details.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", "notes.md") == []

    def test_should_leave_out_an_absolute_reference_to_a_file_outside_the_repo(self, tmp_path):
        repo = new_fixture(tmp_path)
        outside = tmp_path / "outside" / "notes.md"
        write_file(outside, "Personal notes.\n")
        write_skill(repo, "demo-skill", f"See `{outside}` for details.\n")

        output = run_on_fixture(tmp_path, repo).stdout

        assert files_matching(output, "demo-skill", "notes.md") == []
