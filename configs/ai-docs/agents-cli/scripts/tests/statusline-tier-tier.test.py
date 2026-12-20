"""The tier segment, its credential-store cache, the five-hour
limit probe, and the settings.json statusLine snapshot."""

import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from statusline_tier_support import (
    make_home, private_env, run_cli, run_script, snapshot_statusline_command,
    write_fake_security, write_shared_fakes,
)
from statusline_tier import paths, rows, tier

MAX_SECRET = '{"claudeAiOauth":{"subscriptionType":"max"}}'
WEEKLY_ONLY = '{"rate_limits":{"seven_day":{"used_percentage":34,"resets_at":1796277600}}}'
BOTH_WINDOWS = (
    '{"rate_limits":{"five_hour":{"used_percentage":42,"resets_at":1796220000},'
    '"seven_day":{"used_percentage":34,"resets_at":1796277600}}}'
)
FAKE_GNU_STAT = """#!/bin/sh
if [ "$1" = "-f" ]; then
  printf '  File: "%%m"\\n    ID: 0        Namelen: 255     Type: fakefs\\n'
  exit 1
elif [ "$1" = "-c" ]; then
  printf '1700000000\\n'
  exit 0
fi
exit 1
"""


@pytest.fixture(scope="session")
def fakes(tmp_path_factory):
    return write_shared_fakes(tmp_path_factory)


@pytest.fixture
def home(tmp_path, fakes):
    """A private HOME whose PATH starts with a fake `security`
    that hangs on a secret read, so no test reaches the real
    Keychain."""
    home = make_home(tmp_path)
    write_fake_security(home / "bin", fakes, "hang")
    return home


def keychain_env(home, **overrides):
    return private_env(home, STATUSLINE_CREDENTIALS_FILE=home / "nonexistent-credentials.json", **overrides)


def file_env(home, **overrides):
    return private_env(home, STATUSLINE_CREDENTIALS_FILE=home / "credentials.json", **overrides)


def scan_for_marker(directory, marker):
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        try:
            contents = path.read_text(errors="replace")
        except FileNotFoundError:
            continue
        if marker in contents:
            return True
    return False


def test_detects_a_marker_in_a_surviving_file_when_the_first_scanned_file_disappears(tmp_path, monkeypatch):
    marker = "RAW-SECRET-MARKER-do-not-leak"
    (tmp_path / "first-cache").write_text(marker)
    (tmp_path / "second-cache").write_text(marker)
    read_text = Path.read_text
    disappeared = False

    def read_after_disappearance(path, *args, **kwargs):
        nonlocal disappeared
        if not disappeared and path in {tmp_path / "first-cache", tmp_path / "second-cache"}:
            path.unlink()
            disappeared = True
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_after_disappearance)
    try:
        found = scan_for_marker(tmp_path, marker)
    except FileNotFoundError as error:
        raise AssertionError("The credential scan must continue after a file disappears") from error

    assert (disappeared, found) == (True, True)


class TestTierHappy:
    def test_reads_subscription_type_from_the_credentials_file_when_one_exists(self, home):
        (home / "credentials.json").write_text('{"subscriptionType":"enterprise"}')

        assert tier.read_subscription_tier(file_env(home)) == "enterprise"

    def test_reads_subscription_type_from_the_login_keychain_when_no_credentials_file_exists(self, home, fakes):
        write_fake_security(home / "bin", fakes, MAX_SECRET)

        assert tier.read_subscription_tier(keychain_env(home)) == "max"

    def test_returns_well_under_the_timeout_on_a_successful_keychain_read(self, home, fakes):
        write_fake_security(home / "bin", fakes, MAX_SECRET)
        started = time.monotonic()

        value = tier.read_tier_from_keychain(keychain_env(home, STATUSLINE_KEYCHAIN_TIMEOUT_SECS=5))

        assert (value, time.monotonic() - started <= 2) == ("max", True)


