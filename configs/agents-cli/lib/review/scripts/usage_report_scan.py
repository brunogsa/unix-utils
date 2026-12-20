# usage_report_scan - Reads one transcript into cost, token and
# counter stats, and links each subagent run to the Task/Agent
# call that spawned it.
#
# Split out of claude-usage-report.py, which re-exports every
# public name here, so callers keep importing them from that
# script.

import bisect
import json
import os
from collections import defaultdict, namedtuple

from usage_report_core import (
    AB_MARKER_RE, BUILTIN_SILENT_COMMANDS, COMMAND_NAME_RE,
    INTERRUPT_SENTINEL, TOKEN_KINDS, billing_id, cache_writes,
    first_text, is_human_message, iter_records, iter_text_payloads,
    local_day, message_cost, model_key, parse_ts, price_family,
    repo_class)


def collect_agent_spawns(main_files):
    """session file -> [(subagent_type, full dispatch prompt,
    record_index, tool_use_id)] for subagent attribution.

    record_index is this record's position in the SAME
    iter_records(path) sequence scan_transcript() enumerates
    below, so a spawn's index lines up with the
    skill-invocation and message-cost positions
    scan_transcript records for that file - that alignment is
    what lets by_skill_marginal place a subagent into the
    skill span it was spawned in.

    The prompt is stored in full, not truncated, because
    match_spawn() needs to compare candidates past whatever
    prefix length they happen to share - a 150-char cut here
    would silently reintroduce the same collision it exists
    to resolve, just at a longer prefix.

    tool_use_id is the tool_use block's own "id" - what a
    subagent's .meta.json sidecar's "toolUseId" resolves
    against in find_spawn_by_tool_use_id(), the exact
    (non-heuristic) link attribute_subagent() prefers over
    prompt-prefix matching.
    """
    spawns = defaultdict(list)
    for path in main_files:
        for record_index, record in enumerate(iter_records(path)):
            for spawn_type, prompt, tool_use_id in spawn_calls(record):
                spawns[path].append((spawn_type, prompt, record_index, tool_use_id))
    return spawns


def spawn_calls(record):
    """(subagent_type, prompt, tool_use_id) of every Task/Agent
    call one record makes."""
    content = (record.get("message") or {}).get("content")
    if not isinstance(content, list):
        return
    for item in content:
        is_spawn = isinstance(item, dict) and item.get("type") == "tool_use" and item.get("name") in ("Task", "Agent")
        if not is_spawn:
            continue
        spawn_input = item.get("input") or {}
        yield (spawn_input.get("subagent_type") or "general-purpose",
               spawn_input.get("prompt") or "",
               item.get("id"))


def new_scan_stats():
    """The zeroed counters scan_transcript() fills for one
    transcript."""
    return {
        "cost": 0.0,
        "by_family": defaultdict(float),
        "by_model": defaultdict(float),
        "by_day": defaultdict(float),

        # Per RECORD, not per session: a
        # session that cd's between work and
        # this config splits across both halves,
        # not rounded to whichever it started in.
        "by_repo_class": defaultdict(float),
        "touches_by_repo_class": defaultdict(
            lambda: {"user_messages": 0, "interruptions": 0}),
        "first_prompt": "",
        "title": "",
        "api_calls": 0,
        "tokens": dict.fromkeys(TOKEN_KINDS, 0),
        "thinking_blocks": 0,
        "text_blocks": 0,
        "user_messages": 0,
        "interruptions": 0,
        "compactions": 0,
        "skills": defaultdict(int),

        # [(record_index, skill_name)], one entry per
        # invocation, in file order - by_skill_marginal's span
        # split (aggregate()) uses these as span boundaries.
        "skill_events": [],

        # [(record_index, cost)] for every priced API message -
        # the per-message cost by_skill_marginal sums into
        # whichever skill's span it falls in.
        "message_costs": [],

        # One dict per distinct (experiment, arm, pr) [ABTest]
        # marker found in this session - see ab_seen in
        # TranscriptScan for how repeats within a session
        # collapse to a single trial.
        "ab_trials": [],
        "first_epoch": None,
        "last_epoch": None,
    }


