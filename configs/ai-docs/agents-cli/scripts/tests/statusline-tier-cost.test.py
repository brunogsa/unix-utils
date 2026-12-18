"""The session-cost and subagent-cost segments, priced from the
session's transcripts against a synthetic model-rate catalog."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from statusline_tier_support import SCRIPTS_DIR, SYSTEM_PATH, make_home, private_env, run_cli
from statusline_tier import pricing, proc, rates

SANDBOX_SCAN_TIMEOUT_SECS = 60
UNKNOWN_MODEL = "a-model-the-installed-catalog-has-never-heard-of"
FIXTURE_CATALOG = (
    "//! synthetic catalog fixture\n"
    "schema_version:1,pricing_tiers:"
    "{tier_sonnet:{input:2,output:10,cache_write_5m:2.5,cache_write_1h:4,cache_read:0.2},"
    "tier_haiku:{input:1,output:5,cache_write_5m:1.25,cache_write_1h:2,cache_read:0.1},"
    "tier_opus55:{input:4,output:20,cache_write_5m:5,cache_write_1h:8,cache_read:0.2}},"
    "models:["
    '{id:"claude-sonnet-5",pricing:"tier_sonnet"},'
    '{id:"claude-haiku-4-5",pricing:"tier_haiku"},'
    '{id:"claude-opus-5-5",pricing:"tier_opus55"},'
    '{id:"claude-opus-9",pricing:{input:6,output:30,cache_write_5m:7.5,cache_write_1h:12,cache_read:0.6}}'
    "]\n"
)
ADVISOR_CONSULT_ON_OPUS_9 = (
    '{"type":"advisor_message","model":"claude-opus-9","input_tokens":114090,"output_tokens":7139,'
    '"cache_read_input_tokens":0,"cache_creation_input_tokens":0}'
)
UNKNOWN_ADVISOR_CONSULT = (
    '{"type":"advisor_message","model":"%s","input_tokens":114090,"output_tokens":7139}' % UNKNOWN_MODEL
)
MAIN_REPLY_USAGE = (
    '"input_tokens":3,"output_tokens":4213,"cache_read_input_tokens":190000,"cache_creation_input_tokens":2646,'
    '"cache_creation":{"ephemeral_1h_input_tokens":2646,"ephemeral_5m_input_tokens":0}'
)
FIRST_ITERATION = (
    '{"type":"message","input_tokens":1,"output_tokens":26,"cache_read_input_tokens":95000,'
    '"cache_creation_input_tokens":1073,"cache_creation":{"ephemeral_1h_input_tokens":1073,"ephemeral_5m_input_tokens":0}}'
)
LAST_ITERATION = (
    '{"type":"message","input_tokens":2,"output_tokens":4187,"cache_read_input_tokens":95000,'
    '"cache_creation_input_tokens":1573,"cache_creation":{"ephemeral_1h_input_tokens":1573,"ephemeral_5m_input_tokens":0}}'
)


class Session:
    """A private HOME holding one session transcript, its
    subagents directory and the fixture catalog binary."""

    def __init__(self, home):
        self.home = home
        self.transcript = home / "projects" / "a-project" / "a-session.jsonl"
        self.subagents = home / "projects" / "a-project" / "a-session" / "subagents"
        self.subagents.mkdir(parents=True)
        self.transcript.write_text("")
        self.catalog = home / "claude-fixture-binary"
        self.catalog.write_text(FIXTURE_CATALOG)
        self.rates_cache = home / "model-rates-cache.json"

    def env(self, binary=None, **caller_env):
        """The caller's variables, then this fixture's own
        pinned timeouts, so a loaded machine cannot decide the
        figure."""
        settings = dict(caller_env)
        settings.setdefault(
            "PATH",
            os.pathsep.join((str(self.home / "bin"), str(Path(sys.executable).parent), SYSTEM_PATH)),
        )
        settings.update({
            "STATUSLINE_CLAUDE_BINARY": binary or self.catalog,
            "STATUSLINE_MODEL_RATES_CACHE": self.rates_cache,
            "STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS": SANDBOX_SCAN_TIMEOUT_SECS,
            "STATUSLINE_MODEL_RATES_TIMEOUT_SECS": SANDBOX_SCAN_TIMEOUT_SECS,
        })
        return private_env(self.home, **settings)

    def agent(self, name):
        return self.subagents / f"agent-{name}.jsonl"

    def render(self, mode, main_cost=0, transcript=None, **overrides):
        """`overrides` go to env(), so `binary=` picks the
        catalog."""
        payload = {"cost": {"total_cost_usd": main_cost}, "transcript_path": str(transcript or self.transcript)}
        stdin = json.dumps(payload).encode()
        return run_cli([mode], self.env(**overrides), stdin=stdin)


def replies(path, model, usage_json, count):
    """Write `count` distinct assistant replies of one model."""
    lines = [
        '{"type":"assistant","message":{"id":"msg_%s_%02d","model":"%s","usage":%s}}\n'
        % (path.stem, number, model, usage_json)
        for number in range(1, count + 1)
    ]
    path.write_text("".join(lines))


def advisor_consult_entry(message_id, consult_json):
    """A main-model reply whose iterations carry one advisor
    consult."""
    return '{"type":"assistant","message":{"id":"%s","model":"claude-sonnet-5","usage":{%s,"iterations":[%s,%s,%s]}}}\n' % (
        message_id, MAIN_REPLY_USAGE, FIRST_ITERATION, consult_json, LAST_ITERATION,
    )


def make_unscannable(path):
    """Replace a transcript with a directory so reading it
    fails."""
    if path.exists():
        path.unlink()
    path.mkdir(parents=True)


def rates_cache_key(binary):
    real = os.path.realpath(binary)
    return f"{real}@{int(os.stat(real).st_mtime)}"


@pytest.fixture
def sandbox(tmp_path):
    return make_home(tmp_path)


@pytest.fixture
def session(sandbox):
    return Session(sandbox)


class TestSubagentCostHappy:
    def test_should_report_every_subagents_spend_as_a_single_addendum_term(self, session):
        replies(session.agent("aa11"), "claude-sonnet-5",
                '{"input_tokens":137,"output_tokens":4213,"cache_creation_input_tokens":38093,"cache_read_input_tokens":55125}', 6)
        replies(session.agent("bb22"), "claude-haiku-4-5",
                '{"input_tokens":89,"output_tokens":1247,"cache_creation_input_tokens":17032,"cache_read_input_tokens":21908}', 4)
        assert session.render("subagent-cost", main_cost=1.37).out == "+ $1.01\n"

    def test_should_render_nothing_when_the_session_spawned_no_subagents(self, session):
        result = session.render("subagent-cost", main_cost=2.25)
        assert (result.out, result.code) == ("", 0)

    def test_should_price_an_opus_5_5_subagent_at_its_catalog_rate_with_no_floor_marker(self, session):
        replies(session.agent("o55"), "claude-opus-5-5", '{"output_tokens":1000,"cache_read_input_tokens":5000}', 1)
        assert session.render("subagent-cost").out == "+ $0.02\n"

    def test_should_price_a_model_that_first_appears_in_a_newer_catalog_with_no_script_edit(self, session):
        replies(session.agent("o9"), "claude-opus-9", '{"output_tokens":2000}', 1)
        assert session.render("subagent-cost").out == "+ $0.06\n"

    def test_should_report_the_main_sessions_advisor_consults_even_when_no_subagent_ran(self, session):
        session.subagents.rmdir()
        session.transcript.write_text(advisor_consult_entry("msg_main_consult", ADVISOR_CONSULT_ON_OPUS_9))
        result = session.render("subagent-cost")
        assert (result.out, result.code) == ("+ $0.90\n", 0)

    def test_should_add_the_main_sessions_and_each_subagents_advisor_consults_to_the_subagents_spend(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_main_consult", ADVISOR_CONSULT_ON_OPUS_9))
        session.agent("adv1").write_text(advisor_consult_entry(
            "msg_subagent_consult",
            '{"type":"advisor_message","model":"claude-opus-5-5","input_tokens":114090,"output_tokens":7139}',
        ))
        assert session.render("subagent-cost").out == "+ $1.59\n"

    def test_should_render_nothing_when_the_main_session_consulted_no_advisor_and_spawned_no_subagents(self, session):
        replies(session.transcript, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        result = session.render("subagent-cost")
        assert (result.out, result.code) == ("", 0)


class TestSubagentCostCorner:
    def test_should_bill_a_streamed_reply_once_at_its_final_token_count(self, session):
        session.agent("cc33").write_text(
            '{"type":"assistant","message":{"id":"msg_stream","model":"claude-sonnet-5","usage":{"cache_read_input_tokens":190000,"output_tokens":8}}}\n'
            '{"type":"assistant","message":{"id":"msg_stream","model":"claude-sonnet-5","usage":{"cache_read_input_tokens":190000,"output_tokens":4213}}}\n'
        )
        assert session.render("subagent-cost").out == "+ $0.08\n"

    def test_should_price_a_dated_model_alias_at_its_base_models_rate(self, session):
        replies(session.agent("dd44"), "claude-haiku-4-5-20251001", '{"output_tokens":2800,"cache_read_input_tokens":190000}', 4)
        assert session.render("subagent-cost").out == "+ $0.13\n"

    def test_should_mark_the_total_as_a_floor_when_a_subagent_ran_on_a_model_with_no_known_rate(self, session):
        replies(session.agent("ee55"), "claude-sonnet-5", '{"output_tokens":4213,"cache_read_input_tokens":55125}', 2)
        replies(session.agent("ff66"), UNKNOWN_MODEL, '{"output_tokens":4213,"cache_read_input_tokens":55125}', 3)
        assert session.render("subagent-cost").out == "+ ~$0.11\n"

    def test_should_bill_only_this_sessions_subagents_not_a_sibling_sessions(self, session):
        replies(session.agent("1177"), "claude-sonnet-5", '{"output_tokens":31000}', 2)
        sibling = session.home / "projects" / "a-project" / "subagents"
        sibling.mkdir()
        replies(sibling / "agent-2288.jsonl", "claude-sonnet-5", '{"output_tokens":31000}', 2)
        assert session.render("subagent-cost").out == "+ $0.62\n"

    def test_should_skip_a_request_that_came_back_as_an_api_error(self, session):
        agent = session.agent("3399")
        replies(agent, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        with agent.open("a") as handle:
            handle.write('{"type":"assistant","isApiErrorMessage":true,"message":{"id":"msg_failed",'
                         '"model":"claude-sonnet-5","usage":{"output_tokens":31000}}}\n')
        assert session.render("subagent-cost").out == "+ $0.62\n"

    def test_should_keep_summing_when_a_live_transcripts_last_line_is_only_half_written(self, session):
        agent = session.agent("44aa")
        replies(agent, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        with agent.open("a") as handle:
            handle.write('{"type":"assistant","message":{"id":"msg_partial","mod')
        assert session.render("subagent-cost").out == "+ $0.62\n"

    def test_should_render_nothing_when_every_subagent_is_priced_and_together_they_cost_under_a_cent(self, session):
        replies(session.agent("66cc"), "claude-sonnet-5", '{"output_tokens":100}', 1)
        assert session.render("subagent-cost", main_cost=2.25).out == ""

    def test_should_price_subagents_whatever_scan_timeout_the_callers_environment_carries(self, session):
        replies(session.agent("77dd"), "claude-sonnet-5", '{"output_tokens":31000}', 2)
        result = session.render("subagent-cost", main_cost=2.25,
                                STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS=0, STATUSLINE_MODEL_RATES_TIMEOUT_SECS=0)
        assert result.out == "+ $0.62\n"

    def test_should_still_report_a_floor_when_the_only_subagents_that_ran_had_no_known_rate(self, session):
        replies(session.agent("77dd"), UNKNOWN_MODEL, '{"output_tokens":31000}', 2)
        assert session.render("subagent-cost", main_cost=2.25).out == "+ ~$0.00\n"

    def test_should_not_raise_the_floor_marker_for_a_turn_that_spent_no_tokens(self, session):
        agent = session.agent("55bb")
        replies(agent, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        with agent.open("a") as handle:
            handle.write('{"type":"assistant","message":{"id":"msg_synthetic","model":"<synthetic>","usage":'
                         '{"input_tokens":0,"output_tokens":0,"cache_creation_input_tokens":0,"cache_read_input_tokens":0}}}\n')
        assert session.render("subagent-cost").out == "+ $0.62\n"

    def test_should_bill_a_1_hour_cache_write_at_double_the_5_minute_rate(self, session):
        session.agent("1h88").write_text(
            '{"type":"assistant","message":{"id":"msg_1h","model":"claude-sonnet-5","usage":{"input_tokens":53,'
            '"output_tokens":612,"cache_read_input_tokens":9188,"cache_creation_input_tokens":48300,'
            '"cache_creation":{"ephemeral_1h_input_tokens":48213,"ephemeral_5m_input_tokens":0}}}}\n'
        )
        assert session.render("subagent-cost").out == "+ $0.20\n"

    def test_should_bill_a_5_minute_cache_write_at_its_own_lower_rate(self, session):
        session.agent("5m77").write_text(
            '{"type":"assistant","message":{"id":"msg_5m","model":"claude-sonnet-5","usage":{"input_tokens":41,'
            '"output_tokens":389,"cache_read_input_tokens":6720,"cache_creation_input_tokens":22150,'
            '"cache_creation":{"ephemeral_1h_input_tokens":0,"ephemeral_5m_input_tokens":22150}}}}\n'
        )
        assert session.render("subagent-cost").out == "+ $0.06\n"

    def test_should_bill_a_legacy_entrys_flat_cache_field_at_the_5_minute_rate_when_it_has_no_ttl_breakdown(self, session):
        replies(session.agent("leg66"), "claude-sonnet-5",
                '{"input_tokens":19,"output_tokens":274,"cache_read_input_tokens":5031,"cache_creation_input_tokens":15820}', 1)
        assert session.render("subagent-cost").out == "+ $0.04\n"

    def test_should_reuse_a_cached_rate_instead_of_re_reading_the_catalog_on_every_render(self, session):
        replies(session.agent("cache"), "claude-sonnet-5", '{"output_tokens":1000}', 1)
        injected = {"claude-sonnet-5": {"input": 0, "output": 0.0009, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0}}
        session.rates_cache.write_text(json.dumps({"key": rates_cache_key(session.catalog), "rates": injected}))
        assert session.render("subagent-cost").out == "+ $0.90\n"

    def test_should_re_read_the_catalog_once_the_cached_key_no_longer_matches_the_binarys_mtime(self, session):
        replies(session.agent("upgrade"), "claude-sonnet-5", '{"output_tokens":1000}', 1)
        stale_key = rates_cache_key(session.catalog).rsplit("@", 1)[0] + "@1"
        stale = {"claude-sonnet-5": {"input": 0, "output": 0.0009, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0}}
        session.rates_cache.write_text(json.dumps({"key": stale_key, "rates": stale}))
        assert session.render("subagent-cost").out == "+ $0.01\n"

    def test_should_rebuild_a_malformed_rate_cache_from_the_catalog(self, session):
        replies(session.agent("cache"), "claude-sonnet-5", '{"output_tokens":1000}', 1)
        session.rates_cache.write_text('{"key":')

        result = session.render("subagent-cost")

        assert (result.out, result.code) == ("+ $0.01\n", 0)
        assert json.loads(session.rates_cache.read_text())["key"] == rates_cache_key(session.catalog)

    def test_should_price_from_the_catalog_when_the_rate_cache_is_a_named_pipe(self, session, monkeypatch):
        replies(session.agent("cache"), "claude-sonnet-5", '{"output_tokens":1000}', 1)
        os.mkfifo(session.rates_cache)

        def open_without_blocking_on_the_pipe(path, *args, **kwargs):
            target = Path(path)
            if target == session.rates_cache and target.is_fifo():
                pytest.fail("Opening the rate cache pipe would wait for a writer")
            return open(path, *args, **kwargs)

        monkeypatch.setattr(rates, "open", open_without_blocking_on_the_pipe, raising=False)

        result = session.render("subagent-cost")

        assert (result.out, result.code) == ("+ $0.01\n", 0)
        assert session.rates_cache.is_file()

    def test_should_price_at_the_last_read_rates_when_the_upgraded_binary_no_longer_carries_a_readable_catalog(self, session):
        replies(session.agent("compiled"), "claude-sonnet-5", '{"output_tokens":1000}', 1)
        compiled_binary = session.home / "claude-compiled-binary"
        compiled_binary.write_text("compiled bytecode with no plain-text catalog\n")
        older_binary_key = rates_cache_key(session.catalog)
        last_read = {"claude-sonnet-5": {"input": 0, "output": 0.0009, "cache_write_5m": 0, "cache_write_1h": 0, "cache_read": 0}}
        session.rates_cache.write_text(json.dumps({"key": older_binary_key, "rates": last_read}))
        assert session.render("subagent-cost", binary=compiled_binary).out == "+ $0.90\n"

    def test_should_mark_the_addendum_a_floor_when_only_the_main_sessions_advisor_consult_had_no_known_rate(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_main_consult", UNKNOWN_ADVISOR_CONSULT))
        replies(session.agent("adv2"), "claude-sonnet-5", '{"output_tokens":31000}', 2)
        assert session.render("subagent-cost").out == "+ ~$0.62\n"

    def test_should_report_the_subagents_spend_as_complete_when_the_main_sessions_transcript_is_missing(self, session):
        replies(session.agent("ok"), "claude-sonnet-5", '{"output_tokens":31000}', 2)
        session.transcript.unlink()
        assert session.render("subagent-cost").out == "+ $0.62\n"


class TestSubagentCostFailure:
    def test_should_render_nothing_and_exit_zero_when_the_session_has_no_transcript_to_price(self, sandbox):
        result = run_cli(["subagent-cost"], private_env(sandbox), stdin=b"{}")
        assert (result.out, result.code) == ("", 0)

    def test_should_render_a_bare_question_mark_when_subagents_ran_but_no_catalog_can_be_read(self, session):
        replies(session.agent("nocat"), "claude-sonnet-5", '{"output_tokens":31000}', 2)
        assert session.render("subagent-cost", binary=session.home / "no-such-binary").out == "+ ?\n"

    def test_should_render_unknown_cost_when_the_compiled_catalog_has_no_cached_rates(self, session):
        replies(session.agent("compiled"), "claude-sonnet-5", '{"output_tokens":1000}', 1)
        compiled_binary = session.home / "claude-compiled-binary"
        compiled_binary.write_text("compiled bytecode with no plain-text catalog\n")

        result = session.render("subagent-cost", binary=compiled_binary)

        assert (result.out, result.code) == ("+ ?\n", 0)
        assert not session.rates_cache.exists()

    def test_should_mark_the_addendum_a_floor_when_a_subagents_transcript_cannot_be_scanned(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_main_consult", ADVISOR_CONSULT_ON_OPUS_9))
        make_unscannable(session.agent("a"))
        assert session.render("subagent-cost").out == "+ ~$0.90\n"

    def test_should_mark_the_addendum_a_floor_when_the_main_sessions_transcript_cannot_be_scanned(self, session):
        replies(session.agent("ok"), "claude-sonnet-5", '{"output_tokens":31000}', 2)
        make_unscannable(session.transcript)
        assert session.render("subagent-cost").out == "+ ~$0.62\n"

    def test_should_render_a_bare_question_mark_when_no_subagent_ran_and_the_main_transcript_cannot_be_scanned(self, session):
        session.subagents.rmdir()
        make_unscannable(session.transcript)
        result = session.render("subagent-cost")
        assert (result.out, result.code) == ("+ ?\n", 0)


class TestSessionCostHappy:
    def test_should_price_the_sessions_own_transcript_so_a_resumed_session_keeps_its_spend(self, session):
        replies(session.transcript, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        result = session.render("session-cost")
        assert (result.out, result.code) == ("$0.62\n", 0)

    def test_should_leave_advisor_consults_out_of_the_main_models_own_session_cost(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_main_consult", ADVISOR_CONSULT_ON_OPUS_9))
        result = session.render("session-cost")
        assert (result.out, result.code) == ("$0.09\n", 0)


class TestSessionCostCorner:
    def test_should_mark_the_session_total_as_a_floor_when_the_session_ran_on_a_model_with_no_known_rate(self, session):
        replies(session.transcript, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        with session.transcript.open("a") as handle:
            handle.write('{"type":"assistant","message":{"id":"msg_main_unrated","model":"%s","usage":{"output_tokens":31000}}}\n'
                         % UNKNOWN_MODEL)
        result = session.render("session-cost")
        assert (result.out, result.code) == ("~$0.62\n", 0)

    def test_should_not_mark_the_session_cost_a_floor_when_only_an_advisor_consult_had_no_known_rate(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_main_consult", UNKNOWN_ADVISOR_CONSULT))
        assert session.render("session-cost").out == "$0.09\n"


class TestSessionCostFailure:
    def test_should_fall_back_to_claude_codes_reported_cost_when_no_catalog_can_be_read(self, session):
        replies(session.transcript, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        assert session.render("session-cost", main_cost=4.75, binary=session.home / "no-such-binary").out == "$4.75\n"

    def test_should_report_the_cost_claude_code_sent_when_the_session_transcript_cannot_be_read(self, session):
        missing = session.home / "a-session-that-was-never-written.jsonl"
        assert session.render("session-cost", main_cost=4.75, transcript=missing).out == "$4.75\n"

    def test_should_render_nothing_and_exit_zero_when_neither_the_transcript_nor_claude_code_offers_a_cost(self, sandbox):
        result = run_cli(["session-cost"], private_env(sandbox), stdin=b"{}")
        assert (result.out, result.code) == ("", 0)


def priced_figures(session):
    """The four figures pricing the session's transcript
    yields."""
    deadline = proc.Deadline(SANDBOX_SCAN_TIMEOUT_SECS)
    model_rates = rates.read_model_rates(session.env(), SCRIPTS_DIR, deadline)
    figures = pricing.price_transcripts([str(session.transcript)], model_rates, deadline)
    return "%.6f %d %.6f %d" % (
        figures.executor_cost, figures.executor_unpriced, figures.advisor_cost, figures.advisor_unpriced,
    )


class TestTranscriptPricing:
    def test_should_price_nothing_when_given_no_transcripts_at_all(self):
        figures = pricing.price_transcripts([], {}, proc.Deadline(SANDBOX_SCAN_TIMEOUT_SECS))
        assert figures == pricing.Figures(0, 0, 0, 0)

    def test_should_price_an_advisor_consult_apart_from_the_main_models_reply_at_the_advisors_own_rate(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_consult", ADVISOR_CONSULT_ON_OPUS_9))
        assert priced_figures(session) == "0.090720 0 0.898710 0"

    def test_should_count_an_advisor_consult_on_a_model_with_no_known_rate_as_unpriced(self, session):
        session.transcript.write_text(advisor_consult_entry("msg_consult", UNKNOWN_ADVISOR_CONSULT))
        assert priced_figures(session) == "0.090720 0 0.000000 1"

    def test_should_price_an_advisor_consults_cache_reads_and_1_hour_writes_at_the_advisors_cache_rates(self, session):
        session.transcript.write_text(advisor_consult_entry(
            "msg_consult",
            '{"type":"advisor_message","model":"claude-opus-9","input_tokens":100,"output_tokens":1000,'
            '"cache_read_input_tokens":200000,"cache_creation_input_tokens":10000,'
            '"cache_creation":{"ephemeral_1h_input_tokens":10000,"ephemeral_5m_input_tokens":0}}',
        ))
        assert priced_figures(session) == "0.090720 0 0.270600 0"

    def test_should_bill_a_streamed_replys_advisor_consult_once_not_once_per_flush(self, session):
        entry = advisor_consult_entry("msg_consult", ADVISOR_CONSULT_ON_OPUS_9)
        session.transcript.write_text(entry + entry)
        assert priced_figures(session) == "0.090720 0 0.898710 0"

    def test_should_report_no_advisor_spend_for_a_reply_logged_before_iterations_existed(self, session):
        replies(session.transcript, "claude-sonnet-5", '{"output_tokens":31000}', 2)
        assert priced_figures(session) == "0.620000 0 0.000000 0"
