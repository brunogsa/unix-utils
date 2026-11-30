"""The learning store's readers and writers.

capture records each PR's counts and pointer under the store
lock. Each file goes to a temp file beside it, is fsynced,
then renamed, so a crash leaves the previous whole file in
place.
"""

import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import warnings
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import retention

LOCK_FILE_NAME = ".store.lock"
POINTERS_FILE_NAME = "pointers.jsonl"
LEARNING_FOLDER_NAME = "learning"
WRITE_FAILURES_FOLDER_NAME = "write-failures"
RESOLVED_REPORTED = "reported"
RESOLVED_ACKNOWLEDGED = "acknowledged"
WRITE_FAILURE_RESOLUTIONS = (RESOLVED_REPORTED, RESOLVED_ACKNOWLEDGED)

# The queue folder both writers default to, relative to the
# skills folder and absolute; the repo's .gitignore lists it.
DEFAULT_STORE_SUBFOLDER = Path("improve-from-user") / "learning-store"
DEFAULT_STORE_FOLDER = (
    Path(__file__).resolve().parent.parent / "skills" / DEFAULT_STORE_SUBFOLDER)
SECRET_FILE_NAME = "hmac-secret"
SECRET_BYTES = 32
REVIEW_SKILLS = (
    "auto-review", "pr-review", "code-review-pipeline", "quality-gate",
    "metrics-review")
FINDING_MEASURES = ("raw_findings", "confirmed_findings", "final_findings")

# The names of FINDING_MEASURES, in the same order: zip pairs
# the two by position.
FINDING_NAMES = ("raw", "confirmed", "final")

DROP_STAGES = ("bug_hunt", "confirmation", "nit_cap")


def per_skill_key(measure, skill):
    """The counts key of a per-skill measure, such as
    raw_findings_quality_gate."""
    return f"{measure}_{skill.replace('-', '_')}"


def escapes_dropped_key(stage, skill):
    """The counts key of how many escapes a drop stage let
    through for a skill."""
    return per_skill_key(f"escapes_dropped_by_{stage}", skill)


def findings_unavailable_key(skill):
    """The counts key of how many of a skill's runs have no
    readable verdict counts, so the skill's finding counts read
    unavailable."""
    return per_skill_key("findings_unavailable", skill)


def escapes_unavailable_key(skill):
    """The counts key of how many escapes no readable run of
    the skill traces while one of its runs has no readable
    verdict, so their drop stage reads unavailable."""
    return per_skill_key("escapes_dropped_unavailable", skill)


# A PR's final findings tagged Important and Recommended, summed
# over its review runs. Left out when the PR has no review run,
# or when any of its runs has no readable verdict counts, so a
# count is never a guessed zero or a partial sum.
SEVERITY_FINDING_KEYS = ("important_findings", "recommended_findings")

INJECTED_DEFECTS_KEY = "injected_defects"
INJECTED_DEFECTS_UNAVAILABLE_KEY = "injected_defects_unavailable"

# The keys of a cap row: a run's capped measures, and the
# start of the period the run falls in.
CAP_ROW_KEYS = (
    "developer_minutes", "harness_minutes", "money_usd", "period_start")

COUNT_KEYS = frozenset(
    {"escapes", "style_suggestions", "unreviewed_code_bugs", "no_review_run", "review_rounds", "applied_fixes", "merged_at", "lost", "repo", "min_author_at",
     "classifier_version", "unclassified", INJECTED_DEFECTS_KEY, INJECTED_DEFECTS_UNAVAILABLE_KEY, *CAP_ROW_KEYS, *SEVERITY_FINDING_KEYS}
    | {per_skill_key(measure, skill)
       for measure in FINDING_MEASURES for skill in REVIEW_SKILLS}
    | {key(skill) for key in (findings_unavailable_key, escapes_unavailable_key)
       for skill in REVIEW_SKILLS}
    | {escapes_dropped_key(stage, skill)
       for stage in DROP_STAGES for skill in REVIEW_SKILLS})
