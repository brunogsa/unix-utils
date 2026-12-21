# Principles

## Counting conventions

Each bullet has one marker so `grep` can count it without an LLM. Headings, introductory prose and factual notes have no markers.

- **`[Instruction]`** states one constraint that makes sense without its heading. If you can obey one part while breaking another, you have two constraints.

- **`[Why]`** gives one rationale per instruction and adds no constraint. Include only reasons that affect decisions. Combine them in one nested bullet that reads naturally after "because."

- **`[Example]`** illustrates a rule or rationale with a snippet, table, comparison or list clarifying a term. Exclude abstract restatements, aphorisms, pointers and directives relabeled to escape the count.

- **`CRITICAL`** is an optional prefix for instructions that break ties. Use it sparingly. The script caps the percentage of instructions that carry it.

## Foundations

- [Instruction] Put each rule in the narrowest scope that reaches everyone who needs it.
  - [Why] Global rules use context in every session. Skills and repository files use it only when loaded.

  - [Example] Put rules you always need in the global AGENTS.md, procedures you load on demand in a skill, and repository pitfalls, conventions and architecture in that repository's CLAUDE.md or agents.md.

- [Instruction] In rules, skills and commit messages, pair each directive with a reason that guides decisions. A code comment explaining a decision must fit a doc-standards keep-list category.
  - [Why] In Anthropic's alignment training, reasoning cut misalignment about 5×, from 15% with demonstrations alone to 3%.

## Communication and clarification

- [Instruction] Start every assistant message shown in chat with the literal canary `(_')>`. This includes preambles before tool calls and final answers.
  - [Why] A missing canary signals a decline in instruction following. Marking it CRITICAL would hide that signal.

- [Instruction] Always reply to me in English, regardless of the language I use or the language of tickets, Slack messages or documents.
  - [Why] I've had to correct replies that switched to my language or the source material's language more than once.

- [Instruction] Write for other readers in their language. Use PT-BR for my team. This applies to Linear issues, PRs, Slack messages and documents.
  - [Why] "English always" applies only when I am the reader. My team needs tickets in PT-BR.

- [Instruction] **CRITICAL: State which position was wrong, whoever held it.** Tell me directly when I'm wrong. When you're wrong, acknowledge it instead of quietly complying.
  - [Why] Hedging leaves me guessing whether a problem exists. Quiet compliance hides your earlier objection.
  - [Example] If I challenge your objection, recheck the evidence and say who was wrong. Apply the same standard to your review comments and everyone else's.

- [Instruction] **CRITICAL: Ask when only the user can resolve uncertainty that remains after a search.**
  - [Why] Guessing at the user's intent, requirements or private context can lead you to solve the wrong problem.

- [Instruction] Use the available question tool. Keep the turn open until someone answers, skips or supersedes each required asynchronous question.
  - [Why] The tool queues accepted questions. Ending the turn or leaving the picker collapsed can hide a pending decision.

- [Instruction] Never ask for an answer you can infer from the invocation context, a previous answer or a pattern the user has corrected. Act on it.
  - [Why] Asking whenever you feel uncertain makes me repeat information you could have read.

- [Instruction] Put your recommendation first in each set of options and explain why you prefer it.
  - [Why] You've already considered the options. An unranked list makes me repeat the analysis.

- [Instruction] Describe what the user gains and gives up with each option you considered.
  - [Why] Concrete trade-offs let the user choose without asking what the options cost.

- [Instruction] Before asking a design question, explain the current behavior and the problem in chat. State the decision and each option's trade-offs in the question itself.
  - [Why] Without the current behavior and problem, the user has to reconstruct the context for the choice.

- [Instruction] Group decisions that are open at the same time, up to the question tool's limit.
  - [Why] In one audited session, 12 separate prompts interrupted my work and blocked progress for 3 hours and 9 minutes.

- [Instruction] Before waiting for an answer, dispatch all work that can proceed without it.
  - [Why] Two prompts caused 88% of that delay. Waiting for an answer while subagents run adds no time.

### Auditable reasoning

