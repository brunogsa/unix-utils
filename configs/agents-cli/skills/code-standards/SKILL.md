---
name: code-standards
description: "USE PROACTIVELY when you write, edit, or review code - any language, including config that is itself code like init.lua, not just settings.json - even one-liners. Not for pure reading."
user-invocable: false
words-budget: 4096
instructions-budget: 63
---

# Code Standards

Open `references/more-examples.md` when you need a worked example to understand a rule.

## Readability & decomposition

### Lower reviewer load: nesting & dense lines

- [Instruction] **CRITICAL: Make each name, helper, literal and test understandable without consulting another file, the plan or a term coined for this change.**
  - [Why] AI writes code in seconds. A reviewer can spend minutes reconstructing the context on every read.

- [Instruction] Review code nested more than two levels deep. If it exceeds the measured limit below, extract inner units or use early returns.
  - [Why] Each nesting level adds conditions to remember. "I don't understand" can mean a bug went unnoticed.

- [Instruction] Write code within the limits `metrics-review` measures, reading each from its constant in [`quality_metrics/`](../../scripts/quality_metrics/), never from a copied number.
  - [Why] A copied limit can go stale and cause avoidable rework when the check fails.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module.

- [Instruction] **CRITICAL: Use intermediate variables for statements that chain 2+ array operations (filter/map/flatMap/reduce/groupBy), nest callbacks or wrap unfamiliar APIs. Name each variable for its contents.**
  - [Why] A chained one-liner hides what each step holds.
  - [Example] Bad/good pair: `references/more-examples.md`, "Chained array operations and nested callbacks".

### Comments

- [Instruction] Cap a code comment at 4 sentences of prose, or convert it to a bullet list of one sentence each.
  - [Why] Readers can scan a list faster than a long paragraph.

- [Instruction] Restructure a function if it needs a long or complex comment to explain it.
  - [Example] Clearer name, narrower params, or a pure return over a mutated accumulator.
  - [Why] Restructuring makes the function understandable even if readers skip the comment.

### Extraction: helpers, components, wrappers

- [Instruction] In any framework, extract each conditional branch into a clearly named subcomponent when a render tree exceeds ~50 lines and has multiple branches. Same-file components are fine.
  - [Why] Named components let readers see the alternatives without reading every branch's markup.

- [Instruction] Preserve data-testids and behavior when extracting markup.
  - [Why] Changing behavior or testids during a move can break tests and undermine trust in the refactor.

- [Instruction] For 2-4 call sites, extract a helper only if it makes the code easier to read and reduces what readers must remember.
  - [Why] Removing duplication alone cannot justify the extra lookup at each call site.
  - [Example] Readability improves when a helper name explains the intent better than the inline code. A helper for obvious code adds a lookup.
  - [Example] Readers have more to track when a 10-line helper spreads a 2-line pattern across two files.

- [Instruction] A wrapper must add behavior such as retries, logging or validation, or simplify a confusing API. This also applies to test helpers that wrap the code under test.
  - [Why] A confusing API invites mistakes at each call site. Wrapping `Date.now()` just adds a lookup.
  - [Example] Bad: `const getKitBimestre = (kit) => kit.bimestre;`, or a body that is one call to what it wraps. Good: `kit.bimestre` at the call site, and call the callee directly.

- [Instruction] When unifying duplicated code, normalize outputs only when callers' existing contracts permit it - never add a parameter whose only job is to preserve a caller's existing wording or formatting.
  - [Why] Every caller inherits a branch for a formatting difference no caller needs.
  - [Example] Bad: `formatRateioViolation(sum, { prefix })`, whose body branches `const kit = options.prefix ? 'KIT' : 'Kit'`. Good: `formatRateioViolation(sum)`, one message for both callers.

## Naming

### Name by purpose, clearly