OPAQUE_ID_PATTERN = re.compile(r"[0-9a-f]{12}")
UTC_TIME_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")


class StoreError(Exception):
    """A store file that can't be read, parsed, written or
    committed; the message names its path."""

    def __init__(self, path, reason):
        super().__init__(f"{path}: {reason}")
        self.path = str(path)


@contextmanager
def locked(folder, *, wait=True):
    """Hold an exclusive flock on the folder's lock file and
    yield True. When wait is False and another run holds the
    lock, yield False at once without holding it."""
    mode = fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB
    with open(Path(folder) / LOCK_FILE_NAME, "a") as lock_file:
        try:
            fcntl.flock(lock_file, mode)
        except BlockingIOError:
            yield False
            return
        yield True


def replace_whole_file(path, text):
    """Write text to a temp file beside path, fsync it, then
    rename it over path, creating its missing folders first."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(
            dir=path.parent, prefix=f"{path.name}.tmp-"
        )
    except OSError as error:
        raise StoreError(path, f"cannot write: {error}") from error
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as temp_file:
            temp_file.write(text)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temp_name, path)
    except BaseException as error:
        Path(temp_name).unlink(missing_ok=True)
        if isinstance(error, OSError):
            raise StoreError(path, f"cannot write: {error}") from error
        raise


def read_text_or_empty(path):
    """Return the file's text, or "" when it does not exist."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except OSError as error:
        raise StoreError(path, f"cannot read: {error}") from error


def parse_json(path, text):
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise StoreError(path, f"cannot parse: {error}") from error


def read_counts(path):
    """Return the counts file as {id: {count key: value}}."""
    text = read_text_or_empty(path)
    counts = parse_json(path, text) if text else {}
    if not isinstance(counts, dict):
        raise StoreError(path, "cannot parse: expected a JSON object")
    return counts


def read_pointers(path):
    """Return the pointers file as {id: pointer entry}."""
    pointers = {}
    for line in read_text_or_empty(path).splitlines():
        entry = parse_json(path, line)
        if not isinstance(entry, dict) or "id" not in entry:
            raise StoreError(path, "cannot parse: expected an object with an id")
        pointers[entry["id"]] = entry
    return pointers


