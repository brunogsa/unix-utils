import importlib
from pathlib import Path

import pytest


@pytest.fixture
def tasklist(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("codex_tasklist")


@pytest.mark.parametrize(
    "prerequisite",
    [
        pytest.param("", id="missing prerequisite"),
        pytest.param("### 2. [#17][Task] Provision\n**Status**: pending\n", id="pending prerequisite"),
        pytest.param("### 2. [#17][Task] Provision\n**Status**: deferred\n", id="unknown-status prerequisite"),
        pytest.param("### 2. [#17][Task] Provision\n**Blocked by**: #11\n", id="dependency cycle"),
    ],
)
def test_tasklist_renders_lock_until_all_prerequisites_complete(tasklist, prerequisite):
    dependent = "### 1. [#11][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #3, #17\n\n"
    completed = "### ✓ 3. [Task] Build\n**Status**: completed\n\n"

    rows = tasklist.tasklist_preview_rows(dependent + completed + prerequisite)

    assert "🔒11" in rows[0]


def test_tasklist_parses_and_navigates_a_locked_heading(tasklist):
    markdown = (
        "# Tasklist\n\n"
        "### 🔒 1. [Task] Deploy\n\n**Blocked by**: #14\n\n"
    )

    assert tasklist.tasklist_preview_rows(markdown)[1] == "🔒 1. [Task] Deploy"
    assert tasklist.first_task_line(markdown) == 3


def test_tasklist_uses_prerequisite_state_over_an_old_lock_marker(tasklist):
    markdown = (
        "### 🔒 1. [Task] Deploy\n**Blocked by**: #14, #8\n\n"
        "### ✓ 2. [#14][Task] Provision\n**Status**: completed\n\n"
        "### ✓ 8. [Task] Prepare artifacts\n**Status**: done\n"
    )

    assert tasklist.tasklist_preview_rows(markdown)[1] == "◻ 1. [Task] Deploy"


def test_tasklist_ignores_a_dependency_example_in_the_description(tasklist):
    markdown = "### 1. [Task] Document the format\n\nUsage example\n\n**Blocked by**: #17\n"

    assert tasklist.tasklist_preview_rows(markdown)[1] == "◻ 1. [Task] Document the format"


def test_tasklist_lists_unblocked_work_then_dependency_layers(tasklist):
    markdown = (
        "### 🔒 1. [#11][Task] Deploy\n**Blocked by**: #12\n\n"
        "### 🔒 2. [#12][Task] Stage\n**Blocked by**: #14\n\n"
        "### ◼ 3. [#13][Task] Monitor previous deploy\n**Status**: in_progress\n\n"
        "### 4. [#14][Task] Build\n"
    )

    assert tasklist.tasklist_preview_rows(markdown) == [
        "4 tasks (4 open, 0 done) · ◼ 13, 14, 🔒12, 🔒11",
        "◼ 3. [#13][Task] Monitor previous deploy",
    ]
    assert tasklist.first_task_line(markdown) == 7


@pytest.mark.parametrize(
    "unavailable",
    [
        pytest.param("", id="missing"),
        pytest.param("### 5. [#77][Task] Provision\n**Status**: deferred\n", id="unknown status"),
        pytest.param("### 5. [#77][Task] Provision\n**Blocked by**: #1\n", id="cycle"),
    ],
)
def test_tasklist_lists_unschedulable_work_after_the_runnable_chain(tasklist, unavailable):
    markdown = (
        "### 🔒 1. [Task] Verify infrastructure\n**Status**: in_progress\n**Blocked by**: #77\n\n"
        "### 🔒 2. [Task] Verify deployment\n**Blocked by**: #1\n\n"
        "### 🔒 3. [Task] Run local verification\n**Blocked by**: #4\n\n"
        "### 4. [Task] Build\n\n"
    ) + unavailable

    rows = tasklist.tasklist_preview_rows(markdown)

    assert rows[0].partition(" · ")[2].removesuffix(" …") == "4, 🔒3, 🔒1, 🔒2"
    assert rows[1] == "◻ 4. [Task] Build"
    assert tasklist.first_task_line(markdown) == 11


def test_tasklist_counts_a_canceled_task_as_done(tasklist):
    markdown = (
        "### ✓ 1. [#1][Spike] Try the fcntl lock\n\n**Status**: canceled\n\n"
        "### 2. [#2][Task] Write the CLI\n"
    )

    assert tasklist.tasklist_preview_rows(markdown)[0] == "2 tasks (1 open, 1 done) · 2"


def test_tasklist_releases_a_dependent_once_its_prerequisite_is_canceled(tasklist):
    markdown = (
        "### 🔒 1. [#11][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #17\n\n"
        "### ✓ 2. [#17][Task] Provision\n\n**Status**: canceled\n"
    )

    assert tasklist.tasklist_preview_rows(markdown)[1] == "◻ 1. [#11][Task] Deploy"


def test_writer_creates_the_first_canonical_entry_with_id_1(tasklist):
    markdown, new_id = tasklist.add_task(
        "",
        tasklist.NewTask(
            category="Harness",
            priority="Important",
            title="Own the tasklist format",
            completion="the CLI writes every entry",
        ),
    )

    assert new_id == "1"
    assert markdown == (
        "<!-- tasklist last-id: 1 -->\n\n"
        "### 1. [#1][Harness][Important] Own the tasklist format\n\n"
        "**Status**: pending\n\n"
        "Completion: the CLI writes every entry\n"
    )


def test_writer_appends_a_new_task_after_the_highest_id_locked_behind_its_open_prerequisite(tasklist):
    markdown = (
        "# Tasklist\n\n"
        "### 3. [#3][Task] Build the parser\n\n**Status**: completed\n\n"
        "### 7. [#7][Task] Write the CLI\n\n**Status**: pending\n"
    )

    updated, new_id = tasklist.add_task(markdown, tasklist.NewTask(category="Task", title="Deploy", blocked_by=["7"]))

    assert new_id == "8"
    assert updated.endswith(
        "### 7. [#7][Task] Write the CLI\n\n**Status**: pending\n\n"
        "### 🔒 8. [#8][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #7\n"
    )


def test_writer_never_reuses_the_id_of_a_dropped_highest_task(tasklist):
    markdown, _ = tasklist.add_task("", tasklist.NewTask(category="Task", title="Build"))
    markdown, _ = tasklist.add_task(markdown, tasklist.NewTask(category="Task", title="Deploy"))
    markdown = tasklist.drop_task(markdown, "2")

    _, new_id = tasklist.add_task(markdown, tasklist.NewTask(category="Task", title="Monitor"))

    assert new_id == "3"


def test_writer_drop_deletes_the_entry_and_removes_its_id_from_every_blocked_by(tasklist):
    markdown = (
        "<!-- tasklist last-id: 3 -->\n\n"
        "### 1. [#1][Task] Build\n\n**Status**: pending\n\n"
        "### 🔒 2. [#2][Task] Stage\n\n**Status**: pending\n\n**Blocked by**: #1\n\n"
        "### 🔒 3. [#3][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #1, #2\n\n"
        "Completion: production serves the build\n"
    )

    assert tasklist.drop_task(markdown, "1") == (
        "<!-- tasklist last-id: 3 -->\n\n"
        "### 2. [#2][Task] Stage\n\n**Status**: pending\n\n"
        "### 🔒 3. [#3][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #2\n\n"
        "Completion: production serves the build\n"
    )


@pytest.mark.parametrize(
    ("status", "mark"),
    [
        pytest.param("in_progress", "◼ ", id="start"),
        pytest.param("completed", "✓ ", id="done"),
        pytest.param("canceled", "✓ ", id="cancel"),
        pytest.param("pending", "", id="reopen"),
    ],
)
def test_writer_status_change_rewrites_the_status_line_and_heading_mark(tasklist, status, mark):
    markdown = "### ◼ 1. [#1][Task] Build\n\n**Status**: in_progress\n"

    assert tasklist.set_status(markdown, "1", status) == (
        f"### {mark}1. [#1][Task] Build\n\n**Status**: {status}\n"
    )


@pytest.mark.parametrize("status", ["completed", "canceled"])
def test_writer_unlocks_a_dependent_when_its_prerequisite_is_completed_or_canceled(tasklist, status):
    markdown = (
        "### 1. [#1][Task] Build\n\n**Status**: pending\n\n"
        "### 🔒 2. [#2][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #1\n"
    )

    assert tasklist.set_status(markdown, "1", status).endswith(
        "### 2. [#2][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #1\n"
    )


def test_writer_blocked_by_locks_the_task_until_its_prerequisites_finish(tasklist):
    markdown = (
        "### 1. [#1][Task] Build\n\n**Status**: pending\n\n"
        "### 2. [#2][Task] Stage\n\n**Status**: completed\n\n"
        "### 3. [#3][Task] Deploy\n\n**Status**: pending\n\nCompletion: production serves it\n"
    )

    assert tasklist.set_blocked_by(markdown, "3", ["2", "1"]).endswith(
        "### 🔒 3. [#3][Task] Deploy\n\n**Status**: pending\n\n**Blocked by**: #1, #2\n\n"
        "Completion: production serves it\n"
    )


@pytest.mark.parametrize(
    "prerequisites",
    [pytest.param(["9"], id="unknown prerequisite"), pytest.param(["1"], id="itself")],
)
def test_writer_rejects_a_prerequisite_that_is_not_another_task(tasklist, prerequisites):
    markdown = "### 1. [#1][Task] Build\n\n**Status**: pending\n"

    with pytest.raises(tasklist.TasklistError):
        tasklist.set_blocked_by(markdown, "1", prerequisites)


def test_writer_edit_title_keeps_the_id_category_and_priority(tasklist):
    markdown = "### ◼ 4. [#4][Scout][Nit] Fix retry wording\n\n**Status**: in_progress\n"

    assert tasklist.edit_title(markdown, "4", "Fix the retry error wording") == (
        "### ◼ 4. [#4][Scout][Nit] Fix the retry error wording\n\n**Status**: in_progress\n"
    )


def test_writer_sync_marks_recomputes_every_stale_heading_mark_from_status_and_prerequisites(tasklist):
    markdown = (
        "### 🔒 1. [#1][Task] Build\n\n**Status**: completed\n\n"
        "### ✓ 2. [#2][Task] Stage\n\n**Status**: pending\n\n**Blocked by**: #1\n\n"
        "### 3. [#3][Task] Deploy\n\n**Status**: in_progress\n\n"
        "### 4. [#4][Task] Monitor\n\n**Status**: pending\n\n**Blocked by**: #2\n"
    )

    assert tasklist.sync_marks(markdown) == (
        "### ✓ 1. [#1][Task] Build\n\n**Status**: completed\n\n"
        "### 2. [#2][Task] Stage\n\n**Status**: pending\n\n**Blocked by**: #1\n\n"
        "### ◼ 3. [#3][Task] Deploy\n\n**Status**: in_progress\n\n"
        "### 🔒 4. [#4][Task] Monitor\n\n**Status**: pending\n\n**Blocked by**: #2\n"
    )


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda module, markdown: module.set_status(markdown, "9", "completed"), id="status"),
        pytest.param(lambda module, markdown: module.drop_task(markdown, "9"), id="drop"),
        pytest.param(lambda module, markdown: module.edit_title(markdown, "9", "Renamed"), id="edit"),
        pytest.param(lambda module, markdown: module.set_blocked_by(markdown, "9", ["1"]), id="block"),
    ],
)
def test_writer_rejects_a_change_to_a_task_id_not_in_the_tasklist(tasklist, change):
    with pytest.raises(tasklist.TasklistError, match="#9"):
        change(tasklist, "### 1. [#1][Task] Build\n\n**Status**: pending\n")


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"title": "Build\n### 2. [#2][Task] Injected"}, id="title"),
        pytest.param({"title": "Build", "completion": "first line\nsecond line"}, id="completion"),
    ],
)
def test_writer_rejects_text_that_spans_more_than_one_line(tasklist, fields):
    with pytest.raises(tasklist.TasklistError):
        tasklist.add_task("", tasklist.NewTask(category="Task", **fields))


