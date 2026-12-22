# Effect receipts: draft specification 0.1

Private working draft · 22 December 2026

## 1. Status and scope

This draft has one author, no external implementer and no independent validation. Nothing in it is stable.

It defines how a system records enough evidence to answer one question later: **which committed effect belongs to which business operation, and how far can that be shown?** The motivating use is tracing a reported value back to the write that produced it, so that a discrepancy can be located.

| In scope | Out of scope |
| --- | --- |
| Identities for operations, attempts, effects and observed outputs | Storage, indexing and retention |
| Four record types that carry those identities | Investigation engines and APIs |
| Attributed declarations of coverage | Access control and disclosure |
| Claim grades, including a required `unknown` | Recovery or retry policy |
| Two questions and the shape of their answers | Business rules that decide whether an effect was permitted |
| A conformance corpus | Transport, signing and sender authentication |

The key words MUST, SHOULD and MAY are used as in RFC 2119.

## 2. Vocabulary

Every identifier is scoped to a source namespace and is never compared across namespaces.

| Term | Definition | Not the same as |
| --- | --- | --- |
| Source | The system and tenant within which identifiers are unique and ordered | A host, topic or database account |
| Stream | An ordered sequence of positions within a source, such as a table's change feed or a provider account's objects | A source. One source may have several streams |
| Operation | One business decision that authorises effects. Stable across retries. Carries a revision | A trace, thread, run or request ID |
| Input event | A message or request asking for an operation to be carried out, identified by producer and event ID | A delivery of that event |
| Attempt | One execution that tries to carry out an operation | The operation |
| Effect | One committed change in a system of record, identified by commit reference and resulting record version | An attempt |
| Record version | A record and the version an effect left it at, written `{source, record, version}` | The record's current state |
| Output | Something a reader saw: a response, an export row, a report cell | The record it was read from |

Rules:

1. An operation ID MUST survive retries, restarts and redelivery unchanged.
2. A change to authorised content MUST produce a new operation revision.
3. An attempt ID MUST NOT be reused.
4. A consumer MUST NOT attribute an effect to an operation from a shared trace, thread, call ID or provider reference.
5. Two effects with different record versions are two effects, even when they share an operation and an input event.
6. A consumer MUST NOT order records from different sources or streams by comparing positions or timestamps.

## 3. Record types

Each record has a `type`, an `id` unique within its `source`, and the `source`. The schemas in `../schemas` are normative for structure. Unknown members MUST be rejected.

### 3.1 Effect receipt (`effect-receipt.v1`)

Binds one committed effect to its operation, attempt and input.

| Field | Required | Meaning |
| --- | --- | --- |
| `operation` | Yes, unless `batch` | `{id, revision}` |
| `batch` | In place of `operation` | `{operations, inputEvents}`. The effect belongs to one of these operations; the pairing is not recorded |
| `attempt` | Yes | Attempt ID |
| `effect` | Yes | `{commit, record, version}`, with optional `value` and `position` |
| `occurredAt` | Yes | Source-local commit time |
| `atomic` | Yes | `true` only if the receipt was written in the same transaction as the effect |
| `inputEvent` | No | `{source, id}` of the triggering event |
| `inputs` | No | Record versions read to compute the effect |
| `resolved` | No | Build, configuration and rule references actually used |

`effect.value` is the value the effect left in the record. `effect.position` is `{stream, at}`, the effect's place in a stream.

A producer MUST set `atomic` to `false` when it cannot write the receipt in the effect's transaction. A producer that cannot pair effects with operations inside a batch MUST emit `batch` and MUST NOT guess.

### 3.2 Read binding (`read-binding.v1`)

States which record versions an output was produced from.

| Field | Required | Meaning |
| --- | --- | --- |
| `output` | Yes | An object identifying the output, compared by equality |
| `producedBy` | Yes | The run or attempt that produced the output |
| `reads` | Yes | The exact record versions read |
| `membership` | For aggregates | `{complete}`. `true` only if `reads` lists every contributing member |
| `transform` | No | Filters, exclusions and conversions applied |

### 3.3 Coverage declaration (`coverage-declaration.v1`)

An attributed assertion that the records for one stream are complete over an interval.

| Field | Required | Meaning |
| --- | --- | --- |
| `declaredBy` | Yes | The party making the assertion |
| `scope.stream` | Yes | The stream covered, within `source` |
| `interval` | Yes | `{from, through}`, inclusive positions |
| `level` | Yes | `partial`, `attempts-complete` or `settled` |
| `observedAt`, `expires` | Yes | The declaration is usable from `observedAt` up to, not including, `expires` |
| `holes` | No | Known gaps inside the interval |
| `basis` | No | What supports the assertion |

| Level | The declarer asserts | A consumer may conclude |
| --- | --- | --- |
| `partial` | Records may be missing | A lower bound from the receipts present |
| `attempts-complete` | Every attempt is present, but writes may still settle | A lower bound |
| `settled` | Every effect in the interval is present and nothing is in flight | An exact count, including zero |

