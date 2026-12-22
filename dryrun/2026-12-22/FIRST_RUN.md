# First complete run

Written immediately after the first complete run of all 31 cases, before any code change. Node v22.24.0. Not edited afterwards.

No `expected` value had been read by me before this run (I had looked at cases 18, 08, B01 and 13 with `expected` stripped, to see the data shapes).

The first run also included the reversed, doubled and malformed checks, because the runner does them in one pass. Raw output follows.

```

| Case | Plain | Reversed | Doubled |
| --- | --- | --- | --- |
| 01-identical-movements-no-bindings | pass | pass | pass |
| 02-receipts-on-each-movement | pass | pass | pass |
| 03-rolled-back-attempt | pass | pass | pass |
| 04-redelivered-and-reordered | pass | pass | pass |
| 05-changed-payload-under-one-id | pass | pass | pass |
| 06-lost-reply-no-observation | pass | pass | pass |
| 07-empty-lookup-partial | pass | pass | pass |
| 08-empty-lookup-settled | pass | pass | pass |
| 09-two-effects-attempts-complete | pass | pass | pass |
| 10-expired-declaration | pass | pass | pass |
| 11-shared-provider-reference | pass | pass | pass |
| 12-position-outside-interval | pass | pass | pass |
| 13-batch-commit | pass | pass | pass |
| 14-output-without-read-binding | pass | pass | pass |
| 15-stale-context-receipt | pass | pass | pass |
| 16-clearfile-branch-01 | pass | pass | pass |
| 17-non-atomic-receipt | pass | pass | pass |
| 18-read-binding-only | pass | pass | pass |
| A01-complete | pass | pass | pass |
| A02-missing | pass | pass | pass |
| A03-incomplete | pass | pass | pass |
| A04-source | pass | pass | pass |
| A05-contradicted | pass | pass | pass |
| A06-late | pass | pass | pass |
| A07-rival | pass | pass | pass |
| B01-native-aggregate | pass | pass | pass |
| B02-future-commit | pass | pass | pass |
| B03-attempt-reuse | pass | pass | pass |
| B04-source-selector | pass | pass | pass |
| B05-native-retry | pass | pass | pass |
| B06-conflicting-declaration | pass | pass | pass |

plain 31/31, reversed 31/31, doubled 31/31

| Malformed input | Exit | Stdout empty | Result |
| --- | --- | --- | --- |
| legacy receipt, atomic removed | 2 | true | pass |
| legacy receipt, unknown member | 2 | true | pass |
| legacy receipt, both operation and batch | 2 | true | pass |
| native receipt, atomic removed | 2 | true | pass |
| native receipt, unknown member | 2 | true | pass |
| native receipt, both operation and batch | 2 | true | pass |
| receipt with neither operation nor batch | 2 | true | pass |
| native receipt, availableAt before occurredAt | 2 | true | pass |
| timestamp without offset | 2 | true | pass |
| timestamp with lowercase z | 2 | true | pass |
| timestamp with seven fractional digits | 2 | true | pass |
| invalid record that is also after the cutoff | 2 | true | pass |
| unknown format | 2 | true | pass |
| native document with unknown member | 2 | true | pass |
| v1 receipt in a native document | 2 | true | pass |
| v2 receipt in a legacy document | 2 | true | pass |
| unknown record type | 2 | true | pass |
| native trace question without source | 2 | true | pass |
| question with unknown ask | 2 | true | pass |
| question with unknown member | 2 | true | pass |
| effects scope with from after through | 2 | true | pass |
| binding with a repeated read | 2 | true | pass |
| v2 aggregate binding without membership | 2 | true | pass |
| v2 scalar binding with two reads | 2 | true | pass |
| declaration with observedAt not before expires | 2 | true | pass |
| declaration with a hole outside its interval | 2 | true | pass |
| declaration with overlapping holes | 2 | true | pass |
| duplicate member in an object | 2 | true | pass |
| non-finite number | 2 | true | pass |
| not JSON | 2 | true | pass |
| records is not a list | 2 | true | pass |

malformed refused 31/31
null/0 comparison self-check: pass
```
