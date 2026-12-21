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

## Choosing the test layer

AI!: Unit tests should be used to test failure scenarios and corner cases of units, in addition to integration tests, even if they "overlap" in the sense of testing the same thing.

- [Instruction] Test a unit’s failure paths and corner cases in isolation, even when an integration test covers the same behavior.
  - [Why] A focused failure tells you which parser, calculation or validation rule broke.

AI!: We are missing here invariants and property-based testing. Let's add it somehow. They should be prefered over example-based testing whenever a clear invariant is defined.

AI!: The integration tests should be the base of our test pyramid, since they test the intended behavior, closer to what the user wants, and caring almost nothing with the internal (blackbox testing).

- [Instruction] Build the suite around black-box integration tests. Exercise real components together through the interface their caller uses.
  - [Why] These tests catch failures in the workflow users rely on and survive changes to internal structure.

- [Instruction] Use a contract test to verify request and response formats, status codes and error formats between two systems without starting the full stack.
  - [Why] Contract tests cost less to set up and run than E2E tests and catch API mismatches before E2E or production.

- [Instruction] Write an E2E test to exercise a real scenario end to end with fake or test data and no mocks.
  - [Why] Real dependencies expose integration bugs that narrower tests can miss.

- [Instruction] Reserve E2E tests for a few critical paths.
  - [Why] Running and maintaining a broad E2E suite can cost more than the failures it catches.

## Choosing inputs and dependencies

- [Instruction] Test every invariant. Prefer property-based tests for clear rules. Generate inputs across the domain and check each rule independently.
  - [Why] A few examples can miss combinations that break a rule. You can check a property at any test layer.
  - [Example] For any nonnegative amount in cents and positive recipient count, the shares must sum to the original amount. Include amounts that leave a remainder.

- [Instruction] **CRITICAL: Prefer blackbox tests over whitebox tests. Check what callers can observe when they use the code.**
  - [Why] A whitebox test can break on an internal rename even when behavior at the boundary stays the same.

  - [Example] A customer lookup returning 200 without the required name passes a status-only assertion. Checking the response name proves the caller receives what its profile screen needs.

- [Instruction] **CRITICAL: Mock only at external I/O boundaries (DB, HTTP, queues, file system). Keep everything inside the boundary real.**
  - [Why] Integration tests survive internal refactors and exercise the path the caller takes.

AI!: I am actually not sure about the bullet anymore, being gonest. These emulators tend to be heavy, which makes hard to iterate faster with AI. Even parallelizing is more difficult because these are hard to shared and generally cost a lot of RAM from the local machine. It's useful to keep them in radar, but I think lightweight mocks might be generally better in AI era.

- [Instruction] Default to lightweight mocks or fakes for external I/O. Use an emulator or real test service when the behavior depends on details the double cannot reproduce.
  - [Why] Heavy services slow local runs, consume memory and can interfere with parallel workers. A mock alone cannot verify a provider’s behavior.

- [Instruction] Use manual tests only when automation would cost too much, as with rare UI flows or third-party integrations without a sandbox.
  - [Why] Without a sandbox, automation costs more than the bug it would catch.

- [Instruction] Preserve independent coverage at each layer. Before removing a test, identify what would still catch a regression at that layer.
  - [Why] A caller can hide a unit’s failure. A unit test can miss a broken connection between components.

## Coverage & the manual-verification checklist

AI!: The rule below might actually even be useful on proof-standards, in the sense that a good evidence is generally something the human would gather/check to verify

- [Instruction] **Before writing tests, list the steps and results you would check by hand.** Automate those checks and any others you perform manually unless the cost is prohibitive.
  - [Why] A person checking a payment would look for the resulting balance. Executing the payment code alone proves little.

AI!: I dont know, it feels to me that this coverage taxonomy is a reusable checklist that is useful when designing, doing tests etc. It might even be repeated in the harness, to some extent. Let's check this.

- [Instruction] Check corner cases and failure modes against this skill's coverage taxonomy.
  - [Why] Using the same taxonomy for probes, checklists and test design prevents gaps as the lists change.

- [Instruction] **Cover every distinct case.** List the fields, operations, variants and paths into shared code. Exercise each with examples or properties that reach it.
  - [Why] A generator can miss a rare branch. One working filter tells you nothing about the others.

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

