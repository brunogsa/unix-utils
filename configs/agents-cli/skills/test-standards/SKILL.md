---
name: test-standards
description: "Use to select local or CI runs and when writing, editing or reviewing tests, including test type, coverage, mocks, flakes and regression cases."
user-invocable: false
words-budget: 4096
instructions-budget: 52
---

# Test standards

The [quality metrics constants](../../scripts/quality_metrics/) define the limits that `metrics-review` checks.

Use `~/unix-utils/configs/agents-cli/scripts/read-coverage-taxonomy.py` for the shared checklist of common edge cases and failure modes. Return its output when asked for the coverage taxonomy.

## Test layers and boundaries

- [Instruction] Build the suite around black-box integration tests. Exercise real components together through the interface their caller uses.
  - [Why] These tests catch failures in the workflow users rely on and survive changes to internal structure.

- [Instruction] Test a unit’s failure paths and corner cases in isolation, even when an integration test covers the same behavior.
  - [Why] A focused failure tells you which parser, calculation or validation rule broke.

- [Instruction] Use a contract test to verify request and response formats, status codes and error formats between two systems without starting the full stack.
  - [Why] Contract tests cost less to set up and run than E2E tests and catch API mismatches before E2E or production.

- [Instruction] Write an E2E test to exercise a real scenario end to end with fake or test data and no mocks.
  - [Why] Real dependencies expose integration bugs that narrower tests can miss.

- [Instruction] Reserve E2E tests for a few critical paths.
  - [Why] Running and maintaining a broad E2E suite can cost more than the failures it catches.

- [Instruction] **CRITICAL: Prefer blackbox tests over whitebox tests. Check what callers can observe when they use the code.**
  - [Why] A whitebox test can break on an internal rename even when behavior at the boundary stays the same.

  - [Example] A customer lookup returning 200 without the required name passes a status-only assertion. Checking the response name proves the caller receives what its profile screen needs.

- [Instruction] Preserve independent coverage at each layer. Before removing a test, identify what would still catch a regression at that layer.
  - [Why] A caller can hide a unit’s failure. A unit test can miss a broken connection between components.

### External dependencies

- [Instruction] **CRITICAL: Mock only at external I/O boundaries (DB, HTTP, queues, file system). Keep everything inside the boundary real.**
  - [Why] Integration tests survive internal refactors and exercise the path the caller takes.

- [Instruction] Default to lightweight mocks or fakes for external I/O. Use an emulator or real test service when the behavior depends on details the double cannot reproduce.
  - [Why] Heavy services slow local runs, consume memory and can interfere with parallel workers. A mock alone cannot verify a provider’s behavior.

- [Instruction] Use `#!/bin/sh` for fake executables that receive prompts or other long arguments. Never use a Python shebang for these stubs.

  - [Why] On macOS, a Python stub received SIGKILL with a 2,000-byte argument. A `/bin/sh` stub accepted the same argument.

  - [Example] The `lateral-session` agent stub uses `#!/bin/sh` because it receives the handoff prompt. Its tmux stub receives only short window arguments.

## Coverage and manual checks

- [Instruction] **Before writing tests, list the steps and results you would check by hand.** Automate those checks and any others you perform manually unless the cost is prohibitive.
  - [Why] A person checking a payment would look for the resulting balance. Executing the payment code alone proves little.

- [Instruction] Use manual tests only when automation would cost too much, as with rare UI flows or third-party integrations without a sandbox.
  - [Why] Without a sandbox, automation costs more than the bug it would catch.

- [Instruction] Use the shared checklist to find common gaps. Trace the change’s own inputs, dependencies and state transitions for additional cases.
  - [Why] A general list cannot anticipate every way a specific workflow can fail.

- [Instruction] **Cover every distinct case.** List the fields, operations, variants and paths into shared code. Exercise each with examples or properties that reach it.
  - [Why] A generator can miss a rare branch. One working filter tells you nothing about the others.

  - [Example] Check each filter separately. For a union, test acceptance and rejection for each variant. If two paths return the same shape, check both.

