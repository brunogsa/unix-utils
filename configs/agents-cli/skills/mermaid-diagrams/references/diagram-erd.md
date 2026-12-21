# Entity Relationship Diagram

Show entities such as tables or collections, the attributes that affect decisions and how many records can participate on each side of a relationship (cardinality).

## Glossary

- **FK** means foreign key, a column or combination of columns that references a key in another table.

- **PK** means primary key, the column or combination of columns that identifies a row.

- **Relationship ends** show how many records of the adjacent entity can participate. A circle means zero, a bar means one and a crow's foot means many.

- **Solid and dotted lines** show whether the child's key includes the parent's key. A solid line means it does. A dotted line means it does not.

- **UK** means unique key. No two rows can have the same value for the marked column in this example.

- **UUID** is a universally unique identifier used as the type of the key columns.

~~~mermaid
erDiagram
  CUSTOMER ||..o{ ORDER : places
  ORDER ||--|{ ORDER_LINE : contains
  PRODUCT ||--o{ ORDER_LINE : "appears in"

  CUSTOMER {
    uuid id PK
    string email UK
    string name
  }
  ORDER {
    uuid id PK
    uuid customer_id FK
    timestamp placed_at
    string status
  }
  ORDER_LINE {
    uuid order_id PK, FK
    uuid product_id PK, FK
    int quantity
    decimal unit_price
  }
  PRODUCT {
    uuid id PK
    string sku UK
    string name
  }
~~~

## Cardinality glyphs - each side describes the entity it touches

Read each symbol separately. The left symbol counts `LEFT` rows per `RIGHT` row. The right symbol counts `RIGHT` rows per `LEFT` row.

The crow's foot (`{` / `}`) always points outward, away from the line.

| Left | Right | Means |
|------|-------|-------|
| `\|o` | `o\|` | zero or one |
| `\|\|` | `\|\|` | exactly one |
| `}o` | `o{` | zero or more |
| `}\|` | `\|{` | one or more |

[Instruction] **Read the symbol closest to an entity as the count of *that* entity.** In `CUSTOMER ||..o{ ORDER`, the `o{` beside `ORDER` means a customer has zero or more orders.

[Why] When the two ends differ, reading them in reverse changes the meaning without causing a parser error.

## Solid vs dotted - identifying vs non-identifying

[Instruction] Use `--` (solid) when the child cannot exist without the parent, because the parent's key is part of the child's primary key.

[Instruction] Use `..` (dotted) when the parent's key is not part of the child's primary key, whether its foreign key is required or nullable.

[Why] The line shows whether the child's key includes the parent's key right where readers check the relationship.

~~~mermaid
erDiagram
  ORDER ||--|{ ORDER_LINE : "contains"
  USER_ACCOUNT |o..o{ AUDIT_EVENT : "triggers"

  AUDIT_EVENT {
    uuid id PK
    uuid actor_id FK "nullable: system events have no actor"
    string action
  }
~~~

## Parse traps specific to `erDiagram`

- **The relationship label is mandatory.** `ORDER ||--o{ SHIPMENT` fails with `Expecting 'COLON', 'STYLE_SEPARATOR', got 'NEWLINE'`.
  - Add a verb as in `ORDER ||--o{ SHIPMENT : fulfils`. Use `: ""` only when no verb fits.
  - A label on the preceding edge can make a missing label easy to overlook.

- **List attributes in the order `type name key "comment"`**. Mermaid puts the type first, unlike most schema languages.
- **Separate multiple keys on one attribute with commas.** For example, use `uuid order_id PK, FK` in a join table with a composite key.
- **Put the attribute comment in quotes at the end of the line.** This is the only place to specify units or say whether an attribute accepts null.

## Scope - attributes that carry a decision, not the whole schema

[Instruction] Include only primary keys, foreign keys, uniqueness constraints and fields the change affects.

[Why] The schema and ORM already list every column. A second full list can become outdated.

A full list also makes the three relevant fields harder to find.

[Instruction] Show 5 to 10 entities per diagram. For larger models, give each bounded context (area with its own model) a separate diagram instead of shrinking the boxes.

[Why] Above roughly ten entities, crossing lines make it hard to tell how many records each relationship allows.