- [Instruction] **CRITICAL: Name functions and variables by what the caller gets, in words a reader new to the change already knows, not how it works.**
  - [Why] A refactor can preserve the contract but make a name based on implementation details misleading.

- [Instruction] Name the operation precisely. Avoid vague or overloaded verbs such as `resolve`, `handle`, `process` and `manage`.
  - [Why] A vague verb could mean any of several operations, forcing the reader to open the body to learn which one happens.

- [Instruction] Rename when a name implies the wrong concept, even when it computes the right value.
  - [Why] A reader can misuse a correct value if the name suggests a different meaning.

- [Instruction] In identifiers, avoid numbered phases (`Phase-1`), abbreviated prefixes (`sa`/`sap`), and platform-colliding acronyms (`SAP` vs ERP).
  - [Why] A reviewer skimming the diff in 18 months shouldn't have to recover spec context to decode `sa` or `Phase-2`.

- [Instruction] Include the external system's name in file, class and module names for concepts specific to that system.
  - [Why] Without the system's name, readers cannot tell which integration's contract applies.
  - [Example] `build-professor-lines.helper.ts` → `build-ebs-professor-lines.helper.ts`; "professor line" is Oracle EBS's term, not SAP B1's, Raizes' or SGE's.

- [Instruction] Use locale-neutral names in shared code (`documentNumber` over `cnpj`). Reserve local terms for locale-specific contracts such as URL segments, validators and translated user-facing strings.
  - [Why] A `cnpj` field assumes one country's regulations. `documentNumber` also works in other countries.

- [Instruction] Use one language for identifiers, English by default. Keep country-specific terms like `cnpj` or `notaFiscal` when translation obscures their meaning.
  - [Why] Mixed names make readers switch languages mid-line and look up the same concept under different terms.

- [Instruction] When a name only makes sense alongside a comment explaining a business rule, rename it instead of keeping the comment.
  - [Why] Readers may skip the comment or follow an outdated explanation. They still rely on the name.
  - [Example] Bad: `enum Scenario { A, B, C, D }` plus a comment mapping each letter to its rule. Good: members named after the rule, like `SCHOOL_MAIN_ADDRESS`.

### Booleans, conditions & naming conventions

- [Instruction] Prefix booleans with `is`/`has`/`should`/`can`.
  - [Why] An affirmative prefix tells readers the value is boolean and what `true` means.

- [Instruction] **CRITICAL: When a condition spans 3+ clauses or negates a quantifier over a collection, extract it into a named boolean used at the if site.**
  - [Why] A name explains what the condition means without making readers unpack each clause or negation.

- [Instruction] Use plural names for arrays and the suffix `Set` or `Map` for the corresponding collection type.
  - [Why] Readers can identify a collection's type at each use without looking up its declaration.

## Architecture & layering

### Layering & responsibilities

- [Instruction] **CRITICAL: Write code top-down. Start at the controller or worker and extract a helper only when a caller needs it.**
  - [Why] A real caller shows which inputs and outputs the helper needs.

- [Instruction] **CRITICAL: Give each function one job at one level of abstraction. Classifying input, checking it and building the result are separate jobs.**
  - [Why] When one function does two jobs, changing one risks breaking the other.

- [Instruction] Let the controller own logging. Avoid duplicate `info` across layers. Helpers may log at `debug`, or at `info` only for facts the controller cannot observe.
  - [Why] One owner per log line keeps the output deduplicated and tells the reader which layer to trust for each fact.

- [Instruction] Report failures as typed errors in low-level clients. Leave business decisions about those errors to the caller.
  - [Why] A policy in the protocol client would force the same business response on callers with different needs.
  - [Example] Bad: a contract-lookup use case throwing a terminal "no contract for this ERP" error. Good: it returns `[]`, and the sync caller decides that empty means an error callback.
  - [Example] One queue contract has the consumer send an error callback and acknowledge a business rejection. The consumer retries a dependency outage.

