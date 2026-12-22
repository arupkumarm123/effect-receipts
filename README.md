# Effect receipts

A draft specification for recording which committed effect belongs to which business operation, and how far that can be shown. It exists so that a system such as a regulatory reporting tool can trace a reported value back to the write that produced it and locate a discrepancy.

**Private working draft 0.2.** Runtime Provenance is the first producer. Cross-vendor validation remains open. All data is synthetic. Do not publish or circulate without clearing it first.

## Contents

| Path | What it holds |
| --- | --- |
| [Draft 0.2, consolidated](spec/effect-receipts-0.2-consolidated.md) | Draft 0.2 as one document, for implementers |
| [Draft 0.2](spec/effect-receipts-0.2.md) | Current contract, profile, semantic rules and producer tests |
| [Draft 0.1](spec/effect-receipts-0.1.md) | Base vocabulary, questions and answer tables |
| [schemas/](schemas/) | Draft 2020-12 records, bundle, question and answer schemas |
| [corpus/](corpus/) | 31 conformance cases, each a bundle of records, a question and the expected answer |
| [reference/consumer.py](reference/consumer.py) | A reference consumer. Python 3.11+, standard library only |
| [HANDOVER.md](HANDOVER.md) | Brief for an independent implementer of 0.2 |
| [CONSOLIDATION-NOTES.md](CONSOLIDATION-NOTES.md) | Rules the corpus does not test, and inconsistencies found while consolidating |
| [REPORT.md](REPORT.md) | Historical report on 0.1 |

## Try it

```sh
python3 reference/consumer.py corpus/16-clearfile-branch-01.json
python3 reference/consumer.py corpus/B01-native-aggregate.json
python3 reference/consumer.py --check corpus/
python3 -m unittest discover -s reference -v
```

The first command traces one reported cell to a ledger write and prints the grade for each link. The second evaluates a native aggregate. The third checks the corpus. Exit code 0 means an answer was produced, including `unknown`. Exit code 2 means the input could not be checked.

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

Run the checks above with Python 3.11 or newer. Install `jsonschema[format]>=4.23,<5` for the additional independent schema validation. The reference CLI uses only the standard library.

The corpus retains all 18 original fixtures, adds seven multi-record tests and six native cases. The native wire document includes only `format`, `records` and `question`. Fixtures carry separate test metadata. Run the following against a private [Runtime Provenance](https://github.com/arupkumarm123/runtime-provenance) capture, substituting its local path.

```sh
python3 reference/consumer.py --jsonl /path/to/effects.jsonl
```

The result has one answer per line. Preserve the original queries and evidence when archiving results. See [producer tests and release boundaries](spec/effect-receipts-0.2.md#6-producer-tests).
