---
name: test-standards
description: "Use to select local or CI runs and when writing, editing or reviewing tests, including test type, coverage, mocks, flakes and regression cases."
user-invocable: false
words-budget: 4096
instructions-budget: 52
---

# Test Standards

The [examples](references/more-examples.md) include platform-specific test doubles.

See [Skipped and redundant tests](references/skipped-and-redundant-tests.md) when encountering a skipped test or considering deleting or combining tests.

The [fake executable guidance](references/more-examples.md#mocking-fixtures--test-data) covers long arguments on macOS.

The [quality metrics constants](../../scripts/quality_metrics/) define the limits that `metrics-review` checks.

When asked for the coverage taxonomy, return the checklists of corner cases and failure modes from `~/unix-utils/configs/agents-cli/scripts/read-coverage-taxonomy.py`. Automated checks also use this read-only operation.

## Test types

- [Instruction] Use a unit test to check corner cases in one isolated function with no further dependencies, such as a parser, normalizer, validator or formatter.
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

- [Instruction] **CRITICAL: Prefer blackbox tests over whitebox tests. Check what callers can observe when they use the code.**
  - [Why] A whitebox test can break on an internal rename even when behavior at the boundary stays the same.

  - [Example] A customer lookup returning 200 without the required name passes a status-only assertion. Checking the response name proves the caller receives what its profile screen needs.

- [Instruction] **CRITICAL: Mock only at external I/O boundaries (DB, HTTP, queues, file system). Keep everything inside the boundary real.**
  - [Why] Integration tests survive internal refactors and exercise the path the caller takes.

- [Instruction] Prefer fakes and emulators like LocalStack over simple mocks when the cost is reasonable.
  - [Why] A fake models the dependency's behavior. A mock can keep replaying an outdated response after the dependency changes.

- [Instruction] Use manual tests only when automation would cost too much, as with rare UI flows or third-party integrations without a sandbox.
  - [Why] Without a sandbox, automation costs more than the bug it would catch.

- [Instruction] **Test each layer independently, from individual units to router integration and end-to-end browser behavior. Never drop coverage in one layer because another tests the same behavior.**
  - [Why] Overlap costs little. Depending on another layer alone can hide regressions when the layers diverge.

## Coverage & the manual-verification checklist

- [Instruction] **Before writing tests, ask "if I had to verify this change by hand, what steps would I take?" Automate that list and each manual check you run unless too costly.**
  - [Why] Line coverage misses what a tester would notice, and a manual check verifies only one run.

  - [Example] Checking 9 CNPJs manually against Protheus in production left no test. A repeatable test replays Protheus responses from debug logs through nock and uses LocalStack for the rest.

- [Instruction] Check corner cases and failure modes against this skill's coverage taxonomy.
  - [Why] Using the same taxonomy for probes, checklists and test design prevents gaps as the lists change.

- [Instruction] **Cover all cases.** List every case the code can handle. Test each separately or as an input to a parameterized test.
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
  - [Example] A price of `1000` in one share never triggers the check for rounding differences. Dividing `1058.33` across 3 shares of `33.33%` does.

- [Instruction] For a guard whose contract is "never allow X", test every failure path, including missing input, parse errors and unmatched cases. Assert that each blocks the action.
  - [Why] Two guards allowed forbidden actions on error. Untested error paths can do this silently.

  - [Example] A CLI invocation ending with `--output` exercises the missing-value branch. The expected exit status signals refusal to scripts, and stderr identifies `--output` as missing its value.

- [Instruction] For filter or transition tests (UI or API), start with an observable non-empty baseline and assert the expected final state, including an empty result when no items should remain.
  - [Why] An empty starting state cannot show that a filter removed existing items.

## Local and CI runs

- [Instruction] Run focused tests locally and rely on PR CI for the full suite when available. Follow project guidance for requested local runs or when CI is unavailable.
  - [Why] Focused tests give fast feedback without the cost of a full local run.

A full suite runs every available kind of test across the workspace, including unit, integration, contract and end-to-end tests.

- [Instruction] Prefer the project's ci/agentic test variant when available.
  - [Why] The ci/agentic variant signals failures with a nonzero exit code, so automation can skip parsing runner output.

- [Instruction] **Hold tests to the limits `metrics-review` measures, reading each from its constant in `quality_metrics/`, and check them once the tests pass.**
  - [Why] Copied limits go stale. Coverage and mutation limits can reveal gaps even when all tests pass.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module, test-file limits included.

## Test titles

### Design test titles before implementation

- [Instruction] **Write test titles before test bodies. Check that each title describes the intended behavior, then run RED-GREEN.**
  - [Why] Reviewing the title first lets you catch an incorrect contract before writing code.

- [Instruction] Commit each test title with its body.
  - [Why] A title committed alone can remain pending indefinitely without testing anything.

### Descriptive titles (BDD-like)

- [Instruction] **CRITICAL: Describe what happens in terms a product manager, tester or designer understands. Keep internal field names and other implementation details out of test titles.**
  - [Why] Readers scan titles more often than bodies. Renaming an internal field can invalidate a title while behavior holds.

- [Instruction] State the business rule a test checks in its title, naming the cases it leaves out, never a count or label.
  - [Why] Together, titles document the rules. A group label alone leaves readers guessing which rules apply.
  - [Example] The title `should pick the address of each of the four scenarios` hides the rule. Give each scenario a test whose title says which address wins and when.

**A generic name can refer to more than one thing**

- [Instruction] When a system has multiple instances of the same kind, name the specific one in the test title, such as the search field, filter, query parameter or endpoint.
  - [Why] When a page has two searches, a generic title leaves readers guessing which search failed.

[Example]
```ts
// Bad - generic noun; page has two searches (school name + externalId); which one?
it('should NOT re-fire schoolsAgreements when search changes (cache hit)', ...);

// Good - names the specific control:
it('should NOT re-fire schoolsAgreements when externalId search changes (cache hit)', ...);
```

**A title about internal state can hide what the operator sees**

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

- [Instruction] **CRITICAL: In a test title, name only behavior the test actually exercises and checks.**

  - [Why] Reviewers rely on titles to tell them what the tests cover. An inaccurate title hides a gap.

  - [Example] A test titled "should throw MediatorNotFoundError" actually checks that `execute` resolves and publishes the callback. Its title should say that both happen.

  - [Example] A lookup returning nothing cannot test "...when only a Rede holds the school CNPJ". The lookup should return a Rede account that the allowlist rejects.

  - [Example] A test titled "...returns both rows" needs a mock that returns two rows and assertions for both. A mock returning one row misses the case.

## Splitting & pruning tests

### Tests that should not exist

- [Instruction] Never test the wording of committed Markdown or the `description` and `summary` fields in committed OpenAPI or AsyncAPI specs.
  - [Why] It catches only a wording edit, never behavior, since the reader of that text is a human or an LLM.
  - [Example] Checking a `.md` file’s heading order or frontmatter values or using `expect(schema.errorCode.description).toContain('NO_AGREEMENT_FOUND')` tests documentation. Checking the schema’s `type`, `required` or `enum` tests the contract.

  - [Example] Testing the format of one committed `.md` misses other files. A checker can inspect every file of that kind and use fixtures for its own tests.

A test can verify how a checker handles a temporary Markdown fixture created with `mktemp` or `TemporaryDirectory`.

### One test per distinct cause

- [Instruction] **CRITICAL: Write one test per code path. Combine cases that follow the same path even when their inputs differ.**
  - [Why] Repeated tests of one path add maintenance and run time without increasing coverage.
  - [Example] For a maximum of 10, a test at 11 checks the first forbidden value. Tests at 12, 15 and 100 repeat that check.

- [Instruction] If different events trigger the same outcome through independent paths, test each path. Use a parameterized test for the shared assertion when useful.
  - [Why] One event can stop triggering the outcome while the others still work.

### Splitting & grouping by behavior

- [Instruction] Assert one behavior per test. Split tests whose titles join cases with "and" or whose bodies check two independent behaviors.
  - [Why] A compound assertion forces readers to inspect the body to see which behavior failed.

  - [Example] Billing and fulfillment cases share an order fixture. Each case names its destination and checks that destination's expected payload, so failures identify the affected consumer.

- [Instruction] Use nested describe blocks to group tests by intent, separating the happy path, corner cases and failure scenarios.
  - [Why] Readers asking "what does this do when it works?" can skip error cases.

- [Instruction] Omit the enclosing group's name from nested groups and test names. This includes describe/context blocks, test classes and parent subtests.

  - [Why] Runners join the names into one path, so the repeated name prints twice and buries the case being tested.

  - [Example] Nesting `describe('GetAgreementsUseCase school errors')` under `describe('GetAgreementsUseCase')` prints "GetAgreementsUseCase GetAgreementsUseCase school errors". The shorter `describe('school errors')` avoids the repetition.

  - [Example] The name `def test_invoice_parser_rejects_empty` repeats the name of its enclosing `class TestInvoiceParser`. The shorter `def test_rejects_empty` keeps the case clear.

- [Instruction] If a test file grows too large to scan, split the code it tests. Keep exactly one test file per resulting code file.

  - [Why] A large suite can reveal too many behaviors in one source file. Splitting only the tests hides that problem.

  - [Example] Testing `sync.ts` in `sync.happy.test.ts` and `sync.errors.test.ts` hides its size. Splitting `sync.ts` into `fetch-page.ts` and `map-order.ts` gives each its own `.test.ts`.

## Determinism & flakes

- [Instruction] **Have each test set up and tear down its own state. Never share state between tests.**
  - [Why] Shared state makes results depend on run order, so a rerun can hide the failure.
  - [Example] Passing a shared fixture to a function that modifies it corrupts the next test’s input. Cloning the fixture first keeps the original intact.

- [Instruction] **Use fixed values for test inputs and assertions.**
  - [Why] A random input can make a failure impossible to reproduce or diagnose.

- [Instruction] **Use fake timers whenever the code reads the clock directly or through helpers. Watch for test names like "expired", "deadline", "min" and "cap".**
  - [Why] A test can start failing when the clock passes a threshold even if the code never changes.

- [Instruction] Tests should not break when the implementation changes the order of items in a collection, unless order is part of the contract.
  - [Why] An iteration order change can break an exact array comparison even when the result is correct.

## Mocking, fixtures & test data

- [Instruction] Use realistic names, emails, IDs and dates in mock data. Avoid placeholder fragments.
  - [Why] A placeholder like `name: "x"` can hide bugs in encoding, length or casing.

- [Instruction] When a test file has a factory, use its overrides for every state. Never change fixture internals directly or use object spread to modify a base object in the test.
  - [Why] Local patches can diverge from the factory and make setup harder to follow.

- [Instruction] **CRITICAL: Use production enums and constants in assertions, mock factories and fixture defaults.**
  - [Why] Hardcoding the literal means an enum rename silently breaks production while the test still passes on the old value.

  - [Example] If a mock factory hardcodes `'PLENO'` while production uses `BrandSlugs.PLENO = 'pleno'`, tests can pass with a value production never uses. TypeScript cannot catch the mismatch.

- [Instruction] Never use an `as` cast in a test to inject a value the type or contract forbids. Pass a valid domain value.
  - [Why] A forced cast fabricates an input production can never receive, so the test guards a case that can't happen.

- [Instruction] When a test deliberately uses a value outside the allowed range or another unexpected value, say so in its title.
  - [Why] Without it a reader takes the odd value for a mistake instead of an intentional case.

- [Instruction] Parametrize inputs only when tests stay readable or writing separate tests becomes impractical. Split them again when their bodies diverge.
  - [Why] Once the bodies differ, shared setup can obscure what each case asserts.

- [Instruction] When the same setup appears 3+ times in a test file, move it into a helper or factory in that file.

  - [Why] Repeated setup hides differences between tests and forces you to update every copy when a fixture changes.

  - [Example] Pasting a 13-line order into 24 tests hides the fields that vary. With `buildSaeOrder({ externalId, schoolDocNumber })`, each test passes only the fields it changes.

- [Instruction] Move a test helper to a shared module only once a second test file needs it.

  - [Why] A shared module with one caller hides setup from the reader and couples files needlessly.

- [Instruction] Keep each asserted value visible in the test body. Pass it to helpers explicitly instead of relying on a hidden default.

  - [Why] Readers have to open the helper to see where the expected value came from.

  - [Example] Calling `buildSaeOrder()` hides the CNPJ the test checks. Calling `buildSaeOrder({ schoolDocNumber: '12345678000195' })` before the assertion makes that value visible.

## Test integrity & maintenance

### Assert real behavior, not implementation

- [Instruction] **CRITICAL: Let the system under test do the work. Define the expected result independently without repeating the production logic.**
  - [Why] A test that repeats a production bug can agree with the wrong result and still pass.

  - [Example] A test that passes even when every function under test returns nothing sets no real expectation.

  - [Example] The check `f(X) === f(X)` always passes when `f` is deterministic, even with a wrong result. Comparing `f(X)` with a hand-written value can catch the mistake.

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
  - [Why] Keeping only one side can drop tests. A passing suite cannot reveal a missing test.

- [Instruction] Before refactoring or rewriting untested code, write tests for its current behavior. Keep them passing throughout the change.
  - [Why] Tests written before the refactor let you compare behavior before and after the change.

  - [Example] For a shell script, `~/unix-utils/configs/agents-cli/scripts/capture-script-behavior.py` records each row's stdout, stderr, exit code and fixture state, then replays it against the rewrite.