### Invariants and independent paths

- [Instruction] Test every invariant. Prefer property-based tests for clear rules. Generate inputs across the domain and check each rule independently.
  - [Why] A few examples can miss combinations that break a rule. You can check a property at any test layer.
  - [Example] For any nonnegative amount in cents and positive recipient count, the shares must sum to the original amount. Include amounts that leave a remainder.

- [Instruction] **CRITICAL: Test every independent path, even when different events trigger the same outcome.**
  - [Why] One event can stop triggering the outcome while the others still work.

- [Instruction] When examples share a setup and assertion, use named parameters for distinct cases. If one rule explains the whole table, prefer a property test.
  - [Why] Repeating the same check for arbitrary inputs adds work. A property can explore that range while named examples pin down important boundaries.

  - [Example] Start on page 2. Check that changing the filter, search text or sort order resets the page to 1. Exercise each trigger separately.

### Examples that expose a failure

- [Instruction] Choose examples that resemble the inputs callers send.
  - [Why] Realistic combinations expose assumptions about the shape and range of the data.

- [Instruction] **Exercise the guarded branch.** Pick values that force the code to handle the case you want to check.
  - [Why] Splitting a whole amount evenly never tests who gets a leftover cent.
  - [Example] Split 1058.33 equally three ways. If the first two recipients get the extra cents, expect 352.78, 352.78 and 352.77.

- [Instruction] Compare the actual result directly with the expected value. Use a tolerance only when the contract allows one.
  - [Why] Rounding before comparing can hide a precision error.

- [Instruction] Give filters items to keep and remove, sorts distinct items out of order, and transitions a visible starting state. Check the exact result, even when empty.
  - [Why] An empty list can pass even when the operation does nothing.

## Test titles and assertions

- [Instruction] **CRITICAL: Describe what happens in terms a product manager, tester or designer understands. Keep internal field names and other implementation details out of test titles.**
  - [Why] Readers scan titles more often than bodies. Renaming an internal field can invalidate a title while behavior holds.

- [Instruction] State the business rule a test checks in its title, naming the cases it leaves out, never a count or label.
  - [Why] Together, titles document the rules. A group label alone leaves readers guessing which rules apply.
  - [Example] The title `should pick the address of each of the four scenarios` hides the rule. Give each scenario a test whose title says which address wins and when.

  - [Example] “Excluded flows stay hidden even when selected” explains how the filters interact. “Apply both filters” and “Regression from PR #2034” leave the result unclear.

- [Instruction] When a system has multiple instances of the same kind, name the specific one in the test title, such as the search field, filter, query parameter or endpoint.
  - [Why] When a page has two searches, a generic title leaves readers guessing which search failed.

  - [Example] The title “Changing the school ID search reuses cached results” distinguishes it from the school name search.

- [Instruction] If an assertion holds only when `Y AND Z`, name both conditions in the title or split the tests if that reads better.
  - [Why] An incomplete title promises behavior even when a required condition is absent.

  - [Example] “Apply becomes available after the operator clears the selection and loading finishes” names both conditions. A group title can name a shared condition such as a feature being on.

- [Instruction] **CRITICAL: In a test title, name only behavior the test actually exercises and checks.**

  - [Why] Reviewers rely on titles to tell them what the tests cover. An inaccurate title hides a gap.

  - [Example] A test titled "should throw MediatorNotFoundError" actually checks that `execute` resolves and publishes the callback. Its title should say that both happen.

  - [Example] A lookup returning nothing cannot test "...when only a Rede holds the school CNPJ". The lookup should return a Rede account that the allowlist rejects.

  - [Example] A test titled "...returns both rows" needs a mock that returns two rows and assertions for both. A mock returning one row misses the case.

- [Instruction] Check only the behavior the title describes. Use as many assertions as that behavior needs. Give each independent behavior its own test.
  - [Why] Extra checks slow the suite and can fail for reasons the title never mentions.

### Expected results

