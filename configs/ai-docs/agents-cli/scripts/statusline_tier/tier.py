"""The account's subscription tier, cached and invalidated
against the credential store's own timestamp.

A credentials file (the Linux case) is read directly and its
mtime is the invalidation signal. Without one (the macOS case)
the login Keychain supplies both: the "mdat" attribute, read
without a password prompt, and the secret itself through `-w`.

SECURITY: the `-w` read returns a live secret. It stays in this
process's memory, piped from `security`; only the derived tier
string is ever printed or written to disk."""

import calendar
import os
import re
import tempfile

from . import paths, proc
from .values import JqError, alt, index, parse_json_text, render_raw

KEYCHAIN_SERVICE = "Claude Code-credentials"
KEYCHAIN_TIMEOUT_VARIABLE = "STATUSLINE_KEYCHAIN_TIMEOUT_SECS"
KEYCHAIN_TIMESTAMP = re.compile(r"[0-9]{14}Z")
CACHE_EPOCH = re.compile(r"[-+]?[0-9]+\Z")
CACHE_FIELD_SEPARATOR = re.compile(r"[ \t]+")


def keychain_timestamp_epoch(raw):
    """A Keychain YYYYMMDDHHMMSSZ (UTC) timestamp as epoch
    seconds, or None when a field is out of range. A day past
    the month's end rolls into the next month, as macOS `date
    -j` does."""
    year, month, day = int(raw[0:4]), int(raw[4:6]), int(raw[6:8])
    hour, minute, second = int(raw[8:10]), int(raw[10:12]), int(raw[12:14])
    is_in_range = 1 <= month <= 12 and 1 <= day <= 31 and hour <= 23 and minute <= 59 and second <= 60
    if not is_in_range:
        return None
    return calendar.timegm((year, month, day, hour, minute, second, 0, 0, 0))


def _keychain_command(*flags):
    return ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, *flags]


def keychain_modified_epoch(env):
    """The Keychain entry's "mdat" attribute, read without `-w`
    so it never prompts for a password."""
    timeout = proc.timeout_secs(env, KEYCHAIN_TIMEOUT_VARIABLE)
    status, attributes = proc.run_with_timeout(_keychain_command(), timeout, env, merge_stderr=True)
    if status != 0:
        return None
    for line in attributes.decode("utf-8", "replace").split("\n"):
        match = KEYCHAIN_TIMESTAMP.search(line) if '"mdat"' in line else None
        if match is not None:
            return keychain_timestamp_epoch(match.group(0))
    return None


def subscription_tier_of(credential_bytes):
    """subscriptionType from a credential JSON document, under
    claudeAiOauth or at the top level, or None."""
    try:
        document = parse_json_text(credential_bytes.decode("utf-8", "replace"))
        tier = alt(index(index(document, "claudeAiOauth"), "subscriptionType"), None)
        if tier is None:
            tier = alt(index(document, "subscriptionType"), None)
    except JqError:
        return None
    if tier is None:
        return None
    return render_raw(tier).rstrip("\n") or None


def read_tier_from_keychain(env):
    timeout = proc.timeout_secs(env, KEYCHAIN_TIMEOUT_VARIABLE)
    status, secret = proc.run_with_timeout(_keychain_command("-w"), timeout, env)
    if status != 0:
        return None
    return subscription_tier_of(secret)


def read_subscription_tier(env):
    credentials = paths.credentials_file(env)
    if not os.path.isfile(credentials):
        return read_tier_from_keychain(env)
    try:
        with open(credentials, "rb") as handle:
            return subscription_tier_of(handle.read())
    except OSError:
        return None


def credential_store_epoch(env):
    credentials = paths.credentials_file(env)
    if os.path.isfile(credentials):
        return paths.mtime_epoch(credentials)
    return keychain_modified_epoch(env)


def read_tier_cache(cache_path):
    """The cache's (epoch text, tier) from its first line, split
    as the shell's `read -r epoch tier` does, or None."""
    try:
        with open(cache_path, "rb") as handle:
            first_line = handle.readline().split(b"\n")[0].decode("utf-8", "surrogateescape")
    except OSError:
        return None
    fields = CACHE_FIELD_SEPARATOR.split(first_line.strip(" \t"), maxsplit=1)
    tier = fields[1].rstrip(" \t") if len(fields) > 1 else ""
    return fields[0], tier


def write_tier_cache(cache_path, epoch, tier):
    """Replace the cache atomically; a failed write leaves it as
    it was and is not an error, since the next render
    retries."""
    directory, name = os.path.split(cache_path)
    try:
        descriptor, temporary = tempfile.mkstemp(prefix=name + ".", dir=directory or ".")
    except OSError:
        return
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(f"{epoch} {tier}\n".encode("utf-8", "surrogateescape"))
        os.replace(temporary, cache_path)
    except OSError:
        _remove_quietly(temporary)


def _remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _is_fresh(cached, store_epoch):
    if cached is None or not CACHE_EPOCH.match(cached[0]):
        return False
    return store_epoch <= int(cached[0])


def resolve_tier(env):
    """The cached tier while the credential store has not
    changed since it was cached, else a fresh read that
    refreshes the cache; None when the tier is unavailable."""
    store_epoch = credential_store_epoch(env)
    if store_epoch is None:
        return None
    cache_path = paths.tier_cache(env)
    cached = read_tier_cache(cache_path) if os.path.isfile(cache_path) else None
    if _is_fresh(cached, store_epoch):
        return cached[1]
    fresh = read_subscription_tier(env)
    if not fresh:
        return None
    write_tier_cache(cache_path, store_epoch, fresh)
    return fresh
