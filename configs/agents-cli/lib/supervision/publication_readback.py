from dataclasses import dataclass
from email.parser import BytesHeaderParser
from email.utils import parsedate_to_datetime
import json
import re
import subprocess
import time
from urllib.parse import urlencode

from .checkpoint import CheckpointError, _unique_fields
from .decision import Action, Decision
from .effects import Create, Edit, Outcome, PullRequest, ReadStatus, Readback, Target, assess
from .recovery import require


@dataclass(frozen=True)
class Draft:
    change: Create | Edit
    title: str | None

    @property
    def endpoint(self) -> str:
        target = self.change.target
        path = f"repos/{target.repository}/pulls"
        if isinstance(self.change, Edit):
            return f"{path}/{self.change.number}"
        owner = target.repository.split("/")[0]
        query = urlencode(dict(state="all", head=f"{owner}:{target.head}", per_page=100))
        return f"{path}?{query}"


@dataclass(frozen=True)
class Observation:
    readback: Readback
    outcome: Outcome
    number: int | None


def _fresh_payload(raw: bytes) -> object:
    header, separator, body = raw.replace(b"\r\n", b"\n").partition(b"\n\n")
    status, _, fields = header.partition(b"\n")
    require(bool(separator) and status.split()[1] == b"200" and status.startswith(b"HTTP/"), "readback_failed")
    headers = BytesHeaderParser().parsebytes(fields)
    require(not headers.defects and len(headers.get_all("Date", [])) == 1, "response_date_unknown")
    require("Link" not in headers and headers.get_all("Age", ["0"]) == ["0"], "partial_or_cached_response")
    date = parsedate_to_datetime(headers["Date"])
    require(date.tzinfo is not None and abs(time.time() - date.timestamp()) <= 120, "stale_response")
    return json.loads(body.decode(), object_pairs_hook=_unique_fields)


def _get(endpoint: str) -> object:
    result = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "--include", "--method", "GET", endpoint],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2, check=True,
    )
    require(len(result.stdout) <= 8 * 1024 * 1024, "readback_too_large")
    return _fresh_payload(result.stdout)


def _pull_request(*, draft: Draft, record: dict) -> PullRequest:
    head = record["head"]
    base = record["base"]
    repository = base["repo"]["full_name"]
    require(head["repo"]["full_name"] == repository, "foreign_repository")
    require(record["draft"] is True and record["state"] == "open", "draft_unavailable")
    require(isinstance(record["body"], str), "body_unknown")
    if draft.title is not None:
        require(record["title"] == draft.title, "title_changed")
    target = Target(repository=repository, head=head["ref"], revision=head["sha"], base=base["ref"])
    return PullRequest(target=target, number=record["number"], body=record["body"])


def observe(draft: Draft) -> Observation:
    change = draft.change
    payload = _get(draft.endpoint)
    if isinstance(change, Edit):
        if not isinstance(payload, dict):
            raise CheckpointError("pull_request_unknown")
        payload = [payload]
    if not isinstance(payload, list) or len(payload) > 1:
        raise CheckpointError("ambiguous_readback")
    requests = tuple(_pull_request(draft=draft, record=item) for item in payload)
    status = ReadStatus.FOUND if requests else ReadStatus.CONFIRMED_ABSENT
    readback = Readback(target=change.target, status=status, requests=requests, number=change.number)
    decision = Decision(Action.HOLD, "readback_only")
    result = assess(intent=change, readback=readback, decision=decision)
    return Observation(readback, result.outcome, requests[0].number if requests else None)


def validate_target(data: dict) -> Target:
    target = Target(**data)
    require(bool(re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", target.repository)), "invalid_repository")
    require(not target.repository.endswith(("/.", "/..")), "invalid_repository")
    require(bool(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", target.revision)), "invalid_revision")
    for branch in (target.head, target.base):
        require(bool(branch) and branch.isprintable() and not branch.startswith("-"), "invalid_branch")
    require(target.head != target.base, "head_is_base")
    return target
