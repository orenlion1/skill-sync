---
name: skill-sync
description: "Publish reproducible skill packages and adopt, check or update versioned carried copies from released catalogs. Use when installing selected skills into a repository, checking package freshness or drift, or updating carried skills and their release pins."
---

# Skill Sync

## Overview

Own distribution, not the workflows a distributed skill performs. Run the standard-library
Python 3.10+ [CLI](scripts/skill_sync.py) from this complete skill folder. Git is required.
Read the [distribution contract](references/distribution.md) before adoption or updates.
The CLI never executes upstream scripts or changes Git branches, commits, remotes or settings.

## When to Use

- Exporting a catalog's released skill packages and checksums.
- Adopting explicitly selected skills into a receiving repository.
- Checking or updating the receiving repo's pinned carried copies.

## Commands

```sh
python3 skills/skill-sync/scripts/skill_sync.py validate --source .
python3 skills/skill-sync/scripts/skill_sync.py export --source . --output outputs/package
python3 skills/skill-sync/scripts/skill_sync.py adopt --repository /target --upstream /source --upstream-url https://github.com/example/skills --skill example-skill
python3 skills/skill-sync/scripts/skill_sync.py check --repository /target --upstream /source
python3 skills/skill-sync/scripts/skill_sync.py update --repository /target --upstream /source
```

Adopt and update preview by default; add `--apply` only within caller authorization after
reviewing selection, requirements, changes and drift. `--to 1.2.3` selects a stable release.
Use the canonical source URL directly when local transport is unnecessary. Run bootstrap
commands from an explicitly selected released checkout, not an unreviewed branch.

Copying a skill does not activate source-repository workflows. The receiving host supplies
its own templates, continuations, timing, report policy and release contract. Missing host
inputs block their dependent operation; never import another repository's policies to fill them.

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
