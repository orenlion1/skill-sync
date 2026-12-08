---
name: skill-sync
description: "Publish reproducible skill packages and adopt, check or update versioned carried copies from released catalogs. Use when installing selected skills into a repository, checking package freshness or drift, or updating carried skills and their release pins."
---

# Skill Sync

## Overview

Run the Python 3.10+ [CLI](scripts/skill_sync.py) from this skill folder. Use Git
for transport and GitHub CLI for GitHub release verification.
Read the [distribution contract](references/distribution.md) before adoption or updates.
The CLI never executes upstream scripts or changes Git branches, commits, remotes or settings.

## When to Use

- Exporting a catalog's released skill packages and checksums.
- Adopting explicitly selected skills into a receiving repository.
- Checking or updating the receiving repo's pinned carried copies.
- Checking, planning or applying updates across an explicit repository inventory.

## Adopt and invoke

To adopt Skill Sync itself, obtain a separate checkout at a reviewed, published stable release
from https://github.com/orenlion1/skill-sync. Run that checkout's helper against the receiving
root. Preserve existing checkouts and the receiver's branch. The
[distribution contract](references/distribution.md#bootstrap-and-selection) owns the bootstrap and pins.

After authorized adoption, add a route to `skills/skill-sync/SKILL.md` in the host's agent
instructions, preserving synchronized root files and review gates. Report release, folder/pin,
route and verification; adoption grants no source workflow authority.

For package requests, load this skill and translate the user's intent to the commands below.
An update keeps the source catalog's already-selected compatible set together; disclose any
additional selected packages it updates. Never imply a single-package update when the helper
updates a selected set.

## Commands

```sh
python3 skills/skill-sync/scripts/skill_sync.py validate --source .
python3 skills/skill-sync/scripts/skill_sync.py export --source . --output outputs/package
python3 skills/skill-sync/scripts/skill_sync.py adopt --repository /target --upstream https://github.com/example/skills --skill example-skill
python3 skills/skill-sync/scripts/skill_sync.py check --repository /target --upstream https://github.com/example/skills
python3 skills/skill-sync/scripts/skill_sync.py check --repository /target
python3 skills/skill-sync/scripts/skill_sync.py update --repository /target --upstream https://github.com/example/skills
python3 skills/skill-sync/scripts/skill_sync.py verify --repository /target
```

Adopt and update preview by default. After reviewing selection, requirements, changes and
drift, apply within caller authorization using `--apply --to VERSION --expect-commit SHA`
with the exact target and commit from the preview. Local mirrors also need `--upstream-url`.

For multiple repositories, follow the [fleet contract](references/fleet.md): check an explicit
inventory, save and review a plan, then apply its exact release identities and receiving state.
Ordinary consumer CI uses offline verification and needs no private-upstream credentials.

After import, resolve [host setup](references/distribution.md#host-setup) through the package's
own guidance. Verify available inputs, complete authorized setup, and report package installation
and readiness separately. Missing inputs block dependent operations; preserve host ownership.

## Common Rationalizations

- "A newer tag means every package changed." Compare selected package contents before updating pins.
- "Adoption activates the source workflow." The receiving host supplies its own integration.

## Red Flags

- Undeclared local drift or unpinned folder collisions.
- Source policies, private settings or generated artifacts included in a carried package.
- A changed release tag, missing required file or unavailable host input treated as success.

## Verification

- Check returns current and clean, or clearly reports update availability or drift.
- Required dependencies and host inputs are disclosed before applying.
- Carried files match their pin except reasoned, declared adaptations.
- Host settings, private stores, tasks and unrelated skill folders retain their bytes.
- Deliver changes through the receiving repository's own review and merge gates.
