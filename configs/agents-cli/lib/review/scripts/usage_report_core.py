# usage_report_core - Pricing, repo classification and the
# transcript-record primitives that claude-usage-report.py and
# its sibling modules share.
#
# Split out of claude-usage-report.py, which re-exports every
# public name here, so callers keep importing them from that
# script.
#
# Nothing in this module reads TRANSCRIPTS_ROOT or the snapshot
# directory: those stay in the script, where the tests patch
# them.

import importlib.util
import json
import os
import re
import sys
from datetime import datetime


def _load_ledger():
    """delivered-work-ledger.py as a module, imported by file
    path.

    Its filename has dashes, so it is not importable as a
    module name and needs the spec dance below.

    Failing loudly beats defaulting: a silent fallback list
    would drift from the ledger's, and the two would then
    disagree about which spend has a PR denominator at all.
    """
    path = os.path.join(os.path.dirname(os.path.realpath(__file__)),
                        "delivered-work-ledger.py")
    spec = importlib.util.spec_from_file_location("delivered_work_ledger", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the ledger from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TOKEN_KINDS = ("input", "output", "cache_read", "cache_write_5m", "cache_write_1h")

# Read from the ledger rather than restated here, so the
# spend split and the delivered-work denominator can never
# disagree about which repos count as tooling.
_LEDGER = _load_ledger()
PERSONAL_ENV = _LEDGER.PERSONAL_ENV

# Reused so both committed files hide a work name the same
# way, rather than two hash schemes drifting apart.
work_placeholder = _LEDGER.work_placeholder
PERSONAL_REPOS = _LEDGER.PERSONAL_REPOS

REPO_CLASSES = ("work", "tooling")

# The literal record Claude Code writes when the user presses
# Escape mid-turn.
INTERRUPT_SENTINEL = "[Request interrupted by user"

# Slash-command invocations land in user records as
# <command-name>/x</command-name>;
# plugin skills can carry a colon (plugin:skill).
COMMAND_NAME_RE = re.compile(r"<command-name>/?([\w:-]+)</command-name>")

# Built-in commands are told apart structurally: the record
# after theirs carries <local-command-stdout>.
# These built-ins emit no stdout record, so the structural
# filter can't catch them - exclude by name.
BUILTIN_SILENT_COMMANDS = {"clear", "compact", "login", "logout"}

# A/B experiment markers a skill prints into chat (e.g.
# pr-review's review-isolation experiment), landing verbatim in
# assistant text blocks:
#
# - [ABTest] experiment=review-isolation arm=A pr=123
# - [ABTest] experiment=review-isolation arm=B pr=124
#   override=manual.
#
# experiment/arm are opaque tokens - the parser never hardcodes
# a slug or arm name, so any future experiment using this shape
# parses for free.
AB_MARKER_RE = re.compile(
    r"\[ABTest\] experiment=(\S+) arm=(\S+) pr=(\d+)(?: override=(manual))?")

# Anthropic LIST prices, $/MTok - verified 2026-07-27 against
# platform.claude.com/docs/en/about-claude/pricing.
# (input, output, cache_read); cache write = input x1.25 (5m
# TTL) / x2 (1h TTL).
#
# Keyed by EXACT model, not by family.
# Family-level pricing was wrong in two directions at once:
# Sonnet 5 bills below its family during its intro window, and
# Opus bills DOUBLE its family under fast mode.
#
# Both are handled below.
#
# The generic family bucket survives only as the fallback for a
# model released after this table was written - a new model
# prices at its family's rate rather than crashing, and shows up
# in by_family so the omission is visible.
FAMILY_PRICES = {
    "fable": (10.0, 50.0, 1.00),
    "opus": (5.0, 25.0, 0.50),
    "sonnet": (3.0, 15.0, 0.30),
    "haiku": (1.0, 5.0, 0.10),
}
MODEL_PRICES = {
    "claude-fable-5": (10.0, 50.0, 1.00),
    "claude-mythos-5": (10.0, 50.0, 1.00),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 0.50),
    "claude-opus-4-7": (5.0, 25.0, 0.50),
    "claude-opus-4-6": (5.0, 25.0, 0.50),
    "claude-opus-4-5": (5.0, 25.0, 0.50),
    "claude-sonnet-5": (3.0, 15.0, 0.30),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30),
    "claude-sonnet-4-5": (3.0, 15.0, 0.30),
    "claude-haiku-4-5": (1.0, 5.0, 0.10),
}

