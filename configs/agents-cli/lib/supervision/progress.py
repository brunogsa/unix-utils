from dataclasses import dataclass, field
from enum import Enum
import json
import sys
from typing import Iterator, NamedTuple, NoReturn

from .checkpoint import CheckpointError, _unique_fields


HELP = """usage: implement-loop-state.py --progress < history.json
Read one JSON object from stdin with outcome, holds and
ordered events. Start active_seconds at zero.
Exclude pauses, human waits and downtime.
Use checkpoint, before_launch, launched, verified, reader_requested or
resolved as the event kind. Give verified and resolved events evidence IDs.
Advice describes when to request a reader. Existing holds take precedence."""
STALL_SECONDS = 30 * 60
LAUNCH_LIMIT = 2


class Kind(Enum):
    CHECKPOINT = "checkpoint"
    BEFORE_LAUNCH = "before_launch"
    LAUNCHED = "launched"
    VERIFIED = "verified"
    READER_REQUESTED = "reader_requested"
    RESOLVED = "resolved"


class Advice(str, Enum):
    CLEAR = "clear"
    REQUEST = "request_reader"
    WAIT = "await_diagnosis"
    HOLD = "hold"


class _Event(NamedTuple):
    number: int
    seconds: int
    kind: Kind
    details: dict


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Outcome, hold and evidence IDs require nonblank text")
    return value.strip()


def _events(events: object) -> Iterator[_Event]:
    if not isinstance(events, list) or not events:
        raise ValueError("events requires a nonempty list")
    previous = 0
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict):
            raise ValueError(f"Event {index} requires an object")
        seconds = event.get("active_seconds")
        if type(seconds) is not int or seconds < previous:
            raise ValueError(f"Event {index} requires an integer clock at or after {previous}")
        if index == 1 and seconds != 0:
            raise ValueError("Start active_seconds at zero")
        previous = seconds
        yield _Event(number=index, seconds=seconds, kind=Kind(event.get("kind")), details=event)


@dataclass
class _Progress:
    launches: int = 0
    last_progress: int = 0
    evidence: set[str] = field(default_factory=set)
    incident: int | None = None
    triggers: list[str] = field(default_factory=list)
    advice: Advice = Advice.CLEAR

    def record_evidence(self, event: _Event) -> None:
        evidence = _text(event.details.get("evidence"))
        if event.kind == Kind.RESOLVED:
            if self.advice != Advice.WAIT or evidence in self.evidence:
                raise ValueError("Resolution requires a requested reader and fresh diagnosis evidence")
            self.launches = 0
            self.advice = Advice.CLEAR
            self.incident = None
            self.triggers = []
        if evidence not in self.evidence:
            self.last_progress = event.seconds
            self.evidence.add(evidence)

    def check_warning(self, event: _Event) -> None:
        if self.incident is not None:
            return
        if event.kind == Kind.BEFORE_LAUNCH and self.launches >= LAUNCH_LIMIT:
            self.triggers.append("third_launch")
        if event.seconds - self.last_progress >= STALL_SECONDS:
            self.triggers.append("elapsed")
        if self.triggers:
            self.incident = event.number
            self.advice = Advice.REQUEST


def _replay(history: dict) -> dict:
    outcome = _text(history.get("outcome"))
    holds = history.get("holds")
    if not isinstance(holds, list):
        raise ValueError("holds requires a list")
    for hold in holds:
        _text(hold)
    state = _Progress()
    for event in _events(history.get("events")):
        if event.kind == Kind.LAUNCHED:
            state.launches += 1
        elif event.kind == Kind.READER_REQUESTED:
            if state.advice != Advice.REQUEST:
                raise ValueError(f"Event {event.number} requires a pending reader request")
            state.advice = Advice.WAIT
        elif event.kind in (Kind.VERIFIED, Kind.RESOLVED):
            state.record_evidence(event)
        else:
            state.check_warning(event)
    return {
        "outcome": outcome,
        "advice": Advice.HOLD if holds else state.advice,
        "incident": state.incident,
        "triggers": state.triggers,
    }


def _invalid_constant(value: str) -> NoReturn:
    raise ValueError(f"Invalid JSON number {value}")


def progress(argv: list[str]) -> int:
    if argv:
        if argv in (["--help"], ["-h"]):
            print(HELP)
            return 0
        print(HELP, file=sys.stderr)
        return 1
    try:
        history = json.load(sys.stdin, object_pairs_hook=_unique_fields, parse_constant=_invalid_constant)
        if not isinstance(history, dict):
            raise ValueError("Provide one outcome history as a JSON object")
        answer = _replay(history)
    except (ValueError, CheckpointError, RecursionError) as error:
        print(f"Invalid progress history: {error}", file=sys.stderr)
        return 1
    print(json.dumps(answer))
    return 0
