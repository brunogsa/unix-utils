"""The spend-limit, duration, advisor and filter segments, and
the whole statusline as settings.json's statusLine command
renders it through a fake and, when installed, the real
ccstatusline."""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from statusline_tier_support import (
    ADVISOR_POLICY, CCSTATUSLINE_CONFIG, RENDER_PATH_TAIL, SCRIPTS_DIR, SETTINGS_JSON, make_home, private_env,
    run_cli, snapshot_statusline_command, usage_cache_path, write_fake_security, write_shared_fakes,
)

ESC = "\x1b"
NBSP = " "
LABEL_COLOR = ESC + "[38;2;211;215;207m"
VALUE_COLOR = ESC + "[38;2;114;159;207m"
FIVE_HOUR_BAR = "░░░░░░░░░│░"
WEEKLY_BAR = "│▓▓░░░░░░░░"
ULTRA_PAYLOAD = '{"rate_limits":{"seven_day":{"used_percentage":34,"resets_at":1796277600}}}'
MAX_PAYLOAD = (
    '{"rate_limits":{"five_hour":{"used_percentage":42,"resets_at":1796220000},'
    '"seven_day":{"used_percentage":34,"resets_at":1796277600}}}'
)
WEEKLY_TEXT = f"7d 34% {WEEKLY_BAR} in 6d 14hr 52m"
SGR = re.compile(r"\x1b\[[0-9;]*m")
REAL_CCSTATUSLINE = shutil.which("ccstatusline", path=os.environ.get("PATH", os.defpath))


@pytest.fixture(scope="session")
def fakes(tmp_path_factory):
    return write_shared_fakes(tmp_path_factory)


@pytest.fixture(scope="session")
def statusline_command():
    command = snapshot_statusline_command(SETTINGS_JSON)
    assert command, f"no readable .statusLine.command in {SETTINGS_JSON}"
    return command


@pytest.fixture
def home(tmp_path, fakes):
    """A private HOME whose PATH starts with a fake `security`
    that hangs on a secret read, so no test reaches the real
    Keychain."""
    home = make_home(tmp_path)
    write_fake_security(home / "bin", fakes, "hang")
    return home


def visible_text(text):
    return SGR.sub("", text).replace(NBSP, " ")


def widget(color, text):
    return f"{ESC}[0m{color}{text}{ESC}[39m{ESC}[0m"


def weekly_segment(percent):
    parts = [widget(LABEL_COLOR, "·"), widget(LABEL_COLOR, "7d"), widget(VALUE_COLOR, percent),
             widget(VALUE_COLOR, WEEKLY_BAR), widget(LABEL_COLOR, "in"), widget(VALUE_COLOR, "6d 14hr 52m")]
    return NBSP.join(parts)


def five_hour_segment(percent, timer):
    parts = [widget(LABEL_COLOR, "5h"), widget(VALUE_COLOR, percent), widget(VALUE_COLOR, FIVE_HOUR_BAR),
             widget(LABEL_COLOR, "in"), widget(VALUE_COLOR, timer)]
    return NBSP.join(parts)


def pacing_row(five_hour_percent, timer, weekly_percent):
    return f"{ESC}[0m{NBSP}{five_hour_segment(five_hour_percent, timer)}{NBSP}{weekly_segment(weekly_percent)}"


def filter_env(home, tier_name, payload=None):
    (home / "credentials.json").write_text('{"subscriptionType":"%s"}' % tier_name)
    env = private_env(home, STATUSLINE_CREDENTIALS_FILE=home / "credentials.json",
                      STATUSLINE_TIER_CACHE=home / "tier-cache")
    if payload is not None:
        env["STATUSLINE_PAYLOAD"] = payload
    return env


def filter_three_rows(home, tier_name, row, payload=None):
    stdin = f"[Max] Opus 5.5 $1.23\n{row}\n$209.01 of $1000\n".encode()
    return run_cli(["filter"], filter_env(home, tier_name, payload), stdin=stdin).out


def second_row(text):
    return text.split("\n")[1]