# Sonnet 5 launched on an introductory rate.
#
# It is a real discount on real days already in the snapshot
# series, so pricing those days at the post-intro rate
# overstates them by 50% - the largest single model in this
# workload.
SONNET_5_INTRO_PRICES = (2.0, 10.0, 0.20)
SONNET_5_INTRO_LAST_DAY = "2026-08-31"

# Fast mode bills Opus 5 / Opus 4.8 at double list.
# Nothing in the token counts reveals it; only usage.speed does,
# so a fast-mode day would silently read as a standard-mode day
# at half the true cost.
FAST_MODE_PRICES = (10.0, 50.0, 1.00)
FAST_MODE_MODELS = {"claude-opus-5", "claude-opus-4-8"}

# Model ids carry an optional release-date suffix
# (claude-haiku-4-5-20251001).
MODEL_DATE_SUFFIX_RE = re.compile(r"-\d{8}$")


def model_key(model):
    """Model id stripped of its release-date suffix, for price
    lookup."""
    return MODEL_DATE_SUFFIX_RE.sub("", (model or "").strip().lower())


def price_family(model):
    m = (model or "").lower()
    if "fable" in m or "mythos" in m:
        return "fable"
    for family in ("opus", "sonnet", "haiku"):
        if family in m:
            return family
    return "sonnet"


def message_rates(model, day, speed):
    """(input, output, cache_read) $/MTok for one message,
    given its day and speed."""
    key = model_key(model)
    if speed == "fast" and key in FAST_MODE_MODELS:
        return FAST_MODE_PRICES
    if key == "claude-sonnet-5" and day and day <= SONNET_5_INTRO_LAST_DAY:
        return SONNET_5_INTRO_PRICES
    return MODEL_PRICES.get(key) or FAMILY_PRICES[price_family(model)]


def billing_id(record, message):
    """The key identifying ONE billed API response, or None when
    unidentifiable.

    `uuid` cannot serve here: it is unique per transcript LINE,
    and one response writes one line per content block.
    `message.id` is the API's own response id, and `requestId`
    disambiguates the retry case where a response is
    re-delivered under a fresh request. A record missing either
    is counted rather than dropped - over-counting a rare
    malformed record beats silently deleting real spend.
    """
    message_id = message.get("id")
    request_id = record.get("requestId")
    if not message_id or not request_id:
        return None
    return (message_id, request_id)


def cache_writes(usage):
    """(5m, 1h) cache-write token counts of one usage record.

    The `cache_creation` breakdown is authoritative, not the
    flat `cache_creation_input_tokens` beside it, which a
    minority of records zero out while the breakdown keeps the
    real figure.

    Those records carry every flat field at 0 and an
    `iterations` entry of type `message` holding the true
    usage, so trusting the flat total drops their cache writes
    entirely.

    Reading the breakdown instead reconciles cache_write to
    0.0000% against ccusage on all 28 retained days (measured
    2026-08-09). Trusting the flat total left 4 of them
    drifting up to 2.5%, in BOTH directions - the sign varies
    because some records zero the total while others carry one
    the breakdown no longer matches.

    The split also decides price, not just the count: the two
    TTLs bill at 1.25x and 2x input.
    """
    breakdown = usage.get("cache_creation") or {}
    write_5m = breakdown.get("ephemeral_5m_input_tokens", 0) or 0
    write_1h = breakdown.get("ephemeral_1h_input_tokens", 0) or 0
    if write_5m or write_1h:
        return write_5m, write_1h

    # No breakdown at all - older records predate the field, and
    # Claude Code writes to the 1h cache.
    return 0, usage.get("cache_creation_input_tokens", 0) or 0


