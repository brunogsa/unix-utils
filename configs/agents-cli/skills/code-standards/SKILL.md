---
name: code-standards
description: Use before writing, editing or reviewing code in any language, even one line. Include executable configuration such as init.lua. Skip this skill when only reading code or changing plain settings.
user-invocable: false
words-budget: 4096
instructions-budget: 54
---

# Code standards

The [scan configuration](sgconfig.yml) loads rules for [unnecessary async functions](rules/async.yml) and [named inputs](rules/named-inputs.yml). See the [rule tests](scripts/tests/) for cases that should trigger each warning.

For comments and docstrings, see [code-comment-standards](../code-comment-standards/SKILL.md). For logs, tracing and progress on jobs over one minute, see [logging-standards](../logging-standards/SKILL.md).

Use [design-checks](../design-checks/SKILL.md) before choosing a design, even when the change needs no interview.

For standalone scripts and hooks, use [script-standards](../script-standards/SKILL.md) before writing, reviewing, converting, renaming or testing them.

For dependency checks, see [metrics-review](../metrics-review/SKILL.md). Its limits come from [quality metrics](../../scripts/quality_metrics/).

## Readability

### Code review and static checks

- [Instruction] **CRITICAL: Make every name, helper, literal and test clear to a reader who has never seen the spec, the plan or terms coined for this change.**
  - [Why] AI writes code in seconds. A reviewer can spend minutes reconstructing the context on every read.

- [Instruction] Follow the limits `metrics-review` measures. Read each limit from its constant in `quality_metrics/`. Never use a copied number.
  - [Why] A copied limit can go stale and cause avoidable rework when the check fails.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module.

- [Instruction] Run the personal signature checks on edited JavaScript, TypeScript, Python and Go files. Check each warning against the caller's contract.
  - [Why] A syntax check cannot tell whether a caller requires an async interface or a function forwards a promise.

```sh
ast-grep scan -c "$HOME/unix-utils/configs/agents-cli/skills/code-standards/sgconfig.yml" -- <edited-files>
```

- [Instruction] **CRITICAL: Use intermediate variables when you chain two or more array operations, nest callbacks or wrap unfamiliar APIs. Name each variable for its contents.**
  - [Why] Reviewers can see what each step produces without tracing the whole chain.
  - [Example] Name the result of `orders.filter(isPaid)` before mapping paid orders to receipts.

  - [Example] A named lookup keeps the requests parallel. `Promise.all` returns results in school order.

```ts
async function fetchSchoolProducts(school: School) {
  const agreements = await loadAgreements(school.id);
  return loadProducts(agreements);
}

const productRequests = schools.map(fetchSchoolProducts);
const results = await Promise.all(productRequests);
```

### Helpers and components

- [Instruction] In any frontend framework, give each branch its own named component when the render tree has several branches and exceeds about 64 lines. You can keep them in one file.
  - [Why] Named components let readers see the alternatives without reading every branch's markup.

- [Instruction] Preserve `data-testid` values and behavior when extracting UI components.
  - [Why] A renamed test ID can break a test even when the component looks the same.

- [Instruction] For two to four call sites, extract a helper only if it makes the code easier to read and reduces what readers must remember.
  - [Why] Removing duplication alone cannot justify the extra lookup at each call site.
  - [Example] Readability improves when a helper name explains the intent better than the inline code. A helper for obvious code adds a lookup.
  - [Example] Readers have more to track when a 10-line helper spreads a 2-line pattern across two files.

- [Instruction] A wrapper must add behavior such as retries, logging or validation, or simplify a confusing API. This also applies to test helpers that wrap the code under test.
  - [Why] A confusing API invites mistakes at each call site. Wrapping an obvious one just adds a lookup.
  - [Example] Use `kit.bimestre` directly. A `getKitBimestre` wrapper that only reads the field adds a lookup.

## Naming

### Operations and domain terms

- [Instruction] **CRITICAL: Name functions and variables for what the caller gets. Avoid implementation details. Use words a reader new to the change already knows.**
  - [Why] How a function works can change even when it returns the same result.
  - [Example] If `getValues(rows)` returns distinct email addresses, call it `extractUniqueEmails(rows)`.

