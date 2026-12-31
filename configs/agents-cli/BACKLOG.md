### 1. [Harness][Recommended] Remove unused pieces and fix small skill defaults

**Description**: Remove the Arco grill skill and the delivery report, require `--dry-run` for destructive scripts in script-standards, and make `--auto` opt-out.

**Why**: Each item is small, and removing unused parts lowers the harness load before the larger reviews.

**Done when**: The Arco grill skill and delivery report are gone with no stale references, script-standards has the `--dry-run` rule, and skills with `--auto` default to it.

**Rank**: First, because the items are small, independent and shrink what later audits must read.

**Absorbed**:

- "I should remove the Arco grill skill": a removal item.

- "Add to script standards: always have a --dry-run": a new script-standards rule.

- "--auto should be opt-out": a default flip across skills.

- "That delivery report is useless": a removal item.

- "Together with the no-prose project": run the safe-removal audit to find more unused pieces.

**Source notes**:

```text
That delivery report is useless. Never seen one. Let's remove it. I will ask when I need a changelog or something

--auto should be opt-out in my skills, not opt-in

Add to script standards: always have a --dry-run option on anything destructive.

I should remove the Arco grill skill from my setup. Unnecessary complexity

Together with the no-prose project, we should also use that claude code skill that audits what can be safely be removed for us. If codex has a similar one, run it too. We must just ensure on those that removing that keep things working smoothly in both claude code and codex, considering sonnet/sol medium effort.
```

### 2. [Harness][Recommended] Review the backlog skill after its first run

**Description**: Collect what went well and badly while ingesting the first notes file, and check that BACKLOG.md's structure fits learning, improving, trying, adopting and prioritizing.

**Why**: Bruno's notes are valuable, and the backlog skill is now how they enter the harness, always with his approval.

**Done when**: Bruno has reviewed the first run, and any agreed fixes to the backlog skill or BACKLOG.md's structure are committed.

**Rank**: Early, while the first run is fresh.

**Absorbed**:

- "We should have this noted / committed in the repo": the reason the backlog exists and its approval rule.

- "I probably need a BACKLOG.md": met by this file, with the review checking its structure.

**Source notes**:

```text
I probably need a BACKLOG.md so I can note things to learn, improve, try, adopt, prioritize, in a more structured way

We should have this noted / committed in the repo as a specie of backlog and diary. My notes are gold for us. You never note there by yourself. You always ask me before it, or I request you to do so
```

### 3. [Harness][Important] Measure and cut wall clock time in brainstorm, implement and review

**Description**: The worktree and parallelism tooling exists. Map how git-worktrees, swarm, arena, dispatch-and-verify-agent and implement parallelize and which caps they apply, then measure where time goes and cut it, using pstack's lessons.

**Why**: Wall clock time is Bruno's biggest pain in brainstorm, implement and review, and every later task runs faster once it improves.

**Done when**: The five skills and their caps are mapped, an eval measures serial against parallel delivery of a PR stack, and agreed changes cut wall clock time without parallelizing work off the critical path. A check also flags running tasks that miss their resource estimates, and issue-tracker tasks carry their estimates in the appendix.

**Rank**: Third, because faster delivery speeds up every task after it.

**Absorbed**:

- "My harness still lacks proper git worktree isolation": already built, so it is the baseline the eval measures.

- "I MUST have good git worktree from out there Agnostic to vendors": already built, so it is part of the baseline.

- "My wall clock time is awful currently": the three slow workflows, the pstack lessons and the eval.

- "CRITICAL: I need to understand exactly what my git-worktree, swarm, arena": the mapping and the critical-path rule.

- "We need to probably have minimum conditions": headroom checks, capacity caps and worker-estimate snapshots already cover most of it. The open gaps are the estimate-versus-progress check and the issue-tracker appendix.

**Source notes**:

```text
CRITICAL: I need to understand exactly what my git-worktree, swarm, arena, dispatch-and-verify-agents and implement do. And how do they parallelize tasks and PRs, considering sub-agents caps, repo worktress cap, machine resources cap. For instance, critical path, if we parallelize a lot of things in implement, but the total delivery time of a PR stack is still the same on wall clock time, serializing is preferable over the complexity of paralelization. We should probably even eval it.

My wall clock time is awful currently, specially in the brainstorm, implement, review workflow. I MUST learn from these software factories, specially pstack, what to do to fix that. Here we probably need an eval, I guess. 

I MUST have good git worktree from out there Agnostic to vendors, and to use it on unix-utils to refine it overtime and gather the results in project repos. Wall clock time is being a problem, that this probably will help solving

My harness still lacks proper git worktree isolation and parallelism for wall clock speed

We need to probably have minimum conditions (in machine, generally, CPUA, RAM, swap, and how we can verify the work, that might require heavy setup like docker) to ensure a property worker/worktree works well, and progress not too slow. Having high parallelism at the cost of very slow progress on each front does not worth it. It would guide/limit how we parallelize. If we start a work and notice that the minimum conditions aren't met, probably by a wrong estimate, we should stop, pause it in tasklist, re-estimate and wait our time if necessary. I would like it to have some tooling to help us in it, when working on a local machine that can have up to 16 sessions running in parallel, each with up to 16 sub-agents, with a maximum of 64 worktrees per repo. Prefer prior art in the web before building. Research. I guess each task should have a section about an estimate of the resources it needs to run properly. On issue-trackers that should probably goes in the appendix
```

### 4. [Harness][Recommended] Brainstorm why tasklist sessions need a state file

**Description**: Run brainstorm-why with Bruno on whether tasklist sessions should save a JSON state file in the session scratchpad listing unlocked tasks and their resource estimates, like implement's scheduler snapshot does for plans.

**Why**: Bruno wants to settle the problem together before anyone designs or builds it.

**Done when**: A brainstorm-why session ends with an agreed problem statement, or with a decision not to pursue it.

**Rank**: Right after the wall clock task, which maps the scheduler snapshot this would mirror.

**Absorbed**:

- "Tasklist tooling should save json file": the question the brainstorm settles.

**Source notes**:

```text
Tasklist tooling should save json file or something inside a session scratchpad, so LLMs can easily know what tasks are unlocked to be tackled, look how much resources they need, so LLM also easily know how much to parallelize effectively
```

### 5. [Harness][Recommended] Write GLOSSARY.md with industry terms

**Description**: Define the industry names (harness, loop engineering, graph engineering, software factory, sensors, deep modules, information hiding, SDD, adversarial review, risk tier, shift left, ADE) and decide which ones the harness should adopt.

**Why**: Bruno learns and uses the industry's names, and the harness and formats should use those names.

**Done when**: GLOSSARY.md defines each term, says whether the harness does it, and answers whether pstack is a software factory.

**Rank**: Early, because later discussions use this vocabulary.

**Absorbed**:

- "Not sure I got what is graph engineering about": graph engineering entry and its fit.

- "What do I need in my harness to make it a software factory?": software factory entry and gap list.

- "What do I need in my harness to say it does graph engineering?": graph engineering gap list.

- "I probably need a GLOSSARY.md": the file and its two goals.

- "Can pstack be considered a software factory?": a worked example in the software factory entry.

- "I'm still wondering what exactly is graph engineering": when graph engineering is worth enforcing in workflow skills.

- "John Ousterhout's Deep Modules": a deep modules entry, shared with the design principles task.

- "What are \"deep modules\"?": deep modules and information hiding entries that explain how they relate.

- "Do I really do SDD by generating the specs and plan?": an SDD entry that says what the term covers.

- "Do I do proper adversarial review?": an adversarial review entry, written from the review task's research.

- "We should enhance the risk tier bar": a risk tier entry, written from the risk tier task's research.

- "This seems useful good practices for reaching a software factory": pstack's overnight guide as a source for the software factory entry.

- "We probably should encode in the harness the \"shift left\"": a shift left entry.

- "Should I adopt an ADE?": an ADE entry.

**Source notes**:

```text
What do I need in my harness to say it does graph engineering?

What do I need in my harness to make it a software factory? 

Not sure I got what is graph engineering about. Let's learn it and understand what I already do, what I could do, and if it would help me

I'm still wondering what exactly is graph engineering is, if we should absorb it, where, when does it worth it and when it isn't, should we enforce it in all workflows skills? 

Can pstack be considered a software factory? 

I probably need a GLOSSARY.md so I can note definitions of the many names industry has been using, harness, loop engineering, graph engineering, software factory, sensors etc. The main goals: 1.) Using reframe so I learn, know and use the names industry uses for what; 2.) My harness speaks in that grammar, along with my formats

John Ousterhout’s Deep Modules: The best module is a simple, narrow public interface hiding a rich, complex implementation—with zero pass-through wrappers and single-owner state.

What are "deep modules"? Let me learn about it. How does it relate to information hiding? Should it be a principle* in my harness?

Do I really do SDD by generating the specs and plan? Or SDD is bigger than that? I'm seeing that "my SDD" way of doing things is more close to RPI (humanlayer workflow) than SDD per se, since my spec/plan is a discardable artifact for human mental alignment and proper AI execution, instead of "specs are the source of truth"

Do I do proper adversarial review?

We should enhance the risk tier bar based on research and industry top professionals average

This seems useful good practices for reaching a software factory: https://github.com/cursor/plugins/blob/main/pstack/docs/guide/07-overnight.md#let-loops-start-themselves

We probably should encode in the harness the "shift left" recommendation @poteto did at X/Twitter

Should I adopt an ADE? Why? Trade-offs e rationale. Lauren Tan uses one?
```

### 6. [Harness][Recommended] Map which workflows use each script, then update the guides so a fresh clone explains itself

**Depends on**: Write GLOSSARY.md with industry terms

**Description**: Check which workflows actually use each script and record its owner. Then, for each group of owners, update the root AGENTS.md, the directory map, the vocabulary and every workflow diagram.

**Why**: Bruno should be able to open a fresh clone and understand where things go without asking anyone.

**Done when**: Every diagram renders, and in both clients a fresh reviewer following the guides finds each command, what to do if it fails and who owns it.

**Rank**: After the glossary, and after the move into ai-harness that another session is running, so the guides describe the new layout and use its vocabulary.

**Absorbed**:

**Source notes**:

```text
I should be able to open unix-utils on a fresh clone and understand where things go. Check which workflows actually use each script, then update the repo AGENTS.md, directory map, vocabulary and workflow diagrams.
```

### 7. [Harness][Important] Learn and encode design principles

**Description**: Learn deep modules, data-shape-first modeling, pure business logic and the selected pstack principles, then encode the agreed ones as principles in the harness.

**Why**: Bruno marked these CRITICAL, values pstack's practical domain modeling over theoretical DDD, and wants plans to start from data shapes and boundaries.

**Done when**: Bruno has been taught each principle, a principle-versus-tenet definition exists, and the adopted principles are written with blocking todo items for Data Shape, Caller Sketch and Boundary Check.

**Rank**: Early, because the schema, spec and plan tasks build on these principles.

**Absorbed**:

- "I value more the pstack easy of doing a good domain modeling": the domain modeling stance and boundaries.

- "We probably should encode in the harness the \"shift left\"": shift left as one of the principles to learn and encode.

- "Linus Torvalds' Data-Structures-First Rule": a data-shape-first source.

- "John Ousterhout's Deep Modules": the deep modules definition.

- "This is CRITICAL: business logic should ALWAYS be a pure function": a pure-core principle.

- "All the principle* skills I selected above from pstack ARE CRITICAL": the pstack principles list to learn.

- "explicit todo items that block implementation": blocking design-order todo items.

