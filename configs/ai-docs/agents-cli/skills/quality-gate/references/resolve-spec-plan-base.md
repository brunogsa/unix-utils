# Resolve the spec, the plan and the base ref

Read this in §2, before dispatching anything: how to find the spec and plan, what each missing or ambiguous case does, and how `<BASE_REF>` resolves.

## Spec and plan

Use any path given in the arguments as-is. For each of `spec` and `plan` not given, glob CWD, top-level only:

```bash
ls -1 spec_*.md plan_*.md 2>/dev/null
```

- **Exactly one spec and one plan** → use both; print the resolved paths, no prompt.
- **Zero of a kind** → proceed without it, and say so.
  - No spec: the `auto-review` leg runs without spec-conformance context.
  - No plan: the `test-sdd` leg does not run at all.

- **More than one of a kind** → prompt with a numbered list and let the user pick; never guess.

- **Under `--auto` or `--report-only`, never prompt on a multi-match** → proceed without that kind, as a zero match resolves.

## Base ref

Also resolve `<BASE_REF>`:

```bash
~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.sh
```

If detection fails, ask which branch to diff against; under either flag, stop and print what failed, since a missing base has no safe default.

**No git repo encloses CWD** → skip this resolution and never stop: see [`metrics-leg.md`](../../metrics-review/references/metrics-leg.md) §3.