AI!: The instructions below seems actually many. 1.) In example-based testing, prefer realistic fixtures; 2.) Prefer equality assertions over rounded assertions; 3.) In example-based testing, prefer fixtures that exercise more of the code.

- [Instruction] **Exercise the guarded branch.** For precision, rounding, division or deduplication, use realistic fixtures with multiple non-round values. Avoid round numbers and single elements.
  - [Why] A test with one round number may pass without ever running the code that contains the bug.
  - [Example] A price of `1000` in one share never triggers the check for rounding differences. Dividing `1058.33` across 3 shares of `33.33%` does.

AI!: I dont know. The bullet below seems like it could be removed, since it should be present on that coverage-taxonomy / checklist.

- [Instruction] For a guard whose contract is "never allow X", test every failure path, including missing input, parse errors and unmatched cases. Assert that each blocks the action.
  - [Why] Two guards allowed forbidden actions on error. Untested error paths can do this silently.

  - [Example] A CLI invocation ending with `--output` exercises the missing-value branch. The expected exit status signals refusal to scripts, and stderr identifies `--output` as missing its value.

AI!: I guess the main point below is that a filter or sort behavior in example-based testing must need at least some items, non-empty, to be properly be observed and tested. An empty list must pass for the wrong reason.

- [Instruction] For filter or transition tests (UI or API), start with an observable non-empty baseline and assert the expected final state, including an empty result when no items should remain.
  - [Why] An empty starting state cannot show that a filter removed existing items.

## Local and CI runs

AI!: I guess the main concern below is that the full test suite might required TOO LONG, which rinders we progressing. It also might consume too much resources on a local machine. So, leveraging CI or cloud environment in general is a smart move. The full run is still recommended at the end of a PR, but again: if you can do that in the CI (via opening a draft PR or something like that), prefer that over running on the local machine.

- [Instruction] Run focused tests locally and rely on PR CI for the full suite when available. Follow project guidance for requested local runs or when CI is unavailable.
  - [Why] Focused tests give fast feedback without the cost of a full local run.

- [Instruction] **Hold tests to the limits `metrics-review` measures, reading each from its constant in `quality_metrics/`, and check them once the tests pass.**
  - [Why] Copied limits go stale. Coverage and mutation limits can reveal gaps even when all tests pass.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module, test-file limits included.

## Test titles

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

AI!: The phrase below seems out of format here. Let's remove that and proses in similar conditions. Phrases that link/references or this file introductions is fine. But prose between instructions seems weird and out of shape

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

### One test per distinct cause

AI!: I think the main point below is actually about "leverage" parametrized tests in example-based testing. But also, parametrized tests might be a sympton that a property-based testing could be better, I guess.

- [Instruction] **CRITICAL: Write one test per code path. Combine cases that follow the same path even when their inputs differ.**
  - [Why] Repeated tests of one path add maintenance and run time without increasing coverage.
  - [Example] For a maximum of 10, a test at 11 checks the first forbidden value. Tests at 12, 15 and 100 repeat that check.

- [Instruction] If different events trigger the same outcome through independent paths, test each path. Use a parameterized test for the shared assertion when useful.
  - [Why] One event can stop triggering the outcome while the others still work.

### Splitting & grouping by behavior

- [Instruction] Assert one behavior per test. Split tests whose titles join cases with "and" or whose bodies check two independent behaviors.
  - [Why] A compound assertion forces readers to inspect the body to see which behavior failed.

AI!: Just in case, so I dont forget. A test should assert ONLY what it describe in its title too. Over asserting required more time of the test suite for no additional safety. If additional assertions are required, that is a sympton that you need a new test.

- [Instruction] Use nested describe blocks to group tests by intent, separating the happy path, corner cases and failure scenarios.
  - [Why] Readers asking "what does this do when it works?" can skip error cases.

- [Instruction] Omit the enclosing group's name from nested groups and test names. This includes describe/context blocks, test classes and parent subtests.

  - [Why] Runners join the names into one path, so the repeated name prints twice and buries the case being tested.

  - [Example] Nesting `describe('GetAgreementsUseCase school errors')` under `describe('GetAgreementsUseCase')` prints "GetAgreementsUseCase GetAgreementsUseCase school errors". The shorter `describe('school errors')` avoids the repetition.

  - [Example] The name `def test_invoice_parser_rejects_empty` repeats the name of its enclosing `class TestInvoiceParser`. The shorter `def test_rejects_empty` keeps the case clear.