# Whole-file lookups, each keyed by billing key and built
# before the window filter because their inputs must include
# records the window drops.
#
# - anchor_epoch: earliest record epoch per key.
# - peak_output, peak_cache_read: highest value per key.
# - advisor_entries: an /advisor turn's second model per key.
#
# anchor_epoch backs the anchor check in
# TranscriptScan.billable().
#
# The two peaks exist because output_tokens and
# cache_read_input_tokens GROW across a response's blocks, so
# the anchor record holds only a partial figure for each.
#
# advisor_entries is hoisted for the same reason: the pricing
# step only ever sees the ANCHOR record, and a subagent
# transcript never puts these on it.
ResponseIndex = namedtuple(
    "ResponseIndex", "anchor_epoch peak_output peak_cache_read advisor_entries")


def advisor_iterations(usage):
    """The `advisor_message` entries of one usage record."""
    return [
        iteration
        for iteration in usage.get("iterations") or []
        if iteration.get("type") == "advisor_message"
    ]


def prescan_responses(path):
    """The ResponseIndex of every billed response in a
    transcript."""
    index = ResponseIndex({}, {}, {}, {})
    for record in iter_records(path):
        message = record.get("message")

        # This pass sees records the window filter drops, so it
        # meets shapes the main loop never reaches - a non-dict
        # `message` is skipped, not fatal.
        if not isinstance(message, dict):
            continue
        key = billing_id(record, message)
        if key is None:
            continue
        epoch = parse_ts(record.get("timestamp"))
        if epoch is not None:
            index.anchor_epoch[key] = min(index.anchor_epoch.get(key, epoch), epoch)
        usage = message.get("usage") or {}
        out = usage.get("output_tokens", 0) or 0
        index.peak_output[key] = max(index.peak_output.get(key, 0), out)
        read = usage.get("cache_read_input_tokens", 0) or 0
        index.peak_cache_read[key] = max(index.peak_cache_read.get(key, 0), read)
        if key in index.advisor_entries:
            continue
        found = advisor_iterations(usage)
        if found:
            index.advisor_entries[key] = found
    return index


def add_tokens(tokens, usage):
    """Add one usage record's token counts to a `tokens`
    counter."""
    write_5m, write_1h = cache_writes(usage)
    tokens["input"] += usage.get("input_tokens", 0) or 0
    tokens["output"] += usage.get("output_tokens", 0) or 0
    tokens["cache_read"] += usage.get("cache_read_input_tokens", 0) or 0
    tokens["cache_write_5m"] += write_5m
    tokens["cache_write_1h"] += write_1h


def bill_message(stats, model, usage, where):
    """Price one API message into `stats`.

    `where` is (record_index, local day, repo class) of the
    record that carries it.
    """
    record_index, day, cls = where
    cost = message_cost(model, usage, day)
    stats["api_calls"] += 1
    add_tokens(stats["tokens"], usage)
    stats["cost"] += cost
    stats["message_costs"].append((record_index, cost))
    stats["by_family"][price_family(model)] += cost
    stats["by_model"][model_key(model)] += cost
    stats["by_day"][day] += cost
    stats["by_repo_class"][cls] += cost


def count_skill(stats, record_index, name):
    """Record one invocation of skill `name`."""
    stats["skills"][name] += 1
    stats["skill_events"].append((record_index, name))


def note_ab_markers(ab_seen, text):
    """Fold the [ABTest] markers in `text` into `ab_seen`,
    OR-ing the override flag across repeats of one marker."""
    for experiment, arm, pr, override in AB_MARKER_RE.findall(text):
        key = (experiment, arm, pr)
        ab_seen[key] = ab_seen.get(key, False) or bool(override)


