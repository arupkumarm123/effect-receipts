# Role A dry run: report

Consumer: `consumer.mjs` (Node.js 22, standard library only, about 610 lines including a strict JSON parser and a minimal JSON Schema validator).

```
node consumer.mjs <case-file>   # answer as JSON on stdout, exit 0; invalid input: exit 2, nothing on stdout
node run.mjs                    # 31 cases plain, reversed, doubled; 31 malformed inputs; null/0 check
node extra.mjs                  # self-checks for rules the corpus does not exercise (my reading only)
```

The runner strips `expected` from each case, writes the rest to a temporary file and runs the consumer on that file as a separate process. The consumer itself never references `expected`.

## Results

First complete run: 31 of 31 passed, with no code change before or after. `FIRST_RUN.md` is the untouched output. `consumer.mjs` and `run.mjs` have not been edited since that run, so the final result is the same run: `final_run.txt`.

| Check | Result |
| --- | --- |
| 31 cases, records as given | 31 pass |
| 31 cases, records reversed | 31 pass |
| 31 cases, every record delivered twice | 31 pass |
| Malformed inputs refused with exit 2 and empty stdout | 31 of 31 |
| `null` against `0` in the comparison | distinguished both ways |
| Every answer validated against `answer.v2` | all valid |

Per case, all three columns pass: 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, A01, A02, A03, A04, A05, A06, A07, B01, B02, B03, B04, B05, B06.

Malformed inputs tried: receipt with `atomic` removed, with an unknown member, with both `operation` and `batch` (each in legacy and native form); receipt with neither `operation` nor `batch`; `availableAt` before `occurredAt`; timestamp without offset, with lowercase `z`, with seven fractional digits; an invalid record that is also after the cutoff; unknown `format`; unknown member in a native document; v1 receipt in a native document; v2 receipt in a legacy document; unknown record type; native `trace` without `source`; unknown `ask`; unknown question member; scope with `from` after `through`; repeated read; aggregate without `membership`; scalar with two reads; declaration with `observedAt` equal to `expires`, a hole outside the interval, overlapping holes; duplicate object member; `1e999`; truncated JSON; `records` not a list.

## What a clean first run does and does not show

- I read no `expected` value before the first run. No case was passed by reading its answer.
- After the first run I printed all 31 `expected` values beside my full answers, to check the runner was really comparing. So every later statement of mine about what the corpus "confirms" comes from having read `expected`.
- Three literal strings were guesses that happened to be right: `missing: ["read-binding.v1"]` in 8.1 (the text never gives the string), `value` taken from `effect.value` in 8.2 rule 9, and rival receipts not being listed in `conflicts` (A07). A different reasonable reading would have failed 14, 16 and possibly A07.
- `expected` is thin in many cases. 07, 09 and B05 assert three members; B04 asserts two. A clean pass says less than 31 of 31 suggests.

## What I believe is wrong, as distinct from unclear

1. **`bundle.v2.schema.json` rejects all six native corpus files.** It allows only `format`, `records`, `question`; B01 to B06 also carry `title`, `origin`, `expected`. Section 3 contradicts itself in the same way ("Exactly ..." and "reject any member other than those listed", then "a fixture MAY add title, origin and expected to either form"). Checked by running my validator: B01 fails as shipped and passes once the three extras are removed.
2. **The schemas do not enforce section 5.** `format: date-time` is annotation-only by default in draft 2020-12, and where enforced it follows RFC 3339, which allows lowercase `t` and `z` and any number of fractional digits. An implementer who trusts "the schemas are normative for structure" and uses a stock validator will accept timestamps section 5 forbids.
3. **9.4, observation conflicts: the ambiguous entry cannot identify its conflict.** The text asks for one entry `{reason: "conflicting observations"}` per conflicting observation ID, but the entry has no ID member and the `ambiguous` item in `answer.v2` has none to offer. Two such conflicts give two identical entries.
4. **Section 7 and section 10 disagree on `missing`.** Section 7 says the consumer names what is missing for the next grade. Section 10 and the corpus give an output-level `missing` only for no binding and incomplete membership; an output graded `contributed` or `unknown` names nothing at the top level.
5. **8.1 and 8.5 treat rivals differently.** Two different bindings for one output put "the conflicting binding keys" in `conflicts`; two different receipts for one version put nothing there (A07 expects `conflicts: []`). One of the two is probably unintended.
6. **Order of admission steps hides conflicts.** Because exclusion precedes conflict detection, a second payload under an existing ID that becomes available after the cutoff is ignored and the first is used as clean evidence, up to `produced`. In legacy form the availability time is `occurredAt`, which is producer-supplied content. That may be intended ("what the records support at that instant") but it is the one place I found where the consumer answers confidently while the document contains a contradiction of the very record used.
7. **v2 `availableAt` is part of record identity for conflicts.** The same receipt relayed by two paths with different `availableAt` values is a conflict and is set aside, which lowers the answer. Probably not intended for a field described as "the earliest time this receipt was available".
8. **9.1 reason strings.** A position range before the declared interval is labelled `"expired"` and one after it `"pending"`. These are time words applied to positions, and `"expired"` collides with `"declaration expired or not yet made"`. The corpus (case 12) asserts them, so this is a naming defect, not a mismatch.
9. **4.1 against the schema.** The table gives `batch` as `{operations, inputEvents}`; the schema makes `inputEvents` optional. The schema's v2 `oneOf` for bindings does not express "scalar and join: no membership"; only the text does.