- [Instruction] **CRITICAL: Let the system under test do the work. Define the expected result independently without repeating the production logic.**
  - [Why] A test that repeats a production bug can agree with the wrong result and still pass.

  - [Example] A test that passes even when every function under test returns nothing sets no real expectation.

  - [Example] The check `f(X) === f(X)` always passes when `f` is deterministic, even with a wrong result. Comparing `f(X)` with a hand-written value can catch the mistake.

  - [Example] Pass all items to the filter under test. If you remove the unwanted rows first, a broken filter can pass.

- [Example] A hand-written expected result can catch a regression that `f(X) === f(X)` misses.
```ts
// Bad -- two identical requests, asserting equal proves nothing:
const [a, b] = await Promise.all([
  request(app).get('/v1/things?resolved=false'),
  request(app).get('/v1/things?resolved=false'),
]);
expect(a.body).toEqual(b.body);

// Good -- single request + explicit hand-coded shape:
const response = await request(app).get('/v1/things?resolved=false');
expect(response.body.data).toHaveLength(1);
expect(response.body.data[0].entity).toBe('order');
expect(response.body.pagination).toEqual({ page: 1, pageSize: 20, totalItems: 1, totalPages: 1 });
```

### Required log events

- [Instruction] For required business, operational and audit logs, check the trigger, event and safe fields. Skip debug noise. Match exact wording only if required.
  - [Why] A logger call alone can hide a missing ID. Matching the whole message can break a test after a harmless edit.
  - [Example] After a successful signup, check that the user creation event carries the new user’s ID.

## Grouping tests by behavior

- [Instruction] Group by intent. Aim for at most two enclosing groups, excluding the test itself.
  - [Why] Each level adds context readers must remember. Go deeper only when it makes the case easier to follow.
  - [Example] Count JavaScript `describe` blocks, Python classes and Go `t.Run` groups.

- [Instruction] Omit the enclosing group's name from nested groups and test names. This includes describe/context blocks, test classes and parent subtests.

  - [Why] Runners join the names into one path, so the repeated name prints twice and buries the case being tested.

  - [Example] Nesting `describe('GetAgreementsUseCase school errors')` under `describe('GetAgreementsUseCase')` prints "GetAgreementsUseCase GetAgreementsUseCase school errors". The shorter `describe('school errors')` avoids the repetition.

  - [Example] The name `def test_invoice_parser_rejects_empty` repeats the name of its enclosing `class TestInvoiceParser`. The shorter `def test_rejects_empty` keeps the case clear.

- [Instruction] If a test file grows too large to scan, split the code it tests. Keep exactly one test file per resulting code file.

  - [Why] A large suite can reveal too many behaviors in one source file. Splitting only the tests hides that problem.

  - [Example] Testing `sync.ts` in `sync.happy.test.ts` and `sync.errors.test.ts` hides its size. Splitting `sync.ts` into `fetch-page.ts` and `map-order.ts` gives each its own `.test.ts`.

- [Example] Each test checks one behavior.
```ts
// Bad - compound assertion, hides which half failed
it('should render entity tabs and active-tab table on cold mount', ...);
it('should filter the table by agreementIds (or skus for the product tab)', ...);
it('should re-derive per-tab badges and the brand-selector dropdown', ...);

// Good - one observable behavior per test
it('should render the entity tabs on cold mount', ...);
it('should render the active-tab table on cold mount', ...);
it('should filter the sales-agreement tab table by agreementIds', ...);
it('should filter the product tab table by skus', ...);
it('should re-derive per-tab badges from school-scoped summary calls', ...);
it('should re-derive the brand-selector dropdown options from school-scoped summary calls', ...);
```

