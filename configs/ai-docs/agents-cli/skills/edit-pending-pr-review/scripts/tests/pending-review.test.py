from pathlib import Path
import runpy

import pytest


module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "pending_review.py"))
apply_request = module["apply_request"]
SNAPSHOT = {"repository": "org/app", "number": 3, "head_sha": "a" * 40}
REQUEST = {"review_id": 7, "comment_id": 9, "marked_body": "original\nAI! revise",
           "operation": "revise", "expected_body": "reviewed"}


@pytest.fixture
def draft(monkeypatch):
    review = {"id": 7, "state": "PENDING", "submitted_at": None, "user": {"id": 42},
              "commit_id": SNAPSHOT["head_sha"], "body": "summary"}
    comment = {"id": 9, "user": {"id": 42}, "pull_request_review_id": 7, "body": REQUEST["marked_body"]}
    state = {"review": review, "comments": [comment], "writes": [], "moved": False}

    def api(*args, payload=None):
        if args == ("user",):
            return {"id": 42}
        if args[:2] == ("--paginate", "--slurp"):
            return [[], state["comments"]]
        if args[0] != "--method":
            return review
        state["writes"].append(args)
        if args[1] == "DELETE":
            state["comments"].clear()
        elif args[1] == "PUT":
            review["body"] = payload["body"]
        else:
            comment["body"] = payload["body"]

    def check(snapshot, fetch):
        if state["moved"]:
            raise ValueError("head moved")

    monkeypatch.setitem(apply_request.__globals__, "github", api)
    monkeypatch.setitem(apply_request.__globals__, "check_snapshot", check)
    return state


@pytest.mark.parametrize("operation", ["revise", "remove"])
def test_should_verify_mutation_and_recover_without_second_write(operation, draft):
    request = {**REQUEST, "operation": operation}
    first = apply_request(SNAPSHOT, request)
    assert apply_request(SNAPSHOT, request) == first
    assert len(draft["writes"]) == 1
    assert draft["review"]["state"] == "PENDING"
    assert draft["writes"][0][1] == {"revise": "PATCH", "remove": "DELETE"}[operation]
    assert first["body"] == ("reviewed" if operation == "revise" else None)


@pytest.mark.parametrize("change", ["body", "submit", "owner", "head"])
def test_should_preserve_concurrent_edit_and_changed_review(change, draft):
    if change == "body":
        draft["comments"][0]["body"] = "fresh human edit"
    if change == "submit":
        draft["review"]["state"] = "COMMENTED"
    if change == "owner":
        draft["review"]["user"] = {"id": 18}
    if change == "head":
        draft["moved"] = True
    with pytest.raises(ValueError):
        apply_request(SNAPSHOT, REQUEST)
    assert draft["writes"] == []


def test_should_clear_summary_without_removing_review_or_inline_comments(draft):
    receipt = apply_request(SNAPSHOT, {**REQUEST, "comment_id": None,
                                       "marked_body": "summary", "expected_body": ""})
    assert receipt["body"] == ""
    assert draft["writes"][0][1] == "PUT"
    assert draft["comments"][0]["id"] == 9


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