- "Should determinism-over-prose be a principle?": a candidate principle.

- "I should have a proper definition of a principle": the principle-versus-tenet definition.

- "pstack show me the number is probably relevant too": a candidate principle.

- "Revisit adopting these pstack principles": more candidates, including guarding the context window.

- "What are \"deep modules\"?": the learning session and information hiding link.

- "Ensure research backed mixed with my taste": whether information hierarchy and progressive disclosure become a principle.

**Source notes**:

```text
This is CRITICAL: business logic should ALWAYS be a pure function, unless it's proven that is impossible

John Ousterhout’s Deep Modules: The best module is a simple, narrow public interface hiding a rich, complex implementation—with zero pass-through wrappers and single-owner state.

Linus Torvalds’ Data-Structures-First Rule: "Bad programmers worry about the code. Good programmers worry about data structures and their relationships."
If you get the data types and state transitions right, the module boundaries almost draw themselves.

I value more the pstack easy of doing a good domain modeling, than the theoretical DDD way. Even though thinking about layers, boundaries, domains, interfaces seems CRITICAL and should be encoded into my own harness and skills

I should have a proper definition of a principle and make it different from tenets? 

Should determinism-over-prose be a principle? Probably

explicit todo items that block implementation until Data Shape → Caller Sketch → Boundary Check are completed

All the principle* skills I selected above from pstack ARE CRITICAL to me and MUST be absorbed, discussed, learned. Especially: Data-Shape-First Modeling, Parse at the Edge, Trust Inside, Caller-First Sketches, Red-Flag Audit (Split Ownership, Information Leakage, Shallow Wrappers)

What are "deep modules"? Let me learn about it. How does it relate to information hiding? Should it be a principle* in my harness?

Revisit adopting these pstack principles, if I already haven't: principle-prove-it-works, principle-build-the-lever, principle-subtract-before-you-add, principle-experience-first, principle-sequence-verifiable-units, principle-guard-the-context-window (this one matches well with the idea that main sessions should be an orchestrator/manager, while minor coordinations, investigations, researches, executions, verifications and judgements should probably be delegated to sub-agents)

pstack show me the number is probably relevant too. I probably should reflect if they deserves a principle, if it already has not 

Ensure research backed mixed with my taste over the basics of my harness: formats, scratchpad, interview-brief, task and tasklist, diagrams and best practice for them, executive summary, glossary, appendix, information hierarchy and progressive disclosure (should it be a principle?)

We probably should encode in the harness the "shift left" recommendation @poteto did at X/Twitter
```

### 8. [Spike] Learn invariants and property-based testing

**Description**: Learn invariants and property-based testing (PBT), including how Kiro enforces PBT and whether EARS maps rules to invariants.

Practice on a real example: pick one agents-cli Python script, ask what must always be true about it, propose invariants, check them against its contract and callers, and sketch a property test for one.

**Why**: Bruno marked PBT CRITICAL and must understand it before brainstorm, spec and plan skills can include it.

**Done when**: Bruno has been taught the topic, and a report answers the Kiro and EARS question with sources.

**Rank**: Early, because the PBT integration, the PBT legs, the experiment and the spec work depend on it.

**Absorbed**:

- "This one is CRITICAL: invariants and property based testing": the learning step that comes first.

- "How does kiro use/enforce property based testing?": the Kiro and EARS deep dive.

- "What should always be true about each Python script I maintain": the worked example on one agents-cli script.

**Source notes**:

```text
How does kiro use/enforce property based testing? Does it has something to do with the EARS format, that try to fit the rules into invariants? Let's deep dive in this

This one is CRITICAL: invariants and property based testing are things that I need INTEGRATED in my brainstorm skills and spec/plan. I need first to properly learn about it, then I should probably have a dedicated skill for it, and then my harness must help me think more about it as we do tasks together. We should probably have a leg for this inside metrics-review or similar

[M12](harness-milestones/plan_harness-12.md) What should always be true about each Python script I maintain in agents-cli? Have an LLM propose invariants, check them independently against the contracts and callers, then write property-based tests for them.
```

### 9. [Harness][Important] Integrate invariants and PBT into brainstorm, spec and plan skills

**Depends on**: Learn invariants and property-based testing

**Description**: Add a dedicated PBT skill and make the brainstorm, spec and plan skills ask about invariants and how tests enforce them.

**Why**: Bruno marked this CRITICAL and wants the harness to help him think about invariants while doing tasks together.

**Done when**: A PBT skill exists, and brainstorm-why, brainstorm-how, to-spec and to-plan each prompt for invariants and their property-based tests.

**Rank**: Right after learning PBT, before the review legs that check its output.

**Absorbed**:

- "This one is CRITICAL: invariants and property based testing": the dedicated skill and its brainstorm, spec and plan integration.

**Source notes**:

```text
This one is CRITICAL: invariants and property based testing are things that I need INTEGRATED in my brainstorm skills and spec/plan. I need first to properly learn about it, then I should probably have a dedicated skill for it, and then my harness must help me think more about it as we do tasks together. We should probably have a leg for this inside metrics-review or similar
```

### 10. [Spike] Compare my SDD with RPI, QRSPI, pstack and spec-kit

**Description**: Compare Bruno's spec and plan workflow with HumanLayer's RPI, QRSPI, pstack why and how and architect, Matt Pocock's grill-me and spec-kit, and list what to absorb.

**Why**: Bruno suspects his discardable spec and plan are closer to RPI than to "specs are the source of truth" SDD.

**Done when**: A comparison report names what each method does better, and each agreed change to the brainstorm skills or the spec and plan files becomes a backlog task.

**Rank**: Before the spec and plan overhaul and the January presentation, which both need its answers.

**Absorbed**:

- "Do I really do SDD by generating the specs and plan?": the SDD-versus-RPI question.

- "How does RPI research.md and plan.md compare": a direct file comparison.

- "What's the differences and similarities between RPI research and pstack why/how?": the multi-method comparison and absorption list.

- "Deep dive on QRSPI / CRISPY": another method in the comparison.

- "Some project repos might use spec-kit": work seamlessly in spec-kit repos.

- "In pstack guide she says the below": compare plan-through-code with brainstorm-how and to-plan.

**Source notes**:

```text
Deep dive on QRSPI / CRISPY

What's the differences and similarities between RPI research and pstack why/how? How does that compare to the grill-me skill from matt pocock? Should my brainstorm skills absorb any of that, specially the code research part? Anything that my spec/plan files should absorb from RPI research.md and plan.md or pstack architect skill?

How does RPI research.md and plan.md compare to my spec/plan.md files? 

Do I really do SDD by generating the specs and plan? Or SDD is bigger than that? I'm seeing that "my SDD" way of doing things is more close to RPI (humanlayer workflow) than SDD per se, since my spec/plan is a discardable artifact for human mental alignment and proper AI execution, instead of "specs are the source of truth"

In pstack guide she says the below, and I wonder how is that different from my brainstorm-how and to-plan: 
> The two most common design mistakes are taking the agent's first design and polishing a plan that no code has tested. This page fixes both. You plan through code. Prototypes answer the open questions, a README or tutorial sets the target, and the written plan comes last.

Some project repos might use spec-kit and such, and my global configs should allow me with in these too seamlessly 
```

### 11. [Harness][Recommended] Choose a slide design workflow

**Description**: Try frontend-slides and alternatives, then adopt one skill or tool for designing and creating slides.

**Why**: Bruno plans more presentations from now on, so the workflow pays off beyond one deck.

**Done when**: A slide workflow is chosen after trying frontend-slides, and installed or encoded in the harness.

**Rank**: Before the January presentation, which uses it.

**Absorbed**:

- "I probably need some strong skill for slide design": the tool to try and the reason it outlives one deck.

**Source notes**:

```text
I probably need some strong skill for slide design/creation, since I intend to do more presentations from now on. See: https://github.com/zarazhangrui/frontend-slides
```

### 12. [Task] Prepare the January 2027 team presentation

**Depends on**: Choose a slide design workflow

**Description**: Build a presentation on what replaces code review.

**Why**: Bruno presents to his team in January 2027.

**Done when**: A slide deck covers the agreed outline and answers its open questions.

**Rank**: After the SDD comparison it draws on, and early enough for the January deadline.

**Absorbed**:

- "I need to do a presentation for my team in January 2027": the topic outline and open questions.

**Source notes**:

```text
I need to do a presentation for my team in January 2027, no fixed date. I'm thinking about something around "what replaces code review" or something in these lines, that talks about SDD, prototyping and arena, TDD, reviewing proof, PBT, coverage, mutation and determinism (dead code, duplication, boundaries etc), risk tiers, adversarial tests, feature flags, shadow tests and canaries, faster rollbacks and reverts, small PRs in stacks, learn and codify lessons from humans. Humans focusing in intent, architecture, data models and interfaces, security boundaries, and irreversible decisions (which might still required some focused code review by a human). Is clean code (non-slop) still relevant? How "Clean Code" Is Evolving for AI Agents? What about technical debt and scouts?
```

### 13. [Harness][Recommended] Audit the 16 standards and 16 principles for contradictions, duplicate owners and hidden rules

**Description**: Compare all 16 standards with the 16 principles and check that every rule has one owner that both clients reach from an ordinary request.

- List rules that contradict each other or that two files explain.

- Try ordinary prompts in Claude Code and Codex, and record skills that stay hidden or that two routes reach.

- Record broken links, links that need upkeep, package sizes and any instruction budget overrun.

- Keep every proposed move of a rule to another owner as a proposal until Bruno approves it.

**Why**: Contradictory or duplicated rules make both clients behave inconsistently, and the skill trials need a clean baseline.

**Done when**: A committed report shows each rule with one reachable owner or an approved transfer, and lists contradictions, hidden skills, broken links and budget overruns with a fix for each.

**Rank**: Before the auto-trigger eval, so the trials run on a clean set of rules.

**Absorbed**:

- "Do any of my 16 standards and 16 principles contradict each other": the whole audit and its place before the skill trials.

**Source notes**:

```text
[M10 ownership audit](harness-milestones/plan_harness-10.md#task-47) Do any of my 16 standards and 16 principles contradict each other or explain the same rule twice? Check who owns each rule and whether Claude Code and Codex can find it from an ordinary request. Note broken links, upkeep costs and any budget overruns before starting the skill trials.
```

### 14. [Spike] Report an eval proving that auto-trigger skills fire, across the six invocation settings

**Description**: Prove with an eval that every skill meant to auto-trigger fires in Claude Code and Codex from a request that never names it, and that unrelated skills do not fire. Then compare all six combinations of user and model invocation settings.

- Build the runner first and check it offline with synthetic traces of five cases: supplied instructions, a listing alone, failed access, a successful skill read and an unopened link.

- Saved records must match independently computed values, with secrets masked.

- Run each trial in a fresh process with a disposable home, isolated settings and a temporary workspace. Install the exact skill version under test and block writes to real projects.

- Pilot with two requests per client, one naming the skill and one not.

- Stop before the next run if records are incomplete, isolation fails, versions differ, masking fails or a limit is exceeded.

- Cap the full comparison at 144 trials, including the pilot, across two clients and six settings.

- Cover four kinds of work (coding, testing, reviews, commits) and three kinds of request (named, relevant unnamed, unrelated).

- Include cases where the client should follow a link.

- Score four things separately: the skill activated when expected, unrelated skills stayed inactive, required reads happened and the behavior followed.

- Fail any missed, unexpected or unobservable case. Treat 80% only as a reference.

- Design a case for every personal skill, even those only run offline.

Bruno approves the pilot and the full comparison separately, each with a token and spending limit.

