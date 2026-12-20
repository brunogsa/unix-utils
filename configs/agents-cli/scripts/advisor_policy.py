"""Custom-advisor policy shared by both harnesses."""

ADVISOR_ENABLED = False


def advisor_status():
    return "on" if ADVISOR_ENABLED is True else "off"


def dispatch_denial(payload, tool_input, *, is_codex_spawn):
    if advisor_status() == "off":
        return "custom-advisor is off."
    if not is_codex_spawn:
        return None
    if payload.get("agent_type") == "custom-advisor":
        return "custom-advisor cannot spawn another custom-advisor."

    fork_turns = tool_input.get("fork_turns")
    is_fresh_spawn = (
        isinstance(fork_turns, str)
        and fork_turns.strip().lower() == "none"
        and "fork_context" not in tool_input
    )
    if is_fresh_spawn:
        return None

    is_fresh_legacy_spawn = (
        payload.get("tool_name") == "spawn_agent"
        and tool_input.get("fork_context") is False
        and "fork_turns" not in tool_input
    )
    if is_fresh_legacy_spawn:
        return None

    return (
        'custom-advisor needs a fresh context. Retry with fork_turns="none", '
        "or fork_context=false on the legacy tool."
    )


if __name__ == "__main__":
    print(advisor_status())