- [Instruction] Never import a feature-specific module from shared code. Move symbols both need into a shared location.
  - [Why] Importing a feature from shared code ties every consumer to that feature's lifetime.
  - [Example] Bad: a shared use case importing `ERP_TIMEOUT_ERROR` from the listing module's `errors/`. Good: generic codes live in a shared `errors/`, imported by both.

- [Instruction] Builder/factory functions should only assemble data from explicit parameters. Business decisions (conditionals, calculations, transformations) belong at the use-case/caller level.
  - [Why] Callers can see the rules they apply and reuse the same builder with different rules.

- [Instruction] Design one pipeline for all N spec cases. Redesign it for a new requirement instead of adding a branch for each case.
  - [Why] Tying each branch to a spec case forces code changes when cases change and risks inconsistent behavior.

- [Instruction] When working around another system's broken guarantee, state in code that your data covers only records you handled and cannot serve as the source of truth.
  - [Why] The workaround misses every record that never passed through you.
  - [Example] "ERP must reject duplicates and doesn't; this table has only the agreements we created - ERP fix tracked separately."

### Design & performance choices

- [Instruction] **Information hiding.** Expose only the contract and its purpose in code APIs, CLI interfaces, document structures and test helpers. Keep implementation details private.
  - [Why] You can change private details without breaking callers that depend only on the contract.

- [Instruction] **Preserve backward compatibility** for shared code, APIs, schemas and configs unless you have explicit approval to break existing callers.
  - [Why] A change to shared code can break consumers whose code never appears in the diff.

- [Instruction] Never add a dependency as optional only so callers that don't use it keep compiling.
  - [Why] Every use of an optional dependency must branch on "not configured", a mode the callers it protects never need.
  - [Example] Bad: `routing?: Routing` plus `if (!this.routing) throw`, kept so a bare `super(logger)` compiles. Good: `deps: Deps` required, and that consumer implements its handler interface with its own check.

- [Instruction] Use an explicit flag the consumer sets for optional behavior. Never infer intent from incidental state.
  - [Why] An unrelated data change could trigger behavior the consumer never chose.

- [Example] Bad: `hasReadableDetail: detail !== undefined` - inferred from whether a field happened to parse. Good: a `shouldPrintResponse` flag the caller sets deliberately.

- [Instruction] Pass request ID, user, trace and other values needed only for logging or tracing in one `ctx` object.
  - [Why] Separate parameters for these values complicate every layer, even where the business logic ignores them.

- [Instruction] Use worker threads for CPU-bound parallelism. Reserve async for I/O.
  - [Why] CPU-bound tasks still block the event loop when marked async.

- [Instruction] Start with the simplest correct version. Require profiling evidence or a clear Big-O argument before memoizing or caching.
  - [Why] Without evidence, you can add complexity without speeding up the code that limits performance.

- [Instruction] Split a hard-to-follow filter/dedup/build pipeline into named steps, even at a performance cost, unless profiling shows the combined pass is necessary.
  - [Why] Readers can verify one named step at a time. A combined pass requires tracking every stage at once.
  - [Example] Deduplicating by owner and local event ID collapses a replay for one owner and keeps both events when two owners use the same local ID.

## Functions, purity & side effects

- [Instruction] Don't mark a function `async` (or return a `Promise`) unless it performs genuine asynchronous work.
  - [Why] Wrapping already-resolved or purely synchronous logic in `async` forces every caller to `await` for nothing.

- [Example] `buildLines(payload)` became `async buildLines(payload): Promise<Line[]>` only to call an `async` mapper with nothing to await, and the async spread to every caller.

- [Instruction] **CRITICAL: Prefer pure functions, especially for complex or business logic. Keep unavoidable side effects in a few places, such as controllers.**
  - [Why] Pure logic works across HTTP, queues and CLI calls. You can reuse and test it without mocks.
  - [Example] Controller: I/O, validation, logging. Use case: pure business logic, no I/O.

