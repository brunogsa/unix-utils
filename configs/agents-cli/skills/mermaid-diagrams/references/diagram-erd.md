# Entity Relationship Diagram

Show entities such as tables or collections, attributes that affect decisions and cardinality between entities.

## Glossary

- **FK** means foreign key, a column or combination of columns that references a key in another table.

- **PK** means primary key, the column or combination of columns that identifies a row.

- **Relationship ends** use a circle for zero, a bar for one, and a crow's foot for many. Each end shows the count at that end.

- **Solid and dotted lines** distinguish relationships that do and do not use the parent key as part of the child key.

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

Read the two glyphs independently. The left glyph counts `LEFT` rows per `RIGHT` row. The right glyph counts `RIGHT` rows per `LEFT` row.

The crow's foot (`{` / `}`) always points outward, away from the line.

| Left | Right | Means |
|------|-------|-------|
| `\|o` | `o\|` | zero or one |
| `\|\|` | `\|\|` | exactly one |
| `}o` | `o{` | zero or more |
| `}\|` | `\|{` | one or more |

[Instruction] **Read the glyph nearest an entity as the count of *that* entity.** In `CUSTOMER ||..o{ ORDER`, the `o{` next to `ORDER` means one customer has zero or more orders.

[Why] Reading an asymmetric pair left to right reverses its relationship without triggering a parser error.

## Solid vs dotted - identifying vs non-identifying

[Instruction] Use `--` (solid) when the child cannot exist without the parent, because the parent's key is part of the child's primary key.

[Instruction] Use `..` (dotted) when the parent's key is not part of the child's primary key, whether its foreign key is required or nullable.

[Why] The ERD line style records key participation where readers check the relationship.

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

- **Attribute lines are `type name key "comment"`, in that order** - the type comes first, unlike most schema languages.
- **Multiple keys on one attribute are comma-separated**: `uuid order_id PK, FK` for a composite-key join table.
- **The attribute comment is a quoted string at the end of the line** - it is the only place an ERD can carry a nullability or unit note.

## Scope - attributes that carry a decision, not the whole schema

[Instruction] Include only primary keys, foreign keys, uniqueness constraints and fields the change affects.

[Why] The schema and ORM already list every column. A second complete list can drift.

A full list also makes the three relevant fields harder to find.

[Instruction] Show 5 to 10 entities per diagram. For larger models, split by bounded context instead of shrinking the boxes.

[Why] Past roughly ten entities, crossing edges make individual cardinalities hard to trace.
