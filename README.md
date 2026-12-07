# Skill Sync

**Share agent skills between repositories as versioned, verified releases — not loose copies.
Each receiving repository pins exactly what it carries, sees drift, and updates through its own
review.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/DIAGRAM-skill-sync-overview-dark.png">
  <img alt="Problem: a copied skill keeps no record of its release, blends local edits into upstream bytes, brings source policies and templates along, and trusts moved tags and mirrors as releases. How it works: select a release, verify it, preview, apply exactly, and check. Benefit: every copy pinned by version, commit and SHA-256; drift reported and adaptations declared; updates reviewed like any change." src="diagrams/DIAGRAM-skill-sync-overview-light.png">
</picture>

**Figure 1 — Problem, solution, benefit.** Solid arrows are the main handoffs.
([source](diagrams/DIAGRAM-skill-sync-overview.dot) ·
[notes](diagrams/DIAGRAM-skill-sync-overview.md))

## The problem

Copying a skill folder from another repository is easy; keeping it trustworthy is not. A plain
copy records no release or commit, so nobody can tell whether it is current. Local edits blend
into upstream bytes, so the next copy either overwrites them or is skipped. The source's
templates, policies and workflows arrive alongside the skill and start to look like local
rules. A moved tag or an unreviewed mirror can stand in for a release, and skills released
together drift onto incompatible versions.

## How it works

A carried skill is a copy with a contract. The source repository owns the skill and publishes
releases with a catalog (`skill-sync-catalog.json`) declaring each package's folder,
dependencies and host inputs. Skill Sync, run in the receiving repository:

1. **Selects** packages from a published, stable release — never `main`.
2. **Verifies** that the release's tag points to the commit the transport returned, and that
   Skill Sync and Skill Ownership releases passed their tag-triggered checks. A changed tag, a
   downgrade or a modified lock stops it; upstream code is never executed.
3. **Previews** the package set and its host inputs without changing files.
4. **Applies exactly** the reviewed version and commit (`--apply --to … --expect-commit …`),
   writing only the carried folders and their lock, and restoring the previous bytes if a step
   fails. It never commits.
5. **Checks** each copy against its lock: current, behind or changed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/DIAGRAM-carried-skills-flow-dark.png">
  <img alt="A source repository publishes a release whose catalog records the tag, commit and checksums. In the receiving repository, Skill Sync reads the catalog without executing it, then verifies the release, previews, applies exactly, and the change is reviewed and merged before check runs. Apply writes the carried skill folder and the lock or pin; check compares the copy with the lock. Declared adaptations, with a path and reason, return upstream as a fix for the next release." src="diagrams/DIAGRAM-carried-skills-flow-light.png">
</picture>

**Figure 2 — Carried-skill flow.** Solid arrows are the update path; dashed arrows show what
each step produces, writes or compares. When `check` reports a newer release, the next update
starts again at Verify release.
([source](diagrams/DIAGRAM-carried-skills-flow.dot) ·
[notes](diagrams/DIAGRAM-carried-skills-flow.md))

## Why use it

| Benefit | Because |
| --- | --- |
| **Know what you carry** | A lock in `policy/skill-sync/<catalog>.json` records the publisher, release, commit and per-file SHA-256. |
| **Only the skill travels** | The receiver gets the complete `skills/<name>/` folder and supplies its own templates, policies and release process; a missing host input blocks only the operations that need it. |
| **Drift is visible** | `check` reports undeclared changes. An intentional local change survives updates when the lock lists its path and reason. |
| **Fixes flow upstream** | A declared adaptation is a temporary bridge: contribute the fix, update to the release that has it, drop the adaptation. |
| **Your gates decide** | Updates arrive as an ordinary working-tree change through your own pull request checks, review and release. |
| **Released sets stay together** | An update moves a catalog's selected compatible set as one. |

This repository carries its own dependencies the same way: `release-it` from investigation-skills
through `policy/skill-sync/investigation-skills.json`, and `skill-ownership` through
`policy/skill-sync/skill-ownership.json`.

## Quick start

Open the receiving repository in Codex, Claude Code or another agent that reads its agent
instructions, and paste each request below. Steps 1–2 run once; steps 3–5 are the everyday
loop. Nothing is committed for you. **You need** Python 3.10+, Git, and the GitHub CLI signed
in with access to the source repositories and their Actions runs. The
[Skill Sync skill](skills/skill-sync/SKILL.md) owns the underlying commands.

### 1. Install Skill Sync

```text
Adopt skill-sync from https://github.com/orenlion1/skill-sync into this repository. If we already carry it, check its release pin and update it only if behind. Preserve declared local adaptations and host configuration. Do not commit the changes.
```

The agent verifies the published stable release and carries the complete `skills/skill-sync/`
folder with its lock.

### 2. Register Skill Sync with the agent

```text
Route skill-sync requests to skills/skill-sync/SKILL.md in this repository's agent instructions. Preserve existing policy and keep synchronized instruction files consistent. Verify the carried folder, release pin, and route.
```

Skill Sync is now installed and discoverable through the repository's agent instructions.

### 3. Use Skill Sync to import a compatible skill

With Skill Sync installed, ask it to import a skill published in a Skill Sync-compatible
release catalog. **Profile Manager is the example below**; replace its name and source URL
to import another compatible skill.

```text
Use skill-sync to adopt profile-manager from https://github.com/orenlion1/investigation-skills into this repository. Show the package and host-input preview before applying it. Use this repository's own Resources template; do not import investigation-specific templates, policies, workflows, diagrams, or generated artifacts. Do not commit the changes.
```

The agent uses the installed Skill Sync to import and pin Profile Manager. Name multiple
compatible catalog skills in the request to import them together. The receiving repository
supplies their host inputs; missing inputs block only operations that need them.

Skill Ownership, the companion that audits and checks root files against one-owner routing,
is published the same way. Install both tools in one request:

```text
Use skill-sync to adopt skill-ownership from https://github.com/orenlion1/skill-ownership into this repository. If the repository holds a legacy policy/skill-ownership-pin.json, migrate it to a skill-sync lock in the same change. Show the preview before applying it. Do not commit the changes.
```

### 4. Check for updates

```text
Use skill-sync to check whether this repository's carried skills are up to date. Report available updates and undeclared drift without changing files.
```

One `check` without `--upstream` reads every lock, so one report covers every source.

### 5. Apply updates

```text
Use skill-sync to update this repository's selected skills to the latest compatible releases. Preview the complete update set, preserve declared adaptations and host configuration, and stop on undeclared drift. Do not commit the changes.
```

Updates keep each source catalog's selected compatible set together. Published catalog
versions are required; a main-branch merge alone does not make a version adoptable. The
[distribution contract](skills/skill-sync/references/distribution.md) holds the detailed
bootstrap, pin, compatibility and failure rules.

## Skill philosophy

Root files route work to one owning skill. Source distribution, adoption and updating belong
to [Skill Sync](skills/skill-sync/SKILL.md); ownership audits belong to the carried
[Skill Ownership](skills/skill-ownership/SKILL.md). Neither activates a distributed workflow.

## Releases and security

[VERSIONING.md](VERSIONING.md) owns protected releases. Tests, Skill Quality Gate, Secret scan,
Trusted institutional data and Private institutional data gate pull requests and release tags;
the private scan runs in CI, so no local fingerprint file is needed. Workflows use pinned
Actions and read-only default tokens. Report vulnerabilities through [SECURITY.md](SECURITY.md).
Skill Sync is distributed through GitHub source releases; external source catalogs keep their
own licenses and access rules.
