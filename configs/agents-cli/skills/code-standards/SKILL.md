---
name: code-standards
description: "USE PROACTIVELY when you write, edit, or review code - any language, including config that is itself code like init.lua, not just settings.json - even one-liners. Not for pure reading."
user-invocable: false
words-budget: 4096
instructions-budget: 63
---

# Code Standards

Open `references/more-examples.md` when you need a worked example to understand a rule.

AI!: We will need to revisit more-examples.md, since I might remove/update something here.

AI!: Pretty sure you will have to revisit the headings too

## Readability & decomposition

### Lower reviewer load: nesting & dense lines

- [Instruction] **CRITICAL: Make each name, helper, literal and test understandable without consulting the spec/plan or a term coined for this change.**
  - [Why] AI writes code in seconds. A reviewer can spend minutes reconstructing the context on every read.

- [Instruction] Follow the limits `metrics-review` measures. Read each limit from its constant in [`quality_metrics/`](../../scripts/quality_metrics/). Never use a copied number.
  - [Why] A copied limit can go stale and cause avoidable rework when the check fails.
  - [Example] `grep -n '^[A-Z_]*LIMIT' ~/unix-utils/configs/agents-cli/scripts/quality_metrics/*.py` prints each limit beside its module.

- [Instruction] Run the personal signature checks on edited JavaScript, TypeScript, Python and Go files. Review each warning against the caller's contract.
  - [Why] A syntax check cannot tell whether a caller requires an async interface or a function forwards a promise.

```sh
ast-grep scan -c "$HOME/unix-utils/configs/agents-cli/skills/code-standards/sgconfig.yml" -- <edited-files>
```

- [Instruction] **CRITICAL: Use intermediate variables for statements that chain 2+ array operations (filter/map/flatMap/reduce/groupBy), nest callbacks or wrap unfamiliar APIs. Name each variable for its contents.**
  - [Why] A chained one-liner hides what each step holds and makes an eventual human review harder.
  - [Example] Bad/good pair: `references/more-examples.md`, "Chained array operations and nested callbacks".

[Comment rules](../doc-standards/SKILL.md) cover which comments to keep and how to format them.

AI!: The bullet below is a code comment practice, that I am not sure lives here, or doc-standards. Also, pretty sure this is outdated with our new comments-gatekeeper that wipe out most code comments anyway


AI!: The bullet below can be deleted, I guess. since I think the comments-gatekeeper already instructs AI to refactor code when a code comment forbidden is there. Confirm that for me


### Extraction: helpers, components, wrappers

- [Instruction] In any frontend framework, extract each conditional branch into a clearly named subcomponent when a render tree exceeds ~64 lines and has multiple branches. Same-file components are fine.
  - [Why] Named components let readers see the alternatives without reading every branch's markup.

- [Instruction] Preserve data-testids and behavior when extracting UI components.
  - [Why] Changing behavior or testids during a move can break tests and undermine trust in the refactor.

- [Instruction] For 2-4 call sites, extract a helper only if it makes the code easier to read and reduces what readers must remember.
  - [Why] Removing duplication alone cannot justify the extra lookup at each call site.
  - [Example] Readability improves when a helper name explains the intent better than the inline code. A helper for obvious code adds a lookup.
  - [Example] Readers have more to track when a 10-line helper spreads a 2-line pattern across two files.

- [Instruction] A wrapper must add behavior such as retries, logging or validation, or simplify a confusing API. This also applies to test helpers that wrap the code under test.
  - [Why] A confusing API invites mistakes at each call site. Wrapping an obvious one just adds a lookup.
  - [Example] Bad: `const getKitBimestre = (kit) => kit.bimestre;`, or a body that is one call to what it wraps. Good: `kit.bimestre` at the call site, and call the callee directly.

## Naming

### Name by purpose, clearly

- [Instruction] **CRITICAL: Name functions and variables for what the caller gets. Avoid implementation details. Use words a reader new to the change already knows.**
  - [Why] How a function works can change even when it returns the same result.

- [Instruction] **CRITICAL: Name the operation precisely. Avoid vague or overloaded verbs such as `resolve`, `handle`, `process` and `manage`.**
  - [Why] If a verb names several operations, readers must open the function to find out which one it performs.

- [Instruction] Rename when a name implies the wrong concept, even when it computes the right value.
  - [Why] A reader can misuse a correct value if the name suggests a different meaning.