- [Instruction] **CRITICAL: Name the operation precisely. Avoid vague or overloaded verbs such as `resolve`, `handle`, `process` and `manage`.**
  - [Why] If a verb names several operations, readers must open the function to find out which one it performs.

- [Instruction] Rename when a name implies the wrong concept, even when it computes the right value.
  - [Why] A reader can misuse a correct value if the name suggests a different meaning.
  - [Example] Use `isSlowMode` for the current selection. `hasApplied` suggests a past action.

- [Instruction] When a term means something specific to one system, name that system in the file, module or class that uses the term.
  - [Why] A reader can tell which system's rules apply before opening the file.
  - [Example] Only Oracle EBS calls these records professor lines. Name the file `build-ebs-professor-lines.ts` so readers know which format it produces.

- [Instruction] Use locale-neutral names in code (`documentNumber` over `cnpj`). Reserve local terms for locale-specific contracts such as URL segments, validators and translated user-facing strings.
  - [Why] A `cnpj` field assumes one country's regulations. `documentNumber` also works in other countries.

- [Instruction] Use one language for identifiers, English by default. Keep country-specific terms like `cnae` or `sefaz` only when translation obscures their meaning.
  - [Why] Mixed names make readers switch languages mid-line and look up the same concept under different terms.

### Booleans and collections

- [Instruction] Start boolean names with an affirmative verb such as `is`, `has`, `should` or `can`.
  - [Why] An affirmative prefix tells readers the value is boolean and what `true` means.

- [Instruction] **CRITICAL: Use a named boolean in the `if` statement when a condition has three or more clauses or negates a quantifier over a collection, such as "not all".**
  - [Why] A name explains what the condition means without making readers unpack each clause or negation.

  - [Example] The first name explains three conditions. The second explains what a failed search means.

```ts
const isExpandableKit = item.type === KIT && !item.isShrunk && item.children.length === 0;
if (isExpandableKit) {
  showExpandButton();
}

const hasNoPricedItems = !items.some(item => item.totalPrice > 0);
if (hasNoPricedItems) {
  showMissingPrices();
}
```

- [Instruction] Use plural names for arrays and the suffix `Set` or `Map` for the corresponding collection type.
  - [Why] A GitHub diff may omit the declaration. The name tells reviewers the collection type without an editor.

## Architecture

### Layer responsibilities

- [Instruction] **CRITICAL: Give each function one job at one level of abstraction. Classifying input, checking it and building the result are separate jobs.**
  - [Why] When one function does two jobs, changing one risks breaking the other.

- [Instruction] Report failures as typed errors in low-level clients. Leave business decisions about those errors to the caller.
  - [Why] Callers may need to handle the same error differently.
  - [Example] Return `[]` when a successful ERP lookup finds no contracts. Return a typed error if the ERP is unreachable. The sync caller decides how to respond.

- [Instruction] Keep shared code independent of features. Put common definitions in shared code. Check imports with `metrics-review` when the layer map distinguishes the two. Otherwise inspect them directly.
  - [Why] Importing one feature forces every user of the shared code to depend on that feature.

- [Instruction] Give builders and factories the values to assemble. Have the caller compute them with pure domain functions, including any conditions, calculations and transformations.
  - [Why] A builder that decides the price can silently apply a different discount than the checkout.

  - [Example] The pricing rule makes free items cost zero and preserves every other price. The builder assembles the line. The handler reads and saves it.

```ts
function getUnitPrice({ isFree, price }: PriceInputs) {
  return isFree ? 0 : price;
}

function buildLine({ sku, price }: LineInputs) {
  return { sku, price };
}

async function saveLine({ client, itemId }: SaveLineInputs) {
  const { sku, isFree, price } = await client.readItem(itemId);
  const unitPrice = getUnitPrice({ isFree, price });
  await client.saveLine(buildLine({ sku, price: unitPrice }));
}
```

- [Instruction] Design one workflow around the rules that hold across all cases. When a new case changes a rule, update the workflow instead of adding a path for that example.
  - [Why] Separate paths can disagree on the same input. A property test can check the shared rule across many inputs.
  - [Example] If a discount can never make a price negative, test that for every generated price and discount.

### Public contracts and compatibility

- [Instruction] **CRITICAL: Expose only the contract and its purpose in APIs, command lines, document structures and test helpers. Keep implementation details private.**
  - [Why] You can change private details without breaking callers that depend only on the contract.