class TestTierCorner:
    def test_invalidates_the_cached_tier_against_the_keychain_mdat_attribute_on_macos(self, home, fakes):
        write_fake_security(home / "bin", fakes, MAX_SECRET)
        (home / "tier-cache").write_text("100 stale-tier\n")

        assert tier.resolve_tier(keychain_env(home, STATUSLINE_TIER_CACHE=home / "tier-cache")) == "max"

    def test_invalidates_the_cached_tier_against_the_credentials_file_mtime_on_linux(self, home):
        (home / "credentials.json").write_text('{"claudeAiOauth":{"subscriptionType":"pro"}}')
        (home / "tier-cache").write_text("100 stale-tier\n")

        assert tier.resolve_tier(file_env(home, STATUSLINE_TIER_CACHE=home / "tier-cache")) == "pro"

    def test_treats_a_missing_cache_as_infinitely_stale_and_performs_a_fresh_read(self, home):
        (home / "credentials.json").write_text('{"subscriptionType":"team"}')
        cache = home / "nonexistent-cache"

        resolved = tier.resolve_tier(file_env(home, STATUSLINE_TIER_CACHE=cache))

        assert (resolved, cache.read_text().split()[1]) == ("team", "team")

    def test_re_reads_subscription_type_when_the_invalidation_timestamp_is_newer_than_the_cache(self, home):
        credentials = home / "credentials.json"
        credentials.write_text('{"subscriptionType":"old-tier"}')
        old_epoch = 1577836800
        os.utime(credentials, (old_epoch, old_epoch))
        (home / "tier-cache").write_text(f"{old_epoch} cached-tier\n")
        env = file_env(home, STATUSLINE_TIER_CACHE=home / "tier-cache")
        first = tier.resolve_tier(env)
        credentials.write_text('{"subscriptionType":"new-tier"}')
        os.utime(credentials, (old_epoch + 60, old_epoch + 60))

        assert (first, tier.resolve_tier(env)) == ("cached-tier", "new-tier")

    def test_serves_the_cached_tier_without_re_reading_the_credential_store_when_not_stale(self, home, fakes):
        sentinel = home / "secret-read-sentinel"
        write_fake_security(home / "bin", fakes, MAX_SECRET, sentinel=str(sentinel))
        (home / "tier-cache").write_text("9999999999 cached-tier\n")

        resolved = tier.resolve_tier(keychain_env(home, STATUSLINE_TIER_CACHE=home / "tier-cache"))

        assert (resolved, sentinel.exists()) == ("cached-tier", False)


class TestTierFailure:
    def test_omits_the_tier_rather_than_block_on_a_password_prompt(self, home):
        started = time.monotonic()

        value = tier.read_tier_from_keychain(keychain_env(home, STATUSLINE_KEYCHAIN_TIMEOUT_SECS=1))

        assert (value, time.monotonic() - started <= 3) == (None, True)

    def test_exits_zero_with_no_output_when_the_tier_is_unavailable(self, home):
        env = keychain_env(home, STATUSLINE_TIER_CACHE=home / "nonexistent-cache", STATUSLINE_KEYCHAIN_TIMEOUT_SECS=1)

        result = run_script(["tier"], env)

        assert (result.out, result.code) == ("", 0)

    def test_never_writes_the_raw_credential_value_anywhere(self, home, fakes):
        marker = "RAW-SECRET-MARKER-do-not-leak-9f31"
        secret = '{"claudeAiOauth":{"subscriptionType":"max","raw":"%s"}}' % marker
        write_fake_security(home / "bin", fakes, secret, delay="0.3")
        scoped_tmp = home / "scoped-tmp"
        scoped_tmp.mkdir()
        observed, done = [], threading.Event()

        def watch():
            while not done.is_set():
                observed.append(scan_for_marker(scoped_tmp, marker))
                time.sleep(0.01)

        with ThreadPoolExecutor(max_workers=1) as executor:
            watcher = executor.submit(watch)
            try:
                result = run_script(["tier"], keychain_env(home, TMPDIR=scoped_tmp, STATUSLINE_TIER_CACHE=scoped_tmp / "cache"))
            finally:
                done.set()
            watcher.result()

        leaks = (any(observed), marker in result.out + result.err, scan_for_marker(scoped_tmp, marker))
        assert (result.out, leaks) == ("Max\n", (False, False, False))

    def test_never_leaves_the_raw_credential_on_disk_when_the_reader_is_killed_mid_read(self, home, fakes):
        marker = "RAW-SECRET-MARKER-do-not-leak-interrupted-4f2c"
        secret = '{"claudeAiOauth":{"subscriptionType":"max","raw":"%s"}}' % marker
        write_fake_security(home / "bin", fakes, secret, kill_parent="kill-parent")
        scoped_tmp = home / "scoped-tmp"
        scoped_tmp.mkdir()

        result = run_script(["tier"], keychain_env(home, TMPDIR=scoped_tmp, STATUSLINE_TIER_CACHE=scoped_tmp / "cache"))

        assert (result.code, scan_for_marker(scoped_tmp, marker)) == (-15, False)


