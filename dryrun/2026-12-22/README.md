# Dry run of the implementer handover, 22 December 2026

A fresh agent was given `HANDOVER.md`, the consolidated 0.2 specification, the schemas, the corpus and `CONSOLIDATION-NOTES.md`. It was not given `reference/`, the 0.1 and 0.2 source documents, or the repository history. The repository itself was moved out of the workspace for the duration. The agent wrote a consumer in JavaScript for Node.js 22 with no packages.

## Result

| Check | Result |
| --- | --- |
| 31 cases on the first complete run, before any fix | 31 pass |
| Records reversed | 31 pass |
| Every record delivered twice | 31 pass |
| Malformed inputs refused | 31 of 31 |
| Differential test against the reference on 33 inputs outside the corpus | 32 identical, 1 different |

The one difference was in `trace` when two bindings with different IDs match one output. The reference lists no conflicts. The agent listed both binding keys, because the consolidated text said "the conflicting binding keys". The text has been corrected.

## How much this shows

Less than the numbers suggest.

- **The agent is the same model family as the author.** It shares habits with the reference. A human implementer in another organisation is still the real test.
- **It read a document written from the reference.** The consolidated text was produced by someone who had read `reference/consumer.py`. This run tests whether that text is sufficient. It does not test the 0.1 and 0.2 documents as originally written.
- **Three passes were lucky guesses,** by the agent's own account: the literal `missing` string in 8.1, `value` coming from `effect.value`, and rival receipts not being listed in `conflicts`. The text now states all three.
- **Many cases assert little.** Cases 07, 09 and B05 assert three members and B04 two.
- **The 33 differential inputs were written by the author,** aimed at the rules the corpus does not cover. They are a probe, not a second corpus.

## What it found

The agent's full log is in `AMBIGUITY.md` and its report in `REPORT.md`. Its nine points on what it believes is wrong are summarised in `../../CONSOLIDATION-NOTES.md`, split into wording faults that were fixed and specification questions that need a decision.

## Files

| File | Content |
| --- | --- |
| `consumer.mjs` | The independent consumer. Two path lines were changed after the run so that it finds `schemas/` in this repository. Nothing else was edited |
| `run.mjs` | Its runner. One path line changed for the same reason |
| `extra.mjs` | Its 38 self-checks for rules the corpus does not exercise. They test its own reading only |
| `FIRST_RUN.md` | The untouched first-run table |
| `AMBIGUITY.md`, `REPORT.md` | The agent's log and report, verbatim |
| `differential.py` | The 33 probes. Run from the repository root: `python3 -I dryrun/2026-12-22/differential.py` |
