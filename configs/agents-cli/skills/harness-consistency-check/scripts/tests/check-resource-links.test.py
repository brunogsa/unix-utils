import subprocess
import sys
from pathlib import Path

import pytest


CHECKER = Path(__file__).resolve().parents[1] / "check-resource-links.py"


def run_check(*args):
    return subprocess.run(
        [sys.executable, str(CHECKER), *args], capture_output=True, text=True, timeout=15, check=False
    )


def write(root, path, content=""):
    destination = root / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content)


def test_an_empty_public_directory_cannot_hide_an_orphan_in_a_full_named_audit(tmp_path):
    skills = tmp_path / "skills"
    write(skills, "read/SKILL.md", "Read")
    write(skills, "edit/SKILL.md", "Edit")
    (skills / "empty").mkdir()
    write(tmp_path, "internal-skills/inspect/SKILL.md", "Inspect")

    partial = run_check(skills, "read")
    full = run_check(skills, "read", "edit")

    assert partial.returncode == 0, partial
    assert "edit:" not in partial.stdout
    assert full.returncode == 1, full
    assert "internal-skills/inspect/SKILL.md: unreachable from public skills" in full.stdout


def test_a_helper_called_only_through_diagram_steps_is_unreachable_from_workflows(tmp_path):
    skills = tmp_path / "skills"
    entry = skills / "read/SKILL.md"
    diagram = "[Diagram](assets/flowchart.md)"
    write(skills, "read/SKILL.md", diagram)
    write(skills, "read/assets/flowchart.md", "[Steps](../references/steps.md) [Missing](missing.md)")
    write(skills, "read/references/steps.md", "[Inspect](../../../internal-skills/inspect/SKILL.md)")
    write(tmp_path, "internal-skills/inspect/SKILL.md", "Inspect")

    diagram_only = run_check(skills)
    entry.write_text("[Steps](references/steps.md) " + diagram)
    mixed = run_check(skills)

    broken = "read: broken assets/flowchart.md -> missing.md"
    orphan = "internal-skills/inspect/SKILL.md: unreachable from public skills"
    assert mixed.returncode == 1, mixed
    assert broken in mixed.stdout
    assert orphan not in mixed.stdout
    assert diagram_only.returncode == 1, diagram_only
    assert broken in diagram_only.stdout
    assert "unreachable references/steps.md" not in diagram_only.stdout
    assert orphan in diagram_only.stdout


def test_reaches_resources_through_nested_links_and_a_cycle(tmp_path):
    root = tmp_path / "example"
    write(root, "SKILL.md", "[Guide](./references/guide.md#start)")
    write(root, "references/guide.md", "# Start\n[More](more.md) ![Picture](../assets/a%20b.png)")
    write(root, "references/more.md", "[Back](guide.md) [`run`](../scripts/run.py)")
    write(root, "assets/a b.png")
    write(root, "scripts/run.py")
    result = run_check(tmp_path)
    assert result.returncode == 0, result
    assert "example" in result.stdout
    assert not result.stderr


def test_disconnected_cycle_and_dangling_link_report_each_path(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Missing](missing.md)")
    write(tmp_path, "a/a.md", "[B](b.md)")
    write(tmp_path, "a/b.md", "[A](a.md)")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "a: unreachable a.md" in result.stdout
    assert "a: unreachable b.md" in result.stdout
    assert "a: broken SKILL.md -> missing.md" in result.stdout


def test_examples_and_other_skills_cannot_connect_a_resource(tmp_path):
    write(tmp_path, "a/SKILL.md", """
`[Inline](hidden.md)`
```md
[Example](hidden.md)
```
~~~
[Example](hidden.md)
~~~
<!-- [Comment](hidden.md) -->
[Remote](https://example.org/hidden.md)
[Placeholder]({BLOB}/{SPEC_PATH})
[Other](../b/SKILL.md)
""")
    write(tmp_path, "a/hidden.md")
    write(tmp_path, "b/SKILL.md", "[Foreign](../a/hidden.md)")
    result = run_check(tmp_path, "a")
    assert result.returncode == 1
    assert "a: unreachable hidden.md" in result.stdout
    assert "b:" not in result.stdout
    assert "broken" not in result.stdout