def message_cost(model, usage, day=None):
    """Dollar cost of one API message at list prices, split by
    cache-write TTL."""
    p = message_rates(model, day, usage.get("speed"))
    input_tokens = usage.get("input_tokens", 0) or 0
    output_tokens = usage.get("output_tokens", 0) or 0
    cache_read = usage.get("cache_read_input_tokens", 0) or 0
    write_5m, write_1h = cache_writes(usage)
    return (
        input_tokens * p[0]
        + output_tokens * p[1]
        + cache_read * p[2]
        + write_5m * p[0] * 1.25
        + write_1h * p[0] * 2.0
    ) / 1e6


def repo_class(cwd):
    """Which half of the ledger a record's working directory
    belongs to.

    Everything outside the five personal-env repos counts as
    work, mirroring delivered-work-ledger.py's find_repos(),
    which discovers work repos as exactly that complement.
    Matching its rule is what lets work spend divide by the
    merged-PR count that same ledger produces.

    A missing cwd counts as work too: it can only under-report
    the tooling side, and a third "unknown" class would need a
    denominator nothing emits.
    """
    for part in (cwd or "").split("/"):
        if part in PERSONAL_ENV:
            return "tooling"
    return "work"


def parse_ts(iso_timestamp):
    """ISO-8601 timestamp string -> epoch seconds, or None on
    absent/malformed."""
    if not iso_timestamp:
        return None
    try:
        return datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def local_day(epoch):
    """Epoch seconds -> 'YYYY-MM-DD' in the machine's LOCAL
    timezone.

    Transcripts timestamp in UTC ('...Z'), so slicing the raw
    string buckets by UTC day. For any user not on UTC that
    misfiles the tail of each local evening into the next day
    - measured at 44.2% of priced records at UTC-3.
    """
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d")


def parse_json_lines(lines):
    """Every line that is valid JSON, decoded; the rest are
    skipped."""
    for line in lines:
        try:
            yield json.loads(line)
        except json.JSONDecodeError:
            continue


def iter_records(path):
    try:
        with open(path, errors="replace") as fh:
            yield from parse_json_lines(fh)
    except OSError as err:
        print(f"skipping unreadable {path}: {err}", file=sys.stderr)


HUMAN_ORIGIN_KIND = "human"
HARNESS_OUTPUT_TAGS = (
    "<task-notification>",
    "<local-command-stdout>",
    "<bash-stdout>",
)


def is_harness_injected(record, content):
    """True when the harness, not the human, wrote a user
    record: a meta or compact-summary flag, a non-human origin
    kind, or a payload opening with a harness output tag."""
    if record.get("isMeta") or record.get("isCompactSummary"):
        return True
    origin = record.get("origin")
    if isinstance(origin, dict) and origin.get("kind") != HUMAN_ORIGIN_KIND:
        return True
    return first_text(content).lstrip().startswith(HARNESS_OUTPUT_TAGS)


def is_human_message(record, content):
    """True when a user record is a typed human turn: a plain
    string or a text-block list with no tool result, that the
    harness did not inject.

    A record with no origin field still counts, since older
    transcripts and slash-command and interruption records
    carry none."""
    if is_harness_injected(record, content):
        return False
    if isinstance(content, str):
        return True
    if not isinstance(content, list):
        return False
    has_text = any(isinstance(i, dict) and i.get("type") == "text" for i in content)
    has_tool_result = any(isinstance(i, dict) and i.get("type") == "tool_result" for i in content)
    return has_text and not has_tool_result


def first_text(content):
    """First text payload of a user record: the string itself or
    its first text block."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                return item.get("text") or ""
    return ""


def iter_text_payloads(content):
    """Every text payload of a record, whether content is a
    string or a block list."""
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                yield item.get("text") or ""
