# Dispatch findings by review type

- **`test-sdd` entry** (from `verdict_test-sdd_*.md`, or a `[test-sdd]` merged finding): `agent(subAgent=tdd-coder, title=Apply all test-sdd findings)`.
  - Dispatch only `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>` output, which omits the unplanned-tests finding, left unannotated.

  - A test-sdd finding names a planned test the repo lacks, so writing that test IS the fix.

  - Pass every planned title verbatim.

- **`auto-review` entry** (from `verdict_auto-review_*.md`, or an `[auto-review]`-tagged finding in `verdict_quality-gate_*.md`): `agent(subAgent=tdd-coder, title=Apply all auto-review findings)`.
  - Strict TDD, RED before GREEN, once per finding.

- **`refactor` entry** (from `verdict_refactor_*.md`, or a `[refactor]`-tagged finding in `verdict_quality-gate_*.md`): `agent(subAgent=refactor, title=Apply all refactor findings)`.
  - It applies the changes itself and confirms tests are green before and after.

- **`metrics` entry** (a `[metrics]` judge finding citing its record keys), split by what the fix edits - a default classification, not a spec rule:
  - Size, nesting or complexity violations, extract-a-helper findings for duplicate code, and hotspots → `refactor`.
  - Coverage or CRAP violations whose fix is a missing, vacuous or entangled test → `tdd-coder`.
  - A prose or config target → `direct-coder`.

- **`scout` entry** (a `[scout]` merged finding), split by what the fix edits:
  - A behavior change → `tdd-coder`.
  - A test-only fix (failing, flaky or skipped test) → `tdd-coder`; the failing test is the RED.
  - A structure-only change → `refactor`.
  - A document, prose, config or comment change → `direct-coder`.