### 3.4 Observation (`observation.v1`)

A reading of record versions in one stream, taken by an observer independent of the producer: a change feed, a provider export, a lookup.

| Field | Required | Meaning |
| --- | --- | --- |
| `observer` | Yes | Who took the reading |
| `stream` | Yes | The stream read |
| `observedAt` | Yes | When the reading was taken |
| `items` | Yes | Zero or more `{record, version, at}`, with optional `commit`, `value`, `inputEvent` and `reference` |

An observation does two jobs. It shows effects exist whether or not they have receipts. It lets a consumer check a receipt against an independent record of the same commit.

`reference` is a provider correlation value. It is carried for display and MUST NOT be used to attribute an effect.

## 4. Admission

1. A consumer MUST validate every record and MUST refuse the whole bundle if any record is invalid.
2. Identical records received more than once count once.
3. Two different payloads under one `(type, source, id)` are a conflict. Neither is used, and any answer the conflict could affect MUST abstain and list the conflict.
4. Record order MUST NOT change an answer.

## 5. Claim grades

| Grade | Minimum evidence | Does not establish |
| --- | --- | --- |
| `unknown` | None, or conflicting or contradicted records | Anything, including absence |
| `related` | A shared key, reference or time window, or an aggregate with incomplete membership | That one produced the other |
| `contributed` | A read binding from the output to an exact record version | Which operation wrote that version |
| `produced` | An atomic, per-effect receipt for that version, not contradicted by an observation | Why the code chose the value, or whether the effect was permitted |

A consumer reports the highest grade the records support and names what is missing for the next. It MUST NOT collapse grades into a confidence score, and a grade is never permission to retry, repair or disclose.

## 6. Questions and answers

Every question carries `asOf`. Observations taken after `asOf`, and declarations not current at `asOf`, MUST be ignored. A later answer is a new result and never replaces an earlier one.

### 6.1 `trace`

*Which record versions did this output read, and which operation produced each?*

```json
{"ask": "trace", "output": {"digest": "sha256:...", "record": "L2", "column": "balance"}, "asOf": "2026-07-04T00:00:00Z"}
```

| Situation | Answer |
| --- | --- |
| No read binding for the output | `unknown`, `stopsAt: "output"`, missing `read-binding.v1` |
| More than one binding, or a conflicting one | `unknown`, `stopsAt: "output"` |
| A read with no receipt | That read is `contributed`, missing `effect-receipt.v1` |
| A read with one atomic, per-effect receipt | That read is `produced`, with operation, attempt and input event |
| The receipt is non-atomic or batch-level | That read is `contributed`, with the candidate operations |
| More than one receipt for the version, or a conflicting one | That read is `unknown` |
| An observation disagrees with the receipt on `commit`, `value` or `inputEvent` | That read is `unknown`, naming the observation and field |
| `membership.complete` is `false` | The output is capped at `related`. Each read keeps its own grade |

The output's grade is the lowest grade among its reads. A `produced` read also reports `corroborated`: whether an observation saw the same record version.

### 6.2 `effects`

*How many committed effects does this operation have in this stream?*

```json
{"ask": "effects", "operation": {"id": "shipment-41/line-2", "revision": 1},
 "scope": {"source": "stock-eu", "stream": "stock_movements/west", "from": 1, "through": 100},
 "asOf": "2026-07-02T00:00:00Z"}
```

The answer gives `atLeast`, `exact`, the `coverage` level used, the attributed `effects`, the `ambiguous` effects and any `uncovered` ranges.

1. An effect is attributed only by an atomic, per-effect receipt naming the operation. If the question omits `revision`, every revision counts.
2. `atLeast` is the number of attributed effects.
3. `exact` equals `atLeast` only when a current `settled` declaration covers the whole scope and no effect in scope is ambiguous. Otherwise `exact` is `null`.
4. An effect in scope is ambiguous when it was observed with no receipt, or its receipt is batch-level, non-atomic, contradicted, conflicting or rivalled by another receipt for the same record version.
5. A range before a declaration's interval is `expired`, after it `pending`, inside a hole `hole`. None of these is ever reported as absent.

Whether two effects for one operation is a duplicate is a business rule and is not answered here.

### 6.3 Answer reference

Member names and the strings below are normative for draft 0.1. The corpus compares against them.

**`trace` answer**

| Member | Present | Value |
| --- | --- | --- |
| `ask` | Always | `"trace"` |
| `grade` | Always | The output's grade |
| `reads` | Always | One entry per read of the binding, in the binding's order. Empty when the path stops at the output |
| `conflicts` | Always | Conflicting record IDs that affected the answer, each `{type, source, id}` |
| `stopsAt` | When no single usable binding exists | `"output"` |
| `binding`, `producedBy` | When a binding was used | The binding's `id` and `producedBy` |
| `missing` | When something would raise the output's grade | `["read-binding.v1"]` or `["complete membership"]` |
| `reason` | When bindings conflict | `"conflicting read bindings for this output"` |

