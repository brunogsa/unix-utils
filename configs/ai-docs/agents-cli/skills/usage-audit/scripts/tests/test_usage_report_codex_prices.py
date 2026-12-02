import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS.parents[2] / "lib" / "review" / "scripts"))
from usage_report_codex_prices import response_cost

RESPONSE_TOKENS = {
    "input_tokens": 151_313,
    "cached_input_tokens": 99_149,
    "cache_write_input_tokens": 0,
    "output_tokens": 4_131,
}


@pytest.mark.parametrize(("model", "cost"), [
    ("gpt-6-astra", 4.964034),
    ("gpt-6.1-sol", 0.9333174),
])
def test_prices_gpt_6_astra_and_gpt_6_1_sol_ultrafast_responses_at_six_times_standard(model, cost):
    assert response_cost(
        model=model, tier="ultrafast", tokens=RESPONSE_TOKENS, day="2026-12-02", cache_ttl=None,
    ) == pytest.approx(cost)


def test_prices_gpt_5_6_sol_at_five_dollars_per_million_input_and_thirty_for_output():
    assert response_cost(
        model="gpt-5.6-sol", tier="standard", tokens=RESPONSE_TOKENS,
        day="2026-12-02", cache_ttl=None,
    ) == pytest.approx(0.4343245)