AI!: The bullet below feels too specific. Maybe we should make it more generic. Use bro voice

- [Instruction] When a term means something specific to one system, name that system in the file, module or class that uses the term.
  - [Why] A reader can tell which system's rules apply before opening the file.
  - [Example] Only Oracle EBS calls these records professor lines. Name the file `build-ebs-professor-lines.ts` so readers know which format it produces.

- [Instruction] Use locale-neutral names in code (`documentNumber` over `cnpj`). Reserve local terms for locale-specific contracts such as URL segments, validators and translated user-facing strings.
  - [Why] A `cnpj` field assumes one country's regulations. `documentNumber` also works in other countries.

- [Instruction] Use one language for identifiers, English by default. Keep country-specific terms like `cnae` or `sefaz` only when translation obscures their meaning.
  - [Why] Mixed names make readers switch languages mid-line and look up the same concept under different terms.

AI!: The bullet below can be deleted, I guess. since I think the comments-gatekeeper already instructs AI to refactor code when a code comment forbidden is there. Confirm that for me


### Booleans, conditions & naming conventions

- [Instruction] Prefix booleans with `is`/`has`/`should`/`can` etc.
  - [Why] An affirmative prefix tells readers the value is boolean and what `true` means.

- [Instruction] **CRITICAL: Use a named boolean in the if statement when a condition has 3+ clauses or negates a quantifier over a collection, such as "not all".**
  - [Why] A name explains what the condition means without making readers unpack each clause or negation.

AI!: The why below has a nuance too. Currently, most code review are done in platforms like github, so the engineer no longer has the tooling an IDE had to make the review. This makes it easier to review there, if we need to review a specific file.

- [Instruction] Use plural names for arrays and the suffix `Set` or `Map` for the corresponding collection type.
  - [Why] A GitHub diff may omit the declaration. The name tells reviewers the collection type without an editor.

## Architecture & layering

### Layering & responsibilities

- [Instruction] **CRITICAL: Give each function one job at one level of abstraction. Classifying input, checking it and building the result are separate jobs.**
  - [Why] When one function does two jobs, changing one risks breaking the other.

- [Instruction] Let the controller own logging. Avoid duplicate `info` across layers. Helpers may log at `debug`, or at `info` only for facts the controller cannot observe.
  - [Why] When only one layer logs each fact, readers know where to look and see each event once.

- [Instruction] Report failures as typed errors in low-level clients. Leave business decisions about those errors to the caller.
  - [Why] Callers may need to handle the same error differently.
  - [Example] Instead of throwing "no contract for this ERP", return `[]` and let the sync caller choose what to do.

AI!: The instruction below feel like a layer issue that we could automate using a tool? That is only valid if we have the tooling for at least js, ts, py and go

- [Instruction] Keep shared code independent of features. Put common definitions in shared code. Check imports with [metrics-review](../metrics-review/SKILL.md) when the layer map distinguishes the two. Otherwise inspect them directly.
  - [Why] Importing one feature forces every user of the shared code to depend on that feature.

AI!: About the bullet below, it's also CRITICAL that ALL business rules, in the domain lever, remain in pure functions, for increase testability and reliability.

- [Instruction] Give builders and factories the values to assemble. Have the caller compute them with pure domain functions, including any conditions, calculations and transformations.
  - [Why] A builder that decides the price can silently apply a different discount than the checkout.

AI!: The bullet below feels that it needs bro voice. Also, the invariants and PBT will probably affect it, since they are in my radar.

- [Instruction] Design one workflow around the rules that hold across all cases. When a new case changes a rule, update the workflow instead of adding a path for that example.
  - [Why] Separate paths can disagree on the same input. A property test can check the shared rule across many inputs.
  - [Example] If a discount can never make a price negative, test that for every generated price and discount.

### Design & performance choices

AI!: The one below should be CRITICAL.

- [Instruction] **CRITICAL: Expose only the contract and its purpose in APIs, command lines, document structures and test helpers. Keep implementation details private.**
  - [Why] You can change private details without breaking callers that depend only on the contract.

AI!: I guess one important thing in the bullet below is that preserving backward compatibility is a must UNLESS migrating all the caller to the new format is relativelly easy (can be done in that PR or stack of PRs). When you can migrate everyone with some confidence, that is better than preserving backward compatibility, which makes the code more complex and harder to understand and evolve.

