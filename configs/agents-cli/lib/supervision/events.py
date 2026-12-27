from dataclasses import dataclass
from enum import Enum

from .decision import Action, Channel, Client, Decision, Event, Owner, State


class Source(Enum):
    HOOK = "hook"
    TERMINAL = "terminal"


@dataclass(frozen=True)
class Owners:
    client: Client
    version: str
    original: Owner | None = None
    state: State | None = None
    unit: str | None = None
    verdict: object = None
    turn_id: str | None = None
    channel: Channel | None = None
    source: Source = Source.HOOK


@dataclass(frozen=True)
class Probe:
    event: Event | None
    state: State | None
    unit: str | None
    decision: Decision


def parse_event(raw: object, owners: Owners) -> Probe:
    return Probe(None, None, None, Decision(Action.HOLD, ""))
