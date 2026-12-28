---
name: test-standards
description: "Use when writing or reviewing tests, choosing what to run locally or in CI, or investigating flaky tests and regressions."
user-invocable: false
words-budget: 4096
instructions-budget: 52
---

# Test standards

The [quality metrics constants](../../scripts/quality_metrics/) define the limits that `metrics-review` checks.

Use `~/unix-utils/configs/agents-cli/scripts/read-coverage-taxonomy.py` for the shared checklist of common edge cases and failure modes. Return its output when asked for the coverage taxonomy.

## Test layers and boundaries

- [Instruction] Build the suite around black-box integration tests. Exercise real components together through the interface their caller uses.
  - [Why] These tests catch broken workflows even as the implementation changes.

- [Instruction] Test a unit's failure paths and corner cases in isolation, even when an integration test covers the same behavior.
  - [Why] A focused failure tells you which parser, calculation or validation rule broke.

- [Instruction] Use a contract test to verify request and response formats, status codes and error formats between two systems without starting the full stack.
  - [Why] Contract tests catch API mismatches at a lower cost than running the full system.

- [Instruction] In end-to-end tests (E2E), run a real scenario with fake or test data and no mocks.
  - [Why] Real dependencies expose integration bugs that narrower tests can miss.

- [Instruction] Reserve E2E tests for a few critical paths.
  - [Why] Running and maintaining a broad E2E suite can cost more than the failures it catches.

- [Instruction] **CRITICAL: Prefer black-box tests. Check what callers can observe.**
  - [Why] An internal rename can break a test that depends on implementation details.

  - [Example] A customer lookup can return 200 and omit the name the profile needs. Check the name too.

- [Instruction] Preserve independent coverage at each layer. Before removing a test, identify what would still catch a regression at that layer.
  - [Why] A caller can hide a unit's failure. A unit test can miss a broken connection between components.

### External dependencies

- [Instruction] **CRITICAL: Mock only at external I/O boundaries (DB, HTTP, queues, file system). Keep everything inside the boundary real.**
  - [Why] Integration tests survive internal refactors and exercise the path the caller takes.

- [Instruction] Default to lightweight mocks or fakes for external I/O. Use an emulator or real test service when the behavior depends on details the double cannot reproduce.
  - [Why] Services slow runs, use memory and can disrupt other workers. Mocks cannot verify provider behavior.

- [Instruction] Use `#!/bin/sh` for fake executables that receive prompts or other long arguments. Never use a Python shebang for these stubs.
  - [Why] On macOS, a Python stub received SIGKILL with a 2,000-byte argument. A `/bin/sh` stub accepted the same argument.

  - [Example] The `lateral-session` agent stub uses `#!/bin/sh` because it receives the handoff prompt. Its tmux stub receives only short window arguments.

## Coverage and manual checks

- [Instruction] **Before writing tests, list the steps and results you would check by hand.** Automate those checks and any others you perform manually unless the cost is prohibitive.
  - [Why] A person checking a payment would look for the resulting balance. Executing the payment code alone proves little.

  - [Example] Manual testing can be the only affordable option for rare UI flows or third-party integrations without a sandbox.

- [Instruction] Use the shared checklist to find common gaps. Trace the change's own inputs, dependencies and state transitions for additional cases.
  - [Why] A general list cannot anticipate every way a specific workflow can fail.

- [Instruction] **Cover every distinct case.** List the fields, operations, variants and paths into shared code. Exercise each with examples or properties that reach it.
  - [Why] A generator can miss a rare branch. One working filter tells you nothing about the others.

  - [Example] Check each filter separately. For a union, test acceptance and rejection for each variant. If two paths return the same shape, check both.

### Invariants and independent paths

- [Instruction] Test every invariant. Prefer property-based tests for clear rules. Generate inputs across the domain and check each rule independently.
  - [Why] At any test layer, generated inputs can expose combinations that hand-picked examples miss.
  - [Example] For any nonnegative amount in cents and positive recipient count, the shares must sum to the original amount. Include amounts that leave a remainder.

- [Instruction] **CRITICAL: Test every independent path, even when different events trigger the same outcome.**
  - [Why] One event can stop triggering the outcome while the others still work.
  - [Example] Start on page 2. Check that changing the filter, search text or sort order resets the page to 1. Test each change separately.

- [Instruction] When examples share a setup and assertion, use named parameters for distinct cases. If one rule explains the whole table, prefer a property test.
  - [Why] Named cases highlight important boundaries. A property test can explore the range between them.

### Examples that expose a failure

- [Instruction] Choose examples that resemble the inputs callers send.
  - [Why] Realistic combinations expose assumptions about the shape and range of the data.

- [Instruction] **Choose inputs that reach the branch you want to test.**
  - [Why] Splitting a whole amount evenly never tests who gets a leftover cent.
  - [Example] Split 1058.33 equally three ways. If the first two recipients get the extra cents, expect 352.78, 352.78 and 352.77.

- [Instruction] Compare the actual result directly with the expected value. Use a tolerance only when the contract allows one.
  - [Why] Rounding before comparing can hide a precision error.

