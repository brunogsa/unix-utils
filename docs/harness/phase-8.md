# Phase 8. What should we learn from other harnesses?

Start after the Phase 7 property testing report. Read [Bruno’s notes](diary/2026-12-21.txt) and agree on the first experiment with him. Use the [reading list](README.md#reading-list) to locate the sources.

For each candidate, inspect the current source, explain its purpose to Bruno and compare it with the closest local behavior. Show an example where it helps and one where it should stay out of the way.

Ask Bruno whether to adapt it, keep the existing behavior, defer or decline. Check the item only after that discussion. Ask before adding decisions to the diary or changing this backlog. Run `improve-from-user` only on request.

## Critical work

- [ ] Teach invariants and property-based testing using a real Phase 7 failure or a worked case if none surfaced. Derive generators, shrink a counterexample and discuss what the property misses.
- [ ] Investigate Kiro’s use of EARS and property tests. Trace one requirement through an invariant to an executable test. Decide what belongs in brainstorming, specs, plans, a dedicated skill and metrics review.
- [ ] Model data and state transitions first. Compare with formal DDD. Check for split ownership, shallow wrappers and leaked internals. Give each piece of state one owner.
- [ ] Trial three explicit implementation blockers in order. Require a data shape, a sketch of the caller and a boundary check. Parse at the edge and trust validated values inside.
- [ ] Require pure business logic unless evidence shows it is impossible. Test how to separate decisions from I/O and how to challenge a claimed exception.
- [ ] Pilot vendor-independent worktree isolation, parallel work and safe cleanup in unix-utils, then in project repos. Verify sibling work and untracked files survive failures.
- [ ] Time brainstorming, implementation and review separately. Compare parallel and sequential runs on the same tasks. Track elapsed time, human effort, defects and proof quality.

## Critical pstack principles

Work through all 16 with Bruno. For each, teach the principle, challenge it with a counterexample and identify how to absorb the lesson. Check for an existing owner before proposing a new skill.

- [ ] `principle-attack-the-premise`
- [ ] `principle-boundary-discipline`
- [ ] `principle-encode-lessons-in-structure`
- [ ] `principle-exhaust-the-design-space`
- [ ] `principle-foundational-thinking`
- [ ] `principle-laziness-protocol`
- [ ] `principle-make-operations-idempotent`
- [ ] `principle-migrate-callers-then-delete-legacy-apis`
- [ ] `principle-minimize-reader-load`
- [ ] `principle-model-the-domain`
- [ ] `principle-never-block-on-the-human`
- [ ] `principle-prove-it-works`
- [ ] `principle-redesign-from-first-principles`
- [ ] `principle-separate-before-serializing-shared-state`
- [ ] `principle-test-behavior-not-implementation`
- [ ] `principle-type-system-discipline`

## Harness experiments

- [ ] Compare current global instructions and core standards with a short trigger index and detailed principle skills. Measure missed rules, irrelevant loads, context cost and outcome quality on the same prompts.
- [ ] Revisit the proposed combined budget of 200 separately from the standards cap. Compare counting all skills with counting only those each model can invoke. Measure description cost.
- [ ] Decide whether to keep `*-standards`. Test whether readers can distinguish a rule, a principle and a format from their names.
- [ ] Compare `poteto-mode` playbooks with standalone orchestration skills such as `implement`. Identify which playbooks have independent callers. Keep the skills directory flat.
- [ ] Compare a shared format skill with a public file under `configs/agents-cli/formats/`. Test individual links from consumers, nested references and an exported skill outside the repo. Check discovery cost and information hiding.
- [ ] Research improvements to skill, agent and AGENTS.md authoring standards. Test automatic interview triggers and false positives.
- [ ] Try a top-down, breadth-first decision tree in brainstorming. Require candid challenges to assumptions before narrowing the design.
- [ ] Audit adversarial review with seeded failures. Compare independent coverage, competing proposals and adversarial challenges. Allow same-model Arena runs.
- [ ] Compare human proof review with manual verification. Focus human attention on data shapes, public interfaces, plans, security and state mutations. Use deterministic checks for implementation details.
- [ ] Prototype a table in local review reports showing which metrics ran, failed, skipped or lacked inputs. Discuss whether it helps readers of other people’s PRs.
- [ ] Evaluate Vercel’s skills CLI against personal skills, agents, hooks and symlinks. Design an integration and rollback before installation.
- [ ] Locate the Arco grill skill and its callers, then remove it from the personal setup without disrupting project workflows.

## Research, planning and tickets

- [ ] Compare research, planning and implementation (RPI), QRSPI, CRISPY and spec-driven development. Identify the source of truth when a spec and plan are temporary alignment aids.
- [ ] Compare HumanLayer’s research and plan artifacts with local specs and plans, pstack’s `how`, `why` and `architect`, and Matt Pocock’s `grill-me`. Identify gaps in code research and alignment.
- [ ] Examine evidence for context degradation and intentional compaction. Compare isolated research and short alignment checkpoints with the current workflow. Save reliable sources with the affected skills.
- [ ] Decide what survives in Linear or other trackers after a plan expires. Draft a human-first ticket with an appendix for agents. Define how `to-tickets`, `issue-tracker` and `plan-to-issue-tracker` share responsibilities.
- [ ] Test the global workflow in a project with Spec Kit and its own rules.

## Individual reviews

Names follow the [notes](diary/2026-12-21.txt). Confirm the upstream version and location before each review. A missing or renamed item needs investigation.

### Cursor pstack

- [ ] `bro`
- [ ] `correct`
- [ ] `automate-me`
- [x] `create-formal-verification-skill` reviewed and deferred. Reconsider it when a project has complex concurrency or state transitions.
- [ ] `create-verification-skill`
- [ ] `in-your-own-words`
- [ ] `interrogate`
- [ ] `ketchup`
- [ ] `ketchup-video`
- [ ] `no-prose`
- [ ] `recall`
- [ ] `reframe`
- [ ] `teach`
- [ ] `technical-writing`
- [ ] `unslop`
- [ ] `why`
- [ ] `how`
- [ ] `blast-radius`
- [ ] `swarm`
- [ ] `arena`
- [ ] `worktree-cleanup`
- [ ] `poteto-mode`
- [ ] `architect`

### Matt Pocock

Look especially at information hierarchy, source quality and how research reaches the skill that relies on it.

- [ ] `to-questionnaire`
- [ ] `writing-for-agents`
- [ ] `domain-modeling`
- [ ] `research`
- [ ] `to-tickets`
- [ ] `triage`
- [ ] `wizard`
- [ ] `grill-me`

### HumanLayer

Start with RPI. Assess the two loop designs against the harness’s existing retry and stopping rules.

- [ ] `rpi`
- [ ] `web-search-researcher`
- [ ] `codebase-pattern-finder`
- [ ] `codebase-locator`
- [ ] `codebase-analyzer`
- [ ] `design-control-loop`
- [ ] `build-iterated-agentic-loop`
- [ ] `show-me`
- [ ] `describe-pr`

### gstack

For `devex-review`, focus on the problem it solves.

- [ ] `canary`
- [ ] `ci-audit`
- [ ] `complexity-killer`
- [ ] `design-html`
- [ ] `design-motion`
- [ ] `design-consultation`
- [ ] `design-review`
- [ ] `devex-review`
- [ ] `eval-plan`
- [ ] `health`
- [ ] `office-hours`

### Superpowers

Limit this review to Git worktrees.

- [ ] `using-git-worktrees`

### Hooks from karanb192 and yurukusa

Check the scope, false positives and recovery path of each safeguard before considering installation.

- [ ] `config-guard`
- [ ] `dead-end-registry`
- [ ] `git-safety`
- [ ] `protect-secrets`
- [ ] `protect-tests`
- [ ] `no-ask-human`

### Presentations and communication

- [ ] Review `frontend-slides` against an upcoming presentation.
- [ ] Brainstorm a Dota 2 style changelog and patch notes skill.
- [ ] Ask Bruno which YouTube channels to include for future talks and mentoring.

## Verification

Apply only approved changes. Compare the old and new harness on identical prompts, including near misses. Have a fresh reviewer assess both sets of outputs against the same criteria. Report improvements, regressions, remaining gaps and elapsed time.
