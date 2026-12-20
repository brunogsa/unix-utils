import re
from datetime import datetime
from zoneinfo import ZoneInfo

TOKENS_PER_MILLION = 1_000_000
LONG_CONTEXT_INPUT_TOKENS = 272_000
ULTRAFAST_PROMOTION_END = "2027-03-01"
RELEASE_DATE_SUFFIX = re.compile(r"-(?:\d{8}|\d{4}-\d{2}-\d{2})$")

# USD per million short-context tokens (input, cache read,
# output, 30m write, 12h write).
# https://developers.openai.com/api/docs/pricing
# https://developers.openai.com/api/docs/guides/fast-mode#how-is-fast-mode-billed
STANDARD_RATES = {
    "gpt-6.3-astra": (8, 0.40, 40, 10, 20),
    "gpt-6.2-astra": (8, 0.40, 40, 10, 20),
    "gpt-6.2-sol": (2, 0.10, 10, 2.50, 5),
    "gpt-6.1-sol": (2, 0.10, 10, 2.50, 5),
    "gpt-6.1-terra": (1, 0.05, 5, 1.25, 2.50),
    "gpt-6-astra": (10, 1, 50, 12.50, 25),
    "gpt-6-sol": (2, 0.20, 10, 2.50, 5),
    "gpt-6-luna": (0.10, 0.01, 0.50, 0.125, 0.25),
    "gpt-5.6-sol": (5, 0.50, 30, 6.25, 12.50),
    "gpt-5.6-terra": (2, 0.20, 12, 2.50, None),
    "gpt-5.6-luna": (0.20, 0.02, 1.20, 0.25, None),
    "gpt-5.5": (5, 0.50, 30, None, None),
    "gpt-5.4": (2.50, 0.25, 15, None, None),
    "gpt-5.4-mini": (0.75, 0.075, 4.50, None, None),
    "gpt-5.4-nano": (0.20, 0.02, 1.25, None, None),
    "gpt-5.3-codex": (1.75, 0.175, 14, None, None),
}
FAST_MODELS = frozenset({
    "gpt-6.3-astra",
    "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-sol", "gpt-6.1-terra",
    "gpt-6-astra", "gpt-6-sol", "gpt-6-luna", "gpt-5.6-sol",
})
LONG_CONTEXT_MODELS = FAST_MODELS | {
    "gpt-5.6-terra", "gpt-5.6-luna", "gpt-5.5", "gpt-5.4",
}
ULTRAFAST_PROMOTIONAL_MODELS = frozenset({"gpt-6.2-astra", "gpt-6.2-sol"})
ULTRAFAST_LIST_RATE_MODELS = frozenset({"gpt-6-astra", "gpt-6.1-sol"})


def pricing_day(epoch):
    """Pacific calendar date for the Ultrafast promotional
    cutoff."""
    return datetime.fromtimestamp(epoch, ZoneInfo("America/Los_Angeles")).date().isoformat()


def model_key(model):
    key = RELEASE_DATE_SUFFIX.sub("", (model or "").strip().lower())
    return "gpt-5.6-sol" if key == "gpt-5.6" else key


def tier_multiplier(model, tier, day):
    if tier in (None, "auto", "default", "standard"):
        return 1
    if tier in ("fast", "priority") and model in FAST_MODELS:
        return 2
    if tier != "ultrafast":
        return None
    if model in ULTRAFAST_LIST_RATE_MODELS:
        return 6
    if model in ULTRAFAST_PROMOTIONAL_MODELS and day is not None:
        return 3 if day < ULTRAFAST_PROMOTION_END else 6
    return None


def standard_cost_components(rates, input_tokens, cached_tokens, output_tokens):
    input_rate, cache_read_rate, output_rate, _, _ = rates
    fresh_input = input_tokens - cached_tokens
    input_cost = fresh_input * input_rate + cached_tokens * cache_read_rate
    return input_cost, output_tokens * output_rate


def standard_token_cost(model, input_tokens, cached_tokens, output_tokens):
    """Short-context fallback estimate for totals without
    response boundaries."""
    rates = STANDARD_RATES.get(model_key(model))
    if rates is None or input_tokens < cached_tokens:
        return None
    input_cost, output_cost = standard_cost_components(rates, input_tokens, cached_tokens, output_tokens)
    return (input_cost + output_cost) / TOKENS_PER_MILLION


def response_cost(*, model, tier, tokens, day, cache_ttl):
    """API-rate estimate in USD, or None when pricing inputs are
    missing or inconsistent."""
    key = model_key(model)
    rates = STANDARD_RATES.get(key)
    multiplier = tier_multiplier(key, tier, day)
    if rates is None or multiplier is None:
        return None
    input_tokens = tokens["input_tokens"]
    cached_tokens = tokens["cached_input_tokens"]
    write_tokens = tokens.get("cache_write_input_tokens", 0)
    write_rate = {"30m": rates[3], "12h": rates[4]}.get(cache_ttl)
    if input_tokens < cached_tokens + write_tokens or (write_tokens and write_rate is None):
        return None
    input_cost, output_cost = standard_cost_components(
        rates, input_tokens - write_tokens, cached_tokens, tokens["output_tokens"],
    )
    input_cost += write_tokens * (write_rate or 0)
    if key in LONG_CONTEXT_MODELS and input_tokens > LONG_CONTEXT_INPUT_TOKENS:
        input_cost *= 2
        output_cost *= 1.5
    return (input_cost + output_cost) * multiplier / TOKENS_PER_MILLION
