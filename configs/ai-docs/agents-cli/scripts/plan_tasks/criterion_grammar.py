"""criterion_grammar.py - read a spec's or plan's criterion entries.

Usage:
  import sys
  sys.path.insert(0, "<agents-cli>/scripts/plan_tasks")
  import criterion_grammar

stdin: none
stdout: none
exit: not a command; imported by the spec and plan checkers
"""

import re
from dataclasses import dataclass, field

NEVER_MATCHES = re.compile(r"(?!)")

UTAC_ID = NEVER_MATCHES
DTAC_ID = NEVER_MATCHES
LEGACY_ID = NEVER_MATCHES
CRITERION_HEADING = NEVER_MATCHES

ENTRY_PARTS = ()


@dataclass
class Scenario:
    given: list = field(default_factory=list)
    when: list = field(default_factory=list)
    then: list = field(default_factory=list)


@dataclass
class PlannedTest:
    file: str
    title: str
    task_tag: object


@dataclass
class ProofLeaf:
    text: str
    step: object
    why: str
    after_deploy: bool
    review_check: bool
    questions: list = field(default_factory=list)
    answer_slot: object = None


@dataclass
class Entry:
    kind: str
    id: str
    number: int
    title: str
    line: int
    scenario: Scenario = field(default_factory=Scenario)
    tests: list = field(default_factory=list)
    proofs: list = field(default_factory=list)


def read_entries(text, section=None):
    return []


def entry_shape(entry):
    return ()
