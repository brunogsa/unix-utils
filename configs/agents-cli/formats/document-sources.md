# Sources in specs and plans

Each document must stand on its own. A reader with only that file must be able to understand the decisions, constraints, acceptance criteria and evidence without the conversation or a checkout.

Summarize each claim where it matters. Use one of these references for supporting detail.

- Link to a heading in the same document. Put detailed evidence, decisions and necessary excerpts under `# Appendix`.
- For a repository file, use a GitHub permalink like `https://github.com/OWNER/REPO/blob/FULL_COMMIT_SHA/path/to/file#L12-L18`. Use the full 40-character commit hash and the exact inclusive line range. For one line, repeat its number.
- For other sources, use a stable public URL that opens the cited material.

Verify the published revision, path and lines on GitHub. Check that the intended readers can open each source and that it supports the claim. A local commit or a plausible URL alone proves neither.

Never link to local paths, temporary files, uncommitted work, moving revisions or another session document. This includes images, reference definitions and links inside collapsed sections.

For unpublished material, include the relevant facts in the appendix and link there. Alternatively, cite the material after an authorized commit and publication. Omit secrets and private data. Flag any essential evidence you cannot include or verify.

File paths in commands and task file lists identify work. They may appear as code, but cannot substitute for a citation.

## Local interview record

Only local, untracked specs and plans may carry [interview briefs](interview-brief.md). Keep this history separate from the document's assertions and citations. Include independently approved decisions in the relevant public sections.

After review, end the appendix with the exact standalone heading `## Interview brief`. Include each relevant brief once in its own Markdown fence longer than any backtick run inside. Preserve the original text. Omit the section when there was no interview.

Reserve that heading and the historical headings `## Original solution brief` and `## Original problem brief` for this boundary. Everything from the first such line through EOF is private, even inside fences. Keep all later document edits above it.

Only text before the boundary may be published. Stop publication if the record lacks a valid boundary.
