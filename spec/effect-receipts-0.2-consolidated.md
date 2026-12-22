# Effect Receipts 0.2, consolidated

Private working draft · 22 December 2026

This is draft 0.2 written as one document. It merges [0.1](effect-receipts-0.1.md) with the changes in [0.2](effect-receipts-0.2.md) and is meant to carry no change of its own. Where it states an order or a rule that neither source document spells out, the line is marked †. Those lines describe what the conformance corpus requires and are listed in [CONSOLIDATION-NOTES.md](../CONSOLIDATION-NOTES.md).

The key words MUST, SHOULD and MAY are used as in RFC 2119.

## 1. Purpose and scope

The draft defines how a system records enough evidence to answer one question later: **which committed effect belongs to which business operation, and how far can that be shown?** The motivating use is tracing a reported value back to the write that produced it, so that a discrepancy can be located.

| In scope | Out of scope |
| --- | --- |
| Identities for operations, attempts, effects and outputs | Storage, indexing and retention |
| Four record families | Investigation engines and APIs |
| Attributed declarations of coverage | Access control, grants and disclosure |
| Claim grades, including a required `unknown` | Recovery or retry policy |
| Two questions and their answers | Business rules that decide whether an effect was permitted |
| A conformance corpus | Transport, signing and sender authentication |

The draft does not guarantee truth, authorisation, correct business rules, access to payloads, or the history of writes to a record before a cutoff. No grade grants authority to act.

## 2. Vocabulary

| Term | Definition |
| --- | --- |
| Source | A namespace within which identifiers are unique. It MUST distinguish institution, system and any incarnation that can reuse identifiers |
| Stream | An ordered sequence of integer positions within one source |
| Operation | One business decision that authorises effects. Stable across retries. Carries a revision |
| Operation issuer | The source that assigned the operation ID. It can differ from the ledger and from the event producer |
| Input event | A message or request asking for an operation to be carried out, identified by `{source, id}` |
| Attempt | One execution that tries to carry out an operation |
| Effect | One committed change, identified by its commit reference and the record version it left |
| Record version | `{source, record, version}` |
| Output | Something a reader saw: a response, an export row, a report cell |
| Cutoff | The instant `asOf` of a question. An answer states what the supplied records support at that instant |

Identity rules:

1. Every comparison includes the relevant source. Equal-looking identifiers in different sources are distinct.
2. Record version, commit reference and stream position are three separate things, even when their values coincide.
3. An operation ID MUST survive retries. Each try gets a new attempt ID.
4. A new authorisation of changed content MUST increment the operation's revision.
5. Broker coordinates, trace IDs and provider references never establish operation identity.
6. Positions in different streams cannot be compared.

## 3. Documents

A consumer reads one document and produces one answer.

| Form | Members | Record types allowed |
| --- | --- | --- |
| Native | `format`, `records`, `question`. `format` is `"effect-receipts/0.2"` | `effect-receipt.v2`, `read-binding.v2`, `coverage-declaration.v1`, `observation.v1` |
| Legacy | `records`, `question`, and no `format` | `effect-receipt.v1`, `read-binding.v1`, `coverage-declaration.v1`, `observation.v1` |

On the wire a native document has exactly those three members, and [bundle.v2](../schemas/bundle.v2.schema.json) describes that wire form. A conformance fixture adds `title`, `origin` and `expected` to either form, so a fixture is not itself valid against bundle.v2. A consumer MUST accept those three extra members and MUST NOT let `expected` reach its logic.

A consumer MUST reject, with no answer:

- an unknown `format`, or, in a native document, any member other than the three wire members and the three fixture members;
- a record type not allowed for the document's form, including any mix of v1 and v2 receipts or bindings;
- duplicate members in any JSON object, and non-finite numbers;
- a `question` that does not match [question.v2](../schemas/question.v2.schema.json);
- a native `trace` question with no `source`, or a native `effects` question with no `operation.source`.

A file MAY hold one native document per UTF-8 line. Each stands alone.

## 4. Records

Every record has `type`, `id` and `source`. The schemas in [`../schemas`](../schemas/) are normative for structure. Unknown members are invalid.

### 4.1 Effect receipt

Written by the system that committed the effect. Binds one record version to an operation, or to a batch, and to an attempt.