def iso8601_utc(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%S.123Z", time.gmtime(epoch))


def write_timestamped_transcript(path, *stamps):
    lines = []
    for stamp in stamps:
        if stamp == "-":
            lines.append('{"type":"file-history-snapshot","messageId":"msg_snapshot","snapshot":{}}')
        else:
            lines.append(json.dumps({"type": "assistant", "timestamp": stamp, "message": {"id": f"msg_{stamp}"}}))
    path.write_text("".join(line + "\n" for line in lines))


def render_duration(home, duration_ms, transcript, now):
    payload = json.dumps({"cost": {"total_duration_ms": duration_ms}, "transcript_path": str(transcript)})
    return run_cli(["duration"], private_env(home), stdin=payload.encode(), now=now)


def policy_scripts_dir(tmp_path, enabled):
    """A scripts dir holding the policy with ADVISOR_ENABLED
    forced, or none when `enabled` is None."""
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    if enabled is not None:
        text = re.sub(r"(?m)^ADVISOR_ENABLED = .*$", f"ADVISOR_ENABLED = {enabled}", ADVISOR_POLICY.read_text())
        (scripts_dir / "advisor_policy.py").write_text(text)
    return scripts_dir


def write_usage_cache(home, used_cents, limit_cents):
    cache = usage_cache_path(home)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({
        "sessionUsage": 0, "weeklyUsage": 0, "extraUsageEnabled": True, "extraUsageLimit": limit_cents,
        "extraUsageUsed": used_cents, "extraUsageCurrency": "USD",
    }))


def render_home(home, fakes, tier_name=None):
    """HOME wired as an installed workstation: scripts, the
    ccstatusline config, fake ccburn and ccstatusline."""
    (home / ".claude").mkdir(exist_ok=True)
    (home / ".claude" / "scripts").symlink_to(SCRIPTS_DIR)
    config_dir = home / ".config" / "ccstatusline"
    config_dir.mkdir(parents=True)
    shutil.copy(CCSTATUSLINE_CONFIG, config_dir / "settings.json")
    if tier_name is not None:
        (home / ".claude" / ".credentials.json").write_text('{"subscriptionType":"%s"}' % tier_name)
    fakes.link("ccburn", home / "bin")
    fakes.link("ccstatusline", home / "bin")


def render(command, home, payload, path_dirs=(), **env):
    path = ":".join([str(home / "bin"), *path_dirs, RENDER_PATH_TAIL])
    full_env = {"HOME": str(home), "PATH": path, **{key: str(value) for key, value in env.items()}}
    completed = subprocess.run(
        ["bash", "-c", command], input=payload.encode(), capture_output=True, env=full_env, timeout=60, check=False,
    )
    return completed.returncode, completed.stdout.decode("utf-8")


def marker_value(output, marker):
    match = re.search(r"\[" + re.escape(marker) + r":([^]]*)\]", output)
    return match.group(1) if match else None


def advisor_policy_value():
    completed = subprocess.run(["python3", str(ADVISOR_POLICY)], capture_output=True, check=True)
    return completed.stdout.decode().strip()


def fake_ccstatusline_output(home, fakes, widget_json):
    fakes.link("ccstatusline", home / "bin")
    config_dir = home / ".config" / "ccstatusline"
    config_dir.mkdir(parents=True)
    (config_dir / "settings.json").write_text('{"lines":[[%s]]}' % widget_json)
    completed = subprocess.run(
        ["ccstatusline"], input=b"{}", capture_output=True, check=False,
        env={"HOME": str(home), "PATH": f"{home / 'bin'}:{RENDER_PATH_TAIL}"},
    )
    return completed.stdout.decode().rstrip("\n")


class TestSpendLimit:
    @pytest.mark.parametrize(("enabled", "limit_cents", "expected"), [
        ("true", 100000, "$1000\n"),
        ("true", 123456, "$1234.56\n"),
        ("false", 100000, ""),
    ], ids=["whole_dollar_cap_without_cents", "uneven_cap_with_both_cents", "extra_usage_disabled_renders_nothing"])
    def test_renders_the_monthly_spend_cap(self, home, enabled, limit_cents, expected):
        cache = home / "usage.json"
        cache.write_text('{"extraUsageEnabled":%s,"extraUsageLimit":%d}\n' % (enabled, limit_cents))

        result = run_cli(["spend-limit"], private_env(home, STATUSLINE_USAGE_CACHE=cache))

        assert (result.out, result.code) == (expected, 0)

    def test_renders_nothing_when_the_usage_cache_has_not_been_written_yet(self, home):
        result = run_cli(["spend-limit"], private_env(home, STATUSLINE_USAGE_CACHE=home / "never-written.json"))

        assert (result.out, result.code) == ("", 0)


