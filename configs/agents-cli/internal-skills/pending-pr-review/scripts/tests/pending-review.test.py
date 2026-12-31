from pathlib import Path
import runpy

import pytest


module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "pending_review.py"))
apply_request = module["apply_request"]
SNAPSHOT = {"repository": "org/app", "number": 3, "head_sha": "a" * 40}
REQUEST = {"review_id": 7, "comment_id": 9, "marked_body": "original\nAI! revise",
           "operation": "revise", "expected_body": "reviewed"}
ADVANCED_HEAD = "b" * 40
PR_ENDPOINT = "repos/org/app/pulls/3"
REVIEW_ENDPOINT = PR_ENDPOINT + "/reviews/7"


@pytest.fixture
def draft(monkeypatch):
    review = {"id": 7, "state": "PENDING", "submitted_at": None, "user": {"id": 42},
              "node_id": "review-7", "commit_id": SNAPSHOT["head_sha"], "body": "summary"}
    comment = {"id": 9, "node_id": "comment-9", "user": {"id": 42}, "pull_request_review_id": 7,
               "body": REQUEST["marked_body"]}
    pr = {"number": 3, "state": "open", "head": {"sha": SNAPSHOT["head_sha"]},
          "base": {"repo": {"full_name": "org/app"}}}
    state = {"review": review, "comments": [comment], "writes": [], "pr": pr, "node_overrides": {}}

    def api(*args, payload=None):
        if args == ("user",):
            return {"id": 42}
        if args == (PR_ENDPOINT,):
            return pr
        if args == (REVIEW_ENDPOINT,):
            return review
        if args[:2] == ("--paginate", "--slurp"):
            return [[], state["comments"]]
        if args == ("graphql",):
            return graphql_reply(state, payload)
        if args == ("--method", "PUT", REVIEW_ENDPOINT):
            state["writes"].append(("PUT", review["id"]))
            review["body"] = payload["body"]
            return review
        raise AssertionError(f"unexpected GitHub API request {args}")

    monkeypatch.setitem(apply_request.__globals__, "github", api)
    return state


def graphql_reply(state, payload):
    query, variables = payload["query"], payload["variables"]
    if "nodes(ids:" in query:
        nodes = [comment_node(comment, state["node_overrides"]) for comment in state["comments"]
                 if comment["node_id"] in variables["ids"]]
        return {"data": {"nodes": nodes}}

    inputs = variables["input"]
    removing = "deletePullRequestReviewComment" in query
    field = "deletePullRequestReviewComment" if removing else "updatePullRequestReviewComment"
    node_id = inputs["id"] if removing else inputs["pullRequestReviewCommentId"]
    comment = next(item for item in state["comments"] if item["node_id"] == node_id)
    state["writes"].append((field, comment["id"]))
    if removing:
        state["comments"].remove(comment)
        return {"data": {field: {"clientMutationId": inputs["clientMutationId"]}}}
    comment["body"] = inputs["body"]
    return {"data": {field: {"pullRequestReviewComment": {"id": node_id}}}}


def comment_node(comment, overrides):
    parent_id = comment.get("graphql_parent_id")
    node = {"id": comment["node_id"], "fullDatabaseId": str(comment["id"]), "state": "PENDING",
            "body": comment["body"], "viewerDidAuthor": True, "viewerCanUpdate": True,
            "viewerCanDelete": True, "pullRequestReview": {"id": "review-7"},
            "pullRequest": {"number": 3, "repository": {"nameWithOwner": "org/app"}},
            "replyTo": {"fullDatabaseId": str(parent_id)} if parent_id else None}
    return {**node, **overrides}


@pytest.mark.parametrize("operation", ["revise", "remove"])
def test_should_verify_mutation_and_recover_without_second_write(operation, draft):
    request = {**REQUEST, "operation": operation}
    first = apply_request(SNAPSHOT, request)
    assert apply_request(SNAPSHOT, request) == first
    assert len(draft["writes"]) == 1
    assert draft["review"]["state"] == "PENDING"
    assert draft["writes"] == [({"revise": "updatePullRequestReviewComment",
                                "remove": "deletePullRequestReviewComment"}[operation], 9)]
    assert first["body"] == ("reviewed" if operation == "revise" else None)


@pytest.mark.parametrize("change", ["body", "submit", "owner", "head", "reviewed commit",
                                    "closed pull request", "other repository", "other pull request"])
