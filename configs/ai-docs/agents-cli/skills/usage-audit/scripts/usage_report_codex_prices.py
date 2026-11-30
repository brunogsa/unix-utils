from usage_report_core import model_key

# Standard short-context rates in USD per million tokens.
# https://developers.openai.com/api/docs/pricing
STANDARD = {
    "gpt-6.2-astra": (8, 0.40, 40, 10, 20),
    "gpt-6.2-sol": (2, 0.10, 10, 2.50, 5),
    "gpt-6.1-sol": (2, 0.10, 10, 2.50, 5),
    "gpt-6.1-terra": (1, 0.05, 5, 1.25, 2.50),
    "gpt-6-astra": (10, 1, 50, 12.50, 25),
    "gpt-6-luna": (0.10, 0.01, 0.50, 0.125, 0.25),
    "gpt-5.3-codex": (1.75, 0.175, 14, None, None),
}


def response_cost(*, model, tier, tokens, day, cache_ttl):
    key = model_key(model)
    rates = STANDARD.get(key)
    if rates is None:
        return None
    rate_multiplier = tier_multiplier(key, tier, day)
    written = tokens["cache_write_input_tokens"]
    write_rate = {"30m": rates[3], "12h": rates[4]}.get(cache_ttl)
    if rate_multiplier is None or (written and write_rate is None):
        return None
    cached = tokens["cached_input_tokens"]
    fresh = tokens["input_tokens"] - cached - written
    if fresh < 0:
        return None
    output = tokens["output_tokens"]
    input_cost = fresh * rates[0] + cached * rates[1] + written * (write_rate or 0)
    output_cost = output * rates[2]
    if key.startswith("gpt-6") and tokens["input_tokens"] > 272_000:
        input_cost *= 2
        output_cost *= 1.5
    return (input_cost + output_cost) * rate_multiplier / 1e6


def tier_multiplier(model, tier, day):
    if tier in (None, "auto", "default", "standard"):
        return 1
    if tier in ("fast", "priority") and model in (
        "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.1-sol", "gpt-6-astra",
        "gpt-6.1-terra", "gpt-6-luna",
    ):
        return 2
    if tier == "ultrafast" and model in ("gpt-6.2-astra", "gpt-6.2-sol"):
        return 3 if day < "2027-03-01" else 6
    return None
