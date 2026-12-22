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

## Findings from the dry run

An independent implementation was built from the consolidated text on 22 December 2026. See [dryrun/2026-12-22](dryrun/2026-12-22/README.md). It passed all 31 cases on its first run and agreed with the reference on 32 of 33 further inputs.

### Wording faults, fixed in the consolidated text

| Section | Fault |
| --- | --- |
| 3 | "Exactly three members" contradicted the fixture members `title`, `origin` and `expected` |
| 4.1 | `inputEvents` shown as part of `batch` when the schema makes it optional |
| 4.1 | Unclear that `availableAt` before `occurredAt` invalidates the record |
| 8.1 | The literal `missing` strings were not given |
| 8.1, 8.5 | Unclear that rival bindings and rival receipts with different IDs are not listed in `conflicts`. This caused the one divergence from the reference |
| 8.2 | `value` comes from `effect.value` |
| 9.3 | Only rule 1 entries carry `receipt`, one entry per rival receipt |

### Specification questions that need a decision

These are not wording. Each is behaviour the reference has today.

1. **Excluding late records hides conflicts.** Admission drops a record that is not yet available before it looks for conflicts. A second payload under an existing receipt ID, dated after the cutoff, is ignored, and the first is used as clean evidence up to `produced`. In legacy form the availability time is `occurredAt`, which the producer writes. Confirmed on case 16 with a later rival payload added: the answer stays `produced` with no conflict listed.
2. **`availableAt` is part of a receipt's identity.** The same receipt relayed by two paths with different `availableAt` values is a conflict and is set aside. Confirmed on B05: the count drops from exactly 2 to at least 1.
3. **An observation conflict cannot be identified in an `effects` answer.** The entry is `{reason: "conflicting observations"}` with no ID, and the answer schema has no member for one. Two such conflicts give two identical entries.
4. **The schemas do not enforce the timestamp rules.** `format: date-time` is an annotation by default, and where enforced it is looser than section 5. An implementer using a standard validator accepts timestamps the text forbids.
5. **`bundle.v2` rejects every native fixture,** because fixtures carry `title`, `origin` and `expected`.
6. **Section 7 says a consumer names what is missing for the next grade.** The answer format gives an output-level `missing` in two situations only.
7. **`"expired"` and `"pending"` are time words used for position ranges,** and `"expired"` collides with `"declaration expired or not yet made"`.
8. **Number handling is unstated:** whether `1` and `1.0` are the same content, and what happens to integers above 2^53. A consumer in a language with separate integer and float types may differ.
9. **String collation for `(type, source, id)` is unstated.** The corpus is ASCII.

### More rules the corpus does not exercise

The agent found two gaps that the table above missed.

- No `effects` case has a receipt without `effect.position`, so placing a receipt by an observed item is never tested.
- Every timestamp in the corpus ends in `Z` with whole seconds. Offsets, fractional seconds and comparison as instants are never tested.

## Suggested follow-up

1. Add one conformance case for each row of the second table. The 33 probes in `dryrun/2026-12-22/differential.py` are a starting point: both implementations already agree on 32 of them.
2. Assert the reason strings in cases 05 and B06.
3. Decide each † rule and move it into the normative text.
4. Decide the nine specification questions above.
5. Mutation-test the corpus: check which deliberately wrong consumers still pass.
