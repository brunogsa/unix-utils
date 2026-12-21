---
name: test-standards
description: "USE PROACTIVELY whenever you write, edit, or review tests - choosing test type (unit/integration/e2e), mocking, flakes, coverage gaps, regression tests, test titles. Any test edit, not pure reading."
user-invocable: false
words-budget: 4096
instructions-budget: 52
---

# Test Standards

Each rule explains why it matters. Examples appear beside the rule they illustrate.

Open `references/more-examples.md` only when a case falls outside the inline examples.

See [Skipped and redundant tests](references/skipped-and-redundant-tests.md) when encountering a skipped test or considering deleting or combining tests.

For a coverage-taxonomy request, return the corner-case and failure-mode checklists from `~/unix-utils/configs/agents-cli/scripts/read-coverage-taxonomy.py`. This read-only operation also supplies deterministic callers.

## Test types

- [Instruction] Use a unit test to exercise corner cases in an isolated leaf function such as a parser, normalizer, validator or formatter.
  - [Why] Unit tests give fast feedback but cannot verify the whole business workflow.

- [Instruction] Use an integration test to exercise several units together. Mock only external I/O such as databases, HTTP and queues.
  - [Why] An integration test checks how real units interact without the setup cost of the full stack.

- [Instruction] Use a contract test to verify request and response formats, status codes and error formats between two systems without starting the full stack.
  - [Why] Contract tests cost less to set up and run than E2E tests and catch API mismatches before E2E or production.

- [Instruction] Write an E2E test to exercise a real scenario end to end with fake or test data and no mocks.
  - [Why] Real dependencies expose integration bugs that narrower tests can miss.

- [Instruction] Reserve E2E tests for a few critical paths.
  - [Why] Running and maintaining a broad E2E suite can cost more than the failures it catches.

## Choosing the test type

- [Instruction] **CRITICAL: Prefer blackbox tests over whitebox tests. Verify behavior at the caller's boundary.**
  - [Why] A whitebox test can break on an internal rename even when behavior at the boundary stays the same.

  - [Example] A customer lookup returning 200 without the required name passes a status-only assertion. Checking the response name proves the caller receives what its profile screen needs.

- [Instruction] **CRITICAL: Mock only at external I/O boundaries (DB, HTTP, queues, file system). Keep everything inside the boundary real.**
  - [Why] Integration tests survive internal refactors and exercise the path the caller takes.

- [Instruction] Prefer fakes and localstack-style emulators over bare mocks where the cost is reasonable.
  - [Why] A fake models the dependency's behavior. A mock can keep replaying an outdated response after the dependency changes.

- [Instruction] Fall back to manual tests only when automation cost is disproportionate (rare UI flows, third-party integrations without sandbox).
  - [Why] Without a sandbox, automation costs more than the bug it would catch.

- [Instruction] **Test the functionality each layer owns independently (unit, integration/router, e2e/browser). Never drop coverage in one layer because another tests the same behavior.**
  - [Why] Overlap costs little. Depending on another layer alone can hide regressions when the layers diverge.

## Coverage & the manual-verification checklist

- [Instruction] **Before writing tests, ask "if I had to verify this change by hand, what steps would I take?" Automate that list and each manual check you run unless too costly.**
  - [Why] Line coverage misses what a tester would notice, and a manual check verifies only one run.

  - [Example] Bad: 9 CNPJs checked by hand against prod Protheus, nothing kept. Good: the Protheus responses the debug logs recorded, replayed through nock, with LocalStack for the rest.

- [Instruction] Check corner cases and failure modes against this skill's coverage taxonomy.
  - [Why] Using the same taxonomy for probes, checklists and test design prevents gaps as the lists change.

The following rules cover cases, fixtures and guards.

- [Instruction] **Cover all cases.** List every case the code can take, then test each directly or through parametrization.
  - [Why] Cases of the same kind can behave differently. A passing test for one tells you little about the others.

[Example]
```ts
// A case is any field, filter, param, tab, entity type, view mode, union
// branch, or path a shared shape can arrive through.

// Bad - one filter tested, the other two ship unverified
it('should filter by status', ...);

// Bad - materiais[].professores[] asserted, suplementares[].professores[] not:
// the same shape arrives through two paths, so both need the assertion.

// Bad - the professor branch's accept case asserted, the student branch's
// reject case missing: a union needs every branch tested, both ways.

// Good - every case covered
it('should filter by status', ...);
it('should filter by date range', ...);
it('should filter by assignee', ...);
```

- [Instruction] **Exercise the guarded branch.** For precision, rounding, division or deduplication, use realistic fixtures with multiple non-round values. Avoid round numbers and single elements.
  - [Why] A test with one round number may pass without ever running the code that contains the bug.
  - [Example] Price `1000` split one way never trips a rounding-reconciliation guard; `1058.33` divided across 3 shares of `33.33%` does.