- [Instruction] Give filters a mix of wanted and unwanted items. Give sorts distinct items out of order. Show the starting state for transitions. Check the exact result, even when empty.
  - [Why] An empty list can pass even when the operation does nothing.

## Test titles and assertions

- [Instruction] **CRITICAL: Describe what happens in terms a product manager, tester or designer understands. Keep internal field names and other implementation details out of test titles.**
  - [Why] Readers scan titles more often than bodies. Renaming an internal field can invalidate a title while behavior holds.

- [Instruction] Name the business rule and its exceptions in the title. Avoid counts and labels that hide the rule.
  - [Why] Together, titles document the rules. A group label alone leaves readers guessing which rules apply.
  - [Example] The title `should pick the address of each of the four scenarios` hides the rule. Give each scenario a test whose title says which address wins and when.

  - [Example] "Excluded flows stay hidden even when selected" explains how the filters interact. "Apply both filters" and "Regression from PR #2034" leave the result unclear.

- [Instruction] When a system has multiple instances of the same kind, name the specific one in the test title, such as the search field, filter, query parameter or endpoint.
  - [Why] When a page has two searches, a generic title leaves readers guessing which search failed.

  - [Example] The title "Changing the school ID search reuses cached results" distinguishes it from the school name search.

- [Instruction] If a result requires several conditions, name them all in the title or split the tests when that reads better.
  - [Why] An incomplete title promises behavior even when a required condition is absent.

  - [Example] "Apply becomes available after the operator clears the selection and loading finishes" names both conditions. A group title can name a shared condition such as a feature being on.

- [Instruction] **CRITICAL: In a test title, name only behavior the test actually exercises and checks.**
  - [Why] Reviewers rely on titles to tell them what the tests cover. An inaccurate title hides a gap.

  - [Example] If the test checks that `execute` resolves and publishes a callback, name both outcomes. "Throws MediatorNotFoundError" predicts the opposite.

  - [Example] To test a school CNPJ held only by a Rede account, return a Rede account that the allowlist rejects. An empty lookup misses that case.

  - [Example] For "returns both rows", have the mock return two rows and assert both.

### Assertion review

During RED verification and after GREEN, review the assertions as you read the test. Which assertion catches a plausible regression? Would a behavior-preserving refactor still pass? What does each assertion prove?

An assertion defect needs a concrete counterexample. The test and its inputs can show a missed regression, a valid change that would fail or a check that adds no evidence.

- [Instruction] Give each independent behavior its own test. Keep every assertion needed to prove the behavior in its title. Omit checks that add no evidence.
  - [Why] A count can miss a wrong item. An unrelated field can fail for reasons the title never mentions.

  - [Example] For "returns only the unpaid invoice", checking both count and identity catches extra invoices and substitution. Checking the internal query builder adds no evidence about the result.

  - [Example] Returning the paid invoice fails the identity check. An equivalent index lookup preserves the result and should still pass.

  - [Example] For the initial page load, use one test for the tabs and another for the active tab's table. A failure then identifies which part is missing.

  - [Example] Test filtering agreements by ID separately from filtering products by SKU. Give tab badges and brand selector options their own tests.

### Expected results

- [Instruction] **CRITICAL: Let the system under test do the work. Define the expected result independently without repeating the production logic.**
  - [Why] A test that repeats a production bug can agree with the wrong result and still pass.

  - [Example] Pass all rows to the filter. Removing unwanted rows first lets a broken filter pass.

  - [Example] Two identical requests can return the same wrong answer. With one resolved invoice and one unresolved order, the filter should return only the order. Check pagination too.

```ts
const response = await request(app).get('/v1/things?resolved=false');
expect(response.body.data).toHaveLength(1);
expect(response.body.data[0].entity).toBe('order');
expect(response.body.pagination).toEqual({ page: 1, pageSize: 20, totalItems: 1, totalPages: 1 });
```

### Required log events

- [Instruction] For required business, operational and audit logs, check the trigger, the event and its safe fields. Skip debug noise. Match exact wording only when required.
  - [Why] A logger call alone can hide a missing ID. Matching the whole message can break a test after a harmless edit.
  - [Example] After a successful signup, check that the user creation event carries the new user's ID.

## Grouping tests by behavior

- [Instruction] Group by intent. Aim for at most two enclosing groups, excluding the test itself.
  - [Why] Each level adds context readers must remember. Go deeper only when it makes the case easier to follow.
  - [Example] Count JavaScript `describe` blocks, Python classes and Go `t.Run` groups. Here the outer group names the lookup and the inner groups separate success from failure.

```ts
describe('school agreements and products', () => {
  describe('valid requests', () => {
    it('returns agreements and products for the selected schools', ...);
    it('includes the product codes', ...);
  });

  describe('failed requests', () => {
    it('rejects a request with no schools', ...);
    it('reports a service failure after all retries', ...);
  });
});
```

- [Instruction] Omit the enclosing group's name from nested groups and test names. This includes describe/context blocks, test classes and parent subtests.
  - [Why] Runners join the names into one path, so the repeated name prints twice and buries the case being tested.

  - [Example] Under `describe('GetAgreementsUseCase')`, name the inner group `school errors`. The runner already prints the use case.

  - [Example] Inside `TestInvoiceParser`, use `test_rejects_empty` instead of `test_invoice_parser_rejects_empty`.