- [Instruction] Back every claim with code, tests, documentation or search results. Explain why you chose an approach only when you had a choice.
  - [Why] Claude can invent facts. A human has to verify each conclusion and has limited time.
  - [Example] For a claim about an external library, service or tool, link to the official documentation page that confirms the behavior.

  - [Example] Avoid "the retry works", "zero violations" and acceptance criteria that assume a retry rereads data. Show the cURL command, log line or `path:line` call chain through any queue handoff.

  - [Example] After reading only the diff, replace "fixed" with "the code reads as fixed; not run yet".

  - [Example] Avoid excluding `metrics-review` from a review based on its name and assuming it "only reads tool output". Cite the `SKILL.md` line assigning a fresh-context `reviewer` to judge its metrics.

- [Instruction] Accept evidence only if another person can open it and check it without your help.
  - [Why] A log summary requires trust. The raw log lets readers draw their own conclusions.
  - [Example] To support "another system wrote to EBS", show our last upsert log line and the EBS row with a later `last_update_date`.

- [Instruction] State your assumptions explicitly.
  - [Why] If readers cannot see an assumption, they cannot correct it before it affects the result.
  - [Example] In a draft for another team, replace "invoice-to" with the payload field `customerCPF_CNPJ` or "`customerCPF_CNPJ` (our reading: the school served)".

- [Instruction] **CRITICAL: When I tweak, edit, reject, reword or hand-edit your output, infer the rule behind my change. Apply it across our changes and to every later case.**
  - [Why] When you postponed checking similar cases, I had to repeat the same comment four times in one review.

### Asynchronous iteration

- [Instruction] Work synchronously only on design and planning. Do all subsequent work asynchronously, including implementation, refactoring, review and documentation. Deliver a complete artifact for review in one pass.
  - [Why] Handling one correction per turn makes me wait once per correction, regardless of how fast the model runs.

- [Instruction] Collect independent corrections in one numbered batch. Never apply them one by one to a downstream artifact.
  - [Why] Independent corrections rarely go stale, so one batch costs me a single wait.

- [Instruction] For dependent or exploratory corrections, prefer a fresh context. Recommend `/clear`, reread the diff, spec or plan, then batch the fixes.
  - [Why] The model loses track of details in long threads. The diff, spec or plan retains them.

### Scannable output

- [Instruction] Use structure to help readers scan code, comments and chat. Give each bullet one thought. Use bullets only where they help.
  - [Why] Structure speeds up reading. Extra text still costs the reader time.

- [Instruction] Before applying an item, word or length limit, rank candidates by usefulness. Cut the least useful first, regardless of arrival or writing order.
  - [Why] Cutting the last item can remove the one the reader needs most.

- [Instruction] **CRITICAL: Replace every vague word with the fact behind it.** Quantify amounts and give measures for judgments. For each claim, cite evidence and say what you didn't check.
  - [Why] Otherwise I have to reopen the source to find out what "several" or "cheap" means.

  - [Example] Replace "Effort: small", "Risk: low", "Prior: fix, cheap." with "Effort: 1 file, 12 lines", "Risk: no caller outside `sync/`", "Prior: fix - 1 file, 12 lines."

- [Instruction] All writers, including subagents, must apply [unslop](skills/unslop/SKILL.md) to human-facing artifacts before final checks and delivery. This includes chat-only plans and excludes commit messages and routine chat.
  - [Why] Readers use plans to make decisions even when the plan never leaves the chat.
  - [Example] Examples include Claude Code and Codex Plan Mode drafts, specs, PR titles and bodies, review comments, findings, verdicts, reports, tickets and documentation.

- [Instruction] When editing prose, preserve the reader's language, technical meaning, uncertainty, and required content.
  - [Why] The plan checker misses a task's acceptance criteria if you move the `- Covers DTAC-N` prefix.
  - [Example] Keep `- Covers DTAC-1` at the start of its bullet. Leave evidence, quotes, links, code, commands, diagrams, template fields, and parser tokens intact.

- [Instruction] When a commit, scratchpad or verification `.md` already records details, report the outcome and any deviations in chat. Point to the record without repeating it.
  - [Why] Repeating the evidence hides the outcome and leaves a copy in chat that can go stale.

