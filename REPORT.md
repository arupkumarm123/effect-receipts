# Report on draft 0.1

22 December 2026. All eighteen corpus cases return their expected answer and all 21 tests pass on Python 3.13. The schemas also validate under the `jsonschema` library, and every corpus record validates against them there.

That result is weak evidence. One author wrote the specification, the consumer, the cases and the expected answers in one sitting. It shows the draft is internally consistent and executable. It does not show the draft is right.

## Results

| Case | Question | Expected | Result |
| --- | --- | --- | --- |
| 01 identical movements, no bindings | effects | exact unknown, 2 ambiguous | pass |
| 02 receipts on each movement | effects | exactly 2 | pass |
| 03 rolled-back attempt | effects | exactly 1 | pass |
| 04 redelivered and reordered | effects | exactly 2, no conflicts | pass |
| 05 changed payload under one ID | effects | at least 1, exact unknown, 1 conflict | pass |
| 06 lost reply, no observation | effects | exact unknown, no declaration | pass |
| 07 empty lookup, partial | effects | exact unknown | pass |
| 08 empty lookup, settled | effects | exactly 0 | pass |
| 09 two effects, attempts-complete | effects | at least 2, exact unknown | pass |
| 10 expired declaration | effects | at least 1, exact unknown | pass |
| 11 shared provider reference | effects | at least 0, exact unknown, 2 ambiguous | pass |
| 12 position outside interval | effects | exact unknown, 1-5 expired, 16-20 pending | pass |
| 13 batch commit | trace | contributed, two candidate operations | pass |
| 14 output without read binding | trace | unknown, stops at the output | pass |
| 15 stale-context receipt | trace | unknown, contradicted on input event | pass |
| 16 ClearFile branch 01 | trace | produced, operation loan-L2, value 260, corroborated | pass |
| 17 non-atomic receipt | trace | contributed, one candidate operation | pass |
| 18 read binding only | trace | contributed, missing a receipt | pass |

Fifteen cases come from the earlier draft. Cases 16 to 18 are additions: the ClearFile trace, and two that pin the non-atomic and binding-only behaviour.

## What building it changed

The earlier draft had three record types and no defined questions. Making the cases executable forced these changes.

1. **A fourth record type, `observation.v1`.** Ten of the eighteen cases use it, and cases 01, 11 and 15 cannot be expressed without it. A provider's effects are observed, not receipted, because no client can write into a provider's transaction. The stale-context case also needs an independent record to contradict the receipt. The earlier plan to solve this with an optional value on the receipt alone was not enough. The optional `value` was added as well.
2. **`atomic` is a required field.** A consumer cannot apply the trust model if atomicity is assumed when unstated.
3. **Record versions are structured** as `{source, record, version}`, not strings such as `stock/K7@50`. Every read names its source explicitly.
4. **Coverage applies to a stream with integer positions.** The earlier free-form scope could not be matched by a machine. An effect may carry its `position`.
5. **Batch-level links have a shape:** `batch.operations` in place of `operation`.
6. **Two questions are defined,** `trace` and `effects`, with answer shapes. Without them "the expected answer" had no meaning.
7. **Non-atomic and batch receipts give `contributed` with candidates,** not `related`. The read binding still establishes the version; only the operation link is weak.

8. **The answer format is normative,** in section 6.3. Writing the implementer handover showed that the member names and reason strings the corpus compares against appeared nowhere in the specification.

## Problems the draft still has

1. **`attempts-complete` does nothing.** With attribution only by explicit receipt, the reference consumer treats it exactly like `partial`. In the recoverability checker it resolves ownership of shared references. Either an attempt record is added so the level has meaning, or the level is removed.
2. **There is no attempt record.** An attempt that committed nothing leaves no trace. The checker's strongest evidence, that a tool was entered twice, has nowhere to go. Case 06 can only abstain on an empty bundle.
3. **A stale operation is usually undetectable.** A receipt with the wrong operation but the right commit and value passes. Case 15 works only because the system of record stores the input event ID on the row. Most do not.
4. **Input event payloads are not carried.** ClearFile needs principal 250 and fee 10 from the event to explain the difference. The trace returns the event's identity and the written value only.
5. **"Was this the last write before the cutoff?" cannot be asked.** ClearFile needs it before calling a finding supported. It is a third question, over the versions of one record, and is not defined.
6. **`atomic: true` is self-declared.** Nothing tests a producer.
7. **Record versions are assumed.** A source with no citable version cannot emit a receipt or be named in a read binding.
8. **Aggregates are thin.** Incomplete membership caps an output at `related`, but no case exercises a multi-member aggregate, and a balance built from a long history is not addressed.

## Limits of this evidence

- No emitter exists. The cases re-express the ideas in existing fixtures by hand. Nothing was exported from runtime-provenance, the recoverability checker or ClearFile.
- All data is synthetic and no bundle has more than eight records. Nothing here speaks to volume or latency.
- The built-in schema validator implements only the JSON Schema keywords these four schemas use.
- The standards mappings in section 9 of the specification are unverified.
- No licence has been chosen and none is included.

## Next steps

1. Decide on the attempt record and on `attempts-complete`.
2. Define the third question, for versions of one record.
3. Have runtime-provenance emit a bundle for case 16 from its live loan-L2 scenario, replacing the hand-written one.
4. Have ClearFile's lineage intake read that bundle.
5. Find one reader outside the project to implement a consumer against the corpus without help.
