"""Per-model $/token rates read from the installed Claude Code
binary's own catalog, cached per binary path and mtime so the
multi-megabyte scan runs once per Claude Code release."""

import json
import os
import tempfile

from . import paths, proc
from .values import JqError, index, parse_json_text

EXTRACTOR_SCRIPT = "extract-claude-model-rates.py"
MODEL_RATES_TIMEOUT_VARIABLE = "STATUSLINE_MODEL_RATES_TIMEOUT_SECS"


class RatesUnavailable(Exception):
    """No Claude Code binary, or its catalog could not be
    read."""


def _cached_rates(cache_path, cache_key):
    """(True, rates) on a cache hit for this key, else (False,
    None)."""
    try:
        with open(cache_path, "rb") as handle:
            cached = parse_json_text(handle.read().decode("utf-8", "replace"))
        is_hit = index(cached, "key") == cache_key
    except (OSError, JqError):
        return False, None
    return (True, index(cached, "rates")) if is_hit else (False, None)


def _extracted_rates(binary, env, scripts_dir, deadline):
    timeout = min(proc.timeout_secs(env, MODEL_RATES_TIMEOUT_VARIABLE), deadline.remaining())
    argv = ["python3", str(scripts_dir / EXTRACTOR_SCRIPT), binary]
    _, out = proc.run_with_timeout(argv, timeout, env)
    deadline.check()
    text = out.decode("utf-8", "replace")
    try:
        rates = parse_json_text(text)
    except JqError as error:
        raise RatesUnavailable() from error
    if rates is None or rates is False:
        raise RatesUnavailable()
    return rates


def _write_cache(cache_path, cache_key, rates):
    """Replace the cache atomically; a failed write only costs
    the next render another catalog scan."""
    directory, name = os.path.split(cache_path)
    try:
        os.makedirs(directory or ".", exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix=name + ".", dir=directory or ".")
    except OSError:
        return
    document = json.dumps({"key": cache_key, "rates": rates}, separators=(",", ":"), ensure_ascii=False)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(document + "\n")
        os.replace(temporary, cache_path)
    except OSError:
        try:
            os.remove(temporary)
        except OSError:
            pass


def read_model_rates(env, scripts_dir, deadline):
    """The rates object keyed by model id, from the cache when
    the binary is unchanged, else freshly extracted within the
    deadline; RatesUnavailable when neither works."""
    binary = paths.claude_binary(env)
    if binary is None:
        raise RatesUnavailable()
    cache_path = paths.model_rates_cache(env)
    cache_key = f"{binary}@{paths.mtime_epoch(binary)}"
    is_hit, rates = _cached_rates(cache_path, cache_key) if os.path.isfile(cache_path) else (False, None)
    if is_hit:
        return rates
    rates = _extracted_rates(binary, env, scripts_dir, deadline)
    _write_cache(cache_path, cache_key, rates)
    return rates