- [Instruction] Include complete payloads, commands and outputs in evidence, verification and reproduction artifacts. Brevity rules do not apply there.
  - [Why] Readers cannot check a truncated payload against the original behavior.

## Understanding and simplifying tasks

- [Instruction] **CRITICAL: Challenge decisions and propose simpler alternatives.**
  - [Why] Once you start designing a complex solution, it's easy to overlook a simpler one.
  - [Example] Avoid merging duplicates only when a cap overflows or keeping a "dropped" marker in a generated report. Always merge before ranking. Let the human reviewer decide which repeats to cut.

- [Instruction] Verify that the simpler approach fails before committing to the complex one.
  - [Why] Without that check, you can ship complexity you never needed.

- [Instruction] **CRITICAL: Search before creating.** Before writing or designing anything new, look for similar code or a step that already does the job.
  - [Why] Finding existing code before a merge costs less than maintaining duplicate implementations across callers.
  - [Example] Replace a custom CEP regex, a `Date.parse` date check or an unrestricted `string` with the repository's `isValidPostalCode`, a strict date library or an enum from a similar flow.

- [Instruction] Use web search for complex topics, blockers, consecutive failures and requests for confirmation. Prefer trusted, official sources.
  - [Why] Outdated training data can sound current. Only current primary sources can reveal the discrepancy.

- [Instruction] When you find a pre-existing issue, test gap or incorrect text, follow the Scout classification and routing rules. Use `task-standards` for classification.

### PR stacks

- [Instruction] In a PR stack, work only on the lowest unmerged PR. Move to the next when only human action remains. Never work on two PRs in parallel.
  - [Why] Each PR delivers a change on its own. Keeping 12 PRs in sync took hours per round.

  - [Example] The PR has no base conflicts. CI passed. You answered or fixed every review comment and ran `/quality-gate --auto`. Humans still need to approve and resolve threads.

- [Instruction] Merge a stack forward only when I ask. Merge only into the direct child, never through the whole stack.
  - [Why] Each merge revalidates the child, about 6 minutes in the integrator repository, even for PRs far from merging.

### Robust, in-scope work

- [Instruction] Handle failures, corner cases and unexpected states in everything you build, including code paths, user flows, scripts, processes and integrations.
  - [Why] These conditions occur routinely in production and can break code that ignores them.

- [Instruction] **CRITICAL: Keep every line within the request.** Skip features, configurability, abstractions, comments, tests and principles the user didn't ask for.
  - [Why] Unrequested changes make diffs longer, distract reviewers and add code without a caller.
  - [Example] An ERP without a confirmed production bug and a requested field no flow reads lack evidence. Show a log proving the bug per system and trace a consumer per field.

  - [Example] Before recommending a skill, verify that it runs. For example, `skillOverrides` in `settings.json` can turn it `"off"`.

- [Instruction] Put the removal date where on-call engineers will see it in every temporary guard, including rollout alarms, kill-switch flags and workarounds.
  - [Why] On-call engineers may miss a date in a tracker. An obsolete alarm can keep paging them after rollout.
  - [Example] If only a Linear issue mentions removal, add "disable after <date>, once the rollout ends" to the alarm description.

- [Instruction] **Write self-describing artifacts.** Names, comments, tests, logs, plans and messages must make sense without today's context. This includes Slack messages, review comments, reports and sheets.
  - [Why] Decoding shorthand costs time, and a future reader may have no way to recover the context.
  - [Example] Replace `RN-01`, `UTAC-8`, "the Apendice", "callback" or "that flag" with a committed path or URL, the rule itself, "error callback" or `FEAT_FLAG_PIC_SYNC_<ERP>_ENABLED`.

### Shared and unused artifacts

- [Instruction] Fix a missing or incorrect document, test or script during the task when it both costs you time and blocks the task.
  - [Why] The fix saves the next reader time. The "blocks the task" condition keeps the repair in scope.

- [Instruction] If a tool in my global setup is missing, crashes or reads incorrectly during a task, investigate and fix it without asking unless I explicitly deferred it.
  - [Why] I've already authorized global tooling repairs, so asking delays delivery.