class TestStatMtimeEpoch:
    def test_returns_a_single_line_integer_epoch_from_the_real_stat(self, tmp_path):
        target = tmp_path / "some-file"
        target.write_text("irrelevant")

        assert paths.mtime_epoch(str(target)) == int(os.stat(target).st_mtime)

    def test_caches_an_integer_epoch_when_the_hosts_stat_treats_dash_f_as_a_gnu_flag(self, home):
        fake_stat = home / "bin" / "stat"
        fake_stat.write_text(FAKE_GNU_STAT)
        fake_stat.chmod(0o755)
        credentials = home / "credentials.json"
        credentials.write_text('{"subscriptionType":"max"}')
        os.utime(credentials, (1700000123, 1700000123))

        result = run_script(["tier"], file_env(home, STATUSLINE_TIER_CACHE=home / "tier-cache"))

        assert (result.out, (home / "tier-cache").read_text()) == ("Max\n", "1700000123 max\n")


class TestPacingDuration:
    def test_reports_session_duration_in_whole_hours_from_the_session_start(self, home):
        payload = b'{"cost":{"total_duration_ms":%d}}' % ((2 * 3600 + 1500) * 1000)

        result = run_cli(["duration"], private_env(home), stdin=payload, now=1785400000)

        assert result.out == "· ⏱ 2h\n"


class TestFiveHourLimitHappy:
    def test_reports_no_five_hour_limit_when_the_payload_carries_only_the_weekly_window(self):
        assert rows.is_five_hour_limit_absent(WEEKLY_ONLY) is True

    def test_reports_a_five_hour_limit_when_the_payload_carries_both_windows(self):
        assert rows.is_five_hour_limit_absent(BOTH_WINDOWS) is False


class TestFiveHourLimitCorner:
    def test_does_not_report_the_limit_absent_when_the_payload_carries_no_rate_limits(self):
        payload = '{"model":{"display_name":"Opus 5.5"},"cost":{"total_cost_usd":1.23}}'

        assert rows.is_five_hour_limit_absent(payload) is False


class TestFiveHourLimitFailure:
    def test_does_not_report_the_limit_absent_when_the_payload_is_empty(self):
        assert rows.is_five_hour_limit_absent("") is False

    def test_does_not_report_the_limit_absent_when_the_payload_is_cut_off_mid_json(self):
        assert rows.is_five_hour_limit_absent('{"rate_limits":{"seven_day":') is False


class TestSettingsSnapshot:
    def test_keeps_serving_the_snapshotted_command_after_the_settings_file_is_rewritten(self, tmp_path):
        settings = tmp_path / "settings.json"
        settings.write_text('{"statusLine":{"command":"echo snapshotted-command"}}\n')
        snapshot = snapshot_statusline_command(settings)
        settings.write_text('{"statusLine":{"command":"echo a-sibling-sessions-command"}}\n')

        assert snapshot == "echo snapshotted-command"

    def test_reports_failure_when_the_settings_file_is_unreadable(self, tmp_path):
        assert snapshot_statusline_command(tmp_path / "never-written.json") is None