def is_allowed_count_value(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    return isinstance(value, str) and bool(
        UTC_TIME_PATTERN.fullmatch(value) or OPAQUE_ID_PATTERN.fullmatch(value)
    )


def check_counts(path, counts):
    """Fail unless every id is opaque and every record holds
    only fixed keys with a number, UTC time or opaque id."""
    for pr_id, record in counts.items():
        if not OPAQUE_ID_PATTERN.fullmatch(pr_id) or not isinstance(record, dict):
            raise StoreError(path, f"record {pr_id!r} is not an opaque id with a record")
        for key, value in record.items():
            if key not in COUNT_KEYS:
                raise StoreError(path, f"key {key!r} is outside the fixed set")
            if not is_allowed_count_value(value):
                raise StoreError(
                    path,
                    f"value of {key!r} is not a number, an ISO-8601 UTC time or an opaque id",
                )


def read_secret(path):
    """Return the secret id material, or None when the file
    does not exist. A file shorter than a whole secret is an
    error, so a half-written secret never keys an id."""
    try:
        secret = Path(path).read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StoreError(path, f"cannot read: {error}") from error
    if len(secret) < SECRET_BYTES:
        raise StoreError(
            path, f"secret holds {len(secret)} bytes, fewer than the {SECRET_BYTES} it needs"
        )
    return secret


def create_secret(path):
    """Write a random secret to a temp file beside path, fsync
    it, then link it into place, so path never holds a partial
    secret. When another run linked first, read that one."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.tmp-")
    except OSError as error:
        raise StoreError(path, f"cannot write: {error}") from error
    try:
        with os.fdopen(descriptor, "wb") as temp_file:
            temp_file.write(secrets.token_bytes(SECRET_BYTES))
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.link(temp_name, path)
    except FileExistsError:
        pass
    except OSError as error:
        raise StoreError(path, f"cannot write: {error}") from error
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return read_secret(path)


def secret_for_store(path, *, has_records):
    """Return the secret id material. A missing secret is
    created only for a store with no records, since a new one
    would start a new id space beside the existing ids."""
    secret = read_secret(path)
    if secret is not None:
        return secret
    if has_records:
        raise StoreError(
            path, "secret id material is missing while records exist; restore it"
        )
    return create_secret(path)


def id_for_pr(pr_url, secret):
    """12 hex characters of an HMAC-SHA256 of the URL, keyed by
    the secret id material."""
    digest = hmac.new(secret, pr_url.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:12]


def append_or_warn(pr, pr_id, learning_folder, now):
    """Append the PR's learning records; when that fails, warn
    with the PR's opaque id and carry on."""
    try:
        append_learning_records(pr, learning_folder, now=now)
    except StoreError as error:
        warnings.warn(
            f"learning record of escape {pr_id} not appended "
            f"and never retried: {error}",
            RuntimeWarning, stacklevel=2)


def capture(*, counts_path, pointers_folder, prs, learning_folder=None, now=None):
    """Record each PR's counts under its id in the counts file
    at counts_path (committed) and its URL in the pointers file
    in pointers_folder (gitignored, holds the store lock too).

    A PR already counted keeps its stored record, and a PR
    already pointed at keeps its pointer entry, so a re-capture
    after a crash between the two file replacements loses
    nothing the first run saved.

    A PR not yet counted also has each of its learning records
    appended to the day files in learning_folder, so a crash
    before the counts file is replaced re-appends them on the
    next capture, and equal proof keys count as one learning.

    An append that raises StoreError does not stop the capture:
    the PR's counts are still written, so no later capture
    retries the append, and a RuntimeWarning names the PR's
    opaque id."""
    counts_path = Path(counts_path)
    pointers_folder = Path(pointers_folder)
    learning_folder = learning_folder or pointers_folder / LEARNING_FOLDER_NAME
    pointers_path = pointers_folder / POINTERS_FILE_NAME
    with locked(pointers_folder, wait=False) as is_lock_held:
        if not is_lock_held:
            return False
        counts = read_counts(counts_path)
        pointers = read_pointers(pointers_path)
        secret = secret_for_store(
            pointers_folder / SECRET_FILE_NAME, has_records=bool(counts or pointers))
        for pr in prs:
            pr_id = id_for_pr(pr["pr_url"], secret)
            if pr_id not in counts:
                append_or_warn(pr, pr_id, learning_folder, now)
            counts.setdefault(pr_id, pr["counts"])
            pointers.setdefault(pr_id, {"id": pr_id, "pr_url": pr["pr_url"]})
        check_counts(counts_path, counts)
        replace_files(
            pointers_path=pointers_path,
            pointers_text="".join(
                json.dumps(pointers[key]) + "\n" for key in sorted(pointers)
            ),
            counts_path=counts_path,
            counts_text=json.dumps(counts, sort_keys=True) + "\n",
        )
    return True


def append_record(folder, record, *, now=None):
    """Append record as one JSON line to the day file named for
    the UTC day of now (default: the current time). An exclusive
    flock on the day file keeps concurrent appends whole. A
    line a crash left without its newline is ended first, so
    the new record starts its own line."""
    now = now or datetime.now(timezone.utc)
    day_file = Path(folder) / f"{now.astimezone(timezone.utc):%Y-%m-%d}.jsonl"
    line = (json.dumps(record) + "\n").encode("utf-8")
    try:
        day_file.parent.mkdir(parents=True, exist_ok=True)
        with open(day_file, "a+b") as store_file:
            fcntl.flock(store_file, fcntl.LOCK_EX)
            if ends_mid_line(store_file):
                line = b"\n" + line
            store_file.write(line)
            store_file.flush()
            os.fsync(store_file.fileno())
    except OSError as error:
        raise StoreError(day_file, f"cannot write: {error}") from error


def record_write_failure(folder, record, reason, *, now=None):
    """Leave one mark beside the day files for a record whose
    append failed, so every later batch run reads completeness
    failed until the mark is resolved. The mark sits in its
    own subfolder, one file per failure."""
    now = now or datetime.now(timezone.utc)
    mark_folder = Path(folder) / WRITE_FAILURES_FOLDER_NAME
    mark = {
        "failed_at": f"{now.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
        "finding_id": record.get("finding_id"),
        "pr_url": record.get("pr") or record.get("pr_url"),
        "reason": str(reason),
        "resolved": None,
    }
    try:
        mark_folder.mkdir(parents=True, exist_ok=True)
        replace_whole_file(
            mark_folder / f"{now:%Y%m%dT%H%M%S%f}-{secrets.token_hex(4)}.json",
            json.dumps(mark))
    except OSError as error:
        raise StoreError(mark_folder, f"cannot write: {error}") from error


def read_write_failures(folder):
    """(path, mark) of each failure mark under the folder."""
    marks = []
    for path in sorted((Path(folder) / WRITE_FAILURES_FOLDER_NAME).glob("*.json")):
        marks.append((path, parse_json(path, read_text_or_empty(path))))
    return marks


def resolve_write_failures(folder, resolution, *, pr_url=None):
    """Mark each unresolved failure as resolved by resolution:
    RESOLVED_REPORTED when a run covering the failure's PR
    reported its finding, or RESOLVED_ACKNOWLEDGED when the
    developer accepts the failure. Any other value raises
    ValueError before a mark changes. With pr_url, only that
    PR's failures; without it, every one."""
    if resolution not in WRITE_FAILURE_RESOLUTIONS:
        raise ValueError(
            f"resolution must be one of {WRITE_FAILURE_RESOLUTIONS}; "
            f"got {resolution!r}")
    for path, mark in read_write_failures(folder):
        covers = pr_url is None or mark.get("pr_url") == pr_url
        if mark.get("resolved") is None and covers:
            replace_whole_file(path, json.dumps({**mark, "resolved": resolution}))


def unresolved_write_failures(folder):
    """The marks of the capture writes no run has reported and
    the developer has not acknowledged."""
    return [mark for _, mark in read_write_failures(folder)
            if mark.get("resolved") is None]


def ends_mid_line(store_file):
    """True when the open file is non-empty and its last byte
    is not a newline."""
    size = store_file.seek(0, os.SEEK_END)
    if size == 0:
        return False
    store_file.seek(size - 1)
    return store_file.read(1) != b"\n"


def read_learning_records(path):
    """Return the day file's records; a line that is not one
    JSON record is an error naming the file path and line."""
    records = []
    for number, line in enumerate(read_text_or_empty(path).splitlines(), 1):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise StoreError(path, f"line {number}: cannot parse: {error}") from error
    return records


def append_learning_records(pr, learning_folder, *, now):
    """Append each learning record the PR carries to the day
    file of now. A record that names no capture time gets now,
    in UTC, so a batch run can place it in its window."""
    now = now or datetime.now(timezone.utc)
    captured_at = f"{now.astimezone(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
    for record in pr.get("learnings", []):
        append_record(
            learning_folder, {"captured_at": captured_at, **record},
            now=now)


def prune_day_files(folder, *, now=None):
    """Delete each day file older than the retention period and
    return the (path, OSError) of each delete that failed.
    retention.prune_older_than does the deleting, by mtime."""
    return retention.prune_older_than(folder, now=now)


def replace_files(*, pointers_path, pointers_text, counts_path, counts_text):
    """Replace the pointers file, then the counts file; the
    caller holds the store lock."""
    replace_whole_file(pointers_path, pointers_text)
    replace_whole_file(counts_path, counts_text)


def replace_locked(*, pointers_path, pointers_text, counts_path, counts_text):
    """Replace the pointers file, then the counts file, under
    the store lock, waiting for it when another run holds it."""
    with locked(Path(pointers_path).parent):
        replace_files(
            pointers_path=pointers_path,
            pointers_text=pointers_text,
            counts_path=counts_path,
            counts_text=counts_text,
        )