| Field | v1 | v2 | Meaning |
| --- | --- | --- | --- |
| `operation` | `{id, revision}` | `{source, id, revision}` | Required unless `batch` is present. In v2, `source` is the operation issuer |
| `batch` | Optional | Optional | `{operations}` in place of `operation`, with optional `inputEvents`. At least two operations. The pairing of effect to operation is not recorded |
| `attempt` | Required | Required | Attempt ID |
| `effect` | Required | Required | `{commit, record, version}`, with optional `value` and `position: {stream, at}` |
| `occurredAt` | Required | Required | The source's commit time |
| `availableAt` | Absent | Required | The earliest time this receipt was available as evidence. A receipt whose `availableAt` is before its `occurredAt` is invalid |
| `atomic` | Required | Required | `true` only if the receipt was committed in the same transaction as the effect |
| `inputEvent` | Optional | Optional | `{source, id}` |
| `inputs`, `resolved` | Optional | Optional | Record versions read, and build or configuration references. Not used by either question |

A record has exactly one of `operation` and `batch`.

### 4.2 Read binding

Written by whatever produced an output. States the exact record versions it read.

| Field | v1 | v2 | Meaning |
| --- | --- | --- | --- |
| `output` | Required | Required | An object identifying the output |
| `producedBy` | Required | Required | The run or attempt that produced it |
| `reads` | Required | Required | A nonempty ordered list of distinct `{source, record, version}` |
| `kind` | Absent | Required | `scalar`, `join` or `aggregate` |
| `membership` | See below | See below | `{complete}`, with optional `selector` and `snapshot` |
| `availableAt` | Absent | Required | The earliest time this binding was available as evidence |
| `transform` | Optional | Optional | Not used by either question |

Semantic checks. A binding that fails one is invalid:

| Form | Rule |
| --- | --- |
| Both | No two entries in `reads` are the same record version |
| v2 `scalar` | Exactly one read. No `membership` |
| v2 `join` | At least two reads. No `membership` |
| v2 `aggregate` | At least one read. `membership` is required, even for one member |
| v1 | More than one read requires `membership` |

### 4.3 Coverage declaration

An attributed assertion that the records for one stream are complete over an interval. One type serves both forms.

| Field | Meaning |
| --- | --- |
| `declaredBy` | The party making the assertion |
| `scope.stream` | The stream covered, within `source` |
| `interval` | `{from, through}`, inclusive nonnegative positions |
| `level` | `partial`, `attempts-complete` or `settled` |
| `observedAt`, `expires` | Usable from `observedAt` inclusive until `expires` exclusive |
| `holes` | Optional list of `{from, through}` |
| `basis` | Optional text |

Semantic checks. A declaration that fails one is invalid: `from` is not after `through`; `observedAt` is before `expires`; every hole lies inside the interval, has `from` not after `through`, and no two holes overlap.

### 4.4 Observation

A reading of record versions in one stream, by an observer that read the system of record independently of the producer. One type serves both forms.

| Field | Meaning |
| --- | --- |
| `observer` | Who took the reading |
| `stream` | The stream read, within `source` |
| `observedAt` | When the reading was taken |
| `items` | Zero or more `{record, version, at}`, each with optional `commit`, `value`, `inputEvent` and `reference` |

`at` is the item's position in the stream. `reference` is a provider correlation value. It is carried for display and MUST NOT be used to attribute an effect.

## 5. Time

A timestamp is RFC 3339 with a full date, an uppercase `T`, seconds, at most six fractional digits, and either uppercase `Z` or a numeric offset `±hh:mm`. A timestamp without an offset is invalid. Timestamps are compared as instants, after applying offsets.

Each record has an availability time:

| Record | Availability time |
| --- | --- |
| `effect-receipt.v2`, `read-binding.v2` | `availableAt` |
| `effect-receipt.v1` | `occurredAt` |
| `observation.v1`, `coverage-declaration.v1` | `observedAt` |
| `read-binding.v1` | None. It is always treated as available |

## 6. Admission

Admission runs in this order.

1. **Validate every record**, structurally against its schema and then against the semantic checks in section 4. This includes records that step 2 will exclude. One invalid record makes the whole document invalid.
2. **Exclude records not yet available.** A record whose availability time is after the cutoff takes no part in anything below, with the single exception in section 8.2 rule 5.
3. **Collapse identical records.** Records with the same `(type, source, id)` and the same content count once. Content is compared as JSON values: object member order is insignificant, array order matters, and `true`, `1` and `"1"` differ.
4. **Set conflicts aside.** Two or more different contents under one `(type, source, id)` are a conflict. None of the variants is used as evidence. Sections 8 and 9 say when a conflict affects an answer.