- [Instruction] Preserve compatibility for shared code, APIs, schemas and configuration. Prefer migrating every caller in the same PR or stack when you can identify and verify them all.
  - [Why] Supporting two formats complicates changes. Dropping one too early breaks callers outside the diff.
  - [Example] Keep the old format until the last deployed client has switched. Breaking an existing caller requires explicit approval.

AI!: I feel the bullet below born from "AI gaming things". But I think the point below should be more about what a "good optional dependency is", so AI can still gaming it, but knowing it's an anti-pattern. Confirm with me after web search what a good optional dependency and parameter are, then update the bullet below.

- [Instruction] Never make a dependency optional just so code that doesn't use it will still compile.
  - [Why] Every use then needs a check for a missing dependency, even though the callers you protected never use it.

- [Instruction] Pass request ID, user, trace and other values needed only for logging or tracing in one optional `ctx` object.
  - [Why] Separate parameters for these values complicate every layer, even where the business logic ignores them.

- [Instruction] Use worker threads to run CPU-intensive work in parallel. Reserve async for I/O.
  - [Why] CPU-bound tasks still block the event loop when marked async.

- [Instruction] Get the behavior right first. Choose the simplest correct version. Optimize for speed or cost only when a requirement calls for it.
  - [Why] Every shortcut adds code that someone must understand and maintain.
  - [Example] Keep filtering and deduplication separate until measurements show that a single pass matters.

AI!: The bullet below feels a repetition. I guess its point should be more about the "priority" when coding. Correctness comes first. Then, the simplest version of it, so it's easy to understand, maintain/evolve. Then general optimizations (performance, cost etc), and only if that is necessary.

- [Instruction] Before caching or memoizing, show a profile or a clear Big-O argument for the improvement.
  - [Why] A cache adds invalidation and memory costs even when the work it saves is negligible.

## Functions, purity & side effects

AI!: I feel that the instruction below should be removed, in favor of static check. Can we do one? If so, do it and remove the bullet below.



AI!: The bullet below is so fucking important, that maybe we should split its nuance in more instructions. 1.) Business logic at the domain level should always be in pure functions, unless it's proven that is impossible; 2.) Minimize non-pure functions, where the side effects are unavoidable. Try to concentrate that in controllers, handlers and suck (border layer); 3.) The unavoidable non-pure functions should be EXTRA SIMPLE. Requiring it to be even more simple than pure functions, so the side effects (which makes things complicated) are easy to grasp.

- [Instruction] **CRITICAL: Put every domain rule in a pure function. Depart from this only if you can show why the rule cannot work with explicit inputs and a returned result.**
  - [Why] The same inputs give the same result, so tests can verify a business decision without clocks, databases or mocks.

- [Instruction] Keep unavoidable side effects in as few places as possible, usually controllers and handlers.
  - [Why] When one handler owns a write, you can see where a retry risks writing twice.

- [Instruction] Keep functions with side effects simpler than pure functions. Limit them to the steps that coordinate those effects.
  - [Why] Each extra branch makes it harder to see which effects already happened when a step fails.
  - [Example] A handler reads an order, calls a pure pricing function and saves the result.

AI!: I feel that the bullet below embodies 2 principles. 1.) The name of a function should be it clear if that returns an immutable value of it mutates something; 2.) Prefer a function that returns immutables values UNLESS doing so makes things so much more complicated to understad OR performance degrates to a non-acceptable level. Let's discuss together what this means in more concrete terms

- [Instruction] **Name a helper for its result. Use `get` followed by a noun for a new immutable value and a verb like `append` for mutation.**
  - [Why] The name is the only clue whether a result is fresh or mutated.

AI!: The bullet below is about Dependency Injection. We generally want to have tests that are e2e-like, mocking some external services, to ensure behavior and invariants. True e2e tests is basically impossible to maintain, so we never do those. If a external service is hard to mock, everything falls down. so this is critical.

- [Instruction] **CRITICAL: When an external service is hard to replace in tests, pass its client to the function that performs the I/O.**
  - [Why] An integration test can run the whole workflow with a fake client and check its rules without calling the service.

AI!: I dont know, I feel that the instruction below could be a rule on a linter for js, ts, py and go. IF we can do a personal lint rule for me on that, do it and remove the bullet below.