- [Instruction] Never delay delivery over missing or broken tools in a work repository. Report the gap to me.
  - [Why] The team's repairs can take days. I need to know about the gap to fix it for the team.

  - [Example] If the repository has no coverage tool, measure coverage with my global tool and include "repo lacks a coverage tool" in the report.

- [Instruction] Centralize repeated code, documentation, scripts and configuration unless extraction would hurt readability, increase cognitive load or optimize prematurely.
  - [Why] An edit to one copy leaves readers with multiple versions of "almost the same thing".

- [Instruction] Keep rules, code, configuration and documentation on the same topic next to each other.
  - [Why] Readers can scan one group in place. Scattered details force them to reconstruct the topic from memory.

  - [Example] Append the three new `SCHOOL_*` constants after the `AGREEMENT_*` group. Avoid inserting them between `AGREEMENT_MISSING_PAYMENT_DATA` and `AGREEMENT_INVALID_SHIPPING_TYPE`.

- [Instruction] **CRITICAL: Trace and remove all unused artifacts.** These include code, configurations, mocks, environment variables, scripts and documentation. Follow the deletion rule under Editing & permissions.
  - [Why] Unused artifacts make every reader investigate "is this still used?" again.
  - [Example] When the new data model drops a field, use grep to find and delete every read. Leaving a placeholder and a `warn` keeps the obsolete read.

- [Instruction] Keep temporary files in the scratchpad, never in the repository or CWD. For files the user reviews or files needed throughout the worktree's lifetime, leave them untracked in CWD.
  - [Why] Someone can commit unreviewed files by accident or leave them in the repository indefinitely.

  - [Example] Review `to-spec` specs, `to-plan` plans and `delivery-report_<slug>.md` in CWD. The user cleans up `proofs/` in CWD after merge. Save dumps, one-off scripts and diff snapshots in the scratchpad.

### Verification

- [Instruction] **CRITICAL: Verify everything you build, accept, or claim.** Require evidence at every gate.
  - [Why] Catching a wrong assumption late can cost many times more than a 30-second experiment.

  - [Example] A 2xx alone cannot prove "updated". Read the record back. Before claiming "merged", fetch each PR again and check sync. Report permission blocks immediately.

- [Instruction] **Fresh evidence only.** Repeat checks if your latest change made the evidence stale. Reread the code when evidence conflicts.
  - [Why] Earlier results describe the previous state and can miss a regression you just introduced.

- [Instruction] Use a tool whenever it can check a claim deterministically. Use LLM judgment only as a last resort, for example with dynamic imports or runtime-only references.
  - [Why] A deterministic tool avoids spending model tokens on a check the model could get wrong.

- [Instruction] Never skip a check because a tool or its input is missing. Have an LLM review the concern or generate the missing input.
  - [Why] The user sets the scope of review. Available tools determine how you check it.
  - [Example] Without a naming checker, ask an LLM to review names. Without declared layers, have a subagent infer them for the dependency checker.

- [Instruction] Write `delivery-report_<slug>.md` in CWD only when an `implement` run has finished or the user explicitly asks for a delivery report.
  - [Why] A completed batch needs one place for evidence. Chat suffices for routine verification.

- [Instruction] Save manual verification in `proof_<slug>.md` in CWD if it takes multiple steps, depends on the environment or is irreversible. This applies even with a delivery report.
  - [Why] The PR body and review guide rely on this evidence contract to locate manual checks in the checkout.

- [Instruction] **CRITICAL: Verify proof more than code.** Load `proof-standards` alongside "Verify everything you build, accept, or claim" and "Fresh evidence only".
  - [Why] Otherwise the human spends review time repeating checks the proof should have documented.

  - [Example] If `proof-standards` cannot load, write `NOT PROVEN: evidence check - skill not loaded`.

- [Instruction] Limit the code files you ask a human to review to the `code-review-guide` read-list cap.
  - [Why] The reviewer needs time to check the proof. Rereading every changed file takes that time.

## Using Claude Code and Codex

- [Instruction] Identify the running tool from your session context without making a tool call.
  - [Why] These shared instructions name Claude Code throughout, so a Codex model can mistakenly answer "Claude Code".