- [Instruction] **Name a helper for its result. Use `get` followed by a noun for a new immutable value and a verb like `append` for mutation.**
  - [Why] The name is the only clue whether a result is fresh or mutated.

- [Instruction] Inject hard-to-mock dependencies by passing I/O collaborators as parameters.
  - [Why] Tests can pass a fake dependency. An imported singleton binds at load time.

- [Instruction] **Use an object with named parameters for any function that takes 2+ parameters.**
  - [Why] Readers cannot tell what `3` means in `configure(3, 5000)` without looking up the signature.

- [Instruction] Never use a boolean parameter to switch behavior. Split the function into two named functions or use a named option or enum for a genuine mode choice.
  - [Why] A bare `true` at the call site says nothing, and the function hides two behaviors behind one name.
  - [Example] Bad: `render(user, true)`. Good: `renderCompact(user)`.

- [Instruction] **CRITICAL: In the signature, list the specific fields the function needs rather than passing whole config objects.**
  - [Why] A whole config object hides which fields a caller must provide.

## Error handling & resilience

[Design checks](../brainstorm-how/SKILL.md) cover scope, failure modes and recovery, including changes that need no interview.

- [Instruction] Always validate data at trust boundaries, including user input, external APIs, queue payloads and runtime-derived enum values. Trust internal data.
  - [Why] Checking at entry catches invalid data before use. Rechecking trusted data repeats that work.
  - [Example] An export contract accepts recognized formats, defaults an omitted format to CSV, and rejects unknown values before passing a narrowed format to the exporter.

- [Example] A runtime-derived enum value checked at the boundary, throwing a domain error on mismatch:
```ts
const SGE_SIGLAS_NIVEL: readonly string[] = Object.values(SgeSiglaNivel);

function assertSgeSiglaNivel(value: string): asserts value is SgeSiglaNivel {
  if (!SGE_SIGLAS_NIVEL.includes(value)) {
    throw new SgeInvalidSiglaNivelError(value);
  }
}
```

- [Instruction] **CRITICAL: Propagate or explicitly log errors. Fail immediately when an internal invariant breaks. Never hide the violation with coercion, suppression or a default.**
  - [Why] Continuing after a hidden error can corrupt downstream data and obscure the cause.

- [Instruction] Include the affected entity's identifying key (SKU, order id, user id) in the error message itself, not only in surrounding logs.
  - [Why] Engineers read the message first. A generic error forces them to search the logs for the affected entity.
  - [Example] A failed order update names the rejected `shippingZone` field and a safe order ID, and keeps the original validation error as its cause.

- [Instruction] State the rule that must hold in the error message. Avoid judgments about the violation.
  - [Why] A judgment makes readers infer which rule broke before they can correct the input.
  - [Example] Bad: "professor marca disagrees with student marca". Good: "professor and student lines must share one marca; got X and Y".

- [Instruction] Make batch operations idempotent and resumable so a crashed batch can restart safely where it stopped.
  - [Why] Restarting a long batch from the beginning repeats work and risks duplicates.
  - [Example] Recovery after an interrupted file replacement restores the original bytes. An empty file at the original path still loses the user data.

- [Instruction] Retry transient failures such as timeouts, rate limits and dropped connections at least once before escalating.
  - [Why] A transient failure often clears on its own, so escalating the first one reports a gap that does not exist.

- [Instruction] On fatal failure, emit a best-effort report of what completed before aborting.
  - [Why] A report shows which work finished before the crash and which work still needs attention.
  - [Example] A report keeps rows from readable sources, names each source it could not read, and lists successfully read sources with zero rows as empty.

## Data handling

- [Instruction] **Normalize data at entry. Convert string dates and numeric strings to their proper types immediately after validation.**
  - [Why] Defer normalization and you scatter `parseInt`/`new Date` across the codebase.
  - [Example] A daily completions report uses completion time. A job starting before midnight and completing at midnight belongs to the new day when its start cutoff is inclusive.

