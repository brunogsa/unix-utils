# JSON snippets in PR descriptions

Follow the [shared JSON formatting rule](../../check-doc-format/SKILL.md) for authored examples. Keep captured output in a `text` fence when its original bytes are the evidence.

## Complete value within 128 characters

```json
{"error":"lines must not be empty"}
```

## Value whose compact form exceeds 128 characters

```json
{
  "data": [
    {
      "entity": "sales_agreement_product",
      "externalId": "all_skus-MTEST-EI-SAPB1-9961-2026-04-29",
      "payload": [
        {
          "salesAgreementId": "MTEST-EI-SAPB1-9961"
        }
      ]
    }
  ],
  "pagination": {
    "totalItems": 1
  }
}
```

Two-space indentation makes the nesting visible and keeps field-level diffs readable.