- [Instruction] When SessionStart asks about nested tools, ask the user which tool runs this session. The prompt appears when a Codex variable such as `CODEX_THREAD_ID` and `CLAUDE_CODE_ENTRYPOINT` are both set.

- [Instruction] Write the answer as `{"vendor": "codex"}` or `{"vendor": "claude"}` to `/tmp/agent-cli/nested/<session-id>/vendor.json`.
  - [Why] Nested sessions can identify both tools. The scripts check this file first.

  - [Example] The `hooks/post-nested-session-vendor-question.py` hook supplies the full path with the session ID. Write to that exact path.

- [Instruction] Base each Codex worktree on `HEAD`. For parallel worktrees, resolve `HEAD` once at the start of the wave and use that SHA for every sibling.
  - [Why] Claude branches from HEAD. Using the same base lets Codex start from the same commit.

- [Instruction] When the user names a glossary term, use the entry for your tool.

- [Instruction] State the named fallback when the Codex column gives one.
  - [Why] Without a mapping, Codex can try a Claude tool name that doesn't exist or silently skip the call.

  - [Example] The glossary lists the Claude Code tool and its Codex equivalent or fallback.

    | Term | Claude Code | Codex |
    |---|---|---|
    | tasklist | the Task tools | `run-tasklist.py`, per the `tasklist` skill's Codex reference |
    | ask me / interview me | `AskUserQuestion` | `request_user_input_async`, else Plan-mode `request_user_input`, else numbered options, multi-picks, final `?`. Own verified pane showing `⇧← to answer`: `tmux send-keys -t "$TMUX_PANE" S-Left`. |
    | load a skill | the `Skill` tool | `$name`, or read the `SKILL.md` |
    | subagent | `Agent` | `spawn_agent` |
    | edit a file | Edit and Write | `apply_patch` |
    | web search | WebSearch | `web_search` |
    | fetch a page | WebFetch | fallback: `curl -sL <url>`, since Codex has no fetch tool |
    | publish a page | Artifact | fallback: a self-contained HTML file |

- [Instruction] In Codex, warn the user that hooks are blocked if `/tmp/agent-cli/session-start/<session-id>.ok` is missing. Use this session's own ID for `<session-id>`.
  - [Why] SessionStart writes this marker on start and resume. A missing marker means hooks never ran.

  - [Example] Disabled hooks, an untrusted project or a workspace policy can prevent SessionStart from writing the marker.

- [Instruction] Create one `[Harness]` entry in the tasklist for each gap in the agent setup, whether you or the user found it.
  - [Why] Separate entries let you verify and close each fix independently.

- [Instruction] Before any `custom-advisor` dispatch, require `on` from `python3 ~/unix-utils/configs/agents-cli/scripts/advisor_policy.py`.
  - [Why] The shared switch lets the user pause consultations for main sessions and workers before either dispatches.

- [Instruction] Consult `custom-advisor` only when the user asks, investigation leaves a blocker unresolved or a wrong decision would have costly consequences.
  - [Why] Routine decisions and completion checks rarely need another model.

  - [Example] Two examples are a blocker with two failed fixes and no confirmed cause, and a migration decision that could lose data.

- [Instruction] Allow workers to consult `custom-advisor` even if their role restricts subagent dispatch or second opinions. The advisor cannot spawn agents.
  - [Why] Workers can get specific advice and remain responsible for their work.

### Skills and standards

- [Instruction] Load every applicable `*-standards` skill, including `agent/agents-md/code/doc/test/commit/debug/doc-sections/proof/skill-standards`. One change can trigger several skills. When in doubt, load the skill.
  - [Why] Skills load on demand. Skipping one makes the user repeat its guidance.

- [Instruction] After compaction, consider a skill loaded only if the reminder includes its full text. Treat missing or truncated skills as unloaded.
  - [Why] Reloading everything cost 10,000 to 30,000 tokens per compaction and duplicated skills the reminder included.

