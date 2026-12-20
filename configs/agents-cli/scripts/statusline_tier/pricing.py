"""What a set of Claude Code transcripts cost, priced from the
catalog rates, split into the executor model's turns and the
advisor consults nested inside them.

A streamed reply is logged once per content block, all sharing
one message id and each repeating the usage, so only the last
entry per id counts. API error lines and half-written lines are
skipped."""

import re
from dataclasses import dataclass

from .values import JqError, add, alt, index, multiply, parse_json_text, subtract

DATED_MODEL_SUFFIX = re.compile(r"-20[0-9]{6}\Z")
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


class UnreadableTranscript(Exception):
    """A transcript could not be opened; the rest were still
    priced."""

    def __init__(self, figures):
        super().__init__("a transcript could not be read")
        self.figures = figures


@dataclass
class Figures:
    """Executor cost and unpriced-turn count, then the same for
    the advisor consults."""

    executor_cost: float
    executor_unpriced: int
    advisor_cost: float
    advisor_unpriced: int


def _field(usage, key):
    return alt(index(usage, key), 0)


def _total_tokens(usage):
    total = None
    for key in TOKEN_FIELDS:
        total = add(total, _field(usage, key))
    return total


def _cache_write_cost(usage, rate):
    creation = index(usage, "cache_creation")
    one_hour = alt(index(creation, "ephemeral_1h_input_tokens"), 0)
    five_minute = alt(index(creation, "ephemeral_5m_input_tokens"), 0)
    unsplit = subtract(subtract(_field(usage, "cache_creation_input_tokens"), one_hour), five_minute)
    flat_five_minute = add(five_minute, max(0.0, unsplit))
    return add(multiply(one_hour, index(rate, "cache_write_1h")), multiply(flat_five_minute, index(rate, "cache_write_5m")))


def _turn_cost(usage, rate):
    cost = multiply(_field(usage, "input_tokens"), index(rate, "input"))
    cost = add(cost, multiply(_field(usage, "output_tokens"), index(rate, "output")))
    cost = add(cost, multiply(_field(usage, "cache_read_input_tokens"), index(rate, "cache_read")))
    return add(cost, _cache_write_cost(usage, rate))


def _rate_for(rates, model):
    model = alt(model, "")
    if not isinstance(model, str):
        raise JqError(f"model {model!r} is not a string")
    return index(rates, DATED_MODEL_SUFFIX.sub("", model, count=1))


def cost_and_unpriced(rated_turns):
    """Summed cost of the turns with a known rate, and how many
    turns used tokens on a model the catalog has no rate for."""
    cost = None
    unpriced = 0
    for usage, rate in rated_turns:
        if rate is not None:
            cost = add(cost, _turn_cost(usage, rate))
        elif _total_tokens(usage) > 0:
            unpriced += 1
    return alt(cost, 0), unpriced


def _advisor_consults(message):
    iterations = alt(index(index(message, "usage"), "iterations"), [])
    if isinstance(iterations, dict):
        iterations = list(iterations.values())
    if not isinstance(iterations, list):
        raise JqError("usage.iterations cannot be iterated")
    return [step for step in iterations if index(step, "type") == "advisor_message"]


def _is_priced_entry(entry):
    if index(entry, "type") != "assistant" or alt(index(entry, "isApiErrorMessage"), False) is not False:
        return False
    message = index(entry, "message")
    return index(message, "id") is not None and index(message, "usage") is not None


def last_message_per_id(lines, deadline):
    """The final logged message for each id, in first-seen
    order."""
    messages = {}
    for line in lines:
        deadline.check()
        try:
            entry = parse_json_text(line)
        except JqError:
            continue
        if not _is_priced_entry(entry):
            continue
        message_id = entry["message"]["id"]
        if not isinstance(message_id, str):
            raise JqError(f"message id {message_id!r} is not a string")
        messages[message_id] = entry["message"]
    return list(messages.values())


def price_messages(messages, rates):
    executor = [(index(message, "usage"), _rate_for(rates, index(message, "model"))) for message in messages]
    consults = [step for message in messages for step in _advisor_consults(message)]
    advisor = [(step, _rate_for(rates, index(step, "model"))) for step in consults]
    executor_cost, executor_unpriced = cost_and_unpriced(executor)
    advisor_cost, advisor_unpriced = cost_and_unpriced(advisor)
    return Figures(executor_cost, executor_unpriced, advisor_cost, advisor_unpriced)


def _read_concatenated(transcript_paths, deadline):
    """Every readable transcript's bytes run together, as `jq
    -R` reads several files as one stream, and whether one
    failed."""
    chunks = []
    has_unreadable = False
    for path in transcript_paths:
        deadline.check()
        try:
            with open(path, "rb") as handle:
                chunks.append(handle.read())
        except OSError:
            has_unreadable = True
    return b"".join(chunks), has_unreadable


def price_transcripts(transcript_paths, rates, deadline):
    """Figures for the transcripts; UnreadableTranscript carries
    the figures when one of them could not be read."""
    stream, has_unreadable = _read_concatenated(transcript_paths, deadline)
    lines = stream.decode("utf-8", "replace").split("\n")
    figures = price_messages(last_message_per_id(lines, deadline), rates)
    if has_unreadable:
        raise UnreadableTranscript(figures)
    return figures