def test_should_preserve_concurrent_edit_and_changed_review(change, draft):
    if change == "body":
        draft["comments"][0]["body"] = "fresh human edit"
    if change == "submit":
        draft["review"]["state"] = "COMMENTED"
    if change == "owner":
        draft["review"]["user"] = {"id": 18}
    if change == "head":
        draft["pr"]["head"]["sha"] = ADVANCED_HEAD
    if change == "reviewed commit":
        draft["review"]["commit_id"] = ADVANCED_HEAD
    if change == "closed pull request":
        draft["pr"]["state"] = "closed"
    if change == "other repository":
        draft["pr"]["base"]["repo"]["full_name"] = "org/other"
    if change == "other pull request":
        draft["pr"]["number"] = 6
    with pytest.raises(ValueError):
        apply_request(SNAPSHOT, REQUEST)
    assert draft["writes"] == []


def test_should_clear_summary_without_removing_review_or_inline_comments(draft):
    receipt = apply_request(SNAPSHOT, {**REQUEST, "comment_id": None,
                                       "marked_body": "summary", "expected_body": ""})
    assert receipt["body"] == ""
    assert draft["writes"] == [("PUT", 7)]
    assert draft["comments"][0]["id"] == 9


@pytest.mark.parametrize("target", ["inline", "reply", "summary"])
def test_should_hold_new_wrapped_prose_before_writing_pending_review(draft, target):
    request = {**REQUEST, "expected_body": "New text wraps across\ntwo source lines."}
    if target == "reply":
        draft["comments"][0]["graphql_parent_id"] = 8
        request["in_reply_to_id"] = 8
    if target == "summary":
        request.update(comment_id=None, marked_body=draft["review"]["body"])

    with pytest.raises(ValueError, match=r"hard-wrap on body line 2"):
        apply_request(SNAPSHOT, request)

    assert draft["writes"] == []


def test_should_preserve_an_unchanged_wrap_in_prior_pending_review_prose(draft):
    captured = "First paragraph spans\ntwo source lines.\n\nOld second paragraph."
    desired = captured.replace("Old", "New")
    draft["review"]["body"] = captured

    receipt = apply_request(SNAPSHOT, {**REQUEST, "comment_id": None,
                                       "marked_body": captured, "expected_body": desired})

    assert receipt["body"] == desired
    assert draft["writes"] == [("PUT", 7)]


def test_should_hold_an_edit_that_creates_a_wrap_by_removing_a_blank_line(draft):
    captured = "First paragraph.\n\nSecond paragraph."
    draft["review"]["body"] = captured
    request = {**REQUEST, "comment_id": None, "marked_body": captured,
               "expected_body": captured.replace("\n\n", "\n")}

    with pytest.raises(ValueError, match=r"hard-wrap on body line 2"):
        apply_request(SNAPSHOT, request)

    assert draft["writes"] == []


def test_should_hold_a_new_unformatted_json_block_before_writing_pending_review(draft):
    record = '{"requestId":"' + "a" * 128 + '"}'
    request = {**REQUEST, "expected_body": f"Example\n\n```json\n{record}\n```"}

    with pytest.raises(ValueError, match="JSON code blocks"):
        apply_request(SNAPSHOT, request)

    assert draft["writes"] == []


def test_should_preserve_an_unchanged_json_block_in_pending_review_prose(draft):
    record = '{"requestId":"' + "a" * 128 + '"}'
    captured = f"```json\n{record}\n```\n\nOld paragraph."
    desired = captured.replace("Old", "New")
    draft["review"]["body"] = captured

    receipt = apply_request(SNAPSHOT, {**REQUEST, "comment_id": None,
                                       "marked_body": captured, "expected_body": desired})

    assert receipt["body"] == desired
    assert draft["writes"] == [("PUT", 7)]


def test_should_preserve_an_unchanged_json_block_after_deleted_pending_review_prose(draft):
    record = '{"requestId":"' + "a" * 128 + '"}'
    desired = f"```json\n{record}\n```"
    captured = f"Old paragraph.\n\n{desired}"
    draft["review"]["body"] = captured

    receipt = apply_request(SNAPSHOT, {**REQUEST, "comment_id": None,
                                       "marked_body": captured, "expected_body": desired})

    assert receipt["body"] == desired
    assert draft["writes"] == [("PUT", 7)]


