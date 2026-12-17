# A/B eval reader prompt

Read this only when dispatching a comprehension reader for one label of the [top-down A/B eval](top-down-ab-eval.md). Dispatch a fresh-context agent with Read, Grep and Glob only. Paste the prompt below verbatim, replacing `<copy>` with the label's neutral review copy, `~/ab-eval/review/<fixture>-p<k>/<label>`, and `<questions>` with the contents of `<pack>/questions.md`, which the packer writes with every expected answer removed.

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