I found no case where the specification text and a corpus `expected` disagree.

## Rules implemented from the text but not checkable against the corpus

Each has a self-check in `extra.mjs`, which tests only my own reading.

- 8.1: conflicting read bindings, and more than one distinct binding matching.
- 8.2 rule 1 for a true receipt conflict (A07 covers only rivals); rule 2 (observation conflict) and its entry in `conflicts`.
- 8.2 rule 5 for a v2 receipt committed before the cutoff but available after it; a v2 binding not yet available.
- 8.2: `missing: "effect-receipt.v2"`, `"atomic effect-receipt.v2"`, `["read-binding.v2"]` (only the v1 strings are asserted).
- 8.2: precedence between rules, beyond what single-cause cases show. No case has a read that meets two conditions.
- 8.4: `commit` as the contradicting field; several items or observations for one version.
- 8.5: the membership cap on a grade that is already `contributed` or `unknown`.
- 4.2: `scalar` and `join` bindings and their semantic checks.
- 9.1: holes; choice between several current declarations (fewest uncovered positions, tie by ID); strongest level among several gap-free declarations.
- 9.2: placing a receipt that has no `effect.position` by an observed item. Every receipt in every `effects` case carries a position, so this whole branch is unexercised. Also the first-item rule for a version observed twice, and the dagger rule about a stated position outside the scope.
- 9.3 rules 1, 2, 3, 4 and 5 in `effects`; whether their entries carry `receipt`.
- 9.4: observation conflicts; the reason strings for receipt and declaration conflicts (05 and B06 produce them but do not assert them); the `uncovered` range for `"conflicting declarations"`.
- 9: omitted `revision`; a native operation with the right ID from another issuer; a legacy question carrying `operation.source`.
- 9.6: ordering of `ambiguous`, including entries with no position.
- 3: line-delimited native documents; duplicate members; non-finite numbers; unknown members in a legacy document.
- 5: offsets other than `Z`, fractional seconds, comparison as instants. Every timestamp in the corpus ends in `Z` and has whole seconds (checked by search).
- 6: content comparison details (`1` against `1.0`, member order), collation of `(type, source, id)` for non-ASCII strings.

## Process notes

- Order followed: handover, specification, consolidation notes, schemas; then four case files with `expected` stripped (18, 08, B01, 13) to see data shapes; then the whole consumer; then the first run.
- Failure classification: there were no first-run failures, so there is nothing to classify as (a), (b) or (c). The ambiguity log holds the points where I had to guess.
- Time: not measured. Roughly half reading and half building; no debugging of corpus cases was needed.
- `reference/`: not present in my copy and not looked for. I found no other implementation of this specification and did not search for one.
- Files read outside `/home/claude/dryrun/`: none. One tool result (my dump of the schema files) was truncated and the harness reported saving a copy under `/root/.claude/`; I did not open it and re-read the missing part from `schemas/` instead. No network, web search or git was used.
