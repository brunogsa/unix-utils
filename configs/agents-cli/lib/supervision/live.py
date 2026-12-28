from pathlib import Path

from .checkpoint import Intent, Outcome
from .decision import Client, Event, Owner
from .events import Owners


def read_owners(client: Client, session: str) -> Owners | None:
    return None


def read_operation(owner: Owner, intent: Intent) -> Event | None:
    return None


def read_confirmation(owner: Owner, intent: Intent) -> Outcome | None:
    return None


def workflow_path(owner: Owner) -> Path | None:
    return None


def is_new_run(owner: Owner) -> bool:
    return False