AI!: Personally, I also feel that a too nested describe/it blocks can become hard to understand. We should probably target an "it" inside at most 2 "describe" blocks, as a soft limit (guidance). That being in one of my review skill is probably a good idea. This should apply for js, py and go too.

- [Instruction] If a test file grows too large to scan, split the code it tests. Keep exactly one test file per resulting code file.

  - [Why] A large suite can reveal too many behaviors in one source file. Splitting only the tests hides that problem.

  - [Example] Testing `sync.ts` in `sync.happy.test.ts` and `sync.errors.test.ts` hides its size. Splitting `sync.ts` into `fetch-page.ts` and `map-order.ts` gives each its own `.test.ts`.

## Determinism & flakes

AI!: Another down side of NOT doing the bullet below, is that a non self-contained test cant be run alone

- [Instruction] **Have each test set up and tear down its own state. Never share state between tests.**
  - [Why] Shared state makes results depend on run order, so a rerun can hide the failure.
  - [Example] Passing a shared fixture to a function that modifies it corrupts the next test’s input. Cloning the fixture first keeps the original intact.

- [Instruction] Use fixed inputs for examples. Make generated failures replayable and keep a minimal failing case as a regression test.
  - [Why] A saved input lets anyone reproduce a failure after the generator or its local cache changes.

AI!: I am not completelly sure about the bullet below. Use your web search. Revisit it if the case. Also brofy it.

- [Instruction] **Use fake timers whenever the code reads the clock directly or through helpers. Watch for test names like "expired", "deadline", "min" and "cap".**
  - [Why] A test can start failing when the clock passes a threshold even if the code never changes.

- [Instruction] Tests should not break when the implementation changes the order of items in a collection, unless order is part of the behavior.
  - [Why] An iteration order change can break an exact array comparison even when the result is correct.

## Mocking, fixtures & test data

AI!: A good point in bullet in below is also that a more realistic fixture enable the user (thus AI too) to have a better feel locally, of what it is going to see in production. That is generally useful when debugging too

- [Instruction] Use realistic names, emails, IDs and dates in mock data. Avoid placeholder fragments.
  - [Why] A placeholder like `name: "x"` can hide bugs in encoding, length or casing.

- [Instruction] **CRITICAL: Use production enums and constants in assertions, mock factories and fixture defaults.**
  - [Why] Hardcoding the literal means an enum rename silently breaks production while the test still passes on the old value.

  - [Example] If a mock factory hardcodes `'PLENO'` while production uses `BrandSlugs.PLENO = 'pleno'`, tests can pass with a value production never uses. TypeScript cannot catch the mismatch.

AI!: Make the bullet below agnostic of the programming language

- [Instruction] Never use an `as` cast in a test to inject a value the type or contract forbids. Pass a valid domain value.
  - [Why] A forced cast fabricates an input production can never receive, so the test guards a case that can't happen.

AI!: The case below is an exception for our "no typecast in tests" above. However, an important point is that we should prefer making invalid states IMPOSSIBLE, via proper typing, instead of having to check in tests for those impossible states.

- [Instruction] When a test deliberately uses a value outside the allowed range or another unexpected value, say so in its title.
  - [Why] Without it a reader takes the odd value for a mistake instead of an intentional case.

AI!: Additional points for bullet below. In the current AI era, human code review is most needed in tests than in the code itself. The volume is so high, that a obscure test is jsut scanned. We need to minimize this.

- [Instruction] Parametrize inputs only when tests stay readable or writing separate tests becomes impractical. Split them again when their bodies diverge.
  - [Why] Once the bodies differ, shared setup can obscure what each case asserts.

AI!: I think we need to refactor bullet below. The main points here are, 1.) In test files, we must prioritize the test beeing easy to verify by a human over DRY; 2.) Drift and DRY in test files are still important. Not sure if we can make this 100% concrete; 3.) We need to avoid premature optimization for DRY though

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

AI!: I think we need to revisit the bullet below. Having logs is an invalid part of the delivery, and today in the AI era, a default way of ensuring that is having a test for it. However, there are good practices. Testing the entire log string makes a britle test, that crashes when the log message change a little. Better is a test that ensure we "log when a user is created, with its ID" and similar.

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
