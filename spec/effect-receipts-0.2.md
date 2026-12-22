# Effect Receipts 0.2

Private working draft · 22 December 2026

## 1. Contract and compatibility

This release incorporates [0.1 sections 1–7](effect-receipts-0.1.md) with the following normative changes. This document takes precedence. The four record families and the `trace` and `effects` questions remain. The claim grades in increasing order are `unknown`, `related`, `contributed` and `produced`. No grade grants authority to act. Mechanism, correctness, authorisation and disclosure remain separate assessments.

A native document MUST match [bundle.v2](../schemas/bundle.v2.schema.json). It contains exactly `format` equal to `effect-receipts/0.2`, `records` and `question`. Resolve the schema URNs from the files in [schemas](../schemas/) locally. A stream MAY contain one complete document per UTF-8 JSON line. Each document stands alone. The reference CLI buffers a file and emits answers in order only after every document succeeds.

| Family | Native schema | Identity and meaning |
| --- | --- | --- |
| Committed write | [effect-receipt.v2](../schemas/effect-receipt.v2.schema.json) | The system that committed the effect binds it to an operation or batch and execution attempt. Include the operation issuer and availability time. |
| Output | [read-binding.v2](../schemas/read-binding.v2.schema.json) | The exporter identifies the actual versions it read, output kind and availability time. |
| Independent reading | [observation.v1](../schemas/observation.v1.schema.json) | The observer reports the versions seen on one source stream. |
| Coverage assertion | [coverage-declaration.v1](../schemas/coverage-declaration.v1.schema.json) | A named declarer states the extent and lifetime of coverage. |

The [question](../schemas/question.v2.schema.json) and [answer](../schemas/answer.v2.schema.json) schemas describe the common structures. Native source requirements are additionally enforced by the envelope. The semantic rules below apply even if structural validation succeeds. An invalid document MUST produce no answer. An ambiguous but valid document MUST return the supported lower grade or count and give the reason.

Conformance fixtures MAY wrap the three members with `title`, `origin` and `expected`. Test runners MUST keep expectations out of the query. For 0.1 compatibility an unversioned document uses only v1 records. A consumer MUST reject unknown formats and mixing v1 and v2 writes or bindings. The 0.1 branch preserves original behaviour. Legacy fixtures in this release also use the stricter consistency checks below. A legacy multi-read binding without membership is invalid. An unqualified legacy trace is safe only inside one authorised output namespace.

## 2. Identity and execution

1. A source MUST distinguish institution, system and any incarnation that can reuse identifiers. Resolve grants before accepting a bundle. Every comparison includes the relevant source. Equal-looking identifiers in different sources MUST remain distinct. A record's admission key is `(type, source, id)`. A written version's key is `(source, record, version)`. Separate record version, commit reference and stream position even if their displayed values coincide.
2. A native `trace` question MUST identify the exporter's `source` as well as `output`. Match both. An output selector is an opaque object. Compare JSON types and values exactly. Object order is insignificant and array order matters. Boolean true, integer 1 and string "1" are distinct. Duplicate JSON members and non-finite numbers are invalid.
3. A native operation is `{source, id, revision}`. The issuer can differ from the ledger and event producer. A native `effects` query specifies the issuer in `operation.source` and the ledger in `scope.source`. Only the revision may be omitted to include every revision. The issuer defaults to the ledger only for legacy records and queries.
4. Preserve the operation on retry and allocate a new attempt. A new authorisation of changed content for the same operation MUST increment its revision. A separately authorised correction MAY use a distinct operation. Broker delivery coordinates and trace IDs alone never establish operation identity.
5. One attempt may produce several versions in one transaction if its operation or batch, input event and commit reference agree. Different contexts for one source and attempt invalidate attribution for every affected version. Report `unknown` for affected reads and `ambiguous` entries for affected in-scope effects with reason `reused attempt`. Rival receipts for one version take precedence. Where a batch's individual assignments are unknown, emit `batch` and preserve candidates.

## 3. Time and admission

Use RFC 3339 with a full calendar date, uppercase T, seconds, up to six fractional digits and uppercase Z or an explicit numeric offset. Reject leap seconds and naive times. Compare instants after applying offsets. An evidence cutoff answers what the supplied records support at that instant. A reporting period or a business effective date is separate.

