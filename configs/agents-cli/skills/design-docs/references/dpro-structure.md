# Decisions, Premises, Risks, Open Questions Structure

Number Decisions, Premises, Risks and Open Questions in HLDs and LLDs.

## Item shape and stable tokens

- Give each decision, premise, risk and open question its own Markdown heading. Put the details beneath it. Never use a flat bullet list.
  - Summarize the item in its heading so readers can skim the outline and open only the sections they need.

  - Use `### <TOKEN> - <summary>`, as in `### OQ-08 - Preço do item: unitário vs total`.
  - Keep the stable `<TOKEN>` (OQ-/PR-/D-/R-N) in the heading as the cross-reference anchor.
  - Cite the item by its stable `<TOKEN>`. When the format supports links, link that text to the heading's actual anchor. A section number can change when an item moves.

## Choosing which of the four sections an item belongs in

- Classify a fact you have validated or assume true as a *Premise* and a genuine unknown as an *Open Question*.
  - Never treat an unknown as a settled premise or close a question before you can answer it.

- If an unknown would block implementation, record a provisional Premise and a Risk.
  - Choose the most reasonable default. Mark the Premise as provisional, as in "Provisória - confirmar com o time X".
  - In the Risk, cite the Premise and describe what breaks if the assumption is wrong.
  - The team can implement the default while seeking confirmation. Reserve Open Questions for unknowns that allow work to continue.

- Keep facts already stated in Context out of Premises, even if later sections cite them often or for a specific purpose.
  - Summarize the fact where readers need it, without giving it a new token or reusing an existing one.

## No duplicates, and Open Questions burn down to none

- State each fact once. Remove any Open Question that a Premise already answers.

- Keep only unanswered questions in Open Questions. The goal is "Nenhuma".
  - When you resolve a question, record the answer as a *Premise*, *Decision* or *Risk*, or include it in the solution or mapping. Remove the question.

  - Never leave an entry marked "[RESOLVIDA]" or "resolved". Readers need to see which questions remain open.

  - Update every `OQ-N` reference to cite the answer's new location or state the fact inline. Then use grep to find `OQ-/PR-/D-/R-` tokens whose entries no longer exist.

## Every item earns its place

Review Premises, Risks and discarded alternatives too. Remove entries that no longer explain a decision or task.

- **A verified premise becomes a plain fact.** State it inline where it matters, without a `PR-` token.
- Remove risks that have no bearing on a decision. Record a confirmed risk as a fact or decision.
- If an existing rule answers a question, apply the rule and record a Decision.
- Try removing the item, even if it is true. Keep it only if a decision or task would lose its rationale.

- List a discarded alternative only if a reader might propose it.
  - Explain the cost that ruled it out. Neither "o usuário decidiu" nor "recusado pelo usuário" explains that cost.
  - Letter the alternatives A, B, C within each decision. Assign letters afresh in each draft.

## Granularity - what counts as one item

- Give each independent assumption, failure mode or decision its own item and token.
  - If a reader can confirm one part while refuting the other, split the item.
  - An entry that starts with "two coupled risks" or "dois riscos acoplados" needs two tokens.

- If one assumption or rule covers several fields, list all the fields in one item. Placing separate entries next to each other still duplicates the rule.

- Use one `D-` item per choice. List rejected options as *"discarded alternatives"* under that decision.

- Use nested bullets for each option's pros and cons. They are easier to scan and keep within the density cap than a Markdown table.

## Ordering the items and opening with a roadmap

- Group items by theme. Order the groups consistently across the four sections, regardless of when you assigned the tokens.
  - Follow the document's order. For example, start with the project's scope or follow the calls from the authoritative source through the header, items, response and read-back.

  - Keep the token when moving an item. If the heading or its anchor changes, update the links to it.
  - **Never renumber a token to fit the new order.** Renumbering breaks every reference to it.

  - Open the section with a **roadmap**. Name each group and list its tokens in reading order, one group per line. Match the order of the `###` items to the roadmap.
  - Prefer a roadmap to group headings. Groups often contain a single item, which would violate the "never a one-item heading" rule.
