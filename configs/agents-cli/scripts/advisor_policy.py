"""Custom-advisor policy shared by both harnesses."""

ADVISOR_ENABLED = False


def advisor_status():
    return "on" if ADVISOR_ENABLED is True else "off"


def dispatch_denial(codex_caller):
    if advisor_status() == "off":
        return "custom-advisor is off."
    if codex_caller == "custom-advisor":
        return "custom-advisor cannot spawn another custom-advisor."
    return None


if __name__ == "__main__":
    print(advisor_status())