- Validate every record before filtering, even a future record. A receipt's `occurredAt` is the source's commit time. `availableAt` is the earliest time the assertion was available in the designated evidence source. A receipt available before its commit is invalid. Both v2 receipt and binding require availability. For a legacy receipt use the commit time. Assume a legacy binding was supplied by the cutoff.
- A receipt or binding available after `asOf` MUST NOT support a claim. An observation or declaration with `observedAt` after the cutoff is likewise excluded. Admission and deduplication use only eligible variants. A future variant cannot invalidate a current one. Preserve earlier answers as separate results.
- When an eligible binding points to a version whose only commit evidence is later than the cutoff, the read is `unknown` with reason `commit after cutoff`. This guard can only weaken the answer. A timely commit with a late receipt is simply missing evidence. A late commit cannot increase an `effects` count.
- Collapse identical records. Set aside all eligible variants of a conflicted key. Report affected keys once in lexicographic order by type, source and ID. A binding conflict stops at the output. A receipt conflict blocks that version. An observation conflict touching a read gives `unknown` with reason `conflicting observations for this record version`. For counts, suppress affected attributions and include one `conflicting observations` ambiguity per affected observation ID. A conflict with overlapping current coverage blocks exactness for the whole question and reports `conflicting declarations` as the uncovered reason.
- Compare shared observation fields in order of commit, value and input event using typed equality. Check disagreement before awarding attribution. An observer must read the system of record independently. Reading the receipt twice does not corroborate it.

## 4. Outputs and membership

The binding MUST supply a nonempty ordered list of distinct version identities. A `scalar` names one version. A `join` names at least two inputs. An `aggregate` has at least one listed member and MUST declare `membership.complete`, even for a singleton. Only an aggregate may carry membership. Use a complete population only with a defensible snapshot and selection. A cell digest or a total alone is insufficient.

Preserve the binding's order. Use the lowest supported member grade. Incomplete membership caps the output at `related` and adds `complete membership` to `missing`. It cannot raise an unknown grade. The reads retain their individual grades. A missing native binding names `read-binding.v2`. A missing native receipt names `effect-receipt.v2`. A non-atomic receipt uses `atomic effect-receipt.v2` as the missing link. All other unchanged fields and strings follow [the answer tables](effect-receipts-0.1.md#63-answer-reference).

## 5. Coverage and ordering

Intervals are inclusive nonnegative integers in one stream. Reject reversed bounds. Holes MUST lie inside the declaration, have valid bounds and be pairwise disjoint. The lifetime must be positive. Use a declaration only from observation inclusive until expiry exclusive.

A fully covering current declaration with the strongest level wins. Do not stitch partial declarations into a settled claim. For incomplete coverage select the single declaration with the fewest uncovered positions, breaking ties by declaration ID. Report the resulting gaps in position order. Source positions cannot order different streams.

An exact count, including zero, requires `settled` coverage of the whole range, no relevant conflict and no ambiguous effect. Otherwise `exact` MUST be null. Both `attempts-complete` and `partial` yield only lower bounds. A failed execution without a committed effect is outside this protocol. No attempt inventory can be inferred.

Order attributed effects by position then receipt ID. Order ambiguities by position (unplaced first), record, then receipt ID. When still tied, process assertions in admission-key order and items in observation order. Multiple receipts for one source version remain rivals even if their stated positions differ. Keep different versions of the same record distinct.

## 6. Producer tests

Producers MUST state which families they support. A service claiming atomic writes MUST commit the binding of version, operation, attempt and input together with the effect. Commit metadata that becomes visible only after commit may be attached from the same transaction's verifiable database evidence. If the link cannot be verified, abstain or emit a non-atomic assertion. Never invent a commit time from a client clock.

| Exercise | Required observation |
| --- | --- |
| Abort after writing the effect and receipt | Both disappear |
| Redeliver one event | The operation is stable and attempts differ. Count only committed versions. |
| Exit after commit before acknowledgement | A new reader can recover the committed effects. Replay must not erase history. |
| Correct a record after an export | The original export binding remains pinned to the actual read version |
| Disagree on an observed input or value | Attribution stops at that version |
| Lack a per-effect pairing in a batch | Only candidate operations are returned |
| Observe an open stream | No exact count, including zero |

## 7. Consumer tests and release status

The corpus includes the original 18 examples, seven aggregate cases A01–A07 and six native cases B01–B06. Compare every expected member recursively with type-sensitive equality and preserve list length and order. Repeat with records reversed and redelivered. Refuse malformed inputs. Run the independent schema checks described in the [README](../README.md). A conforming consumer need not use Python, PostgreSQL, Kafka or a particular transport.

This draft does not guarantee truth, authorisation, correct business rules, payload access or last-write-before-cutoff history. Cross-vendor validation, sender trust and a publication decision remain open.
