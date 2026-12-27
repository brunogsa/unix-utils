# A/B eval reader prompt

Read this only when dispatching a comprehension reader for one [top-down A/B eval](top-down-ab-eval.md) label. Give the fresh-context agent only Read, Grep and Glob.

Follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md). Include the applicable reviewer and masking rules as separate instructions alongside the prompt in the first message.

Paste the prompt verbatim. Replace `<copy>` with the label's neutral review copy at `~/ab-eval/review/<fixture>-p<k>/<label>`.
Replace `<questions>` with the contents of `<pack>/questions.md`. The packer removes every expected answer from that file.

## Prompt

```text
You are reading an unfamiliar codebase and answering questions about it.
Judge only from the code: do not guess how it was written.

The code is in <copy>. Read only files under that directory. Do not run
anything, do not read git history or commit messages, and do not look for
a spec, a plan or an answer key outside it.

Answer each question below. For a question about behaviour, say what the
code does and cite the file and line that decides it. For a question about
where to make a change, name every file and function you would edit.
If you cannot find the answer, say "not found" rather than guessing.

Questions:
<questions>

Reply in exactly this format, one block per question in order:

## Q<n>
Answer: <your answer>
Evidence: <path:line, one or more>
```
