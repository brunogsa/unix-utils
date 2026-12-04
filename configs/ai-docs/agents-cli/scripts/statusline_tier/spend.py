"""The org's monthly extra-usage cap, read from ccstatusline's own
usage cache, so the statusline makes no API call of its own."""

import math
import os

from . import paths
from .values import JqError, awk_number, index, parse_json_text, render_raw


def _limit_cents(cache_path):
    try:
        with open(cache_path, "rb") as handle:
            usage = parse_json_text(handle.read().decode("utf-8", "replace"))
        if index(usage, "extraUsageEnabled") is not True:
            return None
        limit = index(usage, "extraUsageLimit")
    except (OSError, JqError):
        return None
    if limit is None or limit is False:
        return None
    return render_raw(limit).rstrip("\n")


def monthly_spend_limit(env):
    """"$1000\n" for a whole-dollar cap, "$1234.56\n" otherwise, or ""
    when extra usage is off or the cache is missing."""
    cache_path = paths.usage_cache(env)
    if not os.path.isfile(cache_path):
        return ""
    cents = _limit_cents(cache_path)
    if not cents:
        return ""
    dollars = awk_number(cents) / 100
    if math.isfinite(dollars) and dollars == int(dollars):
        return "$%d\n" % dollars
    return "$%.2f\n" % dollars
