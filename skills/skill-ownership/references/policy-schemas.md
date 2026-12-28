# Policy Schemas

Each policy file lives in the adopting repository's `policy/` directory. Start from the
matching file in `templates/policy/`.

| File | Required | Check | Purpose |
| --- | --- | --- | --- |
| `root-contract.json` | Always | `root-contract`, `skill-validation` | Root files, line budget, clause, section allowlist, routing coverage |
| `skill-sync/<catalog>.json` | Always, downstream | `lock` | The Skill Sync lock that carries this skill |
| `skill-size-baseline.json` | Optional | `size-ratchet` | Recorded `SKILL.md` sizes |
| `delegation-contract.json` | Optional | `delegation-contract` | One shared definition of delegation machinery |
| `vendored-imports.json` | Optional | `vendored-imports` | Pins for skills imported from other repositories |

`audit` reports policy coverage: an optional policy the repository shows a concrete signal
for but has not configured, with a block to merge. Today only `docs-contract` has such a
signal, a README that references diagram files; the delegation and vendored-import policies
depend on intent the audit cannot read. Coverage is advice. It is never a finding, never
blocks `audit --fail-on-findings`, and stops once the policy is configured.

## root-contract.json

Schema `root-contract/v1`. `files` lists at least two root files that must stay
byte-identical. `max_lines` is the line budget. `ownership_clause` is matched verbatim after
whitespace is collapsed. `allowed_sections` is the allowlist of level-two headings and
`required_sections` its mandatory subset. `skills_dir` names the catalog. `minimum` declares
how many sections and skills a run must have checked, so an empty scan cannot pass.

The optional `audit_reviewed_sections` key lists allowlisted section titles a reviewer has
judged to be limits although the audit heuristic reads them as workflow. `audit` reports each
as a reviewed exception and `audit --fail-on-findings` does not fail on it; a title outside
`allowed_sections` fails `check`. Adding one is a reviewable policy change, not a way to keep
steps in a root file.

The optional `docs` key adds README and diagram checks: required README sections, complete
diagram sets, and a routing diagram that mentions every routed skill.

## skill-sync/<catalog>.json

Written by Skill Sync, never by hand except to declare `local_adaptations`. Schema
`skill-sync-lock/v1`; [carrying](carrying.md) lists what the `lock` check reads from it.
The carried `SKILL.md` declares its release as one quoted `metadata.version` and no other
`metadata` key. Where the copy came from lives only in the lock.

## skill-size-baseline.json

Schema `skill-size-baseline/v1`: a map from skill path to `SKILL.md` size in bytes. Written
by `ratchet --record`; edit it by hand only to remove a retired skill.
