# Effect receipts

A draft specification for recording which committed effect belongs to which business operation, and how far that can be shown. It exists so that a system such as a regulatory reporting tool can trace a reported value back to the write that produced it and locate a discrepancy.

**Status: private working draft 0.1.** One author, no external implementer, no independent validation. All data is synthetic. Do not publish or circulate without clearing it first.

## Contents

| Path | What it holds |
| --- | --- |
| [spec/effect-receipts-0.1.md](spec/effect-receipts-0.1.md) | The specification: vocabulary, four record types, claim grades, questions and answers |
| [schemas/](schemas/) | One JSON Schema (draft 2020-12) per record type |
| [corpus/](corpus/) | Eighteen conformance cases, each a bundle of records, a question and the expected answer |
| [reference/consumer.py](reference/consumer.py) | A reference consumer. Python 3.11+, standard library only |
| [HANDOVER.md](HANDOVER.md) | Brief for an independent implementer: what to build, acceptance and what to report back |
| [REPORT.md](REPORT.md) | Results, what building the corpus changed in the draft, and known limits |

## Try it

```sh
python3 reference/consumer.py corpus/16-clearfile-branch-01.json
python3 reference/consumer.py --check corpus/
python3 -m unittest discover -s reference -v
```

The first command traces one reported cell to a ledger write and prints the grade for each link. The second checks all eighteen cases. Exit code 0 means an answer was produced, including `unknown`. Exit code 2 means the input could not be checked.

## The four records

| Record | Written by | States |
| --- | --- | --- |
| Effect receipt | The producer, in the effect's transaction | This committed record version belongs to this operation, attempt and input event |
| Read binding | Whatever produced an output | This output was read from these exact record versions |
| Coverage declaration | A named party | The records for this stream are complete over this interval, until this time |
| Observation | An observer independent of the producer | These record versions were seen in this stream |

## What a consumer may conclude

| Grade | Needs |
| --- | --- |
| `unknown` | Nothing, or conflicting records |
| `related` | A shared key, reference or time window |
| `contributed` | A read binding to an exact record version |
| `produced` | An atomic effect receipt for that version |

An exact count, or absence, needs a `settled` coverage declaration that is current and covers the question. Without one the answer is a lower bound.

## Conformance

A consumer conforms to draft 0.1 if it returns the expected answer for every case in `corpus/`. Ten of the eighteen cases expect an abstention. No producer conformance test exists yet.