def test_directory_links_group_only_support_files(tmp_path):
    root = tmp_path / "example"
    write(root, "SKILL.md", "[Code](scripts/) [History](usage-history/) [Guides](references/)")
    write(root, "scripts/support/types.py", "class Data: pass")
    write(root, "scripts/tests/test.py")
    write(root, "usage-history/notes.md")
    write(root, "scripts/run.py", "if __name__ == '__main__': main()")
    write(root, "scripts/check.py", "#!/usr/bin/env python3")
    write(root, "references/guide.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    gaps = [line for line in result.stdout.splitlines() if "unreachable " in line]
    assert gaps == [
        "example: unreachable references/guide.md",
        "example: unreachable scripts/check.py",
        "example: unreachable scripts/run.py",
    ]


def test_a_grouped_helper_with_markdown_cannot_create_links(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Code](scripts/) [History](usage-history/)")
    write(tmp_path, "a/scripts/a.py", "text = '[Asset](../hidden.md)'")
    write(tmp_path, "a/usage-history/README.md", "[Asset](../hidden.md)")
    write(tmp_path, "a/hidden.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert result.stdout.splitlines() == ["a: unreachable hidden.md", "a: 3/4 files reachable"]


def test_scoped_audit_excludes_ignored_files_and_keeps_untracked_resources(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    write(tmp_path, ".gitignore", "private/\n")
    write(tmp_path, "a/SKILL.md")
    for name in ["private/keys", "__pycache__/tmp.pyc", "LICENSE.txt", "LICENSE"]:
        write(tmp_path, "a/" + name)
    write(tmp_path, "synced/x/SKILL.md")
    write(tmp_path, "synced/x/missing.md")
    write(tmp_path, "b/SKILL.md")
    write(tmp_path, "b/assets/new.txt")
    assert run_check(tmp_path, "a").returncode == 0
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "b: unreachable assets/new.txt" in result.stdout
    assert "synced" not in result.stdout


@pytest.mark.parametrize("name", ["missing", "../a", "synced"])
def test_bad_scope_is_an_error(tmp_path, name):
    write(tmp_path, "a/SKILL.md")
    result = run_check(tmp_path, name)
    assert result.returncode == 2
    assert "ERROR: unknown skill" in result.stderr
    assert not result.stdout


def test_empty_audit_is_an_error(tmp_path):
    for args in [(tmp_path,), (tmp_path / "missing",), ()]:
        result = run_check(*args)
        assert result.returncode == 2
        assert "ERROR:" in result.stderr


def test_help_explains_results():
    result = run_check("--help")
    assert result.returncode == 0
    assert "skills-root" in result.stdout
    assert "exit:" in result.stdout


def test_yaml_examples_neither_create_links_nor_hide_body_links(tmp_path):
    write(tmp_path, "a/SKILL.md", """---
description: >-
  [Sample](sample.md)
  ```mermaid``` diagrams
---
[Real](real.md)
""")
    write(tmp_path, "a/sample.md")
    write(tmp_path, "a/real.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert result.stdout.splitlines() == ["a: unreachable sample.md", "a: 2/3 files reachable"]


def test_external_symlink_counts_as_a_leaf_without_following_its_links(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Linked](alias.md)")
    write(tmp_path, "a/hidden.md")
    write(tmp_path, "shared.md", "[Hidden](hidden.md) [Broken](missing.md)")
    (tmp_path / "a/alias.md").symlink_to("../shared.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert result.stdout.splitlines() == ["a: unreachable hidden.md", "a: 2/3 files reachable"]


def test_dangling_symlink_reports_a_broken_target(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Run](run.py)")
    (tmp_path / "a/run.py").symlink_to("../missing.py")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "a: broken SKILL.md -> run.py" in result.stdout


@pytest.mark.parametrize("mode", [0o644, 0o755])
def test_script_symlink_needs_its_own_link_regardless_of_target_permissions(tmp_path, mode):
    write(tmp_path, "a/SKILL.md", "[Helpers](scripts/)")
    write(tmp_path, "run.py")
    (tmp_path / "run.py").chmod(mode)
    scripts = tmp_path / "a/scripts"
    scripts.mkdir()
    (scripts / "run.py").symlink_to("../../run.py")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "a: unreachable scripts/run.py" in result.stdout


def test_regular_file_with_directory_slash_is_broken(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Guide](references/guide.md/)")
    write(tmp_path, "a/references/guide.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "a: broken SKILL.md -> references/guide.md/" in result.stdout
    assert "a: unreachable references/guide.md" in result.stdout


def test_markdown_extension_can_route_readers_to_nested_assets(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Guide](guide.markdown)")
    write(tmp_path, "a/guide.markdown", "[Example](example.json)")
    write(tmp_path, "a/example.json")
    result = run_check(tmp_path)
    assert result.returncode == 0
    assert "a: 3/3 files reachable" in result.stdout


def test_grouped_test_symlinks_must_have_live_targets(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Tests](scripts/tests/)")
    write(tmp_path, "shared.py")
    tests = tmp_path / "a/scripts/tests"
    tests.mkdir(parents=True)
    (tests / "shared.py").symlink_to("../../../shared.py")
    (tests / "missing.py").symlink_to("../../../missing.py")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "a: broken symlink scripts/tests/missing.py" in result.stdout
    assert "shared.py" not in result.stdout


def test_missing_skill_document_is_reported_even_beside_a_valid_skill(tmp_path):
    write(tmp_path, "a/SKILL.md")
    write(tmp_path, "b/references/guide.md")
    write(tmp_path, "cache/__pycache__/module.pyc")
    write(tmp_path, ".pytest_cache/info")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert "b: missing SKILL.md" in result.stdout
    assert "cache" not in result.stdout
    assert run_check(tmp_path, "a").returncode == 0


def test_angle_brackets_allow_a_link_to_a_filename_with_spaces(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Example](<sample file.md#heading>)")
    write(tmp_path, "a/sample file.md", "# Heading")
    result = run_check(tmp_path)
    assert result.returncode == 0
    assert "a: 2/2 files reachable" in result.stdout


def test_percent_encoded_colon_allows_a_link_to_a_filename_with_colon(tmp_path):
    write(tmp_path, "a/SKILL.md", "[Notes](references/12%3A30.md)")
    write(tmp_path, "a/references/12:30.md")
    result = run_check(tmp_path)
    assert result.returncode == 0
    assert result.stdout.splitlines() == ["a: 2/2 files reachable"]


def test_indented_examples_cannot_mask_missing_links_but_list_prose_counts(tmp_path):
    write(tmp_path, "a/SKILL.md", """
    [Code](code.md)

- Read this guide

    [Guide](guide.md)

      [Code in a list](code.md)
""")
    write(tmp_path, "a/guide.md")
    write(tmp_path, "a/code.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert result.stdout.splitlines() == ["a: unreachable code.md", "a: 2/3 files reachable"]


@pytest.mark.parametrize("content", [
    pytest.param(
        "> ```md\n> [Example](references/fix-routing.md)\n> ```\n",
        id="quoted-fenced-example",
    ),
    pytest.param(
        "[Example](references/fix-routing.md invalid title)",
        id="malformed-link-title",
    ),
    pytest.param(
        "[guide]: references/fix-routing.md\n",
        id="unused-reference-definition",
    ),
])
def test_non_navigation_markdown_leaves_resource_unreachable(tmp_path, content):
    write(tmp_path, "review/SKILL.md", content)
    write(tmp_path, "review/references/fix-routing.md")
    result = run_check(tmp_path)
    assert result.returncode == 1
    assert result.stdout.splitlines() == [
        "review: unreachable references/fix-routing.md",
        "review: 1/2 files reachable",
    ]


@pytest.mark.parametrize("content", [
    pytest.param(
        "[Real][guide]\n\n[guide]: references/fix-routing.md\n",
        id="reference-style-link",
    ),
    pytest.param(
        "`<!--` [Real](references/fix-routing.md)",
        id="link-after-inline-code-containing-comment-opener",
    ),
])
def test_markdown_navigation_makes_resource_reachable(tmp_path, content):
    write(tmp_path, "review/SKILL.md", content)
    write(tmp_path, "review/references/fix-routing.md")
    result = run_check(tmp_path)
    assert result.returncode == 0
    assert result.stdout.splitlines() == ["review: 2/2 files reachable"]


@pytest.mark.parametrize(("reference", "target"), [
    ("[Writer](../../skills/build-doc/SKILL.md#usage)", "skills/build-doc/SKILL.md"),
    ("[Agent][a]\n\n[a]: ../../agents/writer.md", "agents/writer.md"),
    ("[Runner](../../scripts/run.py)", "scripts/run.py"),
    ("[Policy](../../AGENTS.md)", "AGENTS.md"),
    ("See `../../agents/writer.md`.", "agents/writer.md"),
    ("Run $build-doc.", "build-doc"),
    ("Load build-doc before writing.", "build-doc"),
    ("Copy evidence from build-doc.", "build-doc"),
    ("Ask `writer` to write the appendix.", "writer"),
    ("Follow the instructions in `../../AGENTS.md`.", "AGENTS.md"),
    ("`build-doc` writes the record.", "build-doc"),
    ('<a href="../../skills/build-doc/SKILL.md">x</a>', "skills/build-doc/SKILL.md"),
])
def test_scoped_run_checks_nested_formats_beside_installed_skills(tmp_path, reference, target):
    root = tmp_path / "source"
    write(root, "skills/reader/SKILL.md")
    write(root, "skills/build-doc/SKILL.md", "# Usage")
    write(root, "agents/writer.md")
    write(root, "scripts/run.py")
    write(root, "AGENTS.md")
    write(root, "formats/doc/FORMAT.md", reference)
    installed = tmp_path / "skills"
    installed.symlink_to(root / "skills")

    result = run_check(installed, "reader")

    assert result.returncode == 1, result
    assert any("formats/doc/FORMAT.md" in line and target in line for line in result.stdout.splitlines())


def test_format_link_cannot_reach_an_agent_through_a_local_symlink(tmp_path):
    write(tmp_path, "skills/reader/SKILL.md")
    write(tmp_path, "agents/writer.md")
    write(tmp_path, "formats/doc.md", "[Writer](alias.md)")
    (tmp_path / "formats/alias.md").symlink_to("../agents/writer.md")

    result = run_check(tmp_path / "skills")

    assert result.returncode == 1, result
    assert "formats/doc.md" in result.stdout


def test_formats_can_share_contracts_and_quote_literal_artifact_data(tmp_path):
    write(tmp_path, "skills/build-doc/SKILL.md", "[Format](../../formats/doc.md)")
    write(tmp_path, "scripts/plan_tasks/criterion_grammar.py")
    write(tmp_path, "formats/criterion.md", "# Title")
    write(tmp_path, "formats/doc.md", """
[Title](criterion.md#title)
[Parser](../scripts/plan_tasks/criterion_grammar.py)
[Source](https://example.org/skills/build-doc/SKILL.md)
The filename is `build-doc-brief.md`.
The field `written_by` can contain `build-doc`.
""")

    result = run_check(tmp_path / "skills")

    assert result.returncode == 0, result


def test_repository_formats_respect_the_dependency_boundary():
    result = run_check(CHECKER.parents[2], "harness-consistency-check")
    assert result.returncode == 0, result
