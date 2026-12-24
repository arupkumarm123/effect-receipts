# Architecture boundary checks

Run these from the repository root with Python 3.12 and a full checkout.

```sh
python3.12 -B architecture/guard.py
python3.12 -B -m unittest discover -s architecture -v
ARCH_BASE="$(git rev-parse HEAD)" python3.12 -B architecture/guard.py
```

The third command compares a working change with the committed register. For a committed series use the SHA immediately before the series. The push workflow fetches history and uses the previous branch tip. The initial adoption commit has no prior register. A manual dispatch runs the checkout checks without a prior-tip comparison.

## Scope and initial register

W01 covers 41 files. The initial 66 contract occurrences span 66 fingerprints with no retirement exceptions. The reference consumer has an explicit dependency list. It must remain runnable independently of producer, database and application code. Tests modify the verifier in memory and reject attempts to import application or storage modules.

The nine schemas and 31 corpus files have individual content fingerprints. The consumer's record families, version names and decision tables are checked separately. An intentional specification revision requires an explicit compatibility review and a full corpus and schema run. The checks themselves confer no additional evidence grade.

## How to review a change

1. Start with [owners.json](owners.json). Each file in the production globs must have one owner. An extra, missing or symlinked source fails. Declare public dependencies by importing file and qualified symbol or module. Pure standard-library modules listed in the policy and same-owner imports are available without individual grants. An unused grant fails. Adapters, prohibited directions and private edges receive additional scrutiny even if an import is listed.
2. Read the diagnostic with the file, enclosing name, rule, target, fingerprint and count. The visitor walks nested functions, relative and type-only imports, simple aliases, calls, fields and returns. It checks individual import edges in cycles, including new edges inside an existing cycle. Branch context and multiplicity matter. Reformatting or moving Python lines alone does not renew an exception.
3. [sites.jsonl](sites.jsonl) stores one row per fingerprint. The site fields are path, owner, scope, rule, target and digest. Each row records multiplicity, risk, reviewer, date and disposition. W01/Codex identifies the initial automated assessment. A numbered disposition assigns removal or narrowing to an implementation package. A contract protects an existing approved surface or technical operation. Counts are rule hits. A single expression may produce multiple hits, for example both a private import and a cycle. These counts do not measure independent product defects.
4. Remove the exact row or decrease its count along with eliminated debt. Stale rows fail. New private, adapter, direction, cycle, handle, generic ledger, dynamic and SQL fingerprints fail the previous-tip comparison even if added to the register. Resolve the dependency through a narrow public interface. For a legitimate new technical use, design a narrow policy rule with passing and failing tests. Never regenerate the baseline from a failing checkout.
5. For a deliberate contract change such as a new route, inspect the caller, authority and expected result, adjust the precise contract row and add a mutation test. Review manifest and checker changes as code. The scanner has no write mode. If the guard itself regresses, revert the guard, policy and workflow changes together and keep the original suites running.

## Limits

The checker uses syntax and explicit declarations. It does not execute project code, prove database privileges, infer arbitrary Python object types or trace every data-dependent string. Embedded SQL and query calls are conservative signals. Only simple literal DML at a listed owner repository can bypass exact SQL matching. Ambiguous expressions require review. Frontend paths and requests are checked textually. Run the normal integration and behavior suites as well.

The standard-library scanner is kept local so verification never needs another checkout. Keep changes to the shared scanner consistent across installations. The policy, tests and register belong to this repository.