def test_should_hold_json_made_invalid_by_a_deletion_in_pending_review(draft):
    captured = '```json\n{\n  "record":\n  true\n}\n```'
    desired = captured.replace("  true\n", "")
    draft["review"]["body"] = captured
    request = {**REQUEST, "comment_id": None, "marked_body": captured, "expected_body": desired}

    with pytest.raises(ValueError, match=r"line 1:"):
        apply_request(SNAPSHOT, request)

    assert draft["writes"] == []


def test_should_release_lock_after_failure_without_stealing_an_active_holder(tmp_path, monkeypatch):
    lock = module["draft_lock"]
    monkeypatch.setitem(apply_request.__globals__, "LOCK_ROOT", tmp_path)
    with pytest.raises(RuntimeError), lock(SNAPSHOT):
        with pytest.raises(FileExistsError), lock(SNAPSHOT):
            pytest.fail("second holder entered")
        raise RuntimeError("simulated readback failure")
    assert list(tmp_path.iterdir()) == []


def test_should_reconcile_interrupted_readback_without_reposting(draft, monkeypatch):
    real_api = apply_request.__globals__["github"]

    def interrupted(*args, **kwargs):
        if draft["writes"] and args[:2] == ("--paginate", "--slurp"):
            raise OSError("readback connection lost")
        return real_api(*args, **kwargs)

    monkeypatch.setitem(apply_request.__globals__, "github", interrupted)
    with pytest.raises(OSError, match="connection lost"):
        apply_request(SNAPSHOT, REQUEST)
    monkeypatch.setitem(apply_request.__globals__, "github", real_api)
    assert apply_request(SNAPSHOT, REQUEST)["body"] == "reviewed"
    assert len(draft["writes"]) == 1


def test_should_read_the_original_pending_review_and_reply_after_the_pull_request_advances(draft):
    draft["pr"]["head"]["sha"] = ADVANCED_HEAD
    draft["comments"][0]["graphql_parent_id"] = 8

    receipt = apply_request(SNAPSHOT, {"operation": "read", "review_id": 7})

    assert receipt["review"]["commit_id"] == SNAPSHOT["head_sha"]
    assert receipt["current_head_sha"] == ADVANCED_HEAD
    assert [comment["in_reply_to_id"] for comment in receipt["comments"]] == [8]
    assert draft["writes"] == []


def test_should_edit_the_original_inline_finding_and_remove_its_marker_reply_on_the_reconfirmed_head(draft):
    draft["pr"]["head"]["sha"] = ADVANCED_HEAD
    reply = {**draft["comments"][0], "id": 10, "node_id": "comment-10",
             "body": "AI! revise this finding", "graphql_parent_id": 9}
    draft["comments"].append(reply)
    pinned = {**REQUEST, "current_head_sha": ADVANCED_HEAD}

    apply_request(SNAPSHOT, pinned)
    apply_request(SNAPSHOT, {**pinned, "operation": "remove", "comment_id": 10,
                             "marked_body": reply["body"], "in_reply_to_id": 9})

    assert draft["writes"] == [("updatePullRequestReviewComment", 9),
                               ("deletePullRequestReviewComment", 10)]
    assert [comment["body"] for comment in draft["comments"]] == [REQUEST["expected_body"]]


@pytest.mark.parametrize("node_changes", [
    {"body": "another edit"}, {"state": "SUBMITTED"}, {"viewerDidAuthor": False},
    {"pullRequestReview": {"id": "another-review"}},
    {"pullRequest": {"number": 5, "repository": {"nameWithOwner": "org/app"}}},
    {"replyTo": {"fullDatabaseId": "99"}}, {"viewerCanUpdate": False},
])
def test_should_hold_a_comment_when_github_cannot_reconfirm_its_body_or_draft_identity(node_changes, draft):
    draft["node_overrides"].update(node_changes)
    with pytest.raises(ValueError):
        apply_request(SNAPSHOT, REQUEST)
    assert draft["writes"] == []


def test_should_hold_a_marker_reply_when_it_belongs_to_a_different_finding(draft):
    draft["comments"][0]["graphql_parent_id"] = 8
    with pytest.raises(ValueError):
        apply_request(SNAPSHOT, {**REQUEST, "in_reply_to_id": 10})
    assert draft["writes"] == []