class TestSessionDuration:
    def test_reports_hours_since_the_transcripts_first_entry(self, home):
        now = int(time.time())
        transcript = home / "a-session.jsonl"
        write_timestamped_transcript(transcript, iso8601_utc(now - 3 * 3600 - 900))

        result = render_duration(home, 0, transcript, now)

        assert (result.out, result.code) == ("· ⏱ 3h\n", 0)

    def test_reports_hours_from_the_earliest_entry_when_the_transcript_is_out_of_order(self, home):
        now = int(time.time())
        start = now - 3 * 3600 - 900
        transcript = home / "a-session.jsonl"
        write_timestamped_transcript(
            transcript, iso8601_utc(start + 7200), iso8601_utc(start), iso8601_utc(start + 3600),
        )

        assert render_duration(home, 0, transcript, now).out == "· ⏱ 3h\n"

    def test_reports_hours_from_the_earliest_entry_when_the_transcript_opens_untimestamped(self, home):
        now = int(time.time())
        start = now - 3 * 3600 - 900
        transcript = home / "a-session.jsonl"
        write_timestamped_transcript(transcript, "-", iso8601_utc(start), iso8601_utc(start + 7200))

        assert render_duration(home, 0, transcript, now).out == "· ⏱ 3h\n"

    def test_reports_the_duration_claude_code_sent_when_the_transcript_cannot_be_read(self, home):
        result = render_duration(home, 21600000, home / "a-session-that-was-never-written.jsonl", int(time.time()))

        assert result.out == "· ⏱ 6h\n"

    def test_renders_no_duration_when_neither_the_transcript_nor_the_payload_has_one(self, home):
        result = run_cli(["duration"], private_env(home), stdin=b"{}")

        assert (result.out, result.code) == ("", 0)


class TestAdvisorSegment:
    def test_shows_the_advisor_is_on_when_enabled(self, home, tmp_path):
        result = run_cli(["advisor"], private_env(home), scripts_dir=policy_scripts_dir(tmp_path, True))

        assert result.out == "on\n"

    def test_shows_the_advisor_is_off_despite_native_advisor_metadata(self, home, tmp_path):
        transcript = home / "a-session.jsonl"
        transcript.write_text('{"type":"assistant","advisorModel":"claude-opus-5","message":{"id":"msg_014Qk"}}\n')
        (home / "settings.json").write_text('{"advisorModel":"opus"}')
        env = private_env(home, STATUSLINE_SETTINGS_FILE=home / "settings.json")
        stdin = json.dumps({"transcript_path": str(transcript)}).encode()

        result = run_cli(["advisor"], env, stdin=stdin, scripts_dir=policy_scripts_dir(tmp_path, False))

        assert result.out == "off\n"

    def test_shows_the_advisor_is_off_when_the_policy_is_missing(self, home, tmp_path):
        result = run_cli(["advisor"], private_env(home), scripts_dir=policy_scripts_dir(tmp_path, None))

        assert result.out == "off\n"


class TestPacingRowFilterHappy:
    def test_shows_five_hour_not_applicable_on_an_account_with_no_five_hour_limit(self, home):
        output = filter_three_rows(home, "max", pacing_row("0.0%", "52m", "34.0%"), ULTRA_PAYLOAD)

        assert visible_text(second_row(output)) == f"5h n/a · {WEEKLY_TEXT}"

    def test_keeps_the_5h_label_color_when_showing_not_applicable(self, home):
        output = filter_three_rows(home, "max", pacing_row("0.0%", "52m", "34.0%"), ULTRA_PAYLOAD)

        assert f"{LABEL_COLOR}5h n/a" in second_row(output)

    def test_leaves_the_weekly_segment_byte_for_byte_when_showing_not_applicable(self, home):
        output = filter_three_rows(home, "max", pacing_row("0.0%", "52m", "34.0%"), ULTRA_PAYLOAD)

        assert second_row(output).endswith(f"n/a{ESC}[39m{ESC}[0m{NBSP}{weekly_segment('34%')}")

    def test_keeps_the_five_hour_figures_on_an_account_with_a_five_hour_limit(self, home):
        output = filter_three_rows(home, "max", pacing_row("42.0%", "52m", "34.0%"), MAX_PAYLOAD)

        assert visible_text(second_row(output)) == f"5h 42% {FIVE_HOUR_BAR} in 52m · {WEEKLY_TEXT}"