class TranscriptScan:
    """The state of one scan_transcript() run, and the steps
    that fold one in-window record into it."""

    def __init__(self, path, seen_messages):
        self.stats = new_scan_stats()

        # The caller's billing-key set, shared across every
        # file of one run.
        self.seen_messages = seen_messages
        self.index = prescan_responses(path)

        # Commands seen but not yet classified as skill vs
        # built-in, as (record_index, name); settled by the
        # NEXT user record (see settle_commands).
        self.pending_commands = []

        # (experiment, arm, pr) -> override-seen bool.
        # A session can print the same marker more than once
        # (e.g. reprinted after a retry).
        #
        # Dedupe to one trial per distinct tuple, OR-ing the
        # override flag across repeats.
        self.ab_seen = {}

    def read_record(self, record_index, record, epoch):
        """Fold one record that is inside the window."""
        stats = self.stats
        if record.get("subtype") == "compact_boundary":
            stats["compactions"] += 1

        # Claude Code writes an auto-generated title as this
        # session progresses; the transcript's last one is the
        # final title.
        if record.get("type") == "ai-title" and record.get("aiTitle"):
            stats["title"] = record["aiTitle"]
        self.widen_window(epoch)
        message = record.get("message") or {}
        content = message.get("content")
        if message.get("role") == "user":
            self.read_user(record_index, record, content)
        elif message.get("role") == "assistant" and isinstance(content, list):
            self.read_blocks(record_index, content)
        self.price(record_index, record, message, epoch)

    def widen_window(self, epoch):
        """Every surviving record is timestamped and inside the
        window, so these bounds measure the session's
        wall-clock WITHIN the window.

        A session spanning midnight contributes its own slice
        to each day it touches.
        """
        stats = self.stats
        if stats["first_epoch"] is None or epoch < stats["first_epoch"]:
            stats["first_epoch"] = epoch
        if stats["last_epoch"] is None or epoch > stats["last_epoch"]:
            stats["last_epoch"] = epoch

    def read_user(self, record_index, record, content):
        # Command-name tags also appear in meta/local-command
        # records, so scan every user record, not just typed
        # human turns.
        self.settle_commands(record_index, content)
        if is_human_message(record, content):
            self.count_human_turn(record, content)

    def settle_commands(self, record_index, content):
        """Settle the pending commands, then queue this
        record's own.

        A built-in command's record is immediately followed by
        a <local-command-stdout> user record; a skill
        invocation's never is.

        Defer counting each command until the next user record
        settles which kind it was.
        """
        texts = list(iter_text_payloads(content))
        is_stdout_record = any("<local-command-stdout>" in t for t in texts)
        if not is_stdout_record:
            for pending_index, name in self.pending_commands:
                count_skill(self.stats, pending_index, name)
        self.pending_commands.clear()
        if is_stdout_record:
            return
        for text in texts:
            for name in COMMAND_NAME_RE.findall(text):
                if name not in BUILTIN_SILENT_COMMANDS:
                    self.pending_commands.append((record_index, name))

    def count_human_turn(self, record, content):
        stats = self.stats
        text = first_text(content)
        touches = stats["touches_by_repo_class"][repo_class(record.get("cwd"))]

        # An Escape press is a correction event, not a typed
        # turn - count it apart.
        if text.startswith(INTERRUPT_SENTINEL):
            stats["interruptions"] += 1
            touches["interruptions"] += 1
            return
        stats["user_messages"] += 1
        touches["user_messages"] += 1
        if not stats["first_prompt"]:
            stats["first_prompt"] = text[:150]

    def read_blocks(self, record_index, content):
        stats = self.stats
        for item in content:
            if not isinstance(item, dict):
                continue

            # Transcripts persist thinking blocks with EMPTY
            # text (signature only), so block counts are the
            # only locally measurable thinking signal;
            #
            # the thinking tokens themselves hide inside
            # usage.output_tokens.
            if item.get("type") == "thinking":
                stats["thinking_blocks"] += 1
            elif item.get("type") == "text":
                stats["text_blocks"] += 1
                note_ab_markers(self.ab_seen, item.get("text") or "")
            elif item.get("type") == "tool_use" and item.get("name") == "Skill":
                skill = (item.get("input") or {}).get("skill")
                if skill:
                    count_skill(stats, record_index, skill)

    def price(self, record_index, record, message, epoch):
        """Bill the record's API response, when it carries one
        not billed yet."""
        usage = message.get("usage")
        model = message.get("model") or ""
        if not usage or model == "<synthetic>":
            return
        key = billing_id(record, message)
        usage = self.billable(key, usage, epoch)
        if usage is None:
            return
        where = (record_index, local_day(epoch), repo_class(record.get("cwd")))
        bill_message(self.stats, model, usage, where)
        self.bill_advisor(key, where)

    def billable(self, key, usage, epoch):
        """The usage to price for a record, or None when its
        response is billed already or belongs to another day.

        ONE API response becomes N transcript records - one per
        content block - and Claude Code stamps the same
        request-side `message.usage` figures on every one.

        Summing records bills each response once per block it
        emitted.

        Measured on 2026-07-20: 6,989 priced records carried
        3,345 distinct billing keys, inflating output tokens
        3.64x and the day's dollars 2.97x against ccusage.

        Worse than a constant bias, the multiplier IS the
        blocks-per-response count, which rises with thinking
        and tool-call density.

        It correlates with the very levers this report
        measures and does not cancel out of a day-over-day
        delta.
        """
        if key is None:
            return usage
        if key in self.seen_messages:
            return None

        # Those N records are written over a real
        # interval, so they can straddle local midnight.
        #
        # msg_011Cd6t8KHRgiEBkBq9N9AYs wrote block 1 at
        # 2026-07-16 23:59:59 and blocks 2-4 within the
        # next 1.5s.
        #
        # The dedup set above is per-day, so each side saw
        # an unseen key and both billed the response in
        # full.
        #
        # Charging it to the day of its EARLIEST record
        # makes exactly one day claim it, whichever days are
        # scanned.
        if self.index.anchor_epoch.get(key, epoch) != epoch:
            return None
        self.seen_messages.add(key)

        # `output_tokens` and `cache_read_input_tokens`
        # are both written CUMULATIVELY as a response
        # streams, so the anchor record holds a partial
        # count and only the final block the total.
        #
        # Keeping the anchor's value under-bills the two
        # priciest buckets by a factor that tracks the
        # blocks-per-response count.
        #
        # So the error grows with exactly the thinking
        # and tool-call density these reports measure.
        #
        # Measured on 2026-08-06: 385 of 1,490 responses
        # grew output_tokens, and the peak summed to
        # 1,163,896 against the anchor's 691,710 -
        # matching ccusage to the single token.
        #
        # cache_read grows on fewer responses but each
        # carries more: 12 of 640 on 2026-08-07, and 17
        # of 1,968 on 2026-07-12.
        #
        # The anchor left those two days 1.4% and 1.0%
        # under ccusage; the peak matches exactly, which
        # is what makes them citable at all.
        return dict(
            usage,
            output_tokens=self.index.peak_output.get(key, 0),
            cache_read_input_tokens=self.index.peak_cache_read.get(key, 0),
        )

    def bill_advisor(self, key, where):
        """Bill the /advisor iterations of a response.

        An /advisor turn bills a SECOND model beside the main
        one, and Claude Code reports it only inside
        `usage.iterations`. The top-level usage fields sum the
        `"message"` iterations alone.

        So an advisor call's tokens are structurally absent
        from every field read for the main message. This was
        the whole residual ccusage drift: a day that never
        invoked /advisor reconciles at 0.000%, so it read as
        noise.

        Measured on 2026-07-19: the top-level fields carry
        8,363 input tokens against ccusage's 3,137,652, and
        the advisor iterations hold the missing 3,115,470.

        Priced under the advisor's OWN model, a tier above the
        session's main one here. Billed inside the dedup gate
        because these entries repeat across a response's block
        records: 1,555 copies of 436 real calls.

        Read from the pre-pass, not from this record: a
        subagent transcript never carries them on the anchor.

        On 2026-07-19 all 13 subagent advisor calls sat on a
        later block, so reading `usage` here billed the main
        sessions' 1,541,451 input tokens and none of the
        subagents' 1,574,019.

        Taking whichever record carries them first is safe: of
        436 keys, 216 appear on several records and none
        disagreed on list length or on any entry.

        Each is counted as its own call so that any
        cost-per-call ratio stays true once its dollars are
        included.
        """
        for iteration in self.index.advisor_entries.get(key, ()):
            bill_message(self.stats, iteration.get("model") or "", iteration, where)

    def finish(self):
        """The stats once every in-window record is folded."""

        # A command at end-of-file has no follower to disprove
        # it - count it.
        for pending_index, name in self.pending_commands:
            count_skill(self.stats, pending_index, name)
        self.stats["ab_trials"] = [
            {"experiment": experiment, "arm": arm, "pr": pr, "override": override}
            for (experiment, arm, pr), override in self.ab_seen.items()
        ]
        return self.stats