AI!: The bullet below is tricky, let's discuss about it. I guess the main point of it should be that flags makes code harder to understand in general, so it the flag must be easy to understand what it does, should probably live few places, and we probably want at most 1 flag per function/module UNLESS it as controller/handler (border layer). Even in border layer, we probably want to have at most 3 flags (which already offer 2ˆ3 forks in code). If more of that is required, that is probably a code smell/sympton that we should refactor/redesign.

- [Instruction] Never use a boolean parameter to switch behavior. Split the function into two named functions or use a named option or enum for a genuine mode choice.
  - [Why] A bare `true` at the call site says nothing, and the function hides two behaviors behind one name.
  - [Example] Bad: `render(user, true)`. Good: `renderCompact(user)`.

AI!: The bullet below I guess is more about "functions receive as parameter only what they need". Passing an entire jungle if only need a banana makes everyones like difficult. That together with "maximize pure functions" should help us.

- [Instruction] **CRITICAL: Give each function only the inputs it uses. Name them in the signature.**
  - [Why] Passing an entire order hides which fields affect the result and makes tests build unrelated data.
  - [Example] A tax calculation that uses only the amount and tax rate needs neither the order nor the customer record.

## Error handling & resilience

AI!: The reference on brainstorm-how below should be more granular, the specific file we need, never reference a section of a file. In this case, since that part seems important here and on that skill, that is a signal a new skill must be created for it.

Use [design-checks](../design-checks/SKILL.md) before choosing a design, even when the change needs no interview.

AI!: The bullet below feels CRITICAL. We should validate those at the "borders" / trust boundaries everything, launch proper errors, or returning proper domain level objects, so the internal can work without reverifying everything. Also, it's better to have a clear error of "something we received is wrong" at trust boundaries, that have a subtle bug due that deep down in the workload that will be hard to debug.

- [Instruction] **CRITICAL: Validate every untrusted value at entry. Return a valid domain value or raise a specific error. Trust that value inside the application.**
  - [Why] An error at entry identifies the bad input. A failure several calls later can hide its cause.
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

AI!: The bullet below is somewhat what I said above, but less clear to understand. Let's fix that.

- [Instruction] **CRITICAL: Stop the affected operation as soon as an internal rule breaks. Propagate or log the error. Never hide it with a cast, suppression or default.**
  - [Why] A fallback can turn a detectable error into a wrong result that looks valid.

- [Instruction] Include the affected entity's identifying key (SKU, order id, user id) in the error message itself, not only in surrounding logs.
  - [Why] Engineers read the message first. A generic error forces them to search the logs for the affected entity.

AI!: Not sure if we have one, but I will leave this here in case I forget about it later. CPU-bound workloads, or even slow IO-bound workloads (like batch processing) require a proper loggin so user/engineer can see it's progress. Also, a long-running workload must NEVER have to be re-run ENTIRELLY if a single value crashes or fails. It should be able to continue from there, or skipping already done work without work duplication. Anything longer than 1 minute should enter in this category, I guess.

- [Instruction] State the rule that must hold in the error message. Avoid judgments about the violation.
  - [Why] A judgment makes readers infer which rule broke before they can correct the input.
  - [Example] Bad: "professor marca disagrees with student marca". Good: "professor and student lines must share one marca; got X and Y".

- [Instruction] For work that takes more than one minute, log progress at regular intervals. Include completed work and the total when known.
  - [Why] People need to tell whether a calculation or a slow transfer is still making progress.

- [Instruction] Make every batch and any job over one minute safe to resume. Save progress so a retry continues at the failed step or skips completed work without duplicating effects.
  - [Why] One bad item should never force someone to repeat a whole run or risk charging a customer twice.
  - [Example] Save each completed order ID and use that ID as the payment's idempotency key. A crash between payment and checkpoint must not cause a second charge.

- [Instruction] Retry transient failures such as timeouts, rate limits and dropped connections at least once before escalating.
  - [Why] A transient failure often clears on its own, so escalating the first one reports a gap that does not exist.

AI!: I guess the bullet below could be bro-fied. And I feel that is true for batch processing cases, not sure it's valid for single transactions.

- [Instruction] When a batch stops, report what finished, what failed and what remains. For a single transaction, report whether it committed, rolled back or has an unknown outcome.
  - [Why] Treating rolled-back work as complete makes a retry skip work that never took effect.
  - [Example] Keep rows from readable sources. List unreadable sources separately from sources that returned no rows.

## Data handling

