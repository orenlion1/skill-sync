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

## Adopt and invoke

For “Adopt skill-sync from https://github.com/orenlion1/skill-sync into this repository”,
read this upstream skill first. With no local copy, obtain a separate checkout through the
user's existing GitHub access and select a reviewed stable release. Run that checkout's
bundled helper to adopt `skill-sync` from its own released catalog into the receiving root.
Do not overwrite an existing checkout, switch the receiver's branch or substitute main for
an unavailable release. The [distribution contract](references/distribution.md#bootstrap-and-selection)
owns the bootstrap and pin mechanics.

After authorized adoption, route skill distribution requests to the carried
`skills/skill-sync/SKILL.md` in the receiving host's agent instructions. Preserve its policy,
root-file synchronization and review requirements. This makes later agent requests invoke
the owner rather than requiring users to remember helper commands. Report the adopted release,
complete folder/pin, route and verification results; adoption grants no source workflow authority.

For package requests, load this skill and translate the user's intent to the commands below.
An update keeps the source catalog's already-selected compatible set together; disclose any
additional selected packages it updates. Never imply a single-package update when the helper
updates a selected set.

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