- [Instruction] For a guard whose contract is "never allow X", test every failure path, including missing input, parse errors and unmatched cases. Assert that each blocks the action.
  - [Why] Two guards failed open. An untested error branch can silently allow a forbidden action.

  - [Example] A CLI invocation ending with `--output` exercises the missing-value branch. The expected exit status signals refusal to scripts, and stderr identifies `--output` as missing its value.

- [Instruction] For filter or transition tests (UI or API), start with an observable non-empty baseline and assert the expected final state, including an empty result when no items should remain.
  - [Why] An empty starting state cannot show that a filter removed existing items.

The [global test policy](../../AGENTS.md#slow-commands) sets the local and CI run conditions. A full suite covers every reachable test tier across the workspace, including unit, integration, contract and end-to-end tests.

- [Instruction] Prefer the project's ci/agentic test variant when available.
  - [Why] The ci/agentic variant signals failures with a nonzero exit code, so automation can skip parsing runner output.

- [Instruction] **Hold tests to the limits `metrics-review` measures, reading each from its constant in [`quality_metrics/`](../../scripts/quality_metrics/), and check them once the tests pass.**
  - [Why] Limits change often, so a copied number goes stale, while coverage and mutant limits catch what green tests miss.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module, test-file limits included.

## Test titles

### Design test titles before implementation

- [Instruction] **Write test titles before test bodies. Check that each title describes the intended behavior, then run RED-GREEN.**
  - [Why] Reviewing the title first lets you catch an incorrect contract before writing code.

- [Instruction] Commit each test title with its body.
  - [Why] A title committed alone can remain pending indefinitely without testing anything.

### Descriptive titles (BDD-like)

- [Instruction] **CRITICAL: Describe observable behavior in domain language a non-engineer (PM, QA, designer) understands. Keep internal field names and implementation tokens out of test titles.**
  - [Why] Readers scan titles more often than bodies. Renaming an internal field can invalidate a title while behavior holds.

- [Instruction] State the business rule a test checks in its title, naming the cases it leaves out, never a count or label.
  - [Why] Together, titles document the rules. A group label alone leaves readers guessing which rules apply.
  - [Example] Bad: `should pick the address of each of the four scenarios`. Good: one test per scenario, each title naming which address wins and when.

**Anti-pattern: generic noun when multiple instances of the same kind exist**

- [Instruction] When a system has multiple instances of the same kind, name the specific one in the test title, such as the search field, filter, query parameter or endpoint.
  - [Why] When a page has two searches, a generic title leaves readers guessing which search failed.

[Example]
```ts
// Bad - generic noun; page has two searches (school name + externalId); which one?
it('should NOT re-fire schoolsAgreements when search changes (cache hit)', ...);

// Good - names the specific control:
it('should NOT re-fire schoolsAgreements when externalId search changes (cache hit)', ...);
```

**Anti-pattern: internal-state predicate instead of operator-language behavior**

[Example]
```ts
// Bad - internal-state expressed as a logical formula
it('should enable Aplicar when pending is empty but applied is non-empty (clear-to-zero is a real commit, not a no-op)', ...);

// Bad - codebase token leaks into the title
it('should render the filtered table sourced from list-with-IDs once the school batch resolves', ...);

// Bad - clean-code assertion (not behavior)
it('should keep the fast-default empty placeholder name distinct from the school-scoped one', ...);

// Good - behavior in operator/domain language
it('should enable Aplicar after the operator clears the school selection so the cleared state can be committed back to no filter', ...);
it('should filter the active-tab table by agreementIds once the school batch resolves in slow mode', ...);
```

The form `should X when Y` implies Y is the only precondition.

- [Instruction] If an assertion holds only when `Y AND Z`, name both conditions in the title or split the tests if that reads better.
  - [Why] An incomplete title promises behavior even when a required condition is absent.

[Example]
```ts
// Bad - incomplete precondition (only true when loading=false)
it('should enable Apply after operator toggles a school off then back on', ...);

// Good - full precondition
it('should enable Apply after operator toggles a school off then back on, only when not loading', ...);
it('should disable Apply while loading (loading dominates dirty state)', ...);

// Bad - holds only while a feature flag is on, and the title hides it
it('should send the delivery address to the ERP', ...);

// Good - the flag state lives in a describe block (or in the title)
describe('with FEAT_FLAG_DELIVERY_ADDRESS_ENABLED on', () => {
  it('should send the delivery address to the ERP', ...);
});
```

- [Instruction] **CRITICAL: Name in a test title only behavior the test's body exercises and asserts.**

  - [Why] Reviewers read the title as the spec, so a title the body doesn't back reports coverage that doesn't exist.

  - [Example] Bad: "should throw MediatorNotFoundError" on a body asserting `execute` resolves and publishes the callback. Good: a title naming that resolve-and-publish outcome.

  - [Example] Bad: "...when only a Rede holds the school CNPJ", while the body stubs the lookup to return nothing. Good: the lookup returns a Rede account and the allowlist rejects it.

  - [Example] Bad: "...returns both rows" on a body whose mock returns one row. Good: the mock returns two rows and the test asserts both.

## Splitting & pruning tests

### Tests that should not exist

- [Instruction] Never write a test whose system under test is human-readable text - prose in a committed `.md`, or a `description`/`summary` field in a committed OpenAPI/AsyncAPI spec.
  - [Why] It catches only a wording edit, never behavior, since the reader of that text is a human or an LLM.
  - [Example] Bad: asserting a `.md`'s heading order or frontmatter values, or `expect(schema.errorCode.description).toContain('NO_AGREEMENT_FOUND')`. Good: asserting the schema's `type`, `required` or `enum`.

  - [Example] A committed doc that must hold a shape: Bad: a test reading that one `.md`. Good: a checker over every file of its kind, tested on fixtures.

A test that writes a temporary `.md` fixture and runs a checker against it tests the checker's behavior.

An assertion about a committed repo document tests the wording. An assertion about a checker's response to a `mktemp` or `TemporaryDirectory` fixture tests behavior.

### One test per distinct cause

- [Instruction] **CRITICAL: Write one test per code path. Combine cases that follow the same path even when their inputs differ.**
  - [Why] Repeated tests of one path add maintenance and run time without increasing coverage.
  - [Example] If "max 10" is enforced, one test at 11 covers it; tests at 12, 15, 100 are redundant - boundary + 1 is the contract.

- [Instruction] When independent event paths converge on one outcome, exercise each path, parametrizing the shared assertion where useful.
  - [Why] An isolated broken trigger can leave the shared outcome correct for the others.

### Splitting & grouping by behavior

- [Instruction] Assert one behavior per test. Split tests whose titles join cases with "and" or whose bodies check two independent behaviors.
  - [Why] A compound assertion forces readers to inspect the body to see which behavior failed.

  - [Example] Billing and fulfillment cases share an order fixture. Each case names its destination and checks that destination's expected payload, so failures identify the affected consumer.

- [Instruction] Use nested describe blocks to group tests by intent, separating the happy path, corner cases and failure scenarios.
  - [Why] Readers asking "what does this do when it works?" can skip error cases.

- [Instruction] Omit the enclosing group's name from nested groups and test names. This includes describe/context blocks, test classes and parent subtests.

  - [Why] Runners join the names into one path, so the repeated name prints twice and buries the case being tested.

  - [Example] Bad: `describe('GetAgreementsUseCase school errors')` nested under `describe('GetAgreementsUseCase')`, printed as "GetAgreementsUseCase GetAgreementsUseCase school errors". Good: `describe('school errors')`.

  - [Example] Bad: `def test_invoice_parser_rejects_empty` inside `class TestInvoiceParser`. Good: `def test_rejects_empty`.

- [Instruction] If a test file grows too large to scan, split the code it tests. Keep exactly one test file per resulting code file.

  - [Why] A large suite can reveal too many behaviors in one source file. Splitting only the tests hides that problem.

  - [Example] Bad: `sync.ts` tested by `sync.happy.test.ts` and `sync.errors.test.ts`. Good: `sync.ts` split into `fetch-page.ts` and `map-order.ts`, each with its own `.test.ts`.

## Determinism & flakes

- [Instruction] **Have each test set up and tear down its own state. Never share state between tests.**
  - [Why] Shared state makes results depend on run order, so a rerun can hide the failure.
  - [Example] Clone an input before passing it to a mutating function; otherwise it corrupts the shared fixture the next test inherits.

- [Instruction] **Use fixed values for test inputs and assertions.**
  - [Why] A random input can make a failure impossible to reproduce or diagnose.

- [Instruction] **Use fake timers whenever the code reads the clock directly or through helpers. Watch for test names like "expired", "deadline", "min" and "cap".**
  - [Why] A test can start failing when the clock passes a threshold even if the code never changes.

- [Instruction] Tests should not break when the implementation changes the order of items in a collection, unless order is part of the contract.
  - [Why] An iteration order change can break an exact array comparison even when the result is correct.

## Mocking, fixtures & test data

- [Instruction] Use realistic names, emails, IDs and dates in mock data. Avoid placeholder fragments.
  - [Why] Cryptic mock data (`name: "x"`) hides bugs that surface only with realistic shapes (encoding, length, casing).

- [Instruction] When a test file has a factory, use its overrides for every state. Never monkey-patch fixture internals or use object spread to patch a base object in the test.
  - [Why] Local patches can diverge from the factory and make setup harder to follow.

- [Instruction] **CRITICAL: Reference the same enums/constants as production code - in assertions, in mock factory bodies, and in fixture defaults.**
  - [Why] Hardcoding the literal means an enum rename silently breaks production while the test still passes on the old value.

  - [Example] A mock factory that hardcodes `'PLENO'` while production uses `BrandSlugs.PLENO = 'pleno'` passes against its own mock but never matches production's shape - and TypeScript can't catch it.

- [Instruction] Never use an `as` cast in a test to inject a value the type or contract forbids; pass a valid domain value instead.
  - [Why] A forced cast fabricates an input production can never receive, so the test guards a case that can't happen.

- [Instruction] When a test deliberately exercises an out-of-domain or otherwise-unexpected value, name that intent in its title.
  - [Why] Without it a reader takes the odd value for a mistake instead of an intentional case.

- [Instruction] Parametrize inputs only when tests stay readable or writing separate tests becomes impractical. Split them again when their bodies diverge.
  - [Why] Once the bodies differ, shared setup can obscure what each case asserts.

- [Instruction] Extract a same-file test helper or factory once a test file repeats the same arrange block 3+ times.

  - [Why] A repeated arrange block buries what differs per test and multiplies the edits every fixture change costs.

  - [Example] Bad: a 13-line order literal pasted into 24 tests. Good: `buildSaeOrder({ externalId, schoolDocNumber })`, each test passing only the fields it varies.

- [Instruction] Move a test helper to a shared module only once a second test file needs it.

  - [Why] A shared module with one caller hides setup from the reader and couples files needlessly.

- [Instruction] Keep each asserted value visible in the test body. Pass it to helpers explicitly instead of relying on a hidden default.

  - [Why] A hidden asserted value forces a jump into the helper, so the test stops documenting it.

  - [Example] Bad: `buildSaeOrder()`, then asserting the CNPJ its default supplies. Good: `buildSaeOrder({ schoolDocNumber: '12345678000195' })` before that assertion.

- [Instruction] Write a fake executable that receives a prompt or another long argument as a `#!/bin/sh` script, never one with a Python shebang.

  - [Why] On macOS a Python-shebang stub got SIGKILL (exit -9) on a 2000-byte argument; a `/bin/sh` stub ran fine.

  - [Example] The lateral-session suite's agent stub, which receives the hand-off prompt, is a `#!/bin/sh` script; its tmux stub receives only short window arguments.

## Test integrity & maintenance

### Assert real behavior, not implementation

- [Instruction] **CRITICAL: Let the system under test do the work. Define the expected result independently without repeating the production logic.**
  - [Why] A test that repeats a production bug can agree with the wrong result and still pass.

  - [Example] Bad: a test that still passes when every function under test returns nothing - it encodes no expectation.

  - [Example] Bad: a regression baseline written as `f(X) === f(X)`, which only proves `f` is deterministic and can never fail. Good: `f(X)` against a value written down by hand.

[Example]
```ts
// Bad -- reproduces filtering logic:
const filtered = items.filter(...);
expect(myFunc(filtered)).toEqual(...);

// Good -- let the system under test do the work:
expect(myFunc(items)).toEqual(expectedFiltered);
```

- [Instruction] Never assert that the code emitted a log.
  - [Why] Callers observe the behavior directly. Testing the log too adds failures when only the wording changes.

### Durable regression coverage

- [Instruction] **CRITICAL: Write a failing regression test that reproduces the bug before the fix, and keep it.**
  - [Why] The initial failure confirms the reproduction. Keeping the test catches the same bug if it returns.

- [Instruction] Move any existing tests with the code. Adapt them to the new path and preserve their coverage.
  - [Why] Tests left behind in a move leave the next bug in that area uncaught.

- [Instruction] After resolving a merge conflict, compare each touched suite's test count before and after, treating any drop as a lost test unless one side deleted it on purpose.
  - [Why] Keeping one side's hunk drops the other side's tests, and a green run cannot show a test that no longer exists.

- [Instruction] Before refactoring or rewriting untested code, pin its current behavior with tests, then keep them green through the change.
  - [Why] Tests written before the refactor let you compare behavior before and after the change.

  - [Example] For a shell script, `~/unix-utils/configs/agents-cli/scripts/capture-script-behavior.py` records each row's stdout, stderr, exit code and fixture state, then replays it against the rewrite.
