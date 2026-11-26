import tomllib
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[2] / "codex" / "config.toml"


def load_config():
    with CONFIG_PATH.open("rb") as handle:
        return tomllib.load(handle)


def test_should_default_codex_to_no_approval_prompts_with_full_disk_and_network_access():
    config = load_config()

    assert config["approval_policy"] == "never"
    assert config["sandbox_mode"] == "danger-full-access"


def test_should_compact_the_main_session_at_200000_tokens():
    config = load_config()

    assert config["model_auto_compact_token_limit"] == 200000


def test_should_show_model_effort_context_weekly_usage_and_thread_cost_with_no_5h_item():
    status_line = load_config()["tui"]["status_line"]

    assert status_line == [
        "model-with-reasoning",
        "context-used",
        "weekly-limit",
        "estimated-thread-cost",
    ]


def test_should_search_the_web_live():
    assert load_config()["web_search"] == "live"