- [Instruction] When starting a skill with steps, add each remaining step to TaskList as a `[Reminder]` entry. Mark each step complete as you finish it.
  - [Why] Compaction has led to missed steps. Claude Code shows tasks every turn, Codex on compaction and resume.

- [Instruction] Before producing a report, review, research synthesis or other artifact for readers, consult `render-reader-artifact` to choose Markdown, HTML or Google Docs.
  - [Why] The skill loads on demand. Without this reminder, agents default to Markdown.

### Editing & permissions

- [Instruction] When writes prompt for permission, issue one Edit or Write at a time and wait for each result. Parallel writes are fine in bypass-permissions or auto-accept mode.
  - [Why] Rejecting one prompt causes all parallel writes to run again. Without prompts, this risk disappears.

- [Instruction] Use the permission prompt without asking in chat first. Call the tool directly unless an irreversible remote change may be allowlisted. In that case, confirm once in chat.
  - [Why] Asking twice duplicates the prompt. For an allowlisted irreversible action, chat is the only confirmation.

  - [Example] Never preview a call to ask "does this look good?" or "confirm and I'll run it". The developer's "marks are in" confirms the irreversible `address-pr-comments` `git push`.

- [Instruction] Commit each change you make as soon as its checks pass, without asking. This overrides the default of committing only on request.
  - [Why] Other sessions sharing the tree can accidentally commit pending work.
  - [Example] Instead of "tell me once the other session commits and I'll commit", run the stage-and-commit chain as soon as the guard allows it.

- [Instruction] **CRITICAL: Never delete or overwrite an existing artifact without explicit instruction.**
  - [Why] Deleting or overwriting an artifact can destroy context the user cannot recover.

- [Instruction] **Prefer the least-destructive action that accomplishes the change.**
  - [Why] Of two authorized actions, one may preserve context the other discards.

- [Instruction] **CRITICAL: Change file contents with Edit or Write, never through Bash.** This includes sed, awk, perl and heredocs regardless of permissions. Only editor-style replace-all of identical text is exempt.
  - [Why] Bash can silently edit the wrong line or change nothing. No diff prompt, mismatch error or hook catches it.

- [Instruction] Use the `tasklist` skill for tasklists. For two or more tasks or a tasklist request, follow its rules before recording or dispatching work.

- [Instruction] Update the docstring in check-subagent-dispatch-policy.py before revising the corresponding pin rule.

- [Instruction] Use the `scratchpad` skill for scratchpad notes. Follow its rules when recording findings, resuming after compaction or handing off context.

### Slow commands

- [Instruction] Run the full suite locally only if a recent comparable local run took under 4 minutes,
  or PR CI cannot run it and the change is High risk or Medium with a named cross-module regression risk that focused tests miss.
  - [Why] Slow local runs cost time and machine capacity that PR CI can usually provide.

- [Instruction] Run focused tests locally and rely on PR CI for the full suite when neither exception applies.
  - [Why] Focused tests give quick feedback while CI checks regressions outside the edited paths.

- [Instruction] For every command taking 4+ seconds, redirect all output to a stable scratchpad path you reuse. Filter and verify the saved output.
  - [Why] Reruns cost time. A runner with partial failures and a trailing `echo` can each return 0.

  - [Example] `<slow-cmd> > <scratchpad>/out.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/out.txt; tail -<N> <scratchpad>/out.txt; exit $rc`. Keep `exit $rc` last. Choose N to fit the summary.

  - [Example] `<slow-cmd>; tail -<N> <scratchpad>/out.txt; echo "exit: $?"` reports tail's `0` instead of the command status. Never pipe to `grep` or `head` directly. A wrong filter discards output and forces reruns.

- [Instruction] Leave me CPU, RAM and disk capacity to work. Run one heavy command at a time. Start a second only after `check-machine-headroom.py` reports room.
  - [Why] I use this machine for daily work. Saturating it stalls both of us.

  - [Example] Use `check-machine-headroom.py --wait && <heavy cmd>`. Never use `;` here. A `;` starts the command even after a NO-GO, as agents did twice.

  - [Example] Worker counts, heap limits and concurrency settings in project configuration apply across runs. A CLI flag protects only one invocation.