class TestPacingRowFilterCorner:
    def test_follows_a_plan_switch_on_the_very_next_render(self, home):
        ultra_env = filter_env(home, "max", ULTRA_PAYLOAD)
        max_env = dict(ultra_env, STATUSLINE_PAYLOAD=MAX_PAYLOAD)

        renders = [
            run_cli(["filter"], env, stdin=f"tier\n{pacing_row(five, '52m', '34.0%')}\n".encode()).out
            for env, five in ((ultra_env, "0.0%"), (max_env, "42.0%"))
        ]

        assert [visible_text(second_row(text)) for text in renders] == [
            f"5h n/a · {WEEKLY_TEXT}", f"5h 42% {FIVE_HOUR_BAR} in 52m · {WEEKLY_TEXT}",
        ]

    def test_still_drops_the_pacing_row_for_an_enterprise_account(self, home):
        output = filter_three_rows(home, "enterprise", pacing_row("0.0%", "52m", "34.0%"), ULTRA_PAYLOAD)

        assert visible_text(output) == "[Max] Opus 5.5 $1.23\n$209.01 of $1000\n"


class TestPacingRowFilterFailure:
    def test_keeps_the_five_hour_figures_when_no_payload_reaches_the_filter(self, home):
        output = filter_three_rows(home, "max", pacing_row("0.0%", "52m", "34.0%"))

        assert visible_text(second_row(output)) == f"5h 0% {FIVE_HOUR_BAR} in 52m · {WEEKLY_TEXT}"

    def test_keeps_a_pacing_row_with_no_separator_unchanged(self, home):
        row = f"{ESC}[0m{NBSP}{five_hour_segment('0.0%', '52m')}"

        output = filter_three_rows(home, "max", row, ULTRA_PAYLOAD)

        assert visible_text(second_row(output)) == f"5h 0% {FIVE_HOUR_BAR} in 52m"


class TestFakeCcstatuslineExitStatus:
    def test_renders_an_exit_n_token_when_a_custom_command_widget_exits_non_zero(self, home, fakes):
        output = fake_ccstatusline_output(home, fakes, '{"type":"custom-command","id":"broken","commandPath":"exit 3"}')

        assert output == "[broken:[Exit: 3]]"

    def test_omits_a_custom_command_widget_that_exits_zero_with_empty_stdout(self, home, fakes):
        output = fake_ccstatusline_output(home, fakes, '{"type":"custom-command","id":"quiet","commandPath":"exit 0"}')

        assert output == ""


class TestStatusLineRender:
    def test_renders_every_segment_and_both_windows(self, home, fakes, statusline_command):
        render_home(home, fakes, "max")
        now = int(time.time())
        payload = json.dumps({
            "model": {"display_name": "Sonnet 5"}, "effort": {"level": "high"},
            "context_window": {"context_window_size": 200000, "used_percentage": 34},
            "cost": {"total_cost_usd": 1.23, "total_duration_ms": 7500000},
            "rate_limits": {"five_hour": {"used_percentage": 40, "resets_at": now + 5040},
                            "seven_day": {"used_percentage": 55, "resets_at": now + 453600}},
        })
        builtins = ["model", "thinking-effort", "context-length", "context-percentage", "session-cost",
                    "session-usage", "reset-timer", "weekly-usage", "weekly-reset-timer"]

        _, output = render(statusline_command, home, payload)

        segments = [marker_value(output, name) for name in ("tier", "advisor", "duration")]
        assert (segments, all(marker_value(output, name) for name in builtins)) == (
            ["Max", advisor_policy_value(), "· ⏱ 2h"], True,
        )

    def test_renders_the_shared_advisor_status_without_a_native_advisor_setting(self, home, fakes, statusline_command):
        render_home(home, fakes, "max")

        _, output = render(statusline_command, home, '{"model":{"display_name":"Sonnet 5"},"cost":{"total_duration_ms":0}}')

        assert marker_value(output, "advisor") == advisor_policy_value()

    def test_renders_the_remaining_segments_when_the_cost_segment_has_no_data_yet(self, home, fakes, statusline_command):
        render_home(home, fakes, "max")

        _, output = render(statusline_command, home, '{"model":{"display_name":"Sonnet 5"},"effort":{"level":"high"}}')

        assert (marker_value(output, "tier"), marker_value(output, "session-cost")) == ("Max", None)

    def test_renders_nothing_and_exits_zero_when_ccstatusline_or_ccburn_is_missing(self, tmp_path, statusline_command):
        completed = subprocess.run(
            ["bash", "-c", statusline_command], input=b"{}", capture_output=True, check=False,
            env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
        )

        assert (completed.stdout, completed.returncode) == (b"", 0)

    def test_omits_the_tier_segment_rather_than_an_exit_n_token_when_tier_data_is_missing(
        self, home, fakes, statusline_command,
    ):
        render_home(home, fakes)

        _, output = render(statusline_command, home, '{"model":{"display_name":"Sonnet 5"}}',
                           STATUSLINE_KEYCHAIN_TIMEOUT_SECS=1)

        assert ("[tier:" in output, marker_value(output, "model")) == (False, "Sonnet 5")