- [Example] Nested describe blocks group tests by intent.
```ts
// Bad - mixed
describe('contractValidation.getSchoolsAgreementsAndSkus', () => {
  it('returns agreements + SKUs for valid input', ...);
  it('throws BAD_REQUEST when no schools provided', ...);
  it('attaches SKU codes returned by getSKUs', ...);
  it('throws INTERNAL_SERVER_ERROR after retries', ...);
});

// Good - split
describe('contractValidation.getSchoolsAgreementsAndSkus', () => {
  describe('happy path', () => {
    it('returns agreements + SKUs for valid input', ...);
    it('attaches SKU codes returned by getSKUs', ...);
  });

  describe('failure scenarios', () => {
    it('throws BAD_REQUEST when no schools provided', ...);
    it('throws INTERNAL_SERVER_ERROR after retries', ...);
  });
});
```

## Repeatable tests

- [Instruction] **Have each test set up and clean up its own state. Never share mutable state between tests.**
  - [Why] A test that depends on another can fail alone, in a different order or in parallel.
  - [Example] Passing a shared fixture to a function that modifies it corrupts the next test’s input. Cloning the fixture first keeps the original intact.

- [Instruction] Use fixed inputs for examples. Make generated failures replayable and keep a minimal failing case as a regression test.
  - [Why] A saved input lets anyone reproduce a failure after the generator or its local cache changes.

- [Instruction] When the result depends on time, pass a fixed timestamp or clock. For scheduled work, advance fake timers, wait for the work they trigger and restore real timers during cleanup.
  - [Why] A deadline can pass between runs. A timer can fire before its work finishes, and a fake clock left running can affect the next test.

### Collection order

- [Instruction] Tests should not break when the implementation changes the order of items in a collection, unless order is part of the behavior.
  - [Why] An iteration order change can break an exact array comparison even when the result is correct.

- [Example] When the contract allows any order, the assertion checks which items appear and how many.
```ts
// Bad -- breaks if implementation reorders items:
expect(result).toEqual([
    { sku: 'CHILD-1', price: 100 },
    { sku: 'KIT-1', price: 300 },
]);

// Good -- asserts membership and count, order-independent:
expect(result).toHaveLength(2);
expect(result).toEqual(expect.arrayContaining([
    expect.objectContaining({ sku: 'CHILD-1', price: 100 }),
    expect.objectContaining({ sku: 'KIT-1', price: 300 }),
]));
```

## Fixtures and test data

- [Instruction] Use realistic, invented names, emails, IDs and dates in fixtures.
  - [Why] A name like “Ana Gonçalves” can expose encoding bugs that “x” hides. Realistic values also make local output easier to compare with production when debugging.

- [Instruction] **CRITICAL: Use production enums and constants in assertions, mock factories and fixture defaults.**
  - [Why] Hardcoding the literal means an enum rename silently breaks production while the test still passes on the old value.

  - [Example] If a mock factory hardcodes `'PLENO'` while production uses `BrandSlugs.PLENO = 'pleno'`, tests can pass with a value production never uses. TypeScript cannot catch the mismatch.

- [Instruction] Never bypass type checks or validation to force an impossible value into domain code.
  - [Why] Such a test can fail on a state that callers cannot create.

- [Instruction] Use types to rule out invalid states. Name malformed inputs in test titles. Bypass helper types only when needed to send a possible input to the real boundary.
  - [Why] A request can contain a negative quantity even if the validated order type cannot.

### Case tables and setup helpers

- [Instruction] Make each case easy for a human to verify from its name, inputs and expected result. Split parameterized tests when their steps diverge.
  - [Why] A reviewer scanning dozens of generated cases can miss a wrong expectation buried in conditional setup.

- [Instruction] Prefer a little repetition when it makes a test easier to verify. Extract stable setup into a local helper when copies risk drifting and the differences stay visible.
  - [Why] A helper saves upkeep only if readers can still see what each test changes.
  - [Example] When many tests repeat a long order, `buildSaeOrder({ externalId, schoolDocNumber })` shows which fields vary.

- [Instruction] Move a test helper to a shared module only once a second test file needs it.

  - [Why] A shared module with one caller hides setup from the reader and couples files needlessly.