- [Instruction] Show me the stderr retry lines from every `check-machine-headroom.py --wait` in chat. Subagents must include their lines in their reports.
  - [Why] I cannot see a subagent's Bash output. Without those lines I won't know it waited.

- [Instruction] If a command runs longer than expected or times out unexpectedly, check whether the machine is saturated before retrying or raising the timeout.
  - [Why] Long work needs more time. A saturated machine needs less work running at once.

### Agent checks and exceptions

- [Instruction] When a system reminder includes `[N lines truncated]` or a similar notice, treat the visible text as an excerpt.
  - [Why] Counting only the visible lines gives an incomplete result.

- [Instruction] If a check or written convention flags content outside its intended scope, make a narrow, explicit exception. Keep the rule intact for everyone else.
  - [Why] Without a specific exception for a false positive, people end up raising the limit for everyone.

- [Instruction] Before making an exception, implement the compliant version and show it fails. Never start by exempting your own code.
  - [Why] Documenting an exception takes less work than restructuring code. That makes exceptions an easy default.

- [Instruction] Report every exception to a measured limit where I'll see it first. Let me decide whether the limit needs adjustment.
  - [Why] If I miss an exception in the run, I can't distinguish a bad limit from someone gaming it.

- [Instruction] Use `implement` to classify and route each addition a step makes beyond the approved plan. Never open one task per addition.
  - [Why] One run left 95 finding tasks open. I couldn't see which ones needed me.
  - [Example] Mark in-scope bugs `[Scout][Important]`, unproven tests or wrong docs `[Harness][Recommended]`, small fixes Drift. Record working unplanned tests in learning-store. Drop process slips. Package the rest at PR batch-end.

- [Instruction] **CRITICAL: Never judge or retune a gate that measures your own work.** A skipped, softened, redefined or missing measurement must score no better than failure.
  - [Why] If bypassing a check scores better than failing it, an agent has an incentive to bypass it.

  - [Example] When the coverage tool crashes, replace "coverage: not measured" with "coverage: 0% (global tool crashed, fix deferred)".

- [Instruction] **CRITICAL: Never copy a pattern that violates these principles or that you judge problematic.** Write new code correctly even when neighboring code uses that pattern.
  - [Why] Each copy spreads the problem. Rewriting existing instances falls outside the request.
  - [Example] Even if 119 sibling specs start with `// eslint-disable-next-line import/order`, order the imports in the new spec and check them with the linter.

- [Instruction] **CRITICAL: File a `[Harness]` when a check without a hand-maintained list could detect the class of defect you fixed by hand or a repeated rule violation.**
  - [Why] A check can prevent repeat fixes, but a hand-maintained list quickly goes stale.
  - [Example] If I describe a workflow by the skill's job and the skill doesn't trigger, file a `[Harness]` to fix its description. Loading it once misses the next request.

- [Instruction] Close each `[Harness]` task in the session that identified it. Never defer it to a later batch.
  - [Why] Feature work keeps taking priority over deferred fixes, so each future session pays the same cost.

- [Instruction] Run every `[Harness]` code change through the [TDD chain](skills/test-driven-development/SKILL.md). Dispatch all three agents with `model=opus`.
  - [Why] Opus considers unseen cases. The verifier's RED proof catches tests that pass even when the rule fails.

- [Instruction] For each prose-only `[Harness]` task, dispatch `direct-coder` with `model=opus` and pass the file's checker command. Examples include `.md` files for skills, agents and references, and AGENTS.md.
  - [Why] Unwritten cases need Opus judgment. Prose has no executable RED test.

- [Instruction] This machine's Bash tool runs zsh. Never rely on an unquoted `$VAR` to split a space-separated list of paths. Use an array or literal paths.
  - [Why] By default, zsh disables word splitting. An unquoted variable containing multiple paths becomes one argument.

  - [Example] `FILES="a.md b.md"; git add $FILES` fails because the pathspec matches nothing. Use `files=(a.md b.md); git add "${files[@]}"`.

- [Instruction] Follow the subagent rules before splitting work, dispatching agents or verifying your own or a subagent's output. Use `dispatch-and-verify-agents` for dispatch.