def scan_transcript(path, since_epoch, until_epoch, seen_messages):
    """Cost, tokens, call/turn counters, skills, and wall-clock
    bounds of one transcript.

    Both bounds are enforced per record, not per file. A file
    can clear the mtime-based find_transcripts() gate while
    holding records far outside the window on either side (a
    long-running or resumed session), so `since_epoch` keeps
    older records out and `until_epoch` (exclusive) keeps
    newer ones out. The upper bound is what makes a past day
    recoverable at all.

    `seen_messages` is the caller's billing-key set, shared
    across every file of one run. Duplicates were measured as
    intra-file only, but a resumed or forked session copies
    its parent's records verbatim into a new file, so a
    per-file set would let that whole prefix bill twice.

    That set is per-DAY, so it cannot see a response whose
    blocks straddle local midnight - the anchor_epoch
    pre-pass is what stops both days billing one. It
    costs a second parse of each file, paid only on a full
    --rebuild.
    """
    scan = TranscriptScan(path, seen_messages)
    for record_index, record in enumerate(iter_records(path)):
        epoch = parse_ts(record.get("timestamp"))

        # An unplaceable record is dropped rather than kept:
        # with one scan per day, a record that matches no window
        # would otherwise match EVERY window and be counted once
        # per backfilled day.
        if epoch is None or not (since_epoch <= epoch < until_epoch):
            continue
        scan.read_record(record_index, record, epoch)
    return scan.finish()