- [Instruction] If a test file grows too large to scan, split the code it tests. Keep exactly one test file per resulting code file.
  - [Why] A large suite can reveal too many behaviors in one source file. Splitting only the tests hides that problem.

  - [Example] Testing `sync.ts` in `sync.happy.test.ts` and `sync.errors.test.ts` hides its size. Splitting `sync.ts` into `fetch-page.ts` and `map-order.ts` gives each its own `.test.ts`.

## Repeatable tests

- [Instruction] **Have each test set up and clean up its own state. Never share mutable state between tests.**
  - [Why] A test that depends on another can fail alone, in a different order or in parallel.
  - [Example] Passing a shared fixture to a function that modifies it corrupts the next test's input. Cloning the fixture first keeps the original intact.

- [Instruction] Use fixed inputs for examples. Make generated failures replayable and keep a minimal failing case as a regression test.
  - [Why] A saved input lets anyone reproduce a failure after the generator or its local cache changes.

- [Instruction] When the result depends on time, pass a fixed timestamp or clock. For scheduled work, advance fake timers, wait for the work they trigger and restore real timers during cleanup.
  - [Why] Deadlines shift between runs. Timers can fire before work ends. A fake clock can leak into the next test.

### Collection order

- [Instruction] Assert collection order only when the contract requires it.
  - [Why] A different iteration order can break an exact array comparison even when every item is correct.

  - [Example] When either order is valid, check both items and the total count.

```ts
expect(result).toHaveLength(2);
expect(result).toEqual(expect.arrayContaining([
    expect.objectContaining({ sku: 'CHILD-1', price: 100 }),
    expect.objectContaining({ sku: 'KIT-1', price: 300 }),
]));
```

## Fixtures and test data

- [Instruction] Use realistic, invented names, emails, IDs and dates in fixtures.
  - [Why] "Ana Gonçalves" exposes encoding bugs "x" hides and makes local output easier to compare with production.

- [Instruction] **CRITICAL: Use production enums and constants in assertions, mock factories and fixture defaults.**
  - [Why] A hardcoded value can drift from the one the application uses.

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

  - [Example] Set the deadline and today's date in the test so readers can see why the badge says "Expired".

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
  - [Why] A wording change can fail a test even when the API behaves exactly as before.
  - [Example] Check the schema's `type`, `required` or `enum`. Looking for `NO_AGREEMENT_FOUND` in a description checks prose.

  - [Example] Use a checker for heading order and frontmatter across all relevant Markdown files. Test the checker with fixtures.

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

  - [Example] If the old title says "returns both accounts with the same CNPJ", quote another title that explicitly ties both accounts to the same CNPJ.

### Regression coverage

- [Instruction] **CRITICAL: Reproduce each bug before fixing it. Keep a permanent regression test unless the [TDD temporary check exception](../test-driven-development/SKILL.md) applies.**
  - [Why] The initial failure confirms the reproduction. Keeping the test catches the same bug if it returns.

- [Instruction] Move any existing tests with the code. Adapt them to the new path and preserve their coverage.
  - [Why] Tests left behind in a move leave the next bug in that area uncaught.

- [Instruction] After a merge conflict, compare test counts in each affected suite before and after resolution. Treat any drop as a lost test unless one side deliberately deleted it.
  - [Why] Keeping only one side can drop tests. A passing suite cannot reveal a missing test.

- [Instruction] Before refactoring or rewriting untested code, write tests for its current behavior. Keep them passing throughout the change.
  - [Why] The same test can reveal when the rewrite changes behavior.

  - [Example] For a shell script, `~/unix-utils/configs/agents-cli/scripts/capture-script-behavior.py` records each row's stdout, stderr, exit code and fixture state, then replays it against the rewrite.

## Fast feedback

[DORA's continuous integration guidance](https://dora.dev/capabilities/continuous-integration/) explains why quick feedback matters.

- [Instruction] Run the project's fast deterministic checks early, after relevant edits and before expensive verification. Fix blockers and repeat affected checks before proceeding.
  - [Why] A broken import, stale generated file or invalid helper can prevent a whole suite from reaching its assertions.

  - [Example] Verify imports, generated files and shared helpers. Run applicable lint, structural checks, instruction budgets and test collection before starting services or a broad run.

  - [Example] During RED preparation, type-check tests and stubs with Pyright or the project's checker. During GREEN, include production changes. A type error never qualifies as RED.

## Local runs, CI and quality checks

- [Instruction] Run focused tests locally. Prefer CI or cloud runners for the full suite at PR completion. Get permission before opening a draft PR.
  - [Why] A long run can tie up the machine while you work. Follow project limits and explicit requests for local runs.

- [Instruction] **Once tests pass, verify that they meet the limits in `metrics-review`. Fix any violations. Read each limit from its constant in `quality_metrics/`.**
  - [Why] Copied limits go stale. Coverage and mutation limits can reveal gaps even when all tests pass.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module, test-file limits included.
