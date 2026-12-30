import re
import subprocess
import sys
from pathlib import Path

import pytest

from perf_check_support import (
    AGENTS_CLI_DIR,
    new_fixture,
    run_check_in_process as run_check,
    table_row,
    words_line,
    write_skill,
    write_skill_with_words,
)


CHECKERS = AGENTS_CLI_DIR / "skills/harness-consistency-check/scripts"
HELPER = Path("internal-skills/review-fix-diff/SKILL.md")
CALLERS = ("address-ai-comments", "address-pr-comments", "address-verdicts")
LINK = re.compile(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)")


def audit(root):
    return subprocess.run(
        [sys.executable, str(CHECKERS / "check-resource-links.py"), str(root / "skills")],
        capture_output=True, text=True,
    )


def write(root, relative, body):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


@pytest.fixture
def shared_reader(tmp_path):
    write(tmp_path, "skills/read/SKILL.md", "[Guide](../../internal-skills/inspect/SKILL.md)")
    write(tmp_path, "internal-skills/inspect/SKILL.md", "[Sample](references/sample.md)")
    write(tmp_path, "internal-skills/inspect/references/sample.md", "Example")
    return tmp_path


@pytest.mark.parametrize("orphan", ["unused/SKILL.md", "inspect/references/unused.md"])
def test_reject_orphaned_helpers_and_unreachable_private_material(shared_reader, orphan):
    write(shared_reader, "internal-skills/" + orphan, "Unused")

    result = audit(shared_reader)

    assert result.returncode == 1, result
    assert "unused" in result.stdout


@pytest.mark.parametrize("reference", [
    "[Inspect](../internal-skills/inspect/SKILL.md)",
    "Load inspect",
    "Read internal-skills/inspect/references/sample.md",
])
def test_reject_forbidden_dependencies_from_formats_to_internal_helpers(shared_reader, reference):
    write(shared_reader, "formats/report.md", reference)

    result = audit(shared_reader)

    assert result.returncode == 1, result
    assert "formats/report.md" in result.stdout
    assert "forbidden dependency" in result.stdout
    assert "inspect" in result.stdout


@pytest.mark.parametrize("dependency", [
    "skills/read/references/private.md",
    "internal-skills/inspect/references/sample.md",
])
def test_helpers_and_public_callers_cannot_bypass_the_owners_entry_point(shared_reader, dependency):
    caller = "internal-skills/inspect" if dependency.startswith("skills/") else "skills/read"
    write(shared_reader, dependency, "Private data")
    write(shared_reader, caller + "/SKILL.md", f"[Private](../../{dependency})")
    if caller == "internal-skills/inspect":
        write(
            shared_reader, "skills/read/SKILL.md",
            "[Inspect](../../internal-skills/inspect/SKILL.md) [Own](references/private.md)",
        )
    result = subprocess.run(
        [sys.executable, str(AGENTS_CLI_DIR / "scripts/check-skill-boundaries.py"), shared_reader / "skills"],
        capture_output=True, text=True,
    )

    assert result.returncode == 1, result
    assert "private dependency" in result.stdout
    assert Path(dependency).parts[1] in result.stdout


def linked_documents(document):
    return {(document.parent / link).resolve() for link in LINK.findall(document.read_text())}


def check_readers(*documents):
    return subprocess.run(
        [sys.executable, str(CHECKERS / "check-refs.py"), *documents],
        capture_output=True, text=True,
    )


def test_a_second_reader_keeps_the_helper_reachable_until_the_last_direct_link_is_removed(shared_reader):
    first = shared_reader / "skills/read/SKILL.md"
    second = write_skill(shared_reader, "second", first.read_text())
    both = audit(shared_reader)
    direct = check_readers(first, second)

    first.write_text("Read the public documentation.")
    remaining = audit(shared_reader)
    second.write_text("Read the public documentation.")
    orphan = audit(shared_reader)

    assert direct.returncode == 0, direct
    assert both.returncode == 0, both
    assert remaining.returncode == 0, remaining
    assert orphan.returncode == 1, orphan
    assert "inspect" in orphan.stdout
    assert re.search(r"(?i)orphan|unreachable|no (?:incoming|caller)", orphan.stdout)