Then turn the cases into a committed eval suite for every personal skill.

- First recheck that both clients report skill reads accurately, using control cases where you know which instructions each client read.

- Stop if either client confuses a listing, a successful read, an unread link and a gap in the record.

- Group cases by owning skill and commit them in small batches. Before release, check that every manual, internal and auto-trigger skill has its routes and exclusions covered.

- Automate offline replays and approved live runs in both clients, and compare live and replay results for the same cases. Fail empty records.

- Before the periodic harness audit, run the live evals as a preflight within a separately approved token and spending limit. A failure, incomplete results or missing approval stops the audit.

**Why**: A client can list a skill without ever using it. The invocation rule in the taxonomy revision should rest on observed activation, not on self-report or guesses, and skills drift as the harness changes.

**Done when**: A committed report gives, per client, which auto-trigger skills fired and which didn't, false activations, and totals behind each rate by setting and kind of work. It recommends an invocation rule, and each skill that failed to fire gets a fix or a backlog task. Evals for every personal skill are committed, and a failing preflight demonstrably blocks the periodic audit.

**Rank**: Right before the taxonomy revision, which applies its recommended rule.

**Absorbed**:

- "When I ask Claude Code or Codex to do something without naming a skill": the auto-trigger eval, which Bruno sees as the main point.

- "Compare all six combinations of user and model invocation settings": the six-setting comparison, its offline runner check and the 144-run cap.

- "I want committed evals for every personal skill": the committed suite, read-report calibration and the preflight before the periodic audit.

**Source notes**:

```text
Compare all six combinations of user and model invocation settings on coding, testing, reviews and commits. Check the runner offline first. I want to approve the pilot and the full comparison separately, with a spending limit and at most 144 runs including the pilot.

[M11](harness-milestones/plan_harness-11.md) When I ask Claude Code or Codex to do something without naming a skill, how often does it find the right one and follow it? Check what it actually reads and does, including the links it follows.

[M13](harness-milestones/plan_harness-13.md) I want committed evals for every personal skill. Check that both clients report skill reads accurately, then automate offline replays and approved live runs. Before the periodic harness audit, run the evals within a separately approved budget and stop if the results are incomplete or fail.
```

### 15. [Harness][Recommended] Revise the skill taxonomy, invocation rules and hook names

**Depends on**: Report an eval proving that auto-trigger skills fire, across the six invocation settings

**Description**: Add workflow and tool skill types, decide which skills the model may invoke, name hooks that serve one skill, and decide which quick skills run in subagents.

**Why**: Model-invocable skills use up context, and the taxonomy should guide deterministic workflows.

**Done when**: skill-taxonomy defines workflow and tool skills, every skill's invocation flags follow the rule the invocation eval supports, hook names follow a pattern, and a brainstorm or analysis decides which quick skills should run in subagents.

**Rank**: Before the template and interview work, which create new skills of these types.

**Absorbed**:

- "Should all workflows skills ... have a deterministic state machine?": the workflow type and its state machine question.

- "We should probably minimize skills that are invocable by LLM": the invocation rule.

- "We must have a pattern when naming hooks": the hook naming review.

- "We should probably create a new \"workflow\" taxonomy": the workflow type.

- "I wonder if should allow in skill taxonomy a \"Tool\" skill": the tool type.

- "Should ketchup, bro, and other similar be delegated to a sub-agent?": the subagent rule, settled by brainstorm or analysis.

- "All my stack should be vendor Agnostic": names and invocation rules that work in any agent CLI.

- "Understand if we should inject the skills descriptions": how the description budget shapes invocation rules and skill names.

- "About the hooks: when they serve a specific skill": `<skill>_<script-title-snakecase>` as the candidate name pattern for skill-specific hooks.

**Source notes**:

```text
We should probably create a new "workflow" taxonomy for skills, that is basically a specialization of Action skills, when they have multiple steps that might require proper graph engineering. 

We must have a pattern when naming hooks that only works/serves certain skills. We need to revisit all of them. I should have a general idea about them

We should probably minimize skills that are invocable by LLM, since that pollutes the context. So, unless a skill is generally useful for all types of agents use, a skill should not be invocable. Instead, that will should either be mentionable or invocable directly by user, or reference in other skills

Should all workflows skills (that should be a specialization of action skill, update taxonomy) have a deterministic state machine?

I wonder if should allow in skill taxonomy a "Tool" skill. Fits well tasklist, scratchpad, ask-user etc. Overlap a little with Action skill. Not sure if a specialization or something different

Should ketchup, bro, and other similar be delegated to a sub-agent? Which ones should and which ones should not and why? If any should, how we avoid having to manually fix this again in the future?

All my stack should be vendor Agnostic. I already work with both Claude and codex, but I foresee at some point working with grok cli and open code too. we need to save this info in the proper place

Understand if we should inject the skills descriptions into context or not. If not, maybe the skill name is important to be more explicit; OR, we need to budget even more the skills descriptions, so injecting them does not hurt us (like 128 instead 250)

About the hooks: when they serve a specific skill, its name should probably start with <skill>_<script-title-snakecase>. Also, I am not sure the standard for naming scripts today is really good. We should research and revisit it
```

### 16. [Harness][Recommended] Migrate quick skills like ketchup and bro to subagents

**Depends on**: Revise the skill taxonomy, invocation rules and hook names

**Description**: If the taxonomy revision's analysis finds it worth it, move the chosen quick skills, such as ketchup and bro, into subagents so the main session's context stays lean. Add a check so new skills follow the rule without manual fixes.

**Why**: Bruno wants a lean main session, but only after deciding the migration pays off.

**Done when**: Each skill the taxonomy revision chose runs in a subagent and a check enforces the rule, or the revision decided against migrating and this task is dropped.

**Rank**: Right after the taxonomy revision that decides it.

**Absorbed**:

- "Should ketchup, bro, and other similar be delegated to a sub-agent?": the migration and its guard against manual fixes.

**Source notes**:

```text
Should ketchup, bro, and other similar be delegated to a sub-agent? Which ones should and which ones should not and why? If any should, how we avoid having to manually fix this again in the future?
```

### 17. [Harness][Recommended] Brainstorm and apply information hierarchy across skills and formats

**Description**: Brainstorm why and how, mixing research with Bruno's taste, and decide whether information hierarchy and progressive disclosure become a principle. Apply the result to every skill and format, with headings that help AI as well as humans. Every .md gets short owns and replies paragraphs, required by the standards files.

**Why**: Bruno wants research plus his taste behind the basics, and readable files help humans and AI alike.

**Done when**: A brainstorm records the why and how, every skill and format follows the result, and the standards files require owns and replies paragraphs.

**Rank**: Before the task template, session file, interview, diagram, proof and spec tasks, which write into these formats.

**Absorbed**:

- "Ensure research backed mixed with my taste": the basics to revisit and the principle question.

- "I should ensure ALL skills follow information hierarchy": headings that help AI too, settled by a brainstorm.

- "It seems that declaring in EVERY .md what it OWNS": the owns and replies paragraphs.

- "I should revisit the spec and plan template": vendor plans, technical writing and PR bodies as formats, with fixed sections that depend less on the LLM.

**Source notes**:

```text
Ensure research backed mixed with my taste over the basics of my harness: formats, scratchpad, interview-brief, task and tasklist, diagrams and best practice for them, executive summary, glossary, appendix, information hierarchy and progressive disclosure (should it be a principle?)

It seems that declaring in EVERY .md what it OWNS and what it should REPLY is a good practice, 1 small paragraph each. Pstack does that, apparently, we probably should too and encode that in the relevant *standards .md files

I should ensure ALL skills follow information hierarchy and progressive disclosure properly, AND that it makes it easy for AI to do so, no only humans, by leveraging headings etc

I should revisit the spec and plan template, if they are the best organization for a proper information hierarchy/progressive disclosure. We should also revisit those vendor plans (generated by Claude code or codex), and other artifacts, like all technical-writing, PR bodies etc. We should leverage templates and their sections, so we minimize depending on the LLM properly applying what we want
```

### 18. [Harness][Recommended] Unify task templates across tasklist, backlog, plan and issue trackers

**Depends on**: Brainstorm and apply information hierarchy across skills and formats

**Description**: Give every task type one shared template, with a core section for humans and an appendix for AI details. Mark in the issue-tracker skill the task types that don't fit trackers.

**Why**: One template that follows the agreed hierarchy lets a task move between tasklist, backlog, plan and tracker unchanged.

**Done when**: Tasklist, backlog, plan and issue-tracker tasks share one template with a human core and an appendix, and the issue-tracker skill marks the task types it rejects.

**Rank**: Right after the hierarchy brainstorm it applies.

**Absorbed**:

- "We must revisit all tasks types and templates": shared task templates with appendices and the tracker marking.

- "Since the plan is ephemeral": the issue-tracker form of the shared template.

**Source notes**:

```text
We must revisit all tasks types and templates that we can have in tasklist, backlogs, plan file or issue trackers. All should follow the information hierarchy and progressive disclosure. All should have the same templates, with the core section for humans, and details and non essential readings, like for AI, kept in appendix. Some tasks probably don't fit well issue trackers, so we must mark those on the issue trackers skill

Since the plan is ephemeral and we don't care to reconcile it, and considering I have a skill to sync a plan into Linear (and issue trackers), what should I save in issue trackers' tasks? Which format? 
```

### 19. [Harness][Recommended] Make scratchpad notes, interview brief and tasklist complement each other

**Description**: Remove overlap between the three session files and link them to each other. Check with evidence whether scratchpad notes.md helps after compaction, and whether subagents have or need one.

**Why**: Overlapping session files waste context and become inconsistent.

**Done when**: Each of the three files owns distinct content and links to the others, and a recorded finding answers the notes.md and subagent questions, with any change it calls for made or added to the backlog.

**Rank**: After the hierarchy brainstorm, which shapes all three files.

**Absorbed**:

- "We must revisit scratchpad notes, interview brief and tasklist": no overlap, proper links.

- "scratchpad notes.md is actually useful after compactings?": the notes.md and subagent question.

**Source notes**:

```text
We must revisit scratchpad notes, interview brief and tasklist, to ensure they work together, complimenting each other, NO OVERLAP, with proper linking/referencing between them

scratchpad notes.md is actually useful after compactings? Does subagents has one? Should they?
```

### 20. [Harness][Important] Brainstorm and extend interview-for-decisions into the core interview skill

**Description**: interview-for-decisions already wraps the ask-user tool and keeps an interview brief. Brainstorm with Bruno how it should trigger more often, detect uncertainty and research first, challenge brutally, and go top-down breadth-first. Decide what makes good questions and options, and whether to confirm intent after each round.

Also decide how answers are noted, digested and reviewed. Then extend the skill and tie it to the brainstorm skills.

**Why**: Bruno finds AI-led interviews the best part of working with AI, and they train him for tough meetings.

**Done when**: A brainstorm records the decisions, interview-for-decisions or its renamed successor implements them, and the brainstorm skills use it.

**Rank**: First of the three core human skills, because the TAC review interview builds on it.

**Absorbed**:

- "My interview skill should trigger automatically more times": triggers, brutal honesty and top-down order.

- "We must make it clearer how AI much use the \"ask user\" tool": the skill's question rules.

- "I feel that interviews conduct by AI, when well done": the interview-me skill and its record.

- "If not sure, we should research and interview": detecting uncertainty to trigger it.

**Source notes**:

```text
I feel that interviews conduct by AI, when well done, is the best thing for me working with AI together. Ensuring they are properly noted, digested and reviewed should be a core thing, well done. Let's brainstorm about it. Thus, we should probably have a interview-me skill, with relates somehow with my brainstorm skill

We must make it clearer how AI much use the "ask user" tool (which should probably be a skill by now, like scratchpad and tasklist), and how it's alternatives is formatted, how they wait and work together with the chat. Socratic questions? Confirm intent after each question round to allow me to confirm intent? What defines a good question and alternatives? Let's discuss this

My interview skill should trigger automatically more times by itself. My brainstorm skills should ALWAYS be brutal honest and critique with me, so the idea is really stressed. That also trains my brain to deal with this brutally in meetings. The brainstorm should act as a decision tree that starts top and goes down, breadth first like, since that is the way my human mind generally works better, top-down 

If not sure, we should research and interview. Would be helpful if we can make AI detect that
```

### 21. [Harness][Important] Brainstorm using diagrams to review work

**Description**: Brainstorm how to use diagrams to review state machines, ideas, flows, architecture, data models and interfaces, starting from the existing mermaid-diagrams skill. Decide later whether a separate diagram-to-me skill is worth it.

**Why**: Diagrams are a core way for Bruno to review work with AI.

**Done when**: Bruno has agreed which diagram fits each review need and whether mermaid-diagrams or its scripts change, including whether to allow a graph type that links larger chunks of text.

**Rank**: Second core human piece, before the spec and plan overhaul that uses it.

**Absorbed**:

- "Using diagrams to review ideas": the review uses to brainstorm, with the diagram-to-me skill as one option.

- "We need a mermaid diagram type exclusive to connecting larger chunks of text": an open question for the brainstorm, not a backlog skill feature.

**Source notes**:

```text
Using diagrams to review ideas, flows, state machines, architecture, data and type models, interfaces, etc is also a core thing for me. That must be also well done. Let's brainstorm about it. Thus, I should probably have a skill diagram-to-me.

We need a mermaid diagram type exclusive to connecting larger chunks of text in a graph. My current scripting forbid this, but it has some use cases. For example: this notes file is gold, and I want these too be properly mapped to a BACKLOG.md file, I would like to review it was done view a diagram that links reach paragraph here until the each backlog task it affected, was covered by
```

### 22. [Harness][Important] Define the human role around intent and proof

**Description**: Write down that Bruno's job is to give context, confirm intent and review proof. Then let him walk through the proof himself.

proof-review already checks proof for agents and writes receipts. A brainstorm decides whether it gains a walkthrough for Bruno or a separate show-me-proof skill is worth it.

**Why**: Bruno should spend his reading time on module boundaries and proof, because those are what deterministic checks cannot judge. Tools verify the details.

**Done when**: AGENTS.md or principle skills state the human role and core practices, and Bruno can review a change's proof through the option the brainstorm picked.

**Rank**: Third core human piece, before the spec and plan overhaul that cites it.

**Absorbed**:

- "Absorb: Instead, concentrate human reading": what humans read and what checks cover.

- "Another core thing should be the proofs/evidences": the proof walkthrough, checked against proof-review first.

- "My main goal as a human should be": the two human goals.

- "So, the core things to make it work in my stack": the core practices and where to encode them.

- "I still need to deep how human escalation will work": escalation shapes when the human steps in.

**Source notes**:

```text
So, the core things to make it work in my stack: interviews, diagrams, TACs, proofs and reviewing them, with information hierarchy and progressive disclosure. We probably need principle skills or entries in AGENTS.md for that probably

My main goal as a human should be: 1.) Providing context and confirming intent (mainly via interviews, diagrams and TACs); 2.) Reviewing proof and evidences

Another core thing should be the proofs/evidences and reviewing them. We probably should have a skill show-me-proof

Absorb: Instead, concentrate human reading on high-leverage boundaries (data shapes, public interfaces, plan.md, and security/state mutations) and rely on deterministic runtime harnesses to verify the implementation details

I still need to deep how human escalation will work in my entire harness
```

### 23. [Harness][Important] Overhaul spec, plan and TAC review

**Depends on**: Learn and encode design principles; Compare my SDD with RPI, QRSPI, pstack and spec-kit; Brainstorm and extend interview-for-decisions into the core interview skill; Brainstorm using diagrams to review work; Define the human role around intent and proof

**Description**: Revisit the TAC format and spec and plan templates, then add a deterministic interview that confirms each TAC before the rest is written.

**Why**: Bruno says spec and plan are still not good, and the TAC is the part everything else follows from.

**Done when**: Every spec and plan, including Claude Code and Codex plan-mode plans, covers intent through TACs, architecture diagrams, data models and interfaces, state, security boundaries and irreversible decisions. Each part uses a format Bruno picked by comparing prototypes.

One good spec and one good plan example exist, and a script tracks each TAC's review state.

**Rank**: After the principles, SDD comparison and core human skills it depends on.

**Absorbed**:

- "CRITICAL: Revisit the Testable Acceptance Criteria format": the UTAC and DTAC research.

- "Spec and plan is still not good": one good example each and split rules.

- "I also feel that the process should help me review the spec and plan": the per-TAC review interview and its program.

- "I should revisit the spec and plan template": information hierarchy in templates, vendor plans and other writing.

- "My specs and plans ... should ALWAYS help me cover these": the coverage list, the task's main outcome, and prototypes to compare formats.

**Source notes**:

```text
I should revisit the spec and plan template, if they are the best organization for a proper information hierarchy/progressive disclosure. We should also revisit those vendor plans (generated by Claude code or codex), and other artifacts, like all technical-writing, PR bodies etc. We should leverage templates and their sections, so we minimize depending on the LLM properly applying what we want

I also feel that the process should help me review the spec and plan, to confirm behavior. Once the first version of spec/plan is written, AI should interview me to solve the open questions. Then, AI should interview me to confirm each TAC, one per "round" (that one that has up to 4 questions, which up to 4 alternatives each), confirm its intent, EARS, gherkin, proof, in order. Each answer/confirmation should probably be noted in both interview-brief and the spec/plan as they go. Any new knowledge that change a previous confirmed TAC, should enqueue that TAC for confirmation next AGAIN. The TAC is the heart of the spec/plan, so we make it right first, then we finish writing the rest of the spec/plan sections as a consequence, so it's even to easier to review on the future. In fact, we should probably have a proper deterministic program to help the review interview to happen, each TAC to be review, each TAC already reviewed, each TAC that needs change thus re-review

Spec and plan is still not good. We should focus in having one good example of each. It's format, when they should split it too big, what are the relationship with projects, milestones, spec-plan pairs, PRs and PR stack, and issue trackers (for at least how to map them into Jira, linear and GitHub projects).

CRITICAL: Revisit the Testable Acceptance Criteria format, and what must be considered an acceptance criteria, for both UTAC and DTAC. Research.

My specs and plans (including from to-plan and those from Plan Modes, of both claude code and codex) should ALWAYS help me cover these: intent (via TACs), architecture (using diagrams, probably C4L1, C4L2, flowcharts, sequence diagrams and alike), data models and interfaces (now sure the best format, let's prototype many so I can compare), state and state machines (now sure the best format, let's prototype many so I can compare, probably state diagrams are useful), security boundaries (now sure the best format, let's prototype many so I can compare), and irreversible decisions (now sure the best format, let's prototype many so I can compare)
```

### 24. [Harness][Recommended] Brainstorm why brainstorm-how should absorb more of pstack architect

**Description**: Run brainstorm-why with Bruno on whether brainstorm-how should match pstack architect and improve on it. brainstorm-how already adapts architect's boundary and caller checks, so start from what it still lacks.

**Why**: Bruno suspects architect is more useful than he thought, but hasn't decided whether to add anything.

**Done when**: A brainstorm-why session ends with an agreed problem statement, or with a decision not to pursue it.

**Rank**: Before adding prototyping and plan-through-code, which changes brainstorm-how too.

**Absorbed**:

- "pstack architect might be more useful than I think": the question the brainstorm settles.

- "I think I don't have a skill similar to pstack interrogate": whether brainstorm-how challenges choices by default, given that breaking things suits built code more than plans.

**Source notes**:

```text
pstack architect might be more useful than I think. brainstorm-how should be it, but better

I think I don't have a skill similar to pstack interrogate. Probably should? Brainstorm-how should challenge whatever we do by default too, even though trying to break a thing is general a review activity, when that is already built, not exactly something useful at the plan phase
```

### 25. [Harness][Recommended] Plan through code with prototypes and README-first targets

**Description**: Absorb pstack's plan-through-code ideas: prototypes answer open questions, a README sets the target for shared code, and the written plan comes last.

**Why**: Prototyping is weak in Bruno's harness, and frontend and game work need it.

**Done when**: brainstorm-how and to-plan use prototypes for open questions, and README-first is adopted for shared code.

**Rank**: After the spec and plan overhaul, which it refines.

**Absorbed**:

- "Prototyping is still weak in my harness": the gap.

- "In pstack guide she says the below": plan-through-code instead of polishing plans.

- "Prototyping might be useful now": frontend and game motivation.

- "Writing the README first for shared code": README-first adoption.

- "This one quote from pstack": settle open questions with prototypes before reviewing.

**Source notes**:

```text
In pstack guide she says the below, and I wonder how is that different from my brainstorm-how and to-plan: 
> The two most common design mistakes are taking the agent's first design and polishing a plan that no code has tested. This page fixes both. You plan through code. Prototypes answer the open questions, a README or tutorial sets the target, and the written plan comes last.

Prototyping might be useful now that I'm gonna work with frontend and game development

Prototyping is still weak in my harness

Writing the README first for shared code might be an useful technique, indeed. We should adopt it: https://github.com/cursor/plugins/blob/main/pstack/docs/guide/04-design.md#write-the-readme-first-for-shared-code

This one quote from pstack is something I would like to dive deeper and discuss with you: 
> Polishing an abstract plan. Adversarial review of a plan with no code behind it invents risks that will never happen. Settle the open questions with prototypes, then review what got built
```

### 26. [Harness][Recommended] Research adversarial review, then strengthen reviews with an interrogate step

**Description**: First research and brainstorm what proper adversarial review means, and audit Bruno's reviews against it. The glossary task gets the resulting entry.

Then add a pstack-style interrogate step that keeps only findings a rerun proves. address-verdicts and address-pr-comments already triage findings and comments. Extend them before adding a new skill.

**Why**: Reviewing abstract plans invents risks, and accepting every comment mixes catches with noise.

**Done when**: A brainstorm defines proper adversarial review and GLOSSARY.md has its entry. Reviews run against built code or prototypes, and an interrogate step reports kept and dropped findings with reasons.

**Rank**: After prototyping, so reviews have code behind them.

**Absorbed**:

- "Do I do proper adversarial review?": the research, brainstorm and audit before the interrogate step.

- "I think I don't have a skill similar to pstack interrogate": the interrogate skill and brainstorm challenge.

- "This one quote from pstack": review built prototypes, not abstract plans.

- "This one pstack listed pitfall": filter review comments by proof.

**Source notes**:

```text
Do I do proper adversarial review?

This one pstack listed pitfall is also something I would like to ensure we don't do too:
> Accepting every review comment. Bots and humans both file real catches and noise in one list. /interrogate keeps only the findings a rerun proves and lists what it dropped and why, and you can override either way.

This one quote from pstack is something I would like to dive deeper and discuss with you: 
> Polishing an abstract plan. Adversarial review of a plan with no code behind it invents risks that will never happen. Settle the open questions with prototypes, then review what got built

I think I don't have a skill similar to pstack interrogate. Probably should? Brainstorm-how should challenge whatever we do by default too, even though trying to break a thing is general a review activity, when that is already built, not exactly something useful at the plan phase
```