- [Instruction] Keep the original value alongside any string the codebase builds from it. Never parse that string to recover the value.
  - [Why] The parser repeats work and can silently return the wrong value when the string format changes.
  - [Example] Bad: `parseBimestreFromBimester(bimester, anoVigencia)` slicing `${bimestre}${anoVigencia}` back apart. Good: pass `bimestre` through beside the composed field.

- [Instruction] Before comparing a value with another, run both through the normalizer that produced the first one.
  - [Why] Two normalizers may handle a character differently and produce a false mismatch.
  - [Example] Bad: comparing `dOeste` (the mapper strips the apostrophe) with `d oeste` (the warn check's regex turns it into a space). Good: one shared normalizer applied to both sides.

- [Instruction] **CRITICAL: Use an enum for a fixed set of related magic values and a named constant for a standalone value. Include repeated string literals, even compiler-checked ones.**
  - [Why] A named constant lets you find and change `10` or `"KIT"` once instead of tracking down every copy.

- [Instruction] Check null/undefined explicitly to distinguish missing values from intentional zeros or empty values. Treat a blank required string as missing.
  - [Why] `if (count)` treats `0` and `undefined` alike, so it can discard a valid zero.

- [Instruction] When a return type separates absent (`undefined`/`null`) from empty, state in the type or its doc comment which real case each one means.

  - [Why] A bare `string[] | undefined` reads as two spellings of "nothing", so callers collapse both with `?? []`.

  - [Example] Bad: `findSchoolContractedBrands(): Promise<string[] | undefined>` alone. Good: its doc says `undefined` = no allowed account holds the CNPJ, `[]` = the account holds no brand.

## Scripts

[Shell arguments](references/script-authoring.md#shell-arguments) covers interpreter detection and passing paths with spaces.

Open `references/script-authoring.md` before creating, converting, renaming or adding tests for a standalone script. It covers language defaults, `.sh` conversion criteria, naming and test layout.

For harness script ownership and placement, see [skill-standards](../skill-standards/SKILL.md). Tests follow the owning script, including `scripts/tests/` inside a skill.

### Scripts: human-friendly

- [Instruction] Give every script a `--help` option.
  - [Why] Users need the invocation forms and I/O contract at the command line.

- [Instruction] Put the help text in a dedicated function as the string it prints directly.
  - [Why] Help stops depending on source comments or docstrings that an editor can reformat.

- [Instruction] Print help to stdout and exit 0. Report bad input to stderr and exit 1. If exit 1 reports a result, use exit 2 for bad input.
  - [Why] Callers tell success from misuse by exit code, and must also tell "found something" from "could not look".

  - [Example] grep and diff: 0 is clean, 1 is a match or difference, 2 is trouble.

- [Example]
```python
#!/usr/bin/env python3
import fileinput
import json
import sys


def print_help():
    print("""extract-field.py - Extract a field from JSON lines

Usage:
  extract-field.py <field> [file]
  cat data.jsonl | extract-field.py .name

stdin: JSON lines, when no file argument is given
stdout: the extracted field value, one per line
exit: 0 on success, 1 on bad input""")


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) not in (1, 2) or args[0].startswith("-"):
        print("Expected a field and optional file. See --help.", file=sys.stderr)
        return 1

    field = args[0].removeprefix(".")
    try:
        with fileinput.input(files=args[1:] or ("-",), encoding="utf-8") as lines:
            for line in lines:
                print(json.dumps(json.loads(line)[field]))
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

### Scripts: composition

- [Instruction] Give each script one job and support Unix pipelines through stdin and stdout.
  - [Why] Callers can combine single-purpose scripts in new pipelines without adapting a private API.

- [Instruction] Let callers choose behavior through parameters instead of hardcoding it.
  - [Why] Parameters let callers reuse a script without maintaining separate copies.