def test_moving_a_format_requires_repairing_the_incoming_and_outgoing_reads_and_keeps_the_helper_private(
    shared_reader,
):
    write(shared_reader, "formats/record.md", "# Record")
    original = write(shared_reader, "formats/report.md", "[Record](record.md)")
    caller = shared_reader / "skills/read/SKILL.md"
    caller.write_text(caller.read_text() + "\n[Report](../../formats/report.md)")
    initial = audit(shared_reader)

    moved = original.with_name("report") / "FORMAT.md"
    moved.parent.mkdir()
    original.rename(moved)
    stale_reader = check_readers(caller)
    stale_dependency = audit(shared_reader)
    moved.write_text("[Record](../record.md)")
    caller.write_text(caller.read_text().replace("report.md", "report/FORMAT.md"))
    repaired = check_readers(caller, moved)
    updated = audit(shared_reader)
    caller.write_text("[Report](../../formats/report/FORMAT.md)")
    orphan = audit(shared_reader)

    assert initial.returncode == 0, initial
    assert stale_reader.returncode == 1, stale_reader
    assert "formats/report.md" in stale_reader.stdout
    assert stale_dependency.returncode == 1, stale_dependency
    assert "formats/report/FORMAT.md" in stale_dependency.stdout
    assert "record.md" in stale_dependency.stdout
    assert repaired.returncode == 0, repaired
    assert updated.returncode == 0, updated
    assert orphan.returncode == 1, orphan
    assert "inspect" in orphan.stdout


@pytest.mark.parametrize("entry", [*CALLERS, "quality-gate"])
def test_review_choices_remain_reachable_through_each_caller_and_quality_gate(entry):
    root = AGENTS_CLI_DIR / "skills" / entry
    skill = root / "SKILL.md"
    references = {
        "address-pr-comments": ["preflight-interview.md", "opt-in-gates.md"],
        "quality-gate": ["prepare-and-dispatch.md"],
    }
    documents = [skill]
    for name in references.get(entry, []):
        reference = root / "references" / name
        assert reference in linked_documents(skill)
        documents.append(reference)
    helper = AGENTS_CLI_DIR / HELPER
    for document in documents[1:] or documents:
        assert helper in linked_documents(document)
    assert helper.is_file()
    assert not (AGENTS_CLI_DIR / "skills" / helper.parent.name).exists()
    nested = [path for path in linked_documents(helper) if path.parent.name == "references"]
    assert nested
    for document in [helper, *nested, helper.parent / "assets/flowchart.md"]:
        assert document.is_file()
        assert all(path.is_file() for path in linked_documents(document))
    review_keys = {"correctness", "testing", "refactor"}
    choices = helper.read_text()
    assert set(re.findall(r"^\| `(\w+)` \|", choices, re.MULTILINE)) >= review_keys
    assert any(all(f"`{key}`" in document.read_text() for key in review_keys) for document in nested)
    if entry in CALLERS:
        preflight = documents[1] if len(documents) > 1 else skill
        body = preflight.read_text()
        assert "--auto" in body
        assert "selected_reviews" in documents[-1].read_text()
        for key in review_keys:
            assert f"`{key}`" in body
    assert helper in linked_documents(AGENTS_CLI_DIR / "flowchart.md")


@pytest.mark.parametrize("caller", CALLERS)
def test_address_diagrams_link_to_the_internal_helper_without_invoking_a_command(caller):
    diagram = AGENTS_CLI_DIR / "skills" / caller / "assets/flowchart.md"
    commands = re.findall(r"(?<![\w./~-])[/$]review-fix-diff(?![\w/-])", diagram.read_text())
    assert commands == []
    assert AGENTS_CLI_DIR / HELPER in linked_documents(diagram)


@pytest.mark.parametrize("words,exit_code", [(2048, 0), (2049, 1)])
def test_internal_packages_count_only_against_authored_and_resource_budgets(tmp_path, fake_home, words, exit_code):
    root = new_fixture(tmp_path)
    write_skill(root, "read", "---\nname: read\ndescription: Read.\n---\n[Check](../../internal-skills/check/SKILL.md)")
    package = write_skill_with_words(root, "check", words).parent
    (root / "internal-skills").mkdir()
    package.rename(root / "internal-skills/check")

    result = run_check(root, fake_home)

    assert table_row(result.stdout, "Skill count") == "| Skill count (excl. synced/) | 2 | 128 | OK |"
    assert table_row(result.stdout, "Model-invocable skill count") == "| Model-invocable skill count | 1 | 90 | OK |"
    assert table_row(result.stdout, "Combined instruction load") == "| Combined instruction load | 2 | 512 | OK |"
    assert result.returncode == exit_code, result
    if exit_code:
        assert "check: words=2049(>2048)" in result.stdout


def test_over_budget_internal_references_are_reported_once(tmp_path, fake_home):
    root = new_fixture(tmp_path)
    write_skill(root, "read", "---\nname: read\ndescription: Read.\n---\n[Check](../../internal-skills/check/SKILL.md)")
    write(
        root, "internal-skills/check/SKILL.md",
        "---\nname: check\ndescription: Check.\n---\n[Guide](references/guide.md)",
    )
    write(root, "internal-skills/check/references/guide.md", "## Guide\n" + words_line(11) * 93)

    result = run_check(root, fake_home)

    assert result.returncode == 1, result
    assert result.stdout.count("check/references/guide.md: words=1025(>1024)") == 1