def lines_matching(pattern, text):
    return sum(1 for line in text.split("\n") if re.search(pattern, line))


def real_render(home, fakes, statusline_command, tier_name, payload):
    render_home(home, fakes, tier_name)
    (home / "bin" / "ccstatusline").unlink()
    write_fake_security(home / "bin", fakes, '{"claudeAiOauth":{"subscriptionType":"%s"}}' % tier_name)
    _, raw = render(statusline_command, home, payload, path_dirs=[os.path.dirname(REAL_CCSTATUSLINE)])
    return visible_text(raw).rstrip("\n")


@pytest.mark.skipif(REAL_CCSTATUSLINE is None, reason="ccstatusline is not installed (run install.sh)")
class TestStatusLineRealRender:
    def test_renders_each_builtin_widget_raw_with_no_duplicate_label_and_no_stray_padding(
        self, home, fakes, statusline_command,
    ):
        write_usage_cache(home, 20901, 100000)
        now = int(time.time())
        payload = json.dumps({
            "model": {"display_name": "Sonnet 5"}, "effort": {"level": "high"},
            "context_window": {"context_window_size": 200000, "used_percentage": 47.86},
            "cost": {"total_cost_usd": 1.23, "total_duration_ms": 21600000},
            "rate_limits": {"five_hour": {"used_percentage": 40, "resets_at": now + 5040},
                            "seven_day": {"used_percentage": 55, "resets_at": now + 453600}},
        })

        output = real_render(home, fakes, statusline_command, "max", payload)

        lines = output.split("\n")
        labels = r"Ctx: |Ctx Used: |Ctx Left: |Cost: |Session: |Weekly: |Reset: |Weekly Reset: "
        assert [lines_matching(labels, output), lines_matching(r"[0-9]\s+%", output),
                lines_matching(r"[0-9]\s{2,}h\s*$", output), "6h" in output] == [0, 0, 0, True]
        assert lines_matching(r"[0-9]+\.[0-9]+%", output) == 0
        assert re.search(r"Ctx [0-9]+\.[0-9]+k\s+48%", output)
        assert "[Max]" in output
        assert re.search(r"Ctx [0-9]+\.[0-9]+k", output)
        assert "⏱ 6h" in output
        assert not re.search(r"\$\s+\$", output)
        assert (bool(re.search(r"[0-9]+\.[0-9]+k", output)), "$1.23" in output) == (True, True)
        assert ("5h 40% ▓▓▓▓░░░│░░ in " in output, "7d 55% ▓▓│▓▓▓░░░░ in " in output) == (True, True)
        assert (lines[0].endswith("6h"), bool(re.search(r"[0-9]+(d|hr|m)$", lines[1]))) == (True, True)
        assert "Advisor" not in output
        edges_clean = all(line == line.strip() for line in lines[:2])
        assert (not re.search(r"\S\s{2,}\S", output), edges_clean) == (True, True)
        assert ("of $1000" not in output, len(lines)) == (True, 2)

    def test_omits_the_pacing_row_for_an_enterprise_account(self, home, fakes, statusline_command):
        write_usage_cache(home, 20901, 100000)
        payload = json.dumps({
            "model": {"display_name": "Sonnet 5"}, "effort": {"level": "high"},
            "context_window": {"context_window_size": 200000, "used_percentage": 47.86},
            "cost": {"total_cost_usd": 1.23, "total_duration_ms": 21600000},
        })

        output = real_render(home, fakes, statusline_command, "enterprise", payload)

        lines = output.split("\n")
        assert (len(lines), lines_matching(r"5h|7d|Loading", output)) == (2, 0)
        assert "[Enterprise]" in output
        assert lines[1] == "$209.01 of $1000"

    def test_shows_5h_not_applicable_for_an_account_with_no_five_hour_limit(self, home, fakes, statusline_command):
        resets_7d = int(time.time()) + 6 * 86400
        payload = '{"model":{"display_name":"Opus 5.5"},"rate_limits":{"seven_day":{"used_percentage":34,"resets_at":%d}}}'

        output = real_render(home, fakes, statusline_command, "max", payload % resets_7d)

        assert output.split("\n")[1].startswith("5h n/a · 7d 34% ")
