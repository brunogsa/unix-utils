"""Apply a captured edit to the same pending review and verify its body."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


HARNESS = Path(__file__).resolve().parents[3]
SNAPSHOT_HELPER = HARNESS / "scripts" / "pin-pr-snapshot.py"
snapshot_helpers = runpy.run_path(str(SNAPSHOT_HELPER))
pr_endpoint = snapshot_helpers["pr_endpoint"]
full_sha = snapshot_helpers["full_sha"]
format_problems = runpy.run_path(
    str(HARNESS / "tools" / "doc-format" / "review-markdown.py")
)["format_problems"]
LOCK_ROOT = Path("/tmp")
COMMENT_NODES = """
query PendingReviewComments($ids: [ID!]!) {
  nodes(ids: $ids) {
    ... on PullRequestReviewComment {
      id fullDatabaseId body state viewerDidAuthor viewerCanUpdate viewerCanDelete
      pullRequestReview { id }
      pullRequest { number repository { nameWithOwner } }
      replyTo { fullDatabaseId }
    }
  }
}
"""
DELETE_COMMENT = """
mutation RemovePendingReviewComment($input: DeletePullRequestReviewCommentInput!) {
  deletePullRequestReviewComment(input: $input) { clientMutationId }
}
"""
UPDATE_COMMENT = """
mutation RevisePendingReviewComment($input: UpdatePullRequestReviewCommentInput!) {
  updatePullRequestReviewComment(input: $input) { pullRequestReviewComment { id } }
}
"""


def github(*args, payload=None):
    command = [snapshot_helpers["executable"]("gh"), "api", *args]
    if payload is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(command, input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, check=True, timeout=60)
    return json.loads(result.stdout) if result.stdout.strip() else None


def positive_id(value):
    if type(value) is not int or value <= 0:
        raise ValueError("expected a positive database ID")
    return value


def graphql(query, **variables):
    response = github("graphql", payload={"query": query, "variables": variables})
    if not response or response.get("errors"):
        raise ValueError("GitHub GraphQL could not verify the pending review operation")
    return response["data"]


@contextmanager
def draft_lock(snapshot):
    repository, number = snapshot["repository"], snapshot["number"]
    pr_endpoint(repository, number)
    lock = LOCK_ROOT / f"pr-review-lock-{repository.replace('/', '-')}-{number}.d"
    lock.mkdir(mode=0o700)
    acquired = lock.stat()
    try:
        yield
    finally:
        if lock.exists() and os.path.samestat(acquired, lock.stat()):
            lock.rmdir()


def open_pr_head(*, repository, number, expected_head):
    pr = github(pr_endpoint(repository, number))
    if pr["number"] != number or pr["base"]["repo"]["full_name"].casefold() != repository.casefold():
        raise ValueError(f"GitHub returned a different pull request for {repository}#{number}")
    if pr["state"] != "open" or pr.get("merged"):
        raise ValueError(f"pull request {repository}#{number} is no longer open")
    head = full_sha(pr["head"]["sha"])
    if expected_head is not None and head != expected_head:
        raise ValueError(f"pull request {repository}#{number} head moved since confirmation")
    return head


def pending_contents(*, review_url, review_id, reviewed_sha, viewer):
    review = github(review_url)
    is_same_draft = (review["id"] == review_id and review["state"] == "PENDING"
                     and review.get("submitted_at") is None
                     and review["commit_id"] == reviewed_sha and review["user"]["id"] == viewer)
    if not is_same_draft:
        raise ValueError(f"review {review_id} is no longer the viewer's pending draft at the reviewed SHA")
    pages = github("--paginate", "--slurp", review_url + "/comments?per_page=100")
    comments = {}
    for page in pages:
        for comment in page:
            if comment["user"]["id"] == viewer and comment["pull_request_review_id"] == review_id:
                comments[comment["id"]] = comment
    return review, comments


def verified_comment(*, comment, node, review_node_id, repository, number):
    pr = node["pullRequest"]
    is_same_comment = (node["id"] == comment["node_id"] and node["state"] == "PENDING"
                       and node["viewerDidAuthor"] is True and node["body"] == comment["body"]
                       and str(node["fullDatabaseId"]) == str(comment["id"])
                       and (node["pullRequestReview"] or {}).get("id") == review_node_id
                       and pr["number"] == number and pr["repository"]["nameWithOwner"].casefold() == repository.casefold())
    if not is_same_comment:
        raise ValueError(f"GitHub could not reconfirm pending comment {comment['id']}")
    parent = node["replyTo"]
    parent_id = positive_id(int(parent["fullDatabaseId"])) if parent else None
    return {**comment, "in_reply_to_id": parent_id}


def comment_nodes(comments):
    ids = [comment["node_id"] for comment in comments]
    nodes_by_id = {}
    for index in range(0, len(ids), 100):
        nodes = graphql(COMMENT_NODES, ids=ids[index:index + 100])["nodes"]
        nodes_by_id.update((node["id"], node) for node in nodes if node and "id" in node)
    if set(nodes_by_id) != set(ids):
        raise ValueError("GitHub did not return every requested pending comment node")
    return nodes_by_id


def edit_inline_comment(*, node, desired):
    node_id = node["id"]
    if desired is None:
        if node["viewerCanDelete"] is not True:
            raise ValueError(f"GitHub does not allow deleting pending comment {node_id}")
        data = graphql(DELETE_COMMENT, input={"id": node_id, "clientMutationId": node_id})
        returned_id = data["deletePullRequestReviewComment"]["clientMutationId"]
    else:
        if node["viewerCanUpdate"] is not True:
            raise ValueError(f"GitHub does not allow updating pending comment {node_id}")
        data = graphql(UPDATE_COMMENT, input={"pullRequestReviewCommentId": node_id, "body": desired})
        returned_id = data["updatePullRequestReviewComment"]["pullRequestReviewComment"]["id"]
    if returned_id != node_id:
        raise ValueError(f"GitHub returned an edit receipt for a different pending comment than {node_id}")


def apply_request(snapshot, request):
    operation = request["operation"]
    if operation not in {"read", "revise", "remove"}:
        raise ValueError("expected read, revise or remove")
    repository, number = snapshot["repository"], snapshot["number"]
    review_id = positive_id(request["review_id"])
    review_url = f"{pr_endpoint(repository, number)}/reviews/{review_id}"
    reviewed_sha = full_sha(request.get("reviewed_sha", snapshot["head_sha"]))
    expected_head = None
    if operation != "read" or "current_head_sha" in request:
        expected_head = full_sha(request.get("current_head_sha", snapshot["head_sha"]))
    pr_scope = {"repository": repository, "number": number}
    current_head = open_pr_head(**pr_scope, expected_head=expected_head)
    viewer = github("user")["id"]
    draft_scope = {"review_url": review_url, "review_id": review_id,
                   "reviewed_sha": reviewed_sha, "viewer": viewer}
    draft = pending_contents(**draft_scope)
    if operation != "read":
        return edit_draft(request=request, draft=draft, current_head=current_head,
                          draft_scope=draft_scope, pr_scope=pr_scope)
    review, comments = draft
    nodes = comment_nodes(comments.values())
    verified = [verified_comment(comment=comment, node=nodes[comment["node_id"]],
                                 review_node_id=review["node_id"], **pr_scope)
                for comment in comments.values()]
    open_pr_head(**pr_scope, expected_head=current_head)
    return {"review": review, "comments": verified, "current_head_sha": current_head}


def edit_bodies(request):
    operation = request["operation"]
    comment_id = request.get("comment_id")
    if comment_id is None and operation == "remove":
        raise ValueError("removing a summary finding requires revising the review body")
    desired = request["expected_body"] if operation == "revise" else None
    if operation == "revise" and not isinstance(desired, str):
        raise ValueError("revision requires a replacement body")
    captured = request["marked_body"]
    if not isinstance(captured, str):
        raise ValueError("edit requires the captured draft body")
    return captured, desired


def checked_comment_node(*, comment, review_node_id, expected_parent_id, pr_scope):
    node = comment_nodes([comment])[comment["node_id"]]
    checked = verified_comment(comment=comment, node=node, review_node_id=review_node_id, **pr_scope)
    if checked["in_reply_to_id"] != expected_parent_id:
        raise ValueError(f"pending comment {comment['id']} does not match the captured parent")
    return node


def edit_draft(*, request, draft, current_head, draft_scope, pr_scope):
    captured, desired = edit_bodies(request)
    review, comments = draft
    comment_id = request.get("comment_id")
    target = review if comment_id is None else comments.get(positive_id(comment_id))
    parent_id = request.get("in_reply_to_id")
    if parent_id is not None:
        positive_id(parent_id)
    node = None
    if target is not None and comment_id is not None:
        node = checked_comment_node(comment=target, review_node_id=review["node_id"],
                                    expected_parent_id=parent_id, pr_scope=pr_scope)
    receipt = {"review_id": review["id"], "comment_id": comment_id, "body": desired}
    if body_matches(target, desired):
        return receipt
    if not body_matches(target, captured):
        raise ValueError("draft changed since capture")
    if desired is not None:
        problems = format_problems(desired, original=captured)
        if problems:
            raise ValueError("Pending review body: " + "\n".join(problems))
    open_pr_head(**pr_scope, expected_head=current_head)
    if node is None:
        github("--method", "PUT", draft_scope["review_url"], payload={"body": desired})
    else:
        edit_inline_comment(node=node, desired=desired)
    review, comments = pending_contents(**draft_scope)
    open_pr_head(**pr_scope, expected_head=current_head)
    saved = review if comment_id is None else comments.get(comment_id)
    if not body_matches(saved, desired):
        raise ValueError("pending review readback differs from the intended edit")
    return receipt


def body_matches(target, body):
    if target is None:
        return body is None
    return target["body"] == body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    try:
        snapshot = json.loads(args.snapshot.read_text())
        request = json.loads(args.request.read_text())
        with draft_lock(snapshot):
            receipt = apply_request(snapshot, request)
    except FileExistsError as error:
        print(f"review lock held: {error.filename}; retry after the holder exits "
              "or retire the abandoned lock after 30 minutes", file=sys.stderr)
        return 1
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(json.dumps(receipt, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
