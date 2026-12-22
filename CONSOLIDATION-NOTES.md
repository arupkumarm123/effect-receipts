# Notes from consolidating draft 0.2

22 December 2026. Written while merging 0.1 and 0.2 into [one document](spec/effect-receipts-0.2-consolidated.md). No schema, case or reference code was changed.

## Rules the consolidated text states that the source documents do not

These are marked † in the consolidated document. Each is what the reference consumer does and what determinism needs. Each should be confirmed or changed by the author, then written into the normative text.

| Section | Rule |
| --- | --- |
| 6 | Where an order among records matters, records are taken in ascending `(type, source, id)` |
| 8.2 | The full precedence of the nine read rules. The sources fix only two points: rival receipts come first, and disagreement is checked before attribution |
| 9 | In a legacy document the operation issuer is taken to be the ledger, for the question and for every receipt |
| 9.2 | When a record version is observed more than once, the first item in admission order supplies its position |
| 9.2 | A receipt with a stated position outside the scope is not in the stream, even if its version was observed inside it |
| 9.3 | The full precedence of the seven classification rules |

## Rules the corpus does not exercise

A consumer can pass all 31 cases without implementing any of these. Seven of the twenty answer strings are never produced by a corpus case, and two more are produced but never asserted.

| Rule | Status in the corpus |
| --- | --- |
| `"conflicting read bindings for this output"` | Never produced |
| `"conflicting observations for this record version"` in `trace` | Never produced |
| `"conflicting observations"` in `effects` | Never produced |
| `"competing receipts for one record version"` in `effects` | Never produced |
| `"batch-level receipt"` and `"non-atomic receipt"` in `effects` | Never produced. Both are covered for `trace` only |
| A `"hole"` range | Never produced. No declaration in the corpus has holes |
| `"conflicting declarations"` | Produced by B06, but `expected` does not assert it |
| `"conflicting payloads under one receipt ID"` | Produced by 05, but `expected` does not assert it |
| `scalar` and `join` bindings | Absent. Every v2 binding in the corpus is an aggregate |
| Reused attempt in `effects` | Absent. B03 covers `trace` only |

The reference's unit tests cover several of these. Unit tests are not conformance cases, and an independent implementer cannot run them.

## Inconsistencies found

1. **Output selectors.** 0.2 section 2 says an output selector is an opaque object in which array order matters. Both the question schema and the binding schemas allow only scalar members, so an array cannot appear.
2. **An unreachable reason.** 0.1 gives `"declaration expired or not yet made"` for a declaration that is not yet current. In 0.2 a declaration observed after the cutoff is excluded at admission, so the answer is `"no declaration"`. Only the expired half of the reason can still occur.
3. **`source` appears twice in the fixtures.** Cases A01 to B04 carry `source` inside the `output` selector and, in the native cases, again as the question's `source`. The two mean different things and happen to hold the same value.
4. **`HANDOVER.md` and `REPORT.md` describe 0.1.** The handover is updated on this branch. The report is left as history; 0.2 has no equivalent statement of what is unverified.
5. **`attempts-complete` still behaves exactly like `partial`.** 0.2 states this outright. The level carries no information a consumer can use.

## Suggested follow-up

1. Add one conformance case for each row of the second table.
2. Assert the reason strings in cases 05 and B06.
3. Decide each † rule and move it into the normative text.