def match_spawn(prompt, session_spawns):
    """(subagent_type, spawn record_index) for the Task/Agent
    call that started this subagent transcript, matched by
    prompt prefix. The fallback attribute_subagent() uses only
    when a subagent's .meta.json sidecar is absent or
    unreadable (older sessions predate sidecars) - see
    attribute_subagent()'s docstring for the primary,
    non-heuristic mechanism. ("UNMATCHED", None) if no call
    matches.

    A spawn is a candidate when either string prefixes the
    other over at least the first 100 characters - kept as the
    recall floor so a transcript whose captured prompt is
    shorter than the dispatch prompt (or vice versa) still
    qualifies. Among candidates, the one with the longest
    common prefix wins, ties going to the earliest
    (lowest-index) candidate.

    The winner is REMOVED from session_spawns (it's the
    caller's own list, mutated in place): two spawns can share
    an opening long enough to collide at the 100-char floor,
    and a verbatim retry collides even at the full prompt.
    Without consuming the winner, every later transcript
    sharing that opening would re-match the same first spawn,
    over-crediting one subagent_type for runs that belong to
    others.
    """
    best_index = None
    best_common_len = -1
    for index, (spawn_type, spawn_prompt, record_index, _tool_use_id) in enumerate(session_spawns):
        if not spawn_prompt:
            continue
        is_candidate = (
            prompt.startswith(spawn_prompt[:100])
            or spawn_prompt.startswith(prompt[:100])
        )
        if not is_candidate:
            continue
        common_len = len(os.path.commonprefix([prompt, spawn_prompt]))
        if common_len > best_common_len:
            best_common_len = common_len
            best_index = index
    if best_index is None:
        return "UNMATCHED", None
    spawn_type, _, record_index, _tool_use_id = session_spawns.pop(best_index)
    return spawn_type, record_index