AI!: Yes, normalization should also happen at the border layer / trust boundaries. This is critical too. Again, internals should work with TRUSTED domain types and objects, which includes they were normalized.

- [Instruction] **CRITICAL: Normalize validated inputs at the trust boundary. Pass domain types to the rest of the application.**
  - [Why] If callers parse the same string independently, they can interpret it differently.
  - [Example] Parse a validated timestamp with its time zone once. Pass the resulting instant to the report.

AI!: I guess the point on the bullet below should be more like "avoid parsing values from strings" if we can receive the extracted value directly. If you need to extract it, do it once at a central place, generally at the trust boundaries.

- [Instruction] Pass the original value directly when available. If an external system supplies only a formatted string, extract the value once at the boundary.
  - [Why] A display format can change without warning and break every caller that parses it.
  - [Example] Pass the term and year separately. Do not recover the term by slicing the label you built from both.

AI!: I guess the tweak to the bullet below is something like "compare values AFTER validation/normalization".

- [Instruction] Compare values only after both pass validation and the same normalization rules.
  - [Why] Two normalizers may handle the same character differently and produce a false mismatch.
  - [Example] Removing the apostrophe in `d'Oeste` gives `dOeste`. Replacing it with a space gives `d Oeste`. Use one spelling rule for both inputs.

- [Instruction] **CRITICAL: Use an enum for a fixed set of related magic values and a named constant for a standalone value. Include repeated string literals, even compiler-checked ones.**
  - [Why] A named constant lets you find and change `10` or `"KIT"` once instead of tracking down every copy.

AI!: I feel the bullet below is 2 instructions.

- [Instruction] Check explicitly for `null` or `undefined` when zero or an empty value is valid.
  - [Why] A truthiness check like `if (count)` discards a valid zero.

- [Instruction] Treat an empty or whitespace-only required string as missing.
  - [Why] A name made of spaces passes a length check but leaves the reader with a blank field.

AI!: I was thinking about the bullet below, and the fact that I dont wanna keep adding code comments everywhere, so "documenting" their differences feels bad. The code should expect by itself. For that, I guess a better design in those cases is probably returning typed errors for some cases, and avoiding returning "empty array" together with "null/undefined", which always required clarification.

- [Instruction] Give an empty collection one meaning. Use a typed error for failure or a named result for a distinct absence. Avoid returning both `[]` and `null` or `undefined`.
  - [Why] A caller using `brands ?? []` can hide a missing account and report that it has no brands.
  - [Example] Return `[]` when the account has no brands. Return `AccountNotFound` when the account does not exist.

## Scripts

AI!: I think we should isolate the "script" part here into a new "script-standards" skill, then we just leave a link/reference to it here. Why: we not always code scripts, so loading those good practices in context everytime we code is wasteful in the context.

See [Shell arguments](references/script-authoring.md#shell-arguments) for how to identify the running shell and pass paths that contain spaces.

Open `references/script-authoring.md` before creating, converting, renaming or adding tests for a standalone script. It covers language defaults, `.sh` conversion criteria, naming and test layout.

See [skill-standards](../skill-standards/SKILL.md) for ownership and placement of scripts in the agent tools. Keep tests with the script, including `scripts/tests/` inside a skill.

### Scripts: human-friendly

- [Instruction] Give every script a `--help` option.
  - [Why] Users need to know how to run the script, what input it accepts and what it prints.

- [Instruction] Give the script a dedicated help function. Put the help string in that function and print it directly.
  - [Why] An editor can reformat comments and docstrings, which would change help text taken from them.

- [Instruction] Print help to stdout and exit 0. Report bad input to stderr and exit 1. If exit 1 reports a result, use exit 2 for bad input.
  - [Why] Callers tell success from misuse by exit code, and must also tell "found something" from "could not look".

  - [Example] grep and diff: 0 is clean, 1 is a match or difference, 2 is trouble.

AI!: The example below is outdated. See comments-gatekeeper. The usage should no longer be a comment, but a string defined inside the usage method or something like that.

- [Example]
```python
#!/usr/bin/env python3
import fileinput
import json
import sys


def print_help():
    usage = """extract-field.py - Extract a field from JSON lines

Usage:
  extract-field.py <field> [file]
  cat data.jsonl | extract-field.py .name

stdin: JSON lines, when no file argument is given
stdout: the extracted field value, one per line
exit: 0 on success, 1 on bad input"""
    print(usage)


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