### 27. [Harness][Important] Standardize schemas and script structure

**Depends on**: Learn and encode design principles

**Description**: Define a language-neutral schema format with one validator that gives clear errors, a per-script folder layout, and a states folder only scripts may write.

**Why**: Bruno wants deep modules and trusted data at script boundaries, with AI-written formats validated every time.

**Done when**: The standard is researched and written, every Python script follows it, and skills reference the schema files.

**Rank**: After the design principles it applies.

**Absorbed**:

- "All the formatted filled and second should be handled through a script": script-written formats.

- "CRITICAL: We MUST have a strong type/contract": the full schema, validator, layout and states folder design.

- "Understand and simplify all my scripts and hooks": the script review that should follow the new structure.

- "About the hooks: when they serve a specific skill": research and revisit the script naming standard together with the folder layout.

**Source notes**:

```text
Understand and simplify all my scripts and hooks. Changes if I point somethings. One by one.

About the hooks: when they serve a specific skill, its name should probably start with <skill>_<script-title-snakecase>. Also, I am not sure the standard for naming scripts today is really good. We should research and revisit it

CRITICAL: We MUST have a strong type/contract between my harness scripts and hooks and my .md files (skills, AGENT.md etc). We have been using .json files to store configs and state, and honestly that is fine, but those json SCHEMAS should ALWAYS be better typed, validated, isolated in their files, and then imported/reference by boths script and .md files alike. Since we will ALWAYS validate formats AI generate (because we dont trust it) via scripts, these schema files should live inside a script folder. These script folders are important to implement proper namespace (if we have an internal model for a script, there is no need to share these models in a global folder) and DEEP modules. .md files reference them from there. We should have a STANDARD format that all my harness use. Currently it is python, but I might have some .sh eventually, or eventually a .js, .ts or .go file, so a format all of them can easily import/parse is better. Something that makes it easy to see how the final json will look is also desirable. Maybe a json schema file, or openapi, I dont know, I would like you to research on the web for us. I expect this file to work BOTH as a contract/schema/interface, but also as a SCHEMA VALIDATION, where we can have a single validator utility that validatior(llmInput, schema) and either pass or provide a GOOD ERROR MESSAGE that makes clear for BOTH HUMANS and AI what is wrong, so LLM can fix it. That would allow my scripts to validate and normalize those in their border / trust boundaries and work with valid data from there, simplifying its internals. It also would allow AI/LLM to generate more trustable formats, that I can process determiniscally more reliably. We need a proper onion script file structure too, standardized, like skills do. Probably a folder per script. Inside it, the .py script, their types/interfaces divided in internals and public, maybe a single folder for utilities, another for its tests. Something like that. But lets implement DEEP MODULES. We must define this standards, this file structure organization, then REFACTOR every single .py script we built to follow it. Internals types/structs dont need to be extracted on their own files I guess, just the public ones. Then refactor the skills that touches them to reference these. EVERY TIME a LLM write one of these types, they should do it through a script, that validates it, so LLM can adjust it if needed. These .json files that are states inside the SCRATCHPAD should probably have a special "states" folder, where LLM is forbidden to write, which would force them write there through their proper scripts, ensuring validation happens. LLM reading from there is allowed. Let's brainstorm this. This is a huge project by itself, but it is important one, because I wanna start using more DEEP MODULES in my solutions, which means I wanna OUR PLANS (using both to-plan skills and Plan Mode from both Claude Code and Codex) to always tackle EXPLICITLY intent, data models and public types/interfaces and their boundaries, security boundaries, and "irreversible" decisions (one that is TOO HARD to reverse also counts in here).

All the formatted filled and second should be handled through a script, like tasklist. Scratchpad, tasklist, interview-brief?
```

### 28. [Harness][Recommended] Reorganize hooks and their tests into per-hook folders

**Depends on**: Standardize schemas and script structure

**Description**: Check whether both Claude Code and Codex can run a hook from its own folder under hooks/, holding its tests and libraries. If both can and it is easy, move each hook there. Otherwise keep hooks flat with a shared lib folder, and group hooks/tests by hook only where a hook has more than one test file.

**Why**: Bruno wants each hook's tests and helpers easy to find, but only if the layout works in both clients.

**Done when**: The layout is chosen with the reason recorded, every hook and test follows it, and both clients still run every hook.

**Rank**: Right after the script structure standard, whose folder layout it applies to hooks.

**Absorbed**:

- "hooks/tests should be refactored": per-hook folders, with the flat fallback.

**Source notes**:

```text
hooks/tests should be refactored, so the tests are splitted in folders of the exactly hooks they test: hooks/tests/<script-name>/<test-files> or something like that, unless there is only 1 file per script anyway. A folder for a single file dont worth it. Being honest, I would prefer if each hook could be a folder inside hooks/ folder, so they could contain its test, libs etc. But only if that is quite easy and works on both claude code and codex. Otherwise, keep the scripts flat on hooks with a flat lib or shared folder + tests folder also works
```

### 29. [Harness][Important] Add PBT and invariant legs to reviews

**Depends on**: Learn invariants and property-based testing

**Description**: Add PBT support to metrics-review and a quality-gate leg that detects invariants and checks tests enforce them.

**Why**: Bruno wants the harness to keep invariants in mind during every task.

**Done when**: metrics-review measures PBT use, and quality-gate runs an invariant leg.

**Rank**: After learning PBT.

**Absorbed**:

- "This one is CRITICAL: invariants and property based testing": the metrics-review leg idea.

- "My metrics-review should have support for property based testing": both legs.

**Source notes**:

```text
My metrics-review should have support for property based testing. My quality-gate should properly have a dedicated leg only for invariant detection and ensuring they are properly enforced through tests

This one is CRITICAL: invariants and property based testing are things that I need INTEGRATED in my brainstorm skills and spec/plan. I need first to properly learn about it, then I should probably have a dedicated skill for it, and then my harness must help me think more about it as we do tasks together. We should probably have a leg for this inside metrics-review or similar
```

### 30. [Spike] Run a PBT eval on harness invariants and fix what it finds

**Depends on**: Learn invariants and property-based testing

**Description**: Plan the eval first, then run it as one piece of work, in three stages.

- Slice the harness into vertical features.
- For each slice, a subagent proposes invariants and a fresh one judges them, dropping false positives.
- Test the valid invariants with PBT, fix the bugs found and aggregate one report.

This is the harness's first eval and starts its eval practice. Follow these rules in each stage.

- Pin one starting revision for the whole experiment. List every tracked Python script, including hooks, skill scripts and libraries, with its tests, and explain each exclusion.

- Record the baseline run: machine, worker count, seeds, example limit and replay commands. Keep the logs redacted and private.

- Check each proposed invariant against the script's contract, callers, examples and existing tests, never against current output alone.

- Each accepted invariant names its input domain, edge cases and an independent oracle. Each rejection gives a reason.

- Run properties in isolation on disposable copies of the pinned revision, starting with coverage. Each property must catch a deliberately injected fault and yield a minimal replayable failure.

- Commit only properties that pass on unmodified source.

- Replay every failure on the original revision. An independent reviewer classifies it as a real defect, injected fault, wrong assumption, test bug or duplicate.

- Group confirmed defects by root cause. Each fix ships with its failing properties and a minimal regression test, and lands only when the full suite passes.

- Measure cost with six pairs of full-suite runs, one with and one without the kept property tests, under the same conditions. Recompute the time difference for each pair.

- Stop expanding the run when a trace is incomplete or the next trial would exceed the approved token or spending limit.

**Why**: Evals are weak in Bruno's harness. No stage is worth it alone. The value is the measured cost and the bugs PBT removes.

**Done when**: The eval plan and report are committed under a harness folder such as `evals/`. The report gives the wall time the tests add across the six paired runs, real bugs by root cause and severity, and lessons learned, with counts that reconcile with the fixes and logs. Each bug is fixed or deferred by Bruno.

**Rank**: After the PBT legs exist to support it, and before revisiting every harness test.

**Absorbed**:

- "Experimenting (evals) and such of still weak": the eval gap this eval starts closing.

- "We should use LLM to improve my harness test suite with invariantes": the three stages, the two measures and the committed report.

- "How many real bugs did those tests catch?": the replay on the original revision, root-cause grouping, six paired runs and the lessons write-up.

- "What should always be true about each Python script I maintain": the invariant proposals, independent contract checks and property tests.

**Source notes**:

```text
We should use LLM to improve my harness test suite with invariantes and property-based testing: 1.) A subagent cut my harness in many FEATURES, vertical slices, generating a .md file in CWD; 2.) For each slice, a new subagent gather what it thinks are the invariants, with a fresh subagent verifying/judging if that invariant is also valid, filtering false-positives. The valid invariantes for each feature are also noted in .md files in CWD. An aggregator builds a single .md for all of them; 3.) For each slice, we use PBT for testing those invariants, and fix the found issues, while noting them in a report .md file in CWD. An aggregator builds a single report .md file for all of them once all settle. I wanna see how much ms were added to the full test suite, and the quantity of bugs (by severity) caught with that. This is going to be AN EXPERIMENT, so we need first to properly plan this eval, note things properly, then generate and commit its report (probably at the harness root, maybe under a new folder researches or evals or better)

Experimenting (evals) and such of still weak in my harness

How many real bugs did those tests catch? Reproduce each failure on the original revision, group failures by root cause and fix confirmed bugs separately. Run the suite six times with and six times without the new tests under the same conditions. Write up what we learned and how much wall time the tests added.

[M12](harness-milestones/plan_harness-12.md) What should always be true about each Python script I maintain in agents-cli? Have an LLM propose invariants, check them independently against the contracts and callers, then write property-based tests for them.
```

### 31. [Harness][Recommended] Report an eval of behavior-only test rules, then revisit every harness test

**Description**: Make every test assert behavior, not implementation, and only what it needs. Start with an eval: apply the two rules to a sample of suites and measure suite time and bugs caught before and after, for example with mutation testing. Roll out to every test only if the eval shows the rules improve those measurements.

Reuse the PBT eval's method. Reproduce each failure on the original revision, group failures by root cause and fix confirmed bugs separately. Time six full-suite runs before and six after under the same conditions, and write up the lessons.

**Why**: Tests that break on refactors cost maintenance time, and over-assertion slows the suite. The eval shows whether the rewrite makes the suite faster or slower and whether it catches more or fewer bugs.

**Done when**: An eval report gives the sample's suite time and bugs caught before and after the rewrite. If the rules improve those measurements, every test passes the red-on-behavior, green-on-refactor rule, with no coverage drop or slower suite.

**Rank**: After the PBT experiment, which changes the same tests.

**Absorbed**:

- "We should revisit EVERY single test": the two rules and limits, measured first by the eval.

- "Pstack is a real benchmark": question 3, whether tests check behavior or implementation.

- "How many real bugs did those tests catch?": the same bug-count and six-run timing method, reused for this eval.

**Source notes**:

```text
We should revisit EVERY single test in my harness, ensuring that: 1.) It asserts behavior not implementation, meaning that a behavior change would make the test RED, and a non-behavior change (implementation only) would keep the test GREEN; 2.) It asserts only what it needs for that test, no over-assertion (performance relevant). We should refactor (or even exclude) all tests with that bar, while ensuring no test coverage drops and the test suite time does not increase

Pstack is a real benchmark of something that works in terms of prose with many different AI providers and models, so we should research it and learn from it: 1.) Extract from all these pstack .md files the hidden instructions, note them and their why (if any); 2.) Compare pstack instruction load with my harness. Could we simplify code, test, doc, commit, debug standards instruction load? Could we make the same with less skills? Should we make much more skills not invocable by LLM to avoid bloating the context? Could we decrease the number of prose in workflow/action skills by leveraging state files and code? 3.) Could we simplify how we verify our harness? Are all tests testing the right thing, and the only thing that it should? Are they testing behavior or implementation (becoming a burden)? Does all tests pass the rules "change behavior makes it red, change only implementation keeps it green"? 4.) when should I add a new agent specialist over using general-purpose? 5.) Should we cap principles* .md to 21 or 32 (Fibonacci or next power of 2)? 6.) Should .md files be written like a human did, for tired engineers to read? Can we make it without losing quality? 7.) Are my hooks doing proper work and serving as a good example for new ones? Or should we simplify it cut some? Rename or refactor maybe? 8.) Does pstack have an analogous to quality-gate on it? Or it focus solely on reviewing it works? Should I stop looking at code entirely? 

How many real bugs did those tests catch? Reproduce each failure on the original revision, group failures by root cause and fix confirmed bugs separately. Run the suite six times with and six times without the new tests under the same conditions. Write up what we learned and how much wall time the tests added.
```

### 32. [Spike] Benchmark the harness against pstack: word counts, size targets, description budget and the eight questions

**Description**: Count the words in pstack's skills, agents and injected files and compare them with the harness's skills, agents and bundled .md files, excluding flowchart.md and scripts. Answer the eight questions and decide whether skill descriptions belong in context.

**Why**: Bruno worries the harness is over-engineered, and pstack works across many models with less.

**Done when**: A spike report gives both word counts, size targets per skill and per bundled file, a description budget, and an answer to each of the eight questions. Each adopted change becomes a backlog task.

**Rank**: First of the harness-size tasks, after the structural tasks, so its targets guide the cuts below.

**Absorbed**:

- "I should learn from the sizes of pstack skills": size limits.

- "Understand if we should inject the skills descriptions": description budget.

- "I should count the number of words the entire pstack have": the word count comparison.

- "Pstack is a real benchmark": the eight-question study.

**Source notes**:

```text
I should count the number of words the entire pstack have, considering agents and skills and the things it inserts on a harness, then compare it to mine: excluding my flowchart.md files, including agents and skills and their bundled .md files (references etc, script files does not count). Could we decrease it using its no-prose and such? What is a good target of lines/words/instructions per skill? And what is a good target for their bundled .md files?

Understand if we should inject the skills descriptions into context or not. If not, maybe the skill name is important to be more explicit; OR, we need to budget even more the skills descriptions, so injecting them does not hurt us (like 128 instead 250)

I should learn from the sizes of pstack skills and playbooks, and apply those limits to my own skills

Pstack is a real benchmark of something that works in terms of prose with many different AI providers and models, so we should research it and learn from it: 1.) Extract from all these pstack .md files the hidden instructions, note them and their why (if any); 2.) Compare pstack instruction load with my harness. Could we simplify code, test, doc, commit, debug standards instruction load? Could we make the same with less skills? Should we make much more skills not invocable by LLM to avoid bloating the context? Could we decrease the number of prose in workflow/action skills by leveraging state files and code? 3.) Could we simplify how we verify our harness? Are all tests testing the right thing, and the only thing that it should? Are they testing behavior or implementation (becoming a burden)? Does all tests pass the rules "change behavior makes it red, change only implementation keeps it green"? 4.) when should I add a new agent specialist over using general-purpose? 5.) Should we cap principles* .md to 21 or 32 (Fibonacci or next power of 2)? 6.) Should .md files be written like a human did, for tired engineers to read? Can we make it without losing quality? 7.) Are my hooks doing proper work and serving as a good example for new ones? Or should we simplify it cut some? Rename or refactor maybe? 8.) Does pstack have an analogous to quality-gate on it? Or it focus solely on reviewing it works? Should I stop looking at code entirely? 
```

### 33. [Spike] Weigh rebuilding the harness on pstack as a base

**Description**: Compare reaching Bruno's stack by starting from pstack and moving harness pieces into it against keeping and trimming the current harness.

**Why**: Bruno is concerned the harness is over-engineered and wants to know what a rebuild would gain and lose.

**Done when**: A spike report lists what a pstack-based rebuild would gain and lose, with a keep-or-rebuild recommendation Bruno accepts or rejects.

**Rank**: Right after the benchmark spike, whose word counts and answers feed it.

**Absorbed**:

- "I'm wondering if it would be easier to reach \"my stack\" starting with pstack": the rebuild option.

**Source notes**:

```text
I'm wondering if it would be easier to reach "my stack" starting with pstack as a base, then moving things from my harness into it. I would like to understand what I would gain and lose. I'm concerned my current harness might be over-engineered
```

### 34. [Harness][Recommended] Research the web to improve skill-standards, agent-standards and agents-md-standards

**Description**: Search first-hand sources for current practice on writing skills, agents and AGENTS.md files, then propose changes to the three standards.

**Why**: The standards should follow what works now, not only what the harness grew into.

**Done when**: Each standard has a list of researched changes with sources, and Bruno has accepted or rejected each one.

**Rank**: After the benchmark spike, so the research can test its size targets.

**Absorbed**:

- "Web search to improve my skill, agent and agents-md-standards": research for the standards.

- "I should learn from the sizes of pstack skills": the size limits skill-standards should adopt.

**Source notes**:

```text
I should learn from the sizes of pstack skills and playbooks, and apply those limits to my own skills

Web search to improve my skill, agent and agents-md-standards
```

### 35. [Harness][Important] Report an eval of pstack no-prose and a safe-removal audit on a sample, then apply the agreed cuts

**Description**: Run pstack's no-prose, its eval playbook and a Claude Code skill that finds safely removable pieces on a sample of skills and prose, plus a Codex equivalent if one exists. Measure what each removes and whether Claude Code and Codex still work with Sonnet and Sol at medium effort.

**Why**: Bruno wants the harness smaller, but a cut must not break either client.

**Done when**: An experiment report gives words removed and behavior kept for the sample, Bruno approves the rollout, and the agreed cuts land with both clients still working.

**Rank**: After the benchmark spike and standards research.

**Absorbed**:

- "pstack no-prose seems like a good audition tool": no-prose and the eval playbook.

- "Together with the no-prose project": the safe-removal audit.

**Source notes**:

```text
Together with the no-prose project, we should also use that claude code skill that audits what can be safely be removed for us. If codex has a similar one, run it too. We must just ensure on those that removing that keep things working smoothly in both claude code and codex, considering sonnet/sol medium effort.

pstack no-prose seems like a good audition tool. pstack eval playbook seems promising too, not only for skills, but any prose
```

### 36. [Harness][Recommended] Review and simplify every script and hook one by one

**Description**: Walk Bruno through each harness script and hook, one at a time, and change what he points out.

**Why**: Bruno wants to understand his whole harness and remove complexity he doesn't need.

**Done when**: Every script and hook has been reviewed with Bruno, and each change he asked for has landed.

**Rank**: After the no-prose cuts, so the review covers what remains.

**Absorbed**:

- "Understand and simplify all my scripts and hooks": a one-by-one review.

- "Pstack is a real benchmark": question 7, whether the hooks do proper work and set a good example.

**Source notes**:

```text
Pstack is a real benchmark of something that works in terms of prose with many different AI providers and models, so we should research it and learn from it: 1.) Extract from all these pstack .md files the hidden instructions, note them and their why (if any); 2.) Compare pstack instruction load with my harness. Could we simplify code, test, doc, commit, debug standards instruction load? Could we make the same with less skills? Should we make much more skills not invocable by LLM to avoid bloating the context? Could we decrease the number of prose in workflow/action skills by leveraging state files and code? 3.) Could we simplify how we verify our harness? Are all tests testing the right thing, and the only thing that it should? Are they testing behavior or implementation (becoming a burden)? Does all tests pass the rules "change behavior makes it red, change only implementation keeps it green"? 4.) when should I add a new agent specialist over using general-purpose? 5.) Should we cap principles* .md to 21 or 32 (Fibonacci or next power of 2)? 6.) Should .md files be written like a human did, for tired engineers to read? Can we make it without losing quality? 7.) Are my hooks doing proper work and serving as a good example for new ones? Or should we simplify it cut some? Rename or refactor maybe? 8.) Does pstack have an analogous to quality-gate on it? Or it focus solely on reviewing it works? Should I stop looking at code entirely? 

Understand and simplify all my scripts and hooks. Changes if I point somethings. One by one.
```

### 37. [Harness][Recommended] Teach unslop to write for a tired engineer

**Description**: Add the tired-engineer mindset to unslop: write so a tired engineer can read and act on the text quickly.

**Why**: Bruno wants the harness prose to read as if a human wrote it for tired engineers.

**Done when**: unslop states the tired-engineer mindset, and a rewrite of one sample file shows the change.

**Rank**: Last of the harness-size tasks; independent of the others.

**Absorbed**:

- "Unslop skill should probably have this mindset": the tired-engineer style.

- "Pstack is a real benchmark": question 6, whether .md files can read as human-written without losing quality.

**Source notes**:

```text
Pstack is a real benchmark of something that works in terms of prose with many different AI providers and models, so we should research it and learn from it: 1.) Extract from all these pstack .md files the hidden instructions, note them and their why (if any); 2.) Compare pstack instruction load with my harness. Could we simplify code, test, doc, commit, debug standards instruction load? Could we make the same with less skills? Should we make much more skills not invocable by LLM to avoid bloating the context? Could we decrease the number of prose in workflow/action skills by leveraging state files and code? 3.) Could we simplify how we verify our harness? Are all tests testing the right thing, and the only thing that it should? Are they testing behavior or implementation (becoming a burden)? Does all tests pass the rules "change behavior makes it red, change only implementation keeps it green"? 4.) when should I add a new agent specialist over using general-purpose? 5.) Should we cap principles* .md to 21 or 32 (Fibonacci or next power of 2)? 6.) Should .md files be written like a human did, for tired engineers to read? Can we make it without losing quality? 7.) Are my hooks doing proper work and serving as a good example for new ones? Or should we simplify it cut some? Rename or refactor maybe? 8.) Does pstack have an analogous to quality-gate on it? Or it focus solely on reviewing it works? Should I stop looking at code entirely? 

Unslop skill should probably have this mindset of writing for a tired engineer
```

### 38. [Scout][Recommended] Map every pstack playbook to a harness workflow

**Description**: List every playbook in pstack's poteto-mode and name the harness workflow that covers it, or mark it as missing.

**Why**: Bruno doesn't know whether his harness covers all of pstack's playbooks, and the map guides the absorb tasks below.

**Done when**: A table maps each playbook to a harness workflow, a backlog task or a recorded rejection.

**Rank**: Before the playbook absorb tasks, which it checks for gaps.

**Absorbed**:

- "Do I have a workflow/skill for ALL playbooks": a playbook coverage map.

- "Pstack hillclimb playbook": the hillclimb playbook's row in the map.

- "pstack sharpen and recall skill": rows for sharpen and recall in the map.

- "pstack no-prose seems like a good audition tool": rows for no-prose and the eval playbook in the map.

**Source notes**:

```text
Do I have a workflow/skill for ALL playbooks of pstack, poteto-mode?

Pstack hillclimb playbook seems useful too. Understand what it does, and how we should absorb it

pstack sharpen and recall skill seems useful too

pstack no-prose seems like a good audition tool. pstack eval playbook seems promising too, not only for skills, but any prose
```