- [Instruction] Preserve shared code, API, schema and configuration compatibility. Prefer migrating every caller together when verifiable within one PR or stack. Get explicit approval before breaking callers.
  - [Why] Supporting two formats complicates changes. Dropping one too early breaks callers outside the diff.
  - [Example] Keep the old format until the last deployed client has switched.

- [Instruction] Make a parameter or dependency optional only when the operation has a defined, correct outcome without it. Handle omission once at entry.
  - [Why] Making a required input optional just to keep callers compiling delays the error until the operation runs.
  - [Example] If tracing is optional, supply a tracer that does nothing when the caller omits it.

- [Instruction] Split operations that need different inputs so each requires exactly what it uses.
  - [Why] If a payment client is optional for both preview and payment, callers can request a charge without a way to collect it.
  - [Example] `previewCharge` needs the order. `charge` also requires a payment client.

### Performance and cost

- [Instruction] Use worker threads to run CPU-intensive work in parallel. Reserve async for I/O.
  - [Why] CPU-bound tasks still block the event loop when marked async.

- [Instruction] Get the behavior right first. Choose the simplest correct version. Optimize for speed or cost only when a requirement calls for it.
  - [Why] Every shortcut adds code that someone must understand and maintain.
  - [Example] Keep filtering and deduplication separate until measurements show that a single pass matters.

- [Instruction] Before caching or memoizing, show a profile or a clear Big-O argument for the improvement.
  - [Why] A cache adds invalidation and memory costs even when the work it saves is negligible.

## Domain rules and side effects

- [Instruction] **CRITICAL: Put every domain rule in a pure function. Depart from this only if you can show why the rule cannot work with explicit inputs and a returned result.**
  - [Why] The same inputs give the same result, so tests can verify a business decision without clocks, databases or mocks.

- [Instruction] Keep unavoidable side effects in as few places as possible, usually controllers and handlers.
  - [Why] When one handler owns a write, you can see where a retry risks writing twice.

- [Instruction] Keep functions with side effects simpler than pure functions. Limit them to the steps that coordinate those effects.
  - [Why] Each extra branch makes it harder to see which effects already happened when a step fails.

- [Instruction] **CRITICAL: When an external service is hard to replace in tests, pass its client to the function that performs the I/O.**
  - [Why] An integration test can run the whole workflow with a fake client and check its rules without calling the service.

## Function inputs and mutation

- [Instruction] **Name a function so callers can tell whether it returns a new value or mutates data visible outside the function.**
  - [Why] A caller may reuse the original value after the call.
  - [Example] `getSortedOrders` returns a new list. `sortOrdersInPlace` changes the caller's list.

- [Instruction] Prefer immutable results. Outside pure domain rules, allow externally visible mutation only if copying substantially complicates the algorithm or measurements show it exceeds a time or memory budget.
  - [Why] Changing an argument or a shared module variable can affect other callers.
  - [Example] Appending to a new list inside a pure function leaves the caller's input unchanged.

- [Instruction] Prefer separate named operations over behavior flags. Keep any necessary switch local to the decision and name it at the call site.
  - [Why] A bare `true` hides which behavior the caller chose.
  - [Example] Use `renderCompact(user)` instead of `render(user, true)`. A fact such as `isPaid` describes the order and does not count as a switch.

- [Instruction] Discuss a redesign before keeping more than one behavior flag per function or module, or more than three per controller or handler. Count independent switches inside options objects too.
  - [Why] Three independent flags allow eight combinations. An options object still permits all eight.

- [Instruction] **CRITICAL: Give each function only the inputs it uses. Name them in the signature.**
  - [Why] Passing an entire order hides which fields affect the result and makes tests build unrelated data.
  - [Example] A tax calculation that uses only the amount and tax rate needs neither the order nor the customer record.

## Validation and normalization at entry

- [Instruction] **CRITICAL: Validate every untrusted value at entry. Return a valid domain value or raise a specific error. Trust that value inside the application.**
  - [Why] An error at entry identifies the bad input. Several calls later, the same error can be hard to trace.
  - [Example] Check user input, API responses, queue messages and enum values obtained at runtime. An exporter can default an omitted format to CSV but must reject an unknown format.

  - [Example] This check rejects an unknown level before any business rule uses it.