def sidecar_path(subagent_path):
    """The .meta.json sidecar path Claude Code writes beside a
    subagent transcript, e.g. agent-<agentId>.jsonl ->
    agent-<agentId>.meta.json."""
    return os.path.splitext(subagent_path)[0] + ".meta.json"


def read_sidecar(subagent_path):
    """subagent_path's sidecar as a dict, or None when it's
    absent or unreadable - a missing file (older sessions
    predate sidecars) and a malformed one are treated
    identically, both falling through to attribute_subagent()'s
    prompt-matching fallback."""
    path = sidecar_path(subagent_path)
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def find_spawn_by_tool_use_id(tool_use_id, session_spawns):
    """record_index for the Task/Agent dispatch record whose
    captured tool_use_id matches tool_use_id, consuming that
    entry from session_spawns (mutated in place, same reason
    match_spawn() consumes its winner: without it, a later
    prompt-prefix fallback for a different subagent could
    re-claim the dispatch record this sidecar already
    resolved). None when tool_use_id is falsy or resolves to
    no record in this session's main transcript - 11 of 39
    subagent runs on a real session carry a toolUseId with no
    matching dispatch record at all.
    """
    if not tool_use_id:
        return None
    for index, (_spawn_type, _prompt, record_index, spawn_tool_use_id) in enumerate(session_spawns):
        if spawn_tool_use_id == tool_use_id:
            session_spawns.pop(index)
            return record_index
    return None


def attribute_subagent(subagent_path, prompt, session_spawns):
    """(subagent_type, record_index) for one subagent run.

    The .meta.json sidecar's "agentType" is authoritative
    whenever the sidecar exists and is readable - it's the
    filesystem link Claude Code itself writes, not a
    heuristic. record_index comes from resolving the
    sidecar's "toolUseId" against session_spawns (needed only
    for by_skill_marginal's span placement); a toolUseId that
    resolves to no record yields record_index=None but NEVER
    falls back to "UNMATCHED" - a missing dispatch record must
    not destroy an attribution the sidecar already answered.

    match_spawn()'s prompt-prefix heuristic is the fallback,
    used only when the sidecar is absent or unreadable (older
    sessions predate sidecars).
    """
    meta = read_sidecar(subagent_path)
    if meta is not None:
        agent_type = meta.get("agentType")
        if agent_type:
            record_index = find_spawn_by_tool_use_id(meta.get("toolUseId"), session_spawns)
            return agent_type, record_index
    return match_spawn(prompt, session_spawns)


def span_owner(sorted_events, event_indices, position):
    """The skill owning `position` (a record_index) under
    by_skill_marginal's span rule: a skill's span runs from its
    invocation event up to the next invocation event (of any
    skill). None if `position` precedes every event in the
    session - that cost is excluded from all skills, same rule
    as pre-invocation messages.

    `sorted_events` is stats["skill_events"] sorted by index;
    `event_indices` is its parallel list of just the indices,
    passed separately so callers doing this
    per-message/per-subagent inside one session build it once
    via bisect, not per call.
    """
    i = bisect.bisect_right(event_indices, position) - 1
    return sorted_events[i][1] if i >= 0 else None