def test_validate_accepts_a_canonical_tasklist(tasklist):
    markdown = (
        "<!-- tasklist last-id: 3 -->\n\n"
        "### ✓ 1. [#1][Task] Build\n\n**Status**: completed\n\n"
        "### ◼ 2. [#2][Task] Stage\n\n**Status**: in_progress\n\n"
        "### 🔒 3. [#3][Harness][Important] Deploy\n\n**Status**: pending\n\n**Blocked by**: #2\n\n"
        "Completion: production serves the build\n"
    )

    assert tasklist.validate(markdown) == []


@pytest.mark.parametrize(
    ("markdown", "problems"),
    [
        pytest.param(
            "# Create PR headings gate\n\n- [x] Pin comparison.\n- [ ] Merge and verify.\n",
            ["no `###` task headings found"],
            id="checkbox list without headings",
        ),
        pytest.param(
            "### ✅ 1. [#1][Task] Rename the reviewer agent\n\n**Status**: completed\n",
            ["line 1: unknown heading mark '✅' (expected ✓, ◼, 🔒 or none)"],
            id="checkmark emoji heading",
        ),
        pytest.param(
            "### ◼ 1. [#1][Reminder] Address comments\n\n**Status**: complete\n",
            ["line 3: unknown status 'complete' (expected pending, in_progress, completed or canceled)"],
            id="status complete",
        ),
        pytest.param(
            "### 1. [Task] Build\n\n**Status**: pending\n",
            ["line 1: heading has no [#id]: 1. [Task] Build"],
            id="heading without id",
        ),
        pytest.param(
            "### 1. [#1][Task] Build\n\nContext first.\n\n**Status**: pending\n",
            ["line 5: **Status** is not directly below its heading"],
            id="status below the description",
        ),
        pytest.param(
            "### 2. [#2][Task] Deploy\n\n**Status**: pending\n\nCompletion: deployed\n\n**Blocked by**: #1\n",
            ["line 7: **Blocked by** is not directly below its heading or **Status** line"],
            id="blocked by below the completion",
        ),
        pytest.param(
            "### 1. [#1][Task] Build\n\n### 2. [#1][Task] Deploy\n",
            ["line 3: duplicate id #1"],
            id="duplicate id",
        ),
    ],
)
def test_validate_reports_each_entry_the_hud_would_misread(tasklist, markdown, problems):
    assert tasklist.validate(markdown) == problems