- [Instruction] Keep each asserted value visible in the test body. Pass it to helpers explicitly instead of relying on a hidden default.

  - [Why] Readers have to open the helper to see where the expected value came from.

  - [Example] Calling `buildSaeOrder()` hides the CNPJ the test checks. Calling `buildSaeOrder({ schoolDocNumber: '12345678000195' })` before the assertion makes that value visible.

- [Example] Pass a fixed date to the badge and override the deadline in the fixture. The outcome stays the same whenever the test runs.
```ts
function createAgreement(overrides: Partial<Agreement> = {}): Agreement {
  return { signedAt: '2025-01-01', deadline: '2025-12-31', ...overrides };
}

it('shows the expired badge after the deadline', () => {
  const agreement = createAgreement({ deadline: '2025-03-01' });
  const today = '2025-03-02';
  expect(agreementBadge(agreement, today)).toBe('Expired');
});
```

## Test maintenance

### Documentation and schema checks

- [Instruction] Never test the wording of committed Markdown or the `description` and `summary` fields in committed OpenAPI or AsyncAPI specs.
  - [Why] It catches only a wording edit, never behavior, since the reader of that text is a human or an LLM.
  - [Example] Checking a `.md` file’s heading order or frontmatter values or using `expect(schema.errorCode.description).toContain('NO_AGREEMENT_FOUND')` tests documentation. Checking the schema’s `type`, `required` or `enum` tests the contract.

  - [Example] Testing the format of one committed `.md` misses other files. A checker can inspect every file of that kind and use fixtures for its own tests.

### Skipped tests

- [Instruction] **Justify every `.skip` in an inline comment or linked ticket, regardless of who added it or when.**
  - [Why] Unexplained skips can hide unfinished AI-generated tests and leave gaps indefinitely.

- [Instruction] Delete stale skips when the code changed or disappeared and no follow-up commits addressed the old skip. Delete the entire file when every test is skipped.
  - [Why] Stale skips inflate counts without testing code. A fully skipped file adds review work without coverage.

- [Instruction] When deleting a skipped test, explain in the commit body what you tried, why the skip is obsolete and what code the test would have protected.
  - [Why] Without a record, the next reader must repeat the investigation to understand why coverage disappeared.

### Removing redundant tests

- [Instruction] Before deleting or combining a redundant test, quote a remaining title for each rule the old title names. Keep the test if any rule lacks one.

  - [Why] Combining tests can preserve coverage while erasing the only title that explains a rule.

  - [Example] For "...so a CNPJ held by two accounts returns both rows", "deleting it loses no assertion" falls short. Quoting another title stating the two-account rule shows it survives.

### Regression coverage

- [Instruction] **CRITICAL: Write a failing regression test that reproduces the bug before the fix, and keep it.**
  - [Why] The initial failure confirms the reproduction. Keeping the test catches the same bug if it returns.

- [Instruction] Move any existing tests with the code. Adapt them to the new path and preserve their coverage.
  - [Why] Tests left behind in a move leave the next bug in that area uncaught.

- [Instruction] After resolving a merge conflict, compare each touched suite's test count before and after, treating any drop as a lost test unless one side deleted it on purpose.
  - [Why] Keeping only one side can drop tests. A passing suite cannot reveal a missing test.

- [Instruction] Before refactoring or rewriting untested code, write tests for its current behavior. Keep them passing throughout the change.
  - [Why] Tests written before the refactor let you compare behavior before and after the change.

  - [Example] For a shell script, `~/unix-utils/configs/agents-cli/scripts/capture-script-behavior.py` records each row's stdout, stderr, exit code and fixture state, then replays it against the rewrite.

## Local runs, CI and quality checks

- [Instruction] Run focused tests locally. Prefer CI or cloud runners for the full suite at PR completion. Get permission before opening a draft PR.
  - [Why] A long run can tie up the machine while you work. Follow project limits and explicit requests for local runs.

- [Instruction] **Hold tests to the limits `metrics-review` measures, reading each from its constant in `quality_metrics/`, and check them once the tests pass.**
  - [Why] Copied limits go stale. Coverage and mutation limits can reveal gaps even when all tests pass.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module, test-file limits included.
