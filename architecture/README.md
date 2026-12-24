# Architecture boundary checks

Run these from the repository root with Python 3.12 and a full checkout.

```sh
python3.12 -B architecture/guard.py
python3.12 -B -m unittest discover -s architecture -v
ARCH_BASE="$(git rev-parse HEAD)" python3.12 -B architecture/guard.py
```

The third command compares the working change with the committed register. Local runs default to HEAD when Git is present. For committed changes, set ARCH_BASE to the exact previous tip.

## Scope and initial register

W01 covers 41 files. The initial 66 contract occurrences span 66 fingerprints with no retirement exceptions. The reference consumer has an explicit dependency list. It must remain runnable independently of producer, database and application code. Tests modify the verifier in memory and reject attempts to import application or storage modules.

The nine schemas and 31 corpus files have individual content fingerprints. The consumer's record families, version names and decision tables are checked separately. An intentional specification revision requires an explicit compatibility review and a full corpus and schema run. The checks themselves confer no additional evidence grade.

## W01 independent review controls

The [common scanner](guard.py) and [regression tests](test_governance.py) run with Python 3.12. Each repository can be checked independently. Run the scanner, architecture tests and the usual application suites. A clean scanner is evidence about covered source forms and specific contract versions. Separate tests are needed for permissions, tenant isolation, rollback and observation.

**Ownership and interfaces.** Nested code inherits its nearest declared owner. For split repositories, a table and verb must be bound to the exact method. Each crossing also needs the caller's grant and a [provider declaration](interfaces.json) naming the consumer with a compatible version. Private, concrete and forbidden legacy edges remain exact compatibility entries. The public declarations of selected typed interfaces are checked including field order, annotations, decorators and signatures. Changes to a method body alone do not change its signature. Provider version 1 here identifies an interface contract, independent of the native receipt format.

**Review deadlines.** A numbered disposition in [the register](sites.jsonl) is a retirement deadline. [The lifecycle file](lifecycle.json) maps owner IDs to responsible roles and marks the last enforced retirement milestone. Roles are proposed responsibilities. They do not assert anyone's sign-off. The W01 floor means the W02 deadline is still open. Advancing to a milestone with any outstanding rows for it or for earlier milestones fails. An optional ISO `expires` date also fails from that day. A contract protects an exact surface. Changing the reviewer, risk, review date, disposition, expiry or W00 evidence on an existing fingerprint fails, even with a policy approval. Retire rows with the code. A necessary extension requires an independently reviewed change to the lifecycle process. Never relabel the row, regenerate the register or edit the deadline to clear a build.

### Reviewing a future governance change

On a push, CI runs [the previous revision's review check](governance.py) before loading this revision's scanner. Changing any tracked file under `architecture/` or `.github/` needs a decision outside the proposed commit. This includes changes to provider contracts, ownership, tests and workflow steps. Ordinary product changes with unchanged governance require no such decision. The initial installation compares against one specific pre-control commit per repository and permits only governance files. It preserves all previous records. Independent acceptance of the installation remains separate.

1. Inspect the complete diff, tests and affected owners. Prepare the exact final commit against current main. Use the complete hexadecimal base and head commit IDs.
2. After independent review, the repository administrator supplies the non-secret Actions repository variable `ARCHITECTURE_REVIEW` for that pair. Its JSON fields are `base`, `head`, `reviewer` (GitHub login distinct from the pushing actor), `reference` (review record) and `reason`. A stale decision cannot cover a different base or commit. No review is read from project files.
3. The administrator can remove the variable after verification. Rebase, amend or merge changes require a fresh decision for the resulting commit. This decision never overrides the scanner. For a local rehearsal of the CI preflight from the proposed commit, use the previous revision's program and a locally provided review value.

~~~sh
export ARCH_BASE="$(git rev-parse HEAD^)"
git show "$ARCH_BASE:architecture/governance.py" | python3.12 -I -B -
python3.12 -B architecture/guard.py
python3.12 -B -m unittest discover -s architecture -v
~~~

The example applies after installation and covers a single commit. For a series, use the previous main tip. CI uses the push's previous tip, or the main merge base on a new branch. Manual dispatch checks the last commit. The repository variable is an administrator attestation. Administrators must restrict who can set it and independently verify the recorded reviewer. A workflow in the same repository cannot enforce its own continued existence or prevent direct pushes. Enforce required checks and workflow protection externally for merge admission. A failed or cancelled run remains unresolved even if a later push passes.

### Standalone reference consumer

The [consumer tests](test_interfaces.py) change the source and both import lists together. The verifier accepts only its exact standard-library imports, including safe aliases. An extra local helper, producer, application, storage or network import cannot be admitted merely by listing it. The published 31 examples and nine schemas keep their original fixture pins. There is no change to native 0.2. Run the standalone schema, reference and corpus tests as well as these checks.

## How to review a change

1. Start with [owners.json](owners.json). Each file in the production globs must have one owner. An extra, missing or symlinked source fails. Declare public dependencies by importing file and qualified symbol or module. Pure standard-library modules listed in the policy and same-owner imports are available without individual grants. An unused grant fails. Adapters, prohibited directions and private edges receive additional scrutiny even if an import is listed.
2. Read the diagnostic with the file, enclosing name, rule, target, fingerprint and count. The visitor walks nested functions, relative and type-only imports, simple aliases, calls, fields and returns. It checks individual import edges in cycles, including new edges inside an existing cycle. Branch context and multiplicity matter. Reformatting or moving Python lines alone does not renew an exception.
3. [sites.jsonl](sites.jsonl) stores one row per fingerprint. The site fields are path, owner, scope, rule, target and digest. Each row records multiplicity, risk, reviewer, date and disposition. W01/Codex identifies the initial automated assessment. A numbered disposition assigns removal or narrowing to an implementation package. A contract protects an existing approved surface or technical operation. Counts are rule hits. A single expression may produce multiple hits, for example both a private import and a cycle. These counts do not measure independent product defects.
4. Remove the exact row or decrease its count along with eliminated debt. Stale rows fail. New private, adapter, direction, cycle, handle, generic ledger, dynamic and SQL fingerprints fail the previous-tip comparison even if added to the register. Resolve the dependency through a narrow public interface. For a legitimate new technical use, design a narrow policy rule with passing and failing tests. Never regenerate the baseline from a failing checkout.
5. For a deliberate contract change such as a new route, inspect the caller, authority and expected result, adjust the precise contract row and add a mutation test. Review manifest and checker changes as code. The scanner has no write mode. If the guard itself regresses, revert the guard, policy and workflow changes together and keep the original suites running.

## Limits

The checker uses syntax and explicit declarations. It does not execute project code, prove database privileges, infer arbitrary Python object types or trace every data-dependent string. Embedded SQL and query calls are conservative signals. Only simple literal DML at a listed owner repository or scoped method can bypass exact SQL matching. Ambiguous expressions require review. Frontend paths and requests are checked textually. Run the normal integration and behavior suites as well.

The standard-library scanner is kept local so verification never needs another checkout. Keep changes to the shared scanner consistent across installations. The policy, tests and register belong to this repository.
