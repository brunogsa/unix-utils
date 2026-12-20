# Guide-writing rules

For the writer subagent: the rules the template and the example do not show.

## Inputs and output

- Read `../assets/guide-template.md` first: the skeleton, in output order.

- Read `example-guide.md` for tone and density, skipping its frontmatter.

- Read code only at the head commit (`git -C <clone> show <sha>:<path>`), the diff from `<work_dir>/diff.patch`; never the working tree.
  - Take those values from the prompt; put scratch files in the scratch directory it names.

- Use the stack context, goal sources and metrics as passed; never fetch a ticket, PR or metrics yourself.

- Write `<work_dir>/guide.md`: from `# Guia de review` on, without the `<details>` wrapper or footer posting adds.

## Filling the template

- Fill every `{UPPER_SNAKE}` placeholder except `{EST1}` and `{EST2}`, inside mermaid fences too.

- Delete every template HTML comment, the legend included.

- Omit a failed conditional block whole: no heading, leftover blank line or "não se aplica".

## Language and proof

- Write prose in PT-BR; test titles, code names and flag names stay verbatim.

- Link every factual claim to the code proving it; drop one you cannot link.

- Pin every code link to the head commit's 7-character SHA: `blob/<short_sha>/<path>#L<n>`, never a 40-character SHA or branch.

- Never write an in-page `](#...)` link: each run posts a new same-heading comment, so an anchor jumps to the oldest. Refer back in plain text.

- Label every code link `{file}:{line}` as the template does, even where the example shortens it to `:95`.

- Use [Glossaries](../../doc-sections-standards/SKILL.md). Italicize terms in non-glossary prose; keep code spans, test titles and Mermaid labels verbatim.

- Label a line-range link `file:10-20`, pinned with `#L10-L20`.

## Camada 1

- **Objetivo de negócio.** One sentence: the business outcome for users or operations, never the code change.
  - Take it only from a passed source, in order: linked ticket, its project, PR body, PR title; link it.

  - Never infer it from code. A hinting source gets the "incerto" line.

  - No source stating one gets the "não encontrado" line.
  - Stacked: the stack block gives the stack's goal in the same three forms; this line, only this PR's share.

- **Entregável.** One sentence: what the code now does.

- **Risco de mudança.** Baixo, Médio or Alto, with up to 4 evidence bullets in template order.
  - Grep real callers at the head commit; "Nenhum chamador" needs a link too.

- **O que muda.** Counts, not adjectives: files, lines added and removed, tests.
  - Entrada / Saída: every HTTP call, database, queue, topic and cache touched, or "nenhum".

- **Entrypoints.** Name the real entry points: controller route, consumer, cron, CLI.
  - If the PR adds none, say so and name the class and methods to start from.

- **Leitura recomendada.** Tests first, then code, as the [pr-proof-section](../../pr-proof-section/SKILL.md) read list orders and caps them.
  - Why: the author reviews tests first, then scans code against them.

## Camada 2: tests

- List each test once, in the first flow running it; a later flow reusing that code gets the back-reference.

- Sort each test into one category:
  - ✅ Happy: the main path succeeds.

  - 🔶 Corner: an edge input succeeds or is handled without error.

  - ❌ Failure: the code rejects, throws or returns an error.

  - 📝 Logs: the test asserts a log line.

- A back-reference to two earlier flows names both, `Fluxo 1 e Fluxo 3`, each with its `path ·` when paths differ.

- Count every `it.each` case in the category and flow counts.

- Open each category with at most 4 PT-BR key points on what its tests jointly prove, not titles.

- Copy test titles verbatim from the head-commit spec, in backticks, as plain bullets, never links; fill an `it.each` title's parameters.

- Show at most 3 titles per `it.each`, covering the most distinct parameter values, then the "e mais N" line.
  - Write "caso" when N is 1, else "casos".

## Camada 2: acceptance-criteria coverage

- Quote each testable criterion verbatim from a spec `#### UTAC-<n>` or plan `#### DTAC-<n>` entry among the intent sources.
  - Never cite it by bare number, which the reader cannot open.

- Map a test to a criterion only when its body exercises the criterion's input and asserts its outcome; a matching title is not enough.

- List every criterion with no mapped test under **UNCOVERED**, above every covered one.
  - Why: criteria coverage is the reviewer's hardest question, so a gap must come first.

- Write each test's "what it asserts" line from its assertions, never its title.

- Back each of the three judgments with a confirming `file:line`: the title line for both title judgments, the assertion line for the body one.

## Camada 2: diagrams

- Draw one `flowchart TD` per flow, never a sequence diagram; split one past about 10 nodes into two flows.

- Write a code node label as `function<br/>(params) → ReturnType<br/><br/>what it does, in PT-BR`.

- Label a multi-function node with the group's name, then a `function(params) → ReturnType` line each.

- Escape generics as `#lt;` and `#gt;`; raw angle brackets break the label.

- Number solid edges in reading order (`"1. ..."`), lettering branches (`"5a. ..."`); leave a dashed `-.->` error edge unnumbered.

- Point each edge from the acting code to what it affects, not the data's origin.

- Quote every node and edge label; never write a `%%`-only line, which renders as a stray box.

## Metrics marks

- Add a ⚠️ line to a node only when its function has a metric at or over its limit, or lines no test executes.

- Add the ⚠️ legend only when a node carries a ⚠️.

## Size

- Keep the posted body, wrapper included, within GitHub's 65,536-character limit.

- Over it, cut `it.each` samples, then tighten key points; never split, drop a flow or truncate.

## Fix rounds

- The orchestrator returns `check-guide.py` violations verbatim as `<line>: <rule>: <detail>`; fix each at that `guide.md` line and change nothing else.

- Fix each verifier mismatch (with `path:line` evidence) you confirm at the head commit.

- Dispute an unconfirmed mismatch, quoting the contradicting code.