Record order MUST NOT change any answer. Wherever an order among records matters, records are taken in ascending order of `(type, source, id)`†.

## 7. Claim grades

In increasing order:

| Grade | Minimum evidence | Does not establish |
| --- | --- | --- |
| `unknown` | None, or conflicting or contradicted records | Anything, including absence |
| `related` | A shared key or reference, or an aggregate whose membership is incomplete | That one produced the other |
| `contributed` | A read binding from the output to an exact record version | Which operation wrote that version |
| `produced` | An atomic, per-effect receipt for that version, not contradicted | Why the code chose the value, or whether the effect was permitted |

A consumer reports the highest grade the records support and names what is missing for the next. Grades MUST NOT be collapsed into a score.

## 8. The `trace` question

*Which record versions did this output read, and which operation produced each?*

```json
{"ask": "trace", "source": "mock-bank-a/export",
 "output": {"report": "R01", "period": "2026-06-30", "cell": "branch-01"},
 "asOf": "2026-07-01T00:00:00Z"}
```

`source` names the exporter. It is required in a native question and optional in a legacy one.

### 8.1 Finding the binding

A binding matches when its `output` equals the question's `output` as a JSON value, and, if the question has `source`, the binding's `source` equals it.

| Situation | Answer |
| --- | --- |
| A conflict among bindings has a variant that matches, or more than one admitted binding matches | Grade `unknown`, `stopsAt: "output"`, `reads: []`, `reason: "conflicting read bindings for this output"`. `conflicts` lists the keys of matching conflicts only. Two admitted bindings with different IDs are rivals, not a conflict, and are not listed |
| No binding matches | Grade `unknown`, `stopsAt: "output"`, `reads: []`, `conflicts: []`, and `missing: ["read-binding.v1"]` in a legacy document or `["read-binding.v2"]` in a native one |
| Exactly one matches | Continue with 8.2 |

### 8.2 Grading each read

Take the binding's reads in order. For each read `{source, record, version}`, a receipt matches when its `source`, `effect.record` and `effect.version` equal the read's. Apply the first rule that fits†.

