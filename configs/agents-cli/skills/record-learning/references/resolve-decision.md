# Resolve a parsed mark

Return the decision, reason, decision maker, full answer and supporting evidence. Resolution is read-only.

Return unresolved if a ruling or required evidence is missing, or if the requested change or verification failed. The caller keeps the mark for retry.

### What each mark leads to

| Mark and what it says | Outcome line | Decided by |
|---|---|---|
| `[AI!]` selects the finding as written, applied and verified | `APPLIED (<sha>)` | developer |
| `AI!: <message>`, applied | `APPLIED (<sha>) - per the note: <message>` | developer |
| `AI: <note>` and the judge changes code | `APPLIED (<sha>)` | AI judge |
| `AI: <note>` says the finding is wrong, the judge verifies it | `INVALID (<why>)`, evidence directly below | AI judge |
| `AI: <note>` says the finding is wrong, the judge finds it right | `SKIPPED (<why the judge disagrees with the note>)`, evidence below | AI judge |
| `AI: <reason>` asks not to apply it, no later fix wanted | `SKIPPED (<reason>)` | developer |
| `AI: <note>` asks for the fix in a later change | `SKIPPED (deferred: <where it will be fixed>)`, the judge's evidence below | developer |
| `AI?: <question>`, answer changes nothing | `SKIPPED (<answer summary>)`, evidence below | AI judge |
| `AI?: <question>`, answer leads to a code change | `APPLIED (<sha>)` | AI judge |
| `AI?: <question>`, answer shows with evidence the finding is wrong | `INVALID (<answer summary>)`, evidence below | AI judge |
| `AI?: <question>` on a valid finding, the question rests on a wrong premise | `SKIPPED (<answer summary>)`, evidence below, never INVALID | AI judge |

- Return the judge's full answer alongside every `AI?` outcome. The caller writes it into the verdict.
  - [Why] The outcome summary omits the answer readers need as a reply and as teaching context.

- When the judge's evidence shows a finding marked `AI: <note>` for a later fix is wrong, write `INVALID (<why>)` with that evidence, never a deferral.

- That record names `ai_judge` as `decided_by` and keeps the developer's note in `developer_note`.
  - [Why] A deferral records a valid finding to fix later, and a wrong finding has nothing to defer.

- Keep `SKIPPED (deferred: <where>)` separate from other SKIPPED outcomes. Include the judge's evidence in the thread reply that `address-pr-comments` posts.

The developer attribution above assumes a human wrote the mark. Preserve AI provenance for a generated triage mark, including its decision maker. Omit human feedback fields for generated text.

## Pending GitHub review

For a pending draft, use the verified original and human-edited body to determine the intended disposition. A note preserves the finding. Answer questions using pinned evidence.

An instruction may revise a finding. Only an explicit human request to remove it authorizes deletion.

Return a held disposition on conflicting requests, failed verification or unsupported answers. The caller captures the decision before editing GitHub.

The caller completes an edited receipt after verifying the edit by reading it back, or records a held receipt with the reason for withholding the edit. The human submits the review.
