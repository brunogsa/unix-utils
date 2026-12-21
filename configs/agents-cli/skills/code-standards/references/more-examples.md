# Code examples

Use these examples with the [code standards](../SKILL.md).

## Chained array operations and nested callbacks

A chain hides the values available after each step.

```ts
const placed = skus.filter(s => !s.isChild).map(s => ({ ...s, segment: toSegment(s) })).filter(s => s.grade);
```

Name the intermediate collections. The final filter still runs after each segment calculation.

```ts
const parentSkus = skus.filter(sku => !sku.isChild);
const segmentedSkus = parentSkus.map(sku => ({ ...sku, segment: toSegment(sku) }));
const placedSkus = segmentedSkus.filter(sku => sku.grade);
```

A nested callback makes the reader follow two things at once, the batch and the individual lookup.

```ts
const results = await Promise.all(schools.map(async school => {
  const agreements = await loadAgreements(school.id);
  return loadProducts(agreements);
}));
```

Give the lookup a name. Keep the parallel calls and the order of results.

```ts
async function fetchSchoolProducts(school: School) {
  const agreements = await loadAgreements(school.id);
  return loadProducts(agreements);
}

const productRequests = schools.map(fetchSchoolProducts);
const results = await Promise.all(productRequests);
```

## Helpers and components

In a render tree with several branches and more than about 64 lines, a warning can bury the rest of the page. This excerpt shows the branch before extraction.

```tsx
{isOverCap && (
  <div data-testid="cap-warning" className="warning">
    <Icon name="warning" />
    <span>Cap reached: {count} / {limit}</span>
    <Button onClick={onClear}>Clear</Button>
  </div>
)}
```

The parent keeps the condition. The component keeps the test ID and passes the same callback to the button.

```tsx
{isOverCap && <CapWarning count={count} limit={limit} onClear={onClear} />}

function CapWarning({ count, limit, onClear }: CapWarningProps) {
  return (
    <div data-testid="cap-warning" className="warning">
      <Icon name="warning" />
      <span>Cap reached: {count} / {limit}</span>
      <Button onClick={onClear}>Clear</Button>
    </div>
  );
}
```

## Names and conditions

- `getValues(rows)` says little about the result. Use `extractUniqueEmails(rows)` if it returns distinct email addresses.
- `phaseOneReady` requires a plan to decode. Use `isSchoolDataReady` if the next step needs school data.
- `hasApplied` suggests a past action. Use `isSlowMode` if the current selection determines the mode.
- An enum member named `A` needs a key. A member named `SCHOOL_MAIN_ADDRESS` tells the reader which address to use.

A compound condition can hide the decision.

```ts
if (item.type === KIT && !item.isShrunk && item.children.length === 0) {
  showExpandButton();
}
```

Name the decision once. Do the same for a negated collection check.

```ts
const isExpandableKit = item.type === KIT && !item.isShrunk && item.children.length === 0;
if (isExpandableKit) {
  showExpandButton();
}

const hasNoPricedItems = !items.some(item => item.totalPrice > 0);
if (hasNoPricedItems) {
  showMissingPrices();
}
```

## Domain rules and side effects

When a builder chooses a price, the caller cannot tell which rule it applied.

```ts
function buildLine(item: Item) {
  return { sku: item.sku, price: item.isFree ? 0 : item.price };
}
```

A pure function decides the price. The builder assembles the line. The handler reads and writes through a client that a test can replace.

```ts
function getUnitPrice({ isFree, price }: PriceInputs) {
  return isFree ? 0 : price;
}

function buildLine({ sku, price }: LineInputs) {
  return { sku, price };
}

async function saveLine({ client, itemId }: SaveLineInputs) {
  const { sku, isFree, price } = await client.readItem(itemId);
  const unitPrice = getUnitPrice({ isFree, price });
  await client.saveLine(buildLine({ sku, price: unitPrice }));
}
```

One property to test is that every free item has a zero price, regardless of its original price. Another is that every other item keeps its original price.

## Inputs and results

Passing `config` to a log query hides which settings it uses. Pass the two fields directly.

```ts
function buildLogQuery({ logGroups, radiusMinutes }: LogQueryInputs) {
  const timeWindow = buildTimeWindow({ radiusMinutes });
  return { logGroups, timeWindow };
}
```

A return type of `string[] | undefined` makes the caller guess why the result is missing. Name both cases in the type.

```ts
type BrandLookup =
  | { kind: "accountNotFound" }
  | { kind: "found"; brands: readonly string[] };
```

A successful lookup with no brands returns `{ kind: "found", brands: [] }`. A missing account has its own result.
