from dataclasses import dataclass
from pathlib import Path

from .decision import Action, Owner


class CheckpointError(Exception):
    pass


@dataclass(frozen=True)
class Intent:
    original: str
    target: str
    effect: str

    @property
    def operation(self) -> str:
        return ""


@dataclass(frozen=True)
class Key:
    action: Action
    value: str


@dataclass(frozen=True)
class Outcome:
    intent: Intent
    step: str
    evidence: Path


@dataclass(frozen=True)
class Snapshot:
    owner: Owner
    version: int = 0
    step: str | None = None
    spent_steps: frozenset[tuple[str, str]] = frozenset()
    spent_operations: frozenset[tuple[str, str]] = frozenset()
    pending: frozenset[Intent] = frozenset()
    outcomes: tuple[Outcome, ...] = ()


@dataclass(frozen=True)
class Checkpoint:
    root: Path
    owner: Owner

    def start(self, *, is_new_run: bool) -> Snapshot:
        return Snapshot(self.owner)

    def read(self) -> Snapshot:
        return Snapshot(self.owner)

    def handoff(self, *, previous: Owner, expected_version: int) -> Snapshot:
        return Snapshot(self.owner)

    def begin(self, *, intent: Intent, expected_version: int) -> Snapshot:
        return Snapshot(self.owner)

    def reserve(self, *, key: Key, expected_version: int) -> Snapshot:
        return Snapshot(self.owner)

    def confirm(self, *, intent: Intent, expected_version: int, step: str, evidence: Path) -> Snapshot:
        return Snapshot(self.owner)
