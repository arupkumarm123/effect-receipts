# Handover for implementers

You are being asked to implement draft 0.2 of the effect receipts specification, independently, and to report where it was unclear. The second part matters as much as the first. This draft has had one author. Your implementation is its first outside test.

Everything here is synthetic and private. Do not publish or share it.

## What the specification is for

A reporting system shows a value that does not match its control. Someone needs to know which upstream write produced that value. Today that takes days of log reading, and often ends in a guess.

The specification defines four small records that upstream systems emit, and the rules for what a reader may conclude from them. The reader's most important duty is to say "unknown" when the records do not settle the question.

## What you have

| File | Use |
| --- | --- |
| `spec/effect-receipts-0.2-consolidated.md` | The specification, in one document. Sections 3 to 10 are what you implement |
| `schemas/*.schema.json` | JSON Schema, draft 2020-12, for each record type |
| `corpus/*.json` | 31 cases. Each has `records`, a `question` and the `expected` answer. 25 are in legacy form and 6 in native form |
| `CONSOLIDATION-NOTES.md` | Known problems, including rules the corpus does not test. Read it so you do not spend time on gaps already found |
| `reference/` | The author's implementation. **Do not open it until you have finished** |

The last row is the one rule of this exercise. If you read the reference first, the test shows only that two programs agree. Its tests are in the same folder and are covered by the same rule.

## Choose a role

There are two things to build. Take one, or both.

| Role | You build | Rough size |
| --- | --- | --- |
| A. Consumer | A program that reads a bundle and a question and returns an answer | A few hundred lines |
| B. Producer | A change to a real service so that it emits the records for one scenario | One service, one database table, one export job |

Use any language. A consumer in a language other than Python is more useful, because it rules out shared habits with the reference.

## Role A: build a consumer

### Input

One JSON file. A native case also has `format`; a legacy case does not. Section 3 of the specification explains the two forms.

```json
{
  "format": "effect-receipts/0.2",
  "records": [ ],
  "question": { "ask": "trace" },
  "expected": { }
}
```

Your program reads `format`, `records` and `question` and produces an answer. It must not read `expected`.

### What to implement

1. **Document and record checks**, sections 3 and 4. Validate every record against its schema and the semantic checks. Refuse the whole document if anything is invalid.
2. **Time and admission**, sections 5 and 6. Exclude records not yet available at the cutoff, collapse identical records and set conflicts aside.
3. **The `trace` question**, section 8.
4. **The `effects` question**, section 9.
5. **The answer format**, section 10.

### Acceptance

Your consumer passes when all of these hold.

1. For each of the 31 cases, every member of `expected` appears in your answer with the same value. Lists match by position and length. Members of your answer that `expected` does not mention are ignored.
2. Reversing `records`, or appending a second copy of every record, changes no answer.
3. A bundle with one invalid record produces no answer and a non-zero exit. Try a receipt with `atomic` removed, with an unknown member added, and with both `operation` and `batch`.
4. `null` and `0` are different. An `exact` of `null` must not satisfy an expected `0`, or the reverse.

Many of the cases expect an abstention. If your consumer answers more confidently than `expected` on any case, that is a failure, even if the answer looks reasonable.

### Suggested order

Start with the legacy cases. Case 18, then 16, 14, 13, 17 and 15 cover `trace`. Then 08, 02, 03 and 01 for `effects`, and the rest of 01 to 18. Then A01 to A07 for aggregates, and B01 to B06 for the native form.

## Role B: build a producer

Section 12 of the specification lists the producer exercises. No automated producer test exists. The acceptance below is the working minimum, and your experience will shape the real one.

### Scenario

Use any service you control that consumes a message, writes one row in a transaction, and is later read by an export. The author's own example is a loan loader: event `loan-L2` arrives, the service writes ledger row L2 at version 701 with value 260, and an export job reads that row into a report.

### What to emit

| Record | Emitted by | Requirement |
| --- | --- | --- |
| `effect-receipt.v1` | The service that writes the row | Written in the same database transaction as the row |
| `read-binding.v1` | The export job | Names the exact record version it read, not the latest |
| `observation.v1` | A reader of the table's change feed, or a plain query run by someone else | Independent of the service's own code path |
| `coverage-declaration.v1` | Whoever owns the table | States the stream, the interval and an expiry |

### Acceptance

1. Run your scenario, collect the four records into a bundle, and ask the `trace` question for one export cell. A conforming consumer returns `produced`.
2. **Rollback.** Force the transaction to roll back after the receipt is written. Neither the row nor the receipt exists afterwards.
3. **Retry.** Deliver the same event twice. The two attempts have different attempt IDs and the same operation ID. If both commit, there are two receipts and two record versions.
4. **Crash.** Kill the service between the write and the acknowledgement. After restart, the answer to `effects` for that operation matches what is in the table.
5. **No guessing.** If your service handles several events in one transaction and cannot pair rows with events, it emits `batch`, and the consumer returns `contributed`.

If you cannot write the receipt in the row's transaction, set `atomic` to `false` and say why. That is a valid and useful result.

### Questions you will have to answer yourself

The draft does not say how to do these. Record what you chose.

- Where the record version comes from. The draft assumes the source can supply one.
- Where the operation ID comes from, and how it reaches the code that writes the row.
- How the receipt leaves the database: a second table, an outbox, the change feed.

## What the draft does not define

Do not invent behaviour for these. Note where you hit them.

| Gap | Effect on you |
| --- | --- |
| No record for an attempt that committed nothing | A failed or abandoned attempt leaves no trace |
| `attempts-complete` behaves like `partial` | Implement it as the specification states. It is likely to change |
| Rules the corpus does not test | Listed in `CONSOLIDATION-NOTES.md`. Implement them from the text and say which you could not check |
| No question for "all versions of one record" | You cannot ask whether a later write happened before a cutoff |
| Input event payloads are not carried | A trace gives the event's identity, not its contents |
| Sender authentication, signing and transport | Out of scope. Read files |
| Aggregates over long histories | Only `membership.complete` exists |

## What to send back

1. **Your implementation,** with instructions to run it.
2. **A results table:** each case, pass or fail, on your first complete run. Do not tidy this up afterwards. First-run failures are the most useful data.
3. **An ambiguity log.** One line for every point where you had to guess, reread, or look at `expected` to find out what the specification meant. Give the section and what you assumed. Format:

   ```
   9.5 | unclear whether a contradicted receipt also counts as "observed with no receipt" | assumed no
   ```

4. **Anything you think is wrong,** as distinct from unclear.
5. **Time spent,** split roughly into reading, building and debugging.
6. **Whether you opened `reference/`,** and when.

A short log with honest entries is worth more than a clean pass.

## After you finish

Open `reference/consumer.py` and compare. Wherever your reading of the specification differs from the author's and both pass the corpus, the corpus has a hole. List those too.