Each entry in `reads` has `source`, `record`, `version` and `grade`, plus:

| Read grade | Extra members |
| --- | --- |
| `produced` | `operation`, `attempt`, `receipt` (the receipt's `id`), `corroborated`, and `inputEvent` and `value` when the receipt has them |
| `contributed`, no receipt | `missing: "effect-receipt.v1"` |
| `contributed`, batch receipt | `candidates` (the batch operations), `missing: "per-effect receipt"` |
| `contributed`, non-atomic receipt | `candidates` (the one operation), `missing: "atomic effect-receipt.v1"` |
| `unknown`, rival or conflicting receipts | `reason: "conflicting receipts for this record version"` |
| `unknown`, contradicted | `reason: "receipt contradicted by an observation"`, `contradiction: {observation, field}` |

**`effects` answer**

| Member | Value |
| --- | --- |
| `ask` | `"effects"` |
| `operation` | As asked |
| `coverage` | The level used: `partial`, `attempts-complete` or `settled` |
| `atLeast` | Number of attributed effects |
| `exact` | An integer, or `null` |
| `effects` | Attributed effects, ascending by `at`. Each has `record`, `version`, `at`, `attempt`, `receipt` |
| `ambiguous` | Ambiguous effects, ascending by `at`. Each has a `reason`, and `record`, `version`, `at` where known |
| `ambiguousCount` | Length of `ambiguous` |
| `uncovered` | Ranges not covered, ascending. Each has `from`, `through`, `reason` |
| `conflicts` | Conflicting receipt IDs with a variant in scope |

| `ambiguous` reason | When |
| --- | --- |
| `"observed effect with no receipt"` | An observed item in scope has no receipt. Carries `reference` if the item has one |
| `"batch-level receipt"` | The receipt has `batch` |
| `"non-atomic receipt"` | The receipt has `atomic: false` |
| `"receipt contradicted by an observation"` | As in `trace` |
| `"competing receipts for one record version"` | Two or more receipts name the same record version. One entry per receipt |
| `"conflicting payloads under one receipt ID"` | An admission conflict with a variant in scope. One entry per conflicting ID, with `receipt` |

| `uncovered` reason | When |
| --- | --- |
| `"no declaration"` | No declaration exists for the source and stream |
| `"declaration expired or not yet made"` | Declarations exist but none is current at `asOf` |
| `"expired"` | The range lies before a current declaration's interval |
| `"hole"` | The range lies inside a declared hole |
| `"pending"` | The range lies after a current declaration's interval |

### 6.4 Rules the cases depend on

1. A contradiction is found only on a member present on both sides. An observation item with no `value` cannot contradict a receipt's `value`.
2. A receipt with no `effect.position` is placed in the stream by an observation of the same record version in that stream. If there is none, the receipt is outside the scope.
3. A declaration covers a question when it is current, its interval contains the whole scope and no hole overlaps the scope. If several cover, the highest level applies.
4. If declarations are current but none covers, `coverage` is `partial` and `uncovered` is computed from the one that leaves the fewest positions uncovered. This tie-break is provisional.
5. A record matches by `source` as well as by record and version. A receipt from another source never matches.

## 7. Trust model

Every record is an assertion by its producer. This specification attributes assertions and makes them checkable against each other. It does not make any of them true.

| Concern | Position |
| --- | --- |
| A faulty producer | The service under investigation may also emit the receipt. An observation of the same commit is the available cross-check |
| A stale operation in reused context | Detectable only when the system of record stores an independent attribute, such as the input event ID, that an observation can carry |
| Authenticity | Out of scope. Verifying a sender shows who sent a record, not that it is correct |
| Declarations | A declaration is only as good as its declarer. `basis` exists so a reader can judge it |
| Self-declared atomicity | `atomic: true` is the producer's claim. Producer conformance tests do not exist yet |

## 8. Conformance

A consumer conforms to this draft if it returns the expected answer for every case in `../corpus`. Each case holds `records`, a `question` and an `expected` object. An answer matches when every expected member is present with the expected value; lists match by position.

Producer conformance is not defined in this draft.

## 9. Mapping to existing standards

Proposals only, written from general knowledge and unverified against current versions.

| Standard | Already carries | This profile would add |
| --- | --- | --- |
| CloudEvents | Event `source` and `id` | Extension attributes for operation ID, revision and attempt ID |
| OpenLineage | Jobs, runs, datasets, column-level dependencies | A run facet for the read binding; a dataset facet for the coverage declaration |
| W3C PROV | Entities, activities, derivations | Effect and output as entities, attempt as activity, receipt as generation, read binding as usage, declarer as agent |
| OpenTelemetry | Spans, links and attributes | Attribute names for operation and attempt. Telemetry never exceeds `related` |

## 10. Open questions

See `../REPORT.md` for the questions that building the corpus raised, and for known limits.
