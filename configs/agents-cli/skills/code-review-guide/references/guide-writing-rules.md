# Guide-writing rules

Follow these rules alongside the template and example.

## Inputs and output

- Follow the order in `../assets/guide-template.md`.

- Read `example-guide.md` for tone and density, skipping its frontmatter.

- Read only code at the head commit (`git -C <clone> show <sha>:<path>`) and `<work_dir>/diff.patch`. Never read the working tree.
  - Use the prompt's values and scratch directory.

- Use supplied stack context, goal sources and metrics. Never fetch tickets, PRs or metrics yourself.

- Write `<work_dir>/guide.md` starting at `# Guia de review`. Posting adds the `<details>` wrapper and footer.

## Filling the template

- Fill every `{UPPER_SNAKE}` placeholder except `{EST1}` and `{EST2}`, including those in Mermaid diagrams.

- Delete all template HTML comments, including the legend.

- If a condition fails, omit the block, heading and blank line. Never write "não se aplica".

## Language and proof

- Write prose in PT-BR. Keep test titles, code names and flag names verbatim.

- Link each factual claim to the code proving it. Drop claims you cannot link.

- Use the head commit's 7-character SHA in every code link (`blob/<short_sha>/<path>#L<n>`). Never use a 40-character SHA or branch.

- Never use `](#...)` links. With repeated headings, they point to the oldest comment. Refer back in plain text.

- Label every code link `{file}:{line}` as the template does, even where the example shortens it to `:95`.

- Use [Glossaries](../../doc-sections-standards/SKILL.md). Italicize terms in prose outside the glossary. Keep code spans, test titles and Mermaid labels verbatim.

- Label a line range `file:10-20` and link to `#L10-L20`.

## Camada 1

- **Objetivo de negócio.** Describe the business outcome for users or operations in one sentence without implementation details.
  - Check the supplied ticket, project, PR body and PR title in order. Link the first applicable source.

  - Never infer the goal from code. Use the "incerto" line if a source only suggests the goal.

  - Use the "não encontrado" line if no source gives a goal.
  - For stacks, use the same three forms for the stack goal. Describe only this PR's contribution here.

- **Entregável.** Describe what the code does in one sentence.

- **Risco de mudança.** Use the [assessed label](../../rate-change-risk/SKILL.md) and up to four evidence bullets in template order. On `Unknown` show `Não avaliado` and explain the failure.
  - Use grep to find callers at the head commit. Even "Nenhum chamador" needs a link.

- **O que muda.** Count files, lines added and removed, and tests.
  - Under Entrada / Saída, list every HTTP call, database, queue, topic and cache touched, or write "nenhum".

- **Entrypoints.** Name every actual entry point, such as a controller route, consumer, cron job or CLI.
  - If the PR adds none, say so and name the class and methods to start from.

- **Leitura recomendada.** List tests before code, following [pr-proof-section](../../pr-proof-section/SKILL.md) for order and limits.
  - The author reviews tests first, then checks code against them.

## Camada 2: tests

- List each test once, in its first flow. Refer back when later flows reuse that code.

- Assign each test to one category.
  - ✅ Happy covers the main success path.

  - 🔶 Corner covers edge cases that succeed or are handled without error.

  - ❌ Failure covers rejections, exceptions and returned errors.

  - 📝 Logs requires an assertion about a log line.

- Name both earlier flows when citing two, as in `Fluxo 1 e Fluxo 3`. Include each `path ·` if paths differ.

- Count every `it.each` case in both the category and flow totals.

- Open each category with up to 4 PT-BR points summarizing what its tests prove together. Put titles afterward.

- Copy test titles verbatim from the spec at head. Use backticks and plain bullets, never links. Fill in `it.each` parameters.

- Show at most 3 titles per `it.each`, covering the most distinct parameter values, then the "e mais N" line.
  - Write "caso" when N is 1, else "casos".

## Camada 2: acceptance-criteria coverage

- Quote each testable criterion verbatim from the spec or plan among the intent sources. Follow the [TAC format](../../../formats/tac.md) to locate the entry.
  - Never cite it by bare number, which the reader cannot open.

- Map tests only when their bodies exercise the criterion's input and assert its outcome. Titles alone prove neither.

- List all criteria without a matching test under **UNCOVERED**, before covered criteria.
  - Gaps come first because coverage is hardest for reviewers to judge.

- Write each test's "what it asserts" line from its assertions, never its title.

- Cite `file:line` for all three judgments. Cite the title line for both title judgments and the assertion line for the test body.

## Camada 2: diagrams

- Use one `flowchart TD` per flow, never sequence diagrams. Split flows exceeding about 10 nodes in two.

- Write a code node label as `function<br/>(params) → ReturnType<br/><br/>what it does, in PT-BR`.

- For multiple functions, give the group name followed by one `function(params) → ReturnType` line per function.

- Escape generics with `#lt;` and `#gt;` because raw angle brackets break labels.

- Number solid edges in reading order (`"1. ..."`). Letter branches (`"5a. ..."`). Leave dashed `-.->` error edges unnumbered.

- Point each arrow from the code to what it affects. Never use the data's origin to set the direction.

- Quote every node and edge label. Never write `%%` alone on a line. It creates a stray box.

## Metrics marks

- Add a ⚠️ line to a node only when its function has a metric at or over its limit, or lines no test executes.

- Add the ⚠️ legend only when a node carries a ⚠️.

## Size

- Keep the posted body, wrapper included, within GitHub's 65,536-character limit.

- If the guide exceeds the limit, cut `it.each` samples, then tighten key points. Never split or truncate the guide or drop a flow.

## Fix rounds

- The caller relays `check-guide.py` violations verbatim as `<line>: <rule>: <detail>`. Fix only those violations at the reported `guide.md` lines.

- Check the verifier's `path:line` evidence at the head commit. Fix each mismatch you confirm.

- Dispute unconfirmed mismatches by quoting the code that contradicts them.