@pytest.mark.parametrize("markdown", [
    "# Tasks\n",
    "### 1. [#1][Task] Document the format\n\n<!-- tasklist last-id: 42 -->\n",
])
def test_progress_without_preamble_id_precedes_original_tasklist(tasklist, markdown):
    updated = tasklist.with_tasklist_progress(markdown)

    assert updated.startswith("<!-- tasklist progress -->\n## Progress\n")
    assert updated.endswith(f"<!-- /tasklist progress -->\n\n{markdown}")


def test_counts_only_progress_has_no_checkpoint(tasklist):
    markdown = "### 1. [#1][Task] Build\n"
    updated = tasklist.with_tasklist_progress(markdown)

    assert updated == (
        "<!-- tasklist progress -->\n## Progress\n\n"
        "**Tasks** 0 completed · 0 in progress · 1 pending · 0 canceled\n"
        "<!-- /tasklist progress -->\n\n" + markdown
    )
    assert tasklist.progress_checkpoint(updated) == ""


def test_reads_saved_checkpoint_after_the_last_id_marker(tasklist):
    markdown = "<!-- tasklist last-id: 1 -->\n\n### 1. [#1][Task] Build\n"
    checkpoint = tasklist.format_progress_checkpoint(done="Parser passed", remaining="Publish", next_action="Upload")
    updated = tasklist.with_tasklist_progress(markdown, checkpoint=checkpoint)

    assert tasklist.progress_checkpoint(updated) == (
        "## Progress\n\n**Tasks** 0 completed · 0 in progress · 1 pending · 0 canceled\n\n"
        "**Verified** Parser passed\n\n**Remaining** Publish\n\n**Next** Upload"
    )


def test_no_progress_block_has_no_checkpoint(tasklist):
    assert tasklist.progress_checkpoint("### 1. [#1][Task] Build\n") == ""
