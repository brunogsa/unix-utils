# Manual evidence: paste the artifact, never narrate it

Read before writing any `<a id="scenario-N"></a>` block in `## Evidences`.

## The rule

- **CRITICAL: Put the command and response immediately after each claim.** A summary paragraph cannot prove what happened.
  - Bad: "Ran four kit-less-collection shapes against Oracle EBS and three against SGE on stage" followed by prose asserting what each ERP did.
  - The reviewer cannot verify the claim without the request, response body and timestamp.

- **CRITICAL: Paste the exact command you ran in a fenced block.**
  - "ran four shapes against stage" is a claim, not a command.

- **Paste the response verbatim**, including the status line and body.

  - Use a `text` fence for byte-exact captured output, including JSON and JSONL. A separately authored illustration follows the [PR JSON examples](json-format-example.md).

- **N runs produce N request/response pairs** -- one bullet may never stand for several runs.
  - Four shapes run means four pairs pasted, not one paragraph summarizing four.

- **Each pair carries its timestamp (ISO-8601 with offset) and the target host or environment** -- e.g. `2026-09-18T14:32:07-03:00, stage.erp.example.com`.
  - Without these details, a later reader cannot tell when or where you ran the check.

## Redaction and elision

- Replace credentials, secrets and personal data in place with a visible `<redacted>` marker. Keep header names.
  - Good: `Authorization: Bearer <redacted>`.
  - Bad: deleting the whole `Authorization` line -- the reader can no longer tell whether the request carried auth.

- Retain reproducible URL components and hosts where safe. Mask sensitive values in any URL component.

- **Elision happens only inside an oversized payload, marked explicitly with what was removed and how much** -- e.g. `… 118 of 120 items elided …`.
  - Keep the request and response. Trim only the oversized content inside the payload.

## Length is never the reason to cut

- **A collapsed `<details>` costs exactly 1 rendered line of the PR body's 64-line budget**, whatever it holds.
  - `scripts/check-pr-page-fit.py` charges a collapsed block only its `<summary>` line, then skips to `</details>`.
  - Even 200 lines of cURL and JSON count as one line when collapsed. Summarizing them saves no space.

- **The only real ceiling is GitHub's 65536-character body cap**, already guarded by `scripts/check-pr-body-size.py`.
  - If you approach that cap, shorten the oversized payload as described above. Keep the request and status line.

## No artifact, no scenario

- **CRITICAL: Delete any unsupported scenario claim.** Record the missing or scheduled check under `Lacunas de verificação`.
  - Every scenario claim in a published PR needs evidence.
  - `scripts/check-pr-evidence.py` rejects a `<a id="scenario-N"></a>` block that contains neither a fenced code block nor an image.

  - Collect the missing evidence before including the scenario. Otherwise remove it.

## Verification gaps

- Use [pr-proof-section](../../pr-proof-section/SKILL.md) to show the level reached, the required check, and the owner and timing for a scheduled check.

- Use a scenario anchor for captured evidence. Keep other verification gaps visible under `Lacunas de verificação`.

## Beyond HTTP

The same rule applies beyond cURL.

- A DB query and its result rows.
- A CLI invocation and its stdout.
- A screenshot that shows the UI state.

Paste the exact invocation and output for each check.

## Shape

    <a id="scenario-1"></a>
    <details>
    <summary>Scenario 1 - short description</summary>

    2026-09-18T14:32:07-03:00, stage.erp.example.com

    ```bash
    curl -sS -X POST https://stage.erp.example.com/v1/sales-agreements \
      -H "Authorization: Bearer <redacted>" \
      -H "Content-Type: application/json" \
      -d '{ "lines": [] }'
    ```

    `HTTP/1.1 422 Unprocessable Entity`

    ```text
    {
      "error": "lines must not be empty"
    }
    ```

    </details>
