"""Custom-advisor policy shared by both harnesses."""

ADVISOR_ENABLED = False


def advisor_status():
    return "on" if ADVISOR_ENABLED is True else "off"


if __name__ == "__main__":
    print(advisor_status())
