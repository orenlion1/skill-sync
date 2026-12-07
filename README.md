# Skill Sync

A tool for publishing and adopting versioned carried skills.
Canonical skills stay with their source owners. Receiving repositories choose packages,
review updates and retain their own configuration and workflows.

## Why carried skills

### The problem with vendoring

Copying a skill folder from another repository is easy; keeping it trustworthy is not.
A plain vendored copy:

- **Loses its provenance.** Nothing records which release or commit it came from, so
  nobody can tell whether it is current or what changed upstream.
- **Drifts silently.** Local edits blend into upstream bytes, and the next copy either
  overwrites them or is skipped because merging by hand is too risky.
- **Brings the source's assumptions with it.** Templates, policies, CI workflows and
  generated artifacts of the source repository arrive alongside the skill and start to
  look like rules of the receiving repository.
- **Trusts whatever the transport returned.** A moved tag, an unpublished branch or an
  unreviewed mirror can stand in for a release, and an update applies without review.
- **Splits dependent skills.** Skills that are released together get updated one at a time
  and end up on incompatible versions.

### The carried-skills practice

A carried skill is a vendored copy with a contract. This repository applies it to itself:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/DIAGRAM-carried-skills-flow-dark.png">
  <img alt="A source repository publishes a release whose catalog records the tag, commit and checksums. In the receiving repository, Skill Sync reads the catalog without executing it, then verifies the release, previews, applies exactly, and the change is reviewed and merged before check runs. Apply writes the carried skill folder and the lock or pin; check compares the copy with the lock. Declared adaptations, with a path and reason, return upstream as a fix for the next release." src="diagrams/DIAGRAM-carried-skills-flow-light.png">
</picture>

**Figure 1 — Carried-skill flow.** Solid arrows are the update path; dashed arrows show
what each step produces, writes or compares. When `check` reports a newer release, the next
update starts again at Verify release.
([source](diagrams/DIAGRAM-carried-skills-flow.dot) ·
[notes](diagrams/DIAGRAM-carried-skills-flow.md))

- **The source owns the skill.** Each skill has one canonical repository that publishes
  versioned releases with a catalog (`skill-sync-catalog.json`) declaring each package's
  folder, dependencies and host inputs.
- **Only the package travels.** The receiver gets the complete `skills/<name>/` folder and
  nothing else. It supplies its own templates, policies and release process; missing host
  inputs block only the operations that need them.
- **Every copy is pinned.** A lock records the publisher, release version, commit and per-file
  SHA-256. Here, `release-it` is carried from `investigation-skills` through
  `policy/skill-sync/investigation-skills.json`, and `skill-ownership` through
  `policy/skill-sync/skill-ownership.json`.
- **Releases are verified, never assumed.** Only a published, stable GitHub Release whose tag
  points to the commit the transport returned is adoptable, and Skill Sync and Skill Ownership
  releases must also have passed their tag-triggered checks. A changed tag, a downgrade or a
  modified lock stops the operation, and upstream code is never executed.
- **Changes are previewed, then applied exactly.** Adopt and update are read-only until
  `--apply` names the reviewed version and commit. Apply writes only the carried folders and
  their lock, restores the previous bytes if a step fails, and never commits.
- **Drift is detected; adaptations are declared.** `check` reports whether a copy is current,
  behind or changed. An intentional local change is kept only when the lock lists its path
  and reason, and it survives updates.
- **Fixes flow upstream.** An adaptation is a temporary bridge. For example, this repository
  carried a hardened `skill-ownership` sync script as a declared adaptation, contributed the
  fix upstream, then synced to the release that includes it and dropped the adaptation.
- **The receiver's gates decide.** Updates arrive as an ordinary working-tree change and go
  through the receiving repository's own pull request checks, review and release process.

## Skill philosophy

Root files route work to one owning skill. Source distribution, adoption and updating belong
to [Skill Sync](skills/skill-sync/SKILL.md); ownership audits belong to the carried
[Skill Ownership](skills/skill-ownership/SKILL.md). Neither activates a distributed workflow.

## Quick start

Open the receiving repository in Codex, Claude Code, or another agent that reads its agent
instructions. **Steps 1–2 install and register Skill Sync in that repository.** Complete
them once; then use the installed skill to import compatible skills in step 3 and maintain
them in steps 4–5. Copy each request into the agent. The
[Skill Sync skill](skills/skill-sync/SKILL.md) owns the underlying commands.

### 1. Install Skill Sync

```text
Adopt skill-sync from https://github.com/orenlion1/skill-sync into this repository. If we already carry it, check its release pin and update it only if behind. Preserve declared local adaptations and host configuration. Do not commit the changes.
```

The agent verifies the published stable release and carries the complete `skills/skill-sync/`
folder with its pin. Use GitHub CLI with access to the source repository and its Actions runs.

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

## Releases and security

[VERSIONING.md](VERSIONING.md) owns protected releases. Tests, Skill Quality Gate, Secret scan
and Trusted institutional data gate PRs. Workflows use pinned Actions and read-only default tokens.
Report vulnerabilities through [SECURITY.md](SECURITY.md). Skill Sync is distributed through
GitHub source releases. External source catalogs retain their own licenses and access rules.