| # | Condition | Read grade | Extra members |
| --- | --- | --- | --- |
| 1 | A receipt conflict has a variant that matches, or more than one admitted receipt matches | `unknown` | `reason: "conflicting receipts for this record version"` |
| 2 | An observation conflict, in the read's source, has a variant with an item for this record and version | `unknown` | `reason: "conflicting observations for this record version"` |
| 3 | The one matching receipt belongs to a reused attempt (8.3) | `unknown` | `reason: "reused attempt"` |
| 4 | No admitted receipt matches, but a receipt in the document matches and its `occurredAt` is after the cutoff | `unknown` | `reason: "commit after cutoff"` |
| 5 | No admitted receipt matches | `contributed` | `missing: "effect-receipt.v1"` in a legacy document, `"effect-receipt.v2"` in a native one |
| 6 | An observation contradicts the receipt (8.4) | `unknown` | `reason: "receipt contradicted by an observation"`, `contradiction: {observation, field}` |
| 7 | The receipt has `batch` | `contributed` | `candidates`: the batch operations, `missing: "per-effect receipt"` |
| 8 | The receipt has `atomic: false` | `contributed` | `candidates`: a list holding the one operation, `missing: "atomic effect-receipt.v1"` or `"atomic effect-receipt.v2"` |
| 9 | Otherwise | `produced` | `operation`, `attempt`, `receipt` (the receipt's `id`), `corroborated`, `inputEvent` when the receipt has one, and `value` when the receipt has `effect.value` |

Rule 4 is the one place an excluded record is consulted. It can only lower an answer. A receipt whose commit was before the cutoff but which became available after it is simply missing, and rule 5 applies.

`corroborated` is `true` when an admitted observation in the receipt's source has an item for the same record and version.

### 8.3 Reused attempts

Among the admitted receipts of the document's receipt type, group by `(source, attempt)`. An attempt is reused when its receipts do not all share the same operation, batch, input event and `effect.commit`. One attempt MAY write several record versions in one transaction, provided those four agree.

### 8.4 Contradiction

An admitted observation in the receipt's source contradicts the receipt when one of its items has the receipt's record and version and differs on a field present on both sides. Fields are checked in the order `commit`, `value`, `inputEvent`. The item's `commit` and `value` are compared with the receipt's `effect.commit` and `effect.value`; the item's `inputEvent` with the receipt's `inputEvent`. Report the first observation, in admission order, and the first field that differs.

### 8.5 The output's grade

The output's grade is the lowest grade among its reads. If the binding has `membership.complete: false`, the grade is then capped at `related` and `missing` is `["complete membership"]`. The cap never raises a grade. Each read keeps its own grade.

`conflicts` lists every receipt or observation conflict, in the sense of section 6, that meets the condition of rule 1 or rule 2 for any read, each once, in ascending order of type, source and ID. Rival receipts with different IDs are not listed.

## 9. The `effects` question

*How many committed effects does this operation have in this stream?*

```json
{"ask": "effects",
 "operation": {"source": "stock-eu/orders", "id": "shipment-41/line-2", "revision": 1},
 "scope": {"source": "stock-eu", "stream": "stock_movements/west", "from": 1, "through": 100},
 "asOf": "2026-07-02T00:00:00Z"}
```

`scope.source` is the ledger. `operation.source` is the issuer; it is required in a native question. In a legacy document the issuer is taken to be the ledger, for the question and for every receipt†. If `revision` is omitted, every revision counts. A scope whose `from` is after `through` is invalid.

### 9.1 Coverage

Consider admitted declarations with the scope's source and stream.

1. A declaration is current when `observedAt` is not after the cutoff and the cutoff is before `expires`.
2. If none is current, coverage is `partial` and `uncovered` is the whole scope, with reason `"declaration expired or not yet made"` if any such declaration was admitted, otherwise `"no declaration"`.
3. For a current declaration, the gaps are, in position order: the part of the scope before its interval, reason `"expired"`; the overlap of the scope with each hole, reason `"hole"`; the part of the scope after its interval, reason `"pending"`.
4. If any current declaration has no gaps, coverage is the strongest level among those, and `uncovered` is empty. Declarations are never stitched together.
5. Otherwise coverage is `partial`, and `uncovered` is the gaps of the current declaration with the fewest uncovered positions, breaking ties by lowest ID.

### 9.2 Placing receipts

The observed versions are the items of admitted observations with the scope's source and stream whose `at` lies in the scope. If a record version is observed more than once, the first item in admission order is used†.

An admitted receipt of the document's receipt type is in the stream when:

- it has `effect.position`, its source and that position's stream equal the scope's, and `at` lies in the scope; or
- it has no `effect.position`, its source equals the scope's, and its record version is among the observed versions. Its position is then the observed item's `at`.

A receipt with a position outside the scope is not in the stream, even if its version was observed there†.

### 9.3 Classifying receipts

For each receipt in the stream, apply the first rule that fits†.

| # | Condition | Result |
| --- | --- | --- |
| 1 | Two or more admitted receipts in the scope's source name this record version, whatever their positions | Ambiguous, `"competing receipts for one record version"`, with `receipt`. One entry per such receipt in the stream |
| 2 | The receipt belongs to a reused attempt (8.3) | Ambiguous, `"reused attempt"` |
| 3 | It has `batch` | Ambiguous, `"batch-level receipt"` |
| 4 | It has `atomic: false` | Ambiguous, `"non-atomic receipt"` |
| 5 | An observation contradicts it (8.4) | Ambiguous, `"receipt contradicted by an observation"` |
| 6 | Its operation is the one asked about | Attributed |
| 7 | Otherwise | It belongs to another operation. Neither attributed nor ambiguous |

Each ambiguous entry carries `record`, `version` and `at`. Only rule 1 entries carry `receipt`.

### 9.4 Conflicts

Only conflicts whose source is the scope's source are considered.

| Conflict among | Relevant when | Effect |
| --- | --- | --- |
| Receipts | A variant is in the stream, or names a record version that a receipt in the stream names | One ambiguous entry `{reason: "conflicting payloads under one receipt ID", receipt}`. Every record version a variant names loses its attribution |
| Declarations | A variant has the scope's stream, an interval overlapping the scope, and `expires` after the cutoff | Coverage becomes `partial`. `uncovered` becomes the whole scope with reason `"conflicting declarations"` |
| Observations | A variant has an item that names a record version a receipt in the stream names, or an item in the scope's stream within the scope | One ambiguous entry `{reason: "conflicting observations"}` per conflicting observation ID. The affected record versions lose their attribution |

A relevant conflict is listed in `conflicts`. Record versions affected by a relevant conflict are contested.

### 9.5 Unreceipted effects

Every observed version that no receipt in the stream names, and that is not contested, is ambiguous with reason `"observed effect with no receipt"`. The entry carries `record`, `version`, `at`, and `reference` if the item has one.

### 9.6 The count

- `effects` lists the attributed effects in ascending position, each with `record`, `version`, `at`, `attempt` and `receipt`.
- `atLeast` is the number of attributed effects.
- `exact` equals `atLeast` when coverage is `settled`, nothing is ambiguous and no conflict is relevant. Otherwise it is `null`.
- `ambiguous` is ordered by position, entries with no position first, then by record, then by receipt ID.
- `conflicts` is in ascending order of type, source and ID, each key once.

`attempts-complete` and `partial` both yield only a lower bound. A failed attempt that committed nothing leaves no record and cannot be inferred. Whether two effects for one operation is a duplicate is a business rule and is not answered here.

## 10. Answers

Member names and strings are normative. [answer.v2](../schemas/answer.v2.schema.json) gives the structure.

**`trace`**

| Member | Present | Value |
| --- | --- | --- |
| `ask` | Always | `"trace"` |
| `grade` | Always | The output's grade |
| `reads` | Always | One entry per read, in the binding's order. Empty when the path stops at the output |
| `conflicts` | Always | Keys `{type, source, id}` |
| `stopsAt` | When no single binding was used | `"output"` |
| `binding`, `producedBy` | When a binding was used | From the binding |
| `missing` | See 8.1 and 8.5 | A list with one string |
| `reason` | When bindings conflict | See 8.1 |

Each read has `source`, `record`, `version`, `grade`, and the extra members from 8.2. In a `produced` read, `operation` is copied from the receipt unchanged, so a v2 operation includes its `source`.

**`effects`**

| Member | Value |
| --- | --- |
| `ask` | `"effects"` |
| `operation` | As asked |
| `coverage` | `partial`, `attempts-complete` or `settled` |
| `atLeast`, `exact` | See 9.6 |
| `effects`, `ambiguous` | See 9.6 |
| `ambiguousCount` | Length of `ambiguous` |
| `uncovered` | Ranges `{from, through, reason}` in position order |
| `conflicts` | Keys `{type, source, id}` |

## 11. Trust model

Every record is an assertion by its producer. The draft attributes assertions and makes them checkable against each other. It does not make any of them true.

| Concern | Position |
| --- | --- |
| A faulty producer | The service under investigation may also emit the receipt. An independent observation of the same commit is the available cross-check. Reading the receipt twice does not corroborate it |
| A wrong operation with the right commit and value | Detectable only when the system of record stores an independent attribute, such as the input event, that an observation carries |
| Declarations | A declaration is only as good as its declarer |
| Atomicity | `atomic: true` is the producer's claim |
| Sender identity and grants | Resolved before a bundle is accepted, outside this draft |

## 12. Producer tests

A producer states which record families it supports. One that claims atomic writes MUST commit the binding of version, operation, attempt and input together with the effect. If the link cannot be verified, it abstains or emits `atomic: false`. It never invents a commit time from a client clock.

| Exercise | Required observation |
| --- | --- |
| Abort after writing the effect and receipt | Both disappear |
| Redeliver one event | The operation is stable and attempts differ. Only committed versions count |
| Exit after commit, before acknowledgement | A new reader can recover the committed effects. Replay does not erase history |
| Correct a record after an export | The original binding stays pinned to the version actually read |
| Disagree on an observed input or value | Attribution stops at that version |
| Lack a per-effect pairing in a batch | Only candidate operations are returned |
| Observe an open stream | No exact count, including zero |

## 13. Consumer conformance

A consumer conforms to draft 0.2 when, for every case in [`../corpus`](../corpus/):

1. every member of `expected` appears in its answer with the same value, compared recursively with type-sensitive equality, lists matching in length and order;
2. the same holds with `records` reversed, and with every record delivered twice;
3. it refuses malformed input with no answer.

The corpus holds 31 cases: 18 from draft 0.1 and 7 aggregate cases in legacy form, and 6 in native form.
