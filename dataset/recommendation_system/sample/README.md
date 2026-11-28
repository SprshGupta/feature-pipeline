# RetailRocket recommender dataset — sample

Small committed samples for understanding the schema. The **full** files
(`events.csv` ~90MB, `item_properties_part1/2.csv` ~890MB) are gitignored — keep
them locally in `dataset/recommendation_system/` but do not commit.

## Schemas

**events_sample.csv** — the interaction log (implicit feedback)
| col | meaning |
|---|---|
| `timestamp` | event time, **ms since epoch** |
| `visitorid` | user id |
| `event` | `view` \| `addtocart` \| `transaction` (increasing intent) |
| `itemid` | item id |
| `transactionid` | set only on `transaction` events |

Full-file stats: 2,756,101 events — view 2,664,312 · addtocart 69,332 · transaction 22,457.

**item_properties_sample.csv** — time-versioned item metadata
| col | meaning |
|---|---|
| `timestamp` | when this property value was recorded (ms epoch) |
| `itemid` | item id |
| `property` | property name — mostly hashed (`888`,`790`…); readable ones: `categoryid`, `available` |
| `value` | hashed tokens; numerics are `n`-prefixed + scaled (e.g. `n552.000`) |

**category_tree.csv** — `categoryid -> parentid` hierarchy (full file, small).

## Why this is a good recommender dataset
- Real **implicit feedback** with intent tiers (view < cart < buy) → weighted CF.
- **Time-ordered** → leak-free time-based train/test split + session modeling.
- **Item features + taxonomy** → content features and cold-start handling.