### 39. [Harness][Recommended] Absorb pstack's multi-phase plan playbook into implement

**Description**: Compare pstack's multi-phase, multi-PR playbook with how implement stacks PRs, and absorb what implement lacks.

**Why**: Bruno expects implement can take over the multi-phase flow instead of adding a new skill.

**Done when**: implement covers each useful piece of the playbook, and a short note lists what was rejected and why.

**Rank**: After the shrink task, so new pieces follow the smaller style. The delivery playbook tasks below follow in this order.

**Absorbed**:

- "The multi phased, multi PR": implement.

**Source notes**:

```text
The multi phased, multi PR can probably be absorbed into my own implement skill: https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/multi-phase-plan.md
```

### 40. [Harness][Recommended] Absorb pstack's create PR playbook into create-pr

**Description**: Compare create-pr with pstack's create PR playbook and absorb what create-pr lacks.

**Why**: Bruno suspects the playbook has practices create-pr misses.

**Done when**: create-pr covers each useful piece of the playbook, and a short note lists what was rejected and why.

**Rank**: After implement's multi-phase work, which calls create-pr.

**Absorbed**:

- "Check if we can absorb something from pstack create PR playbook": create-pr.

**Source notes**:

```text
Check if we can absorb something from pstack create PR playbook
```

### 41. [Harness][Recommended] Rename watch-pr to babysit-pr and absorb pstack's babysit playbook

**Description**: Rename watch-pr to babysit-pr and rework it with pstack's babysit playbook.

**Why**: watch-pr is one of Bruno's weakest and newest workflow skills.

**Done when**: babysit-pr replaces watch-pr everywhere, and it covers each useful piece of the babysit playbook.

**Rank**: After create-pr, since babysitting starts once a PR exists.

**Absorbed**:

- "I probably should rename watch-pr to babysit-pr": rename and absorb babysit.

**Source notes**:

```text
I probably should rename watch-pr to babysit-pr. This is one of the weakest, most recent workflow skills I created, so I probably have a lot to absorb from pstack babysit playbook
```

### 42. [Harness][Recommended] Build a ship skill from pstack's shipping playbook

**Description**: Add a ship workflow based on pstack's shipping playbook.

**Why**: Bruno's harness has no ship workflow.

**Done when**: A ship skill exists, and Bruno has run it once on a real change.

**Rank**: After babysit-pr, which shipping builds on.

**Absorbed**:

- "My harness does not have a \"ship\" workflow": a ship skill.

**Source notes**:

```text
My harness does not have a "ship" workflow skills. We should absorb that from pstack shipping playbook
```

### 43. [Harness][Recommended] Strengthen away mode with pstack's autonomous run and pause safely playbooks

**Description**: Rework away mode with pstack's autonomous run playbook and add a safe pause based on its pause safely playbook.

Use the auto-mode audit from task "Design human escalation": for each skill with an auto mode, away mode must know when it asks Bruno, what it does if nobody answers and which other work it can safely continue.

**Why**: Bruno's away mode is still basic.

**Done when**: Away mode covers each useful piece of both playbooks, can pause safely and resume, and follows each auto-mode skill's no-answer path.

**Rank**: After the ship skill, so unattended runs can reach a shipped change.

**Absorbed**:

- "My \"away-mode\" is pretty humble": the autonomous run playbook.

- "Pstack pause safely playbook": pause safely.

- "The playbooks \"autopilot-full\" and \"autopilot-stack\"": autopilot practices away mode can reuse.

- "Go through every skill with an auto mode": the no-answer path away mode must follow for each auto-mode skill.

**Source notes**:

```text
Pstack pause safely playbook seems also useful 

My "away-mode" is pretty humble right now. We should probably learn and absorb from pstack autonomous run playbook

The playbooks "autopilot-full" and "autopilot-stack"

Go through every skill with an auto mode. When does it ask me for help, what happens if I don't answer, and can it keep working on anything else safely?
```

### 44. [Harness][Recommended] Absorb pstack's autopilot playbooks and self-starting overnight loops

**Description**: Absorb pstack's autopilot-full and autopilot-stack playbooks and its advice to let loops start themselves overnight.

**Why**: These are the next steps toward a software factory.

**Done when**: Each playbook and practice is absorbed or rejected with a reason, and one loop starts itself overnight.

**Rank**: After away mode, which these loops build on.

**Absorbed**:

- "The playbooks \"autopilot-full\" and \"autopilot-stack\"": autopilot playbooks.

- "This seems useful good practices for reaching a software factory": self-starting loops.

**Source notes**:

```text
This seems useful good practices for reaching a software factory: https://github.com/cursor/plugins/blob/main/pstack/docs/guide/07-overnight.md#let-loops-start-themselves

The playbooks "autopilot-full" and "autopilot-stack"
```

### 45. [Harness][Recommended] Brainstorm how improve-from-user absorbs pstack's correct and reflect

**Description**: Extend improve-from-user with pstack's correct skill and a reflect step. Reflect reads a few transcripts and turns repeated failures into tools, skills or checks, covering the harness's own failures as well as Bruno's corrections. A short design decides whether reflect stays inside improve-from-user.

Start with an eval of the corrections made so far. For each harness change made after one of Bruno's corrections, replay the same prompts on the version before and after the change and compare the results.

- Record the prompts, revision, client version, model and effort, and replay masked records offline where possible.

- Hide the expected answer from the workers. Independent reviewers judge each pair with the same rules: positives, negatives, gains, regressions, time and quality.

- For each change left out, record the reason.

- Stop when a trace is incomplete or the next run would exceed the approved token or spending limit.

**Why**: Bruno wants a self-improving harness, and improve-from-user already owns corrections. He can't yet tell whether correcting the harness actually prevents the same mistake.

**Done when**: A committed eval report says, for each correction-driven change, whether the repeat mistake stopped, plus regressions and time. improve-from-user applies pstack's correct practices and can reflect over transcripts, or a design note explains why reflect needs its own skill.

**Rank**: After the delivery playbooks. The self-improvement tasks below follow in this order.

**Absorbed**:

- "We should have a skill like improve-from-user": reflect and its design question.

- "Continuous improvement: Self-improving harness": the self-improving goal this task serves.

- "Pstack correct skill": correct.

- "Did the changes we made after my corrections actually stop the same mistakes": the before-and-after replay eval that starts this task.

**Source notes**:

```text
Pstack correct skill is actually more useful than I initially though, let's absorb it

We should have a skill like improve-from-user that read a few transcripts and turned the repeated failures into tools, skills, or checks. Not only the things I pointed, but of the harness itself. Not sure we need a new skill, like pstack reflect. Let's think about this design

Continuous improvement: Self-improving harness and hillclimb pstack

Did the changes we made after my corrections actually stop the same mistakes from happening again? Replay the same prompts before and after each change and compare the results.
```

### 46. [Harness][Recommended] Brainstorm a self-improving harness from pstack's hillclimb playbook

**Description**: Learn what pstack's hillclimb playbook does and how a continuous improvement loop would fit the harness.

**Why**: Bruno wants the harness to keep improving itself.

**Done when**: A brainstorm decides whether and how to absorb hillclimb, and each adoption becomes a backlog task.

**Rank**: After improve-from-user, which the loop would call.

**Absorbed**:

- "Continuous improvement: Self-improving harness": hillclimb.

- "Pstack hillclimb playbook": hillclimb.

**Source notes**:

```text
Pstack hillclimb playbook seems useful too. Understand what it does, and how we should absorb it

Continuous improvement: Self-improving harness and hillclimb pstack
```

### 47. [Harness][Recommended] Build an investigate skill from pstack's investigation playbook

**Description**: Add an investigate skill, based on pstack's investigation playbook, that changes no code. It reuses debug-standards instead of restating its rules.

**Why**: Bruno has no read-only investigation workflow.

**Done when**: An investigate skill exists, changes no code, links debug-standards for its rules, and Bruno has run it once on a real question.

**Rank**: After the hillclimb brainstorm.

**Absorbed**:

- "We probably should have a $investigate skill": investigate.

**Source notes**:

```text
We probably should have a $investigate skill based on pstack investigation playbook, which changes no code 
```

### 48. [Spike] Evaluate pstack's sharpen and recall skills

**Description**: Learn what pstack's sharpen and recall skills do and where they would fit in the harness.

**Why**: Bruno thinks both look useful.

**Done when**: A spike report gives each skill an adopt-or-reject decision with a destination, and each adoption becomes a backlog task.

**Rank**: After investigate.

**Absorbed**:

- "pstack sharpen and recall skill": sharpen and recall.

**Source notes**:

```text
pstack sharpen and recall skill seems useful too
```

### 49. [Spike] Learn pstack's statechart concepts and trial it on a real repo

**Description**: Teach Bruno each concept pstack's statechart mentions, including information hierarchy and progressive disclosure. Then trial the statechart skill on a repo he knows, such as this harness or integrator, and decide whether to absorb it.

**Why**: The statechart uses many ideas Bruno doesn't know yet.

**Done when**: Bruno has been taught each concept, the trial is reported, and an absorb-or-reject decision is recorded.

**Rank**: After the sharpen and recall spike.

**Absorbed**:

- "Pstack statechart mentions lots of thing": learn and trial statechart.

**Source notes**:

```text
Pstack statechart mentions lots of thing I don't know. Help me learn about each one of those, information hierarchy and progressive disclosure. Then, help me test using the statechart skill on a real repo I know, maybe my own harness, or integrator. Then, we decide if we absorb it or not
```

### 50. [Harness][Recommended] Revise audit-session with progressive disclosure, tuned together with Bruno

**Description**: audit-session already implements the time-breakdown exercise: it reads the transcript, breaks down time, and finds bottlenecks and optimizations, as in BUD from Cracking the Coding Interview. Revise it with progressive disclosure, so SKILL.md keeps the workflow and details move to linked references. Then tune it in sessions with Bruno.

**Why**: Bruno says the exercise works great and wants to keep improving it by hand.

**Done when**: audit-session loads its details only when a step needs them, and Bruno has tuned it in at least one revision session.

**Rank**: Last of the self-improvement tasks, since it refines a working skill rather than absorbing pstack.

**Absorbed**:

- "The exercise of catching up what AI was doing": the exercise audit-session already implements, now to revise.

**Source notes**:

```text
The exercise of catching up what AI was doing, extracting time breakdown from the transcript, identifying bottlenecks and optmizations are actually (BUD from cracking the code interview) WORKING GREAT. We should improve this process, probably creating a new skill from it so I can reuse it manually from now on
```

### 51. [Harness][Important] Model projects, milestones and issue trackers

**Description**: Add projects and milestones to the harness and link them to tasks, PRs, PR stacks and issue trackers. Include a project grouping for BACKLOG.md, so stages that have no value alone stay together, as in the PBT eval.

**Why**: Bruno works at project and milestone levels as a staff engineer and hobbyist.

**Done when**: The harness can drill between project, milestone, task and PR, and issue-tracker tasks have an agreed format.

**Rank**: After the spec and plan overhaul, which defines what maps to trackers.

**Absorbed**:

- "Since the plan is ephemeral": what issue-tracker tasks store.

- "CRITICAL: I should probably add to my harness the idea of projects and milestones": the model.

- "Spec and plan is still not good": how spec-plan pairs map to projects, milestones, PRs, PR stacks and Jira, Linear or GitHub projects.

- "We must revisit all tasks types and templates": tasks that don't fit trackers.

**Source notes**:

```text
Spec and plan is still not good. We should focus in having one good example of each. It's format, when they should split it too big, what are the relationship with projects, milestones, spec-plan pairs, PRs and PR stack, and issue trackers (for at least how to map them into Jira, linear and GitHub projects).

CRITICAL: I should probably add to my harness the idea of projects and milestones, and understand how these link between themselves, and tasks and PRs and PR stacks. And also issue-trackers, of course. Being able to discuss project-level, milestone-level, and drilling up and down is very useful for me as staff engineer and hobbyist.

Since the plan is ephemeral and we don't care to reconcile it, and considering I have a skill to sync a plan into Linear (and issue trackers), what should I save in issue trackers' tasks? Which format? 
```

### 52. [Harness][Important] Research and rework the change risk tiers

**Description**: Rework the risk tier view with research, industry averages and an interview.

**Why**: Bruno marked the current tiers CRITICAL to fix.

**Done when**: rate-change-risk uses researched criteria Bruno approved.

**Rank**: After the review work that uses tiers.

**Absorbed**:

- "CRITICAL: We need to tweak the change risk tier": research and interview.

- "We should enhance the risk tier bar": the industry benchmark.

**Source notes**:

```text
We should enhance the risk tier bar based on research and industry top professionals average

CRITICAL: We need to tweak the change risk tier view an interview and research
```

### 53. [Harness][Recommended] Design human escalation

**Description**: Decide which findings and events escalate to Bruno across the harness.

Start by auditing every skill with an auto mode, including actions that other actions trigger. For each automatic action, record what triggers it, when the agent asks Bruno or stops, what happens if nobody answers and whether it can safely keep working on anything else. Note any conflicting instructions.

**Why**: Escalation is still undefined.

**Done when**: The audit is committed, every automatic action has a documented authority limit and a safe no-answer path, and an escalation rule exists that the skills follow.

**Rank**: After risk tiers, which feed escalation.

**Absorbed**:

- "I still need to deep how human escalation will work": the design gap.

- "Which findings should be escalated to me?": the finding rule.

- "Go through every skill with an auto mode": the auto-mode audit that starts this task.

**Source notes**:

```text
Which findings should be escalated to me? We should brainstorm human escalation as a whole in my harness

I still need to deep how human escalation will work in my entire harness

Go through every skill with an auto mode. When does it ask me for help, what happens if I don't answer, and can it keep working on anything else safely?
```

### 54. [Harness][Important] Brainstorm an automatic way to note, rank and batch scouts and pre-existing issues

**Description**: Design an automatic way to note, rank and batch scouts and pre-existing issues.

**Why**: Judging each one by hand isn't working.

**Done when**: Scouts are captured, ranked and batched without per-item judgment.

**Rank**: After human escalation, which decides what still reaches Bruno.

**Absorbed**:

- "Critical: I probably should brainstorm an enhanced": the design question.

- "This one pstack listed pitfall": drop unproven findings before they reach the scout pile.

**Source notes**:

```text
This one pstack listed pitfall is also something I would like to ensure we don't do too:
> Accepting every review comment. Bots and humans both file real catches and noise in one list. /interrogate keeps only the findings a rerun proves and lists what it dropped and why, and you can override either way.

Critical: I probably should brainstorm an enhanced, more automatic and scalable way of handling Scouts and Pre-Existing issues during AI usage. Manually judging them isn't working well. We probably should note, rank and batch? How?
```

### 55. [Harness][Recommended] Brainstorm where a metrics summary table should appear

**Description**: Brainstorm a summary table of which metrics ran or were skipped in metrics-review, quality-gate and code-review-guide runs, and where it belongs, such as the local verdict file.

**Why**: Bruno can't tell what ran.

**Done when**: The table's content and location are agreed for each of the three workflows, and the build becomes a backlog task.

**Rank**: After the review legs that add metrics.

**Absorbed**:

- "I should see a table of metrics measured": the table and its location.

**Source notes**:

```text
I should see a table of metrics measured in metrics-review and quality-gate runs somehow, to understand what was run or not, like a summary. That should probably appear locally, in the verdict file I guess, I don't know. Not sure if it should appear in code-review-guide when I run pr-review in other people code to. Probably. Let's brainstorm this.
```

### 56. [Harness][Recommended] Keep the harness vendor-agnostic and pick a repo name

**Description**: Record that the harness must work with any agent CLI and company, including personal projects, and choose a new repo name.

**Why**: Bruno uses Claude and Codex and expects Grok CLI and OpenCode later.

**Done when**: The vendor and company rule is recorded, and a name is chosen from alternatives with rationale and trade-offs.

**Rank**: Late, because it renames and records more than it changes.

**Absorbed**:

- "Should I rename the repo ai-harness": the rename.

- "All my stack should be vendor Agnostic": the rule and where to save it.

- "I'm curious about how would we do something similar": the company-agnostic rule, covering company stacks and personal projects such as the game.

- "What's the best name for the repo ai-harness?": alternatives with trade-offs.

- "I probably need a skill manager tool": whether a skill manager keeps the harness portable across agent CLIs.

**Source notes**:

```text
What's the best name for the repo ai-harness? Maybe agents-stack? Let me see some alternatives and their rationale and trade-offs

I'm curious about how would we do something similar to it, https://github.com/cursor/plugins/blob/main/pstack/automations/benny/README.md, given I work in Claude code and codex, not cursor. How would that work? Should we? Does that varies from company to company? My harness should be company Agnostic, and work for personal projects too (like my game). How does that work with company specific tasks and stack? 

All my stack should be vendor Agnostic. I already work with both Claude and codex, but I foresee at some point working with grok cli and open code too. we need to save this info in the proper place

Should I rename the repo ai-harness at something like agents-stack or better?

I probably need a skill manager tool: vercel-labs/skills. Let's integrate that, and brainstorm why and how it is going to integrate with my personal skills, agents and hooks
```

### 57. [Spike] Research benny-style automations for Claude Code and Codex

**Description**: Learn what pstack's benny automation does and how a similar automation would run from Claude Code and Codex instead of Cursor. Cover how it varies between companies and personal projects.

**Why**: Bruno wants to know whether automations like benny fit his harness outside Cursor.

**Done when**: A spike report answers whether to build one, how it would work in each client, and how company-specific tasks and stacks fit.

**Rank**: After the vendor-agnostic rule, which constrains the answer.

**Absorbed**:

- "I'm curious about how would we do something similar": the automation questions.

**Source notes**:

```text
I'm curious about how would we do something similar to it, https://github.com/cursor/plugins/blob/main/pstack/automations/benny/README.md, given I work in Claude code and codex, not cursor. How would that work? Should we? Does that varies from company to company? My harness should be company Agnostic, and work for personal projects too (like my game). How does that work with company specific tasks and stack? 
```

### 58. [Spike] Brainstorm integrating vercel-labs/skills as a skill manager

**Description**: Brainstorm why and how vercel-labs/skills would manage Bruno's personal skills, agents and hooks alongside install.sh.

**Why**: A skill manager could change how Bruno installs and updates skills.

**Done when**: A report gives an adopt-or-reject decision with trade-offs, and an adoption becomes a backlog task.

**Rank**: Late, because it is optional tooling.

**Absorbed**:

- "I probably need a skill manager tool": vercel-labs/skills.

**Source notes**:

```text
I probably need a skill manager tool: vercel-labs/skills. Let's integrate that, and brainstorm why and how it is going to integrate with my personal skills, agents and hooks
```

### 59. [Spike] Decide whether to adopt an agentic development environment

**Description**: Learn what an agentic development environment (ADE) offers, check whether Lauren Tan uses one, and weigh it against Bruno's terminal setup.

**Why**: An ADE could change how Bruno runs agents day to day.

**Done when**: A report gives the trade-offs and rationale with an adopt-or-reject decision, and an adoption becomes a backlog task.

**Rank**: Late, after the skill manager spike, because it is optional tooling.

**Absorbed**:

- "Should I adopt an ADE?": the ADE question.

**Source notes**:

```text
Should I adopt an ADE? Why? Trade-offs e rationale. Lauren Tan uses one?
```

### 60. [Harness][Recommended] Build a user-invoked absorb skill

**Description**: Build an absorb skill Bruno triggers himself. It offers to teach the topic first with information hierarchy and progressive disclosure, researches prior art in reliable sources, then checks the harness deeply and says what to absorb and what not, with rationale. All output is unslopped and written for a tired engineer.

**Why**: Bruno absorbs outside ideas often and wants a repeatable method.

**Done when**: The absorb skill exists and Bruno has run it once on a real topic.

**Rank**: Late, after many manual absorptions show the pattern.

**Absorbed**:

- "I probably should create an \"absorb\" skill": the skill.

- "Unslop skill should probably have this mindset": the tired-engineer writing the skill's output must follow.

**Source notes**:

```text
Unslop skill should probably have this mindset of writing for a tired engineer

I probably should create an "absorb" skill for me, that I trigger by myself. It would ask if I wanna to be taught about it first, using information hierarchy and progressive disclosure. Then, check other prior art in the topic, by researching reliable sources. Then it would check my harness deeply to see what is already there, and what we could/should/must absorb and what we shouldn't, with proper rationale. All unsloped and written as for a tired engineer
```

### 61. [Task] Link Bruno's reference skills and channels in the repo

**Description**: Add a references page that links pstack, gstack, Matt's skills, HumanLayer's skills and the YouTube channels Bruno uses.

**Why**: Bruno wants to find these sources again and show them to younger engineers.

**Done when**: The repo has one references page with every listed source linked.

**Rank**: After the absorb skill, which can cite the page.

**Absorbed**:

- "I should link the pstack, gstack, Matt skills": the references list.

**Source notes**:

```text
I should link the pstack, gstack, Matt skills and humanlayer skills links in the repo, as other YouTube channels that I have been using our watching, as references that I can more commonly refer, or remember later when presenting to younger engineers
```

### 62. [Reminder] Copy the pre-AI Google Keep practices into backlog-notes.txt

**Description**: Bruno copies the good practices he noted in Google Keep before AI into the backlog-notes.txt inbox, so a /backlog run turns them into tasks. The backlog skill does not integrate with Google Keep.

**Why**: Bruno's earlier practices still apply and should guide the agents.

**Done when**: Every pre-AI Google Keep practice sits in the inbox, ready for /backlog.

**Rank**: After the references page; independent of the other tasks.

**Absorbed**:

- "I should encode the good practices I noted in gkeep": the practices to copy into the inbox.

**Source notes**:

```text
I should encode the good practices I noted in gkeep pre-ai
```

### 63. [Task] Run brainstorm-why on reading specs and plans on a phone

**Description**: Run brainstorm-why to settle what problem phone reading solves and what it is worth, before choosing any solution.

**Why**: Bruno can't keep his notebook at hand all the time, but the real need is not yet settled.

**Done when**: brainstorm-why agrees on the problem and its value, and either a solution task joins the backlog or the idea is dropped with a reason.

**Rank**: Late, a convenience.

**Absorbed**:

- "Being able to read spec and plan on my cellphone": the goal.

**Source notes**:

```text
Being able to read spec and plan on my cellphone would be useful. Being with my notebook all the time is impossible or cumbersome 
```

### 64. [Side][Nit] Brainstorm the Dota 2 patch notes skill

**Description**: Brainstorm the Dota 2 changelog skill further so Bruno uses it.

**Why**: It exists but goes unused.

**Done when**: Bruno decides how to use or remove it.

**Rank**: Last, a hobby item.

**Absorbed**:

- "The dota2 changelog / patch notes skill": the brainstorm.

**Source notes**:

```text
The dota2 changelog / patch notes skill should be brainstormed further to be used
```