```ts
const SGE_SIGLAS_NIVEL: readonly string[] = Object.values(SgeSiglaNivel);

function assertSgeSiglaNivel(value: string): asserts value is SgeSiglaNivel {
  if (!SGE_SIGLAS_NIVEL.includes(value)) {
    throw new SgeInvalidSiglaNivelError(value);
  }
}
```

- [Instruction] **CRITICAL: Normalize validated inputs at the trust boundary. Pass domain types to the rest of the application.**
  - [Why] If callers parse the same string independently, they can interpret it differently.
  - [Example] Parse a validated timestamp with its time zone once. Pass the resulting instant to the report.

- [Instruction] Pass the original value directly when available. If an external system supplies only a formatted string, extract the value once at the boundary.
  - [Why] A display format can change without warning and break every caller that parses it.
  - [Example] Pass the term and year separately. Do not recover the term by slicing the label you built from both.

- [Instruction] Compare values only after both pass validation and the same normalization rules.
  - [Why] Two normalizers may handle the same character differently and produce a false mismatch.
  - [Example] Removing the apostrophe in `d'Oeste` gives `dOeste`. Replacing it with a space gives `d Oeste`. Use one spelling rule for both inputs.

## Failures and error messages

- [Instruction] **CRITICAL: Stop the affected operation as soon as an internal rule breaks. Propagate or log the error. Never hide it with a cast, suppression or default.**
  - [Why] A fallback can turn a detectable error into a wrong result that looks valid.

- [Instruction] Include the affected record's key, such as its SKU, order ID or user ID, in the error message itself.
  - [Why] Engineers read the message first. A generic error forces them to search the logs for the affected entity.

- [Instruction] State the rule that must hold in the error message. Avoid judgments about the violation.
  - [Why] A judgment makes readers infer which rule broke before they can correct the input.
  - [Example] Use "Professor and student lines must share one marca. Order 123 has X and Y."

### Test titles and runtime messages

- [Instruction] Describe the rule in plain language in test titles, errors and logs. Keep requirement IDs and source paths out of the message.
  - [Why] Readers need to understand the failure without opening a design document.
  - [Example] Use `rejects local delivery for a virtual store` without appending a ticket number or design path.

- [Instruction] Leave record IDs copied from a single environment out of fixed messages and test titles. Use the actual failing record's key in errors.
  - [Why] A hardcoded order number can send someone investigating the next failure to the wrong order.
  - [Example] Replace a staging contract number in a test title with the behavior the test checks.

## Retries and recovery

- [Instruction] Make every batch and any job over one minute safe to resume. Save progress so a retry continues at the failed step or skips completed work without duplicating effects.
  - [Why] One bad item should never force someone to repeat a whole run or risk charging a customer twice.
  - [Example] Save each completed order ID and use that ID as the payment's idempotency key. A crash between payment and checkpoint must not cause a second charge.

- [Instruction] Retry transient failures such as timeouts, rate limits and dropped connections at least once before escalating.
  - [Why] A retry can resolve a temporary failure without involving an engineer.

- [Instruction] When a batch stops, report what finished, what failed and what remains. For a single transaction, report whether it committed, rolled back or has an unknown outcome.
  - [Why] Treating rolled-back work as complete makes a retry skip work that never took effect.
  - [Example] Keep rows from readable sources. List unreadable sources separately from sources that returned no rows.

## Constants, missing values and empty results

- [Instruction] **CRITICAL: Use an enum for a fixed set of related magic values and a named constant for a standalone value. Include repeated string literals, even compiler-checked ones.**
  - [Why] A named constant lets you find and change `10` or `"KIT"` once instead of tracking down every copy.

- [Instruction] Check explicitly for `null` or `undefined` when zero or an empty value is valid.
  - [Why] A truthiness check like `if (count)` discards a valid zero.

- [Instruction] Treat an empty or whitespace-only required string as missing.
  - [Why] A name made of spaces passes a length check but leaves the reader with a blank field.

- [Instruction] Give an empty collection one meaning. Use a typed error for failure or a named result for a distinct absence. Avoid returning both `[]` and `null` or `undefined`.
  - [Why] A caller using `brands ?? []` can hide a missing account and report that it has no brands.
  - [Example] Return `[]` when the account has no brands. Return `AccountNotFound` when the account does not exist.
