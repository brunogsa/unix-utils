import json
from importlib import import_module
from pathlib import Path


def response_block(*, output_tokens, cache_read_tokens, iterations, message_id="msg_01VQE6P1MX26VKCDESCS"):
    return {
        "type": "assistant",
        "timestamp": "2026-12-16T15:00:00Z",
        "requestId": "req_01HJK7ZC5Y6Z8MQPQ9N3",
        "message": {
            "id": message_id,
            "role": "assistant",
            "model": "claude-sonnet-5",
            "usage": {
                "output_tokens": output_tokens,
                "cache_read_input_tokens": cache_read_tokens,
                "iterations": iterations,
            },
        },
    }


def test_response_keeps_first_advisor_usage_as_token_peaks_grow(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    usage_report_scan = import_module("usage_report_scan")

    main_iteration = {"type": "message"}
    first_advisor = {
        "type": "advisor_message",
        "model": "claude-opus-5",
        "input_tokens": 500,
        "output_tokens": 30,
    }
    later_advisor = {**first_advisor, "output_tokens": 90}
    blocks = [
        response_block(output_tokens=10, cache_read_tokens=400, iterations=[main_iteration]),
        response_block(
            output_tokens=35, cache_read_tokens=500, iterations=[main_iteration, first_advisor],
        ),
        response_block(
            output_tokens=80, cache_read_tokens=700, iterations=[main_iteration, later_advisor],
        ),
        response_block(
            output_tokens=12, cache_read_tokens=45, iterations=[later_advisor],
            message_id="msg_01VQE6P1MX26VKCDESCT",
        ),
    ]
    transcript = tmp_path / "session.jsonl"
    transcript.write_text("".join(f"{json.dumps(block)}\n" for block in blocks), encoding="utf-8")

    index = usage_report_scan.prescan_responses(transcript)

    billing_key = ("msg_01VQE6P1MX26VKCDESCS", "req_01HJK7ZC5Y6Z8MQPQ9N3")
    other_billing_key = ("msg_01VQE6P1MX26VKCDESCT", "req_01HJK7ZC5Y6Z8MQPQ9N3")
    assert index.advisor_entries == {billing_key: [first_advisor], other_billing_key: [later_advisor]}
    assert index.peak_output == {billing_key: 80, other_billing_key: 12}
    assert index.peak_cache_read == {billing_key: 700, other_billing_key: 45}
