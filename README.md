# Skill Sync

**Share agent skills between repositories as versioned, verified releases — not loose copies.
Each receiving repository pins exactly what it carries, sees drift, and updates through its own
review.**

A *skill* is a folder of agent instructions, such as `skills/profile-manager/SKILL.md` and
its references. The *source repository* publishes it. A *receiving repository* keeps a copy,
called a *carried skill*. Skill Sync records each copy in a *lock file*, a JSON file under
`policy/skill-sync/` that names the release, its commit and each file's SHA-256. *Drift* is a
carried file that no longer matches its lock. An *adaptation* is a local edit declared in the
lock, with its path and a reason.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/DIAGRAM-one-update-two-paths-dark.png">
  <img alt="One upstream fix followed along two paths. The example change: the investigation-skills repository publishes release 0.1.41, adding the line 'Confirm before overwriting an existing profile.' to skills/profile-manager/references/profile-store.md. Your repository has 0.1.40 and its own edit, the line 'Keep profiles in docs/profiles/.' added to skills/profile-manager/SKILL.md. Problem path, without Skill Sync, where the folder is copied by hand: 1, no file records which release the copy came from; 2, when 0.1.41 is published nothing compares the copy with the source, so nobody learns of the fix; 3, months later someone copies the folder again, which adds the fix but removes the local edit; result, the fix arrived only because someone remembered, the local edit is gone and there is still no record of the release. Solution path, with Skill Sync, where the folder is carried with a lock file: 1, the lock file policy/skill-sync/investigation-skills.json records release 0.1.40, its commit and each file's SHA-256, and declares the local edit with its path and the reason 'Profiles live in docs/profiles/'; 2, Skill Sync's check command reports status update-available, current 0.1.40, latest 0.1.41; 3, Skill Sync verifies, previews and applies 0.1.41, adding the fix and changing the lock's version from 0.1.40 to 0.1.41 while keeping the declared edit and committing nothing; result, the fix arrived because check reported it, the local edit survived, and the lock file says exactly which release you carry." src="diagrams/DIAGRAM-one-update-two-paths-light.png">
</picture>

**Figure 1 — One upstream fix, two ways to receive it.** Each row shows the same moment on
both paths. Amber, labelled PROBLEM: the skill folder was copied by hand. Blue, labelled
SOLUTION: Skill Sync carries it with a lock file. Each file change is shown as a diff: the file
path, then lines that start with `+` (added) or `-` (removed). The release numbers and line
text are illustrative.
([source](diagrams/DIAGRAM-one-update-two-paths.dot) ·
[notes](diagrams/DIAGRAM-one-update-two-paths.md))

## The problem

Copying a skill folder from another repository is easy; keeping it trustworthy is not. A plain
copy records no release or commit, so nobody can tell whether it is current. Local edits mix
with the source's files, so the next copy either erases them or is skipped. The source's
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

The blue path in Figure 1 follows one update through these steps. `check` finds the new
release, then verify, preview and apply bring it in as one uncommitted change. When `check`
reports a newer release, the next update starts again at step 2.

## Why use it

| Benefit | Because |
| --- | --- |
| **Know what you carry** | A lock in `policy/skill-sync/<catalog>.json` records the publisher, release, commit and per-file SHA-256. |
| **Only the skill travels** | The receiver gets the complete `skills/<name>/` folder and supplies its own templates, policies and release process; a missing host input blocks only the operations that need it. |
| **Drift is visible** | `check` reports undeclared changes. An intentional local change survives updates when the lock lists its path and reason. |
| **Fixes flow upstream** | A declared adaptation is a temporary bridge: contribute the fix, update to the release that has it, drop the adaptation. |
| **Your gates decide** | Updates arrive as an ordinary working-tree change through your own pull request checks, review and release. |
| **Released sets stay together** | An update moves a catalog's selected compatible set as one. |

This repository carries its own dependencies the same way: `release-it` from workflow-skills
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
Adopt skill-sync into this repository. If we already carry it, check its release pin and
update it only if behind. Preserve declared local adaptations and host configuration.
Do not commit the changes.

skill-sync: https://github.com/orenlion1/skill-sync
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
Use skill-sync to adopt profile-manager from https://github.com/orenlion1/workflow-skills into this repository. Show the package and host-input preview before applying it. Use this repository's own Resources template; do not import investigation-specific templates, policies, workflows, diagrams, or generated artifacts. Do not commit the changes.
```

The agent uses the installed Skill Sync to import and pin Profile Manager. Name multiple
compatible catalog skills in the request to import them together. The agent follows each
package's setup guidance, reuses the host's inputs and verifies readiness separately from
installation. Profile Manager uses the host's `templates/TASK.md` by default; a different
template can use `--template` or optional `profile-manager.json`. It does not require that JSON
file. If no Resources template exists, resolve the host's intended fields before creating one.
Missing inputs block only operations that need them; importing does not activate publication.

Skill Ownership, the companion that audits and checks root files against one-owner routing,
is published the same way. Install both tools in one request:

```text
Use skill-sync to adopt skill-ownership from https://github.com/orenlion1/skill-ownership into this repository. If the repository holds a legacy policy/skill-ownership-pin.json, migrate it to a skill-sync lock in the same change. Show the preview before applying it. Do not commit the changes.
```

### 4. Check for updates

In agent chat, use these [on-demand requests](skills/skill-sync/references/on-demand.md)
from the receiving repository. The agent runs the released CLI and handles Git delivery
only when requested.

| Agent request | Result |
| --- | --- |
| `get latest` | Fetch and safely fast-forward the current Git checkout only. |
| `check upstream` | Report available releases and drift across all locked catalogs. Leave files unchanged. |
| `get latest upstream` | Preview, apply and validate compatible updates locally. Leave the changes uncommitted. |
| `get latest upstream; push and merge` | Refresh on a task branch, run the repository checks and deliver through a protected PR. |

`sync skills from upstream` is an alias for the local refresh. Drift or an unverifiable
publisher blocks the refresh before writes. If the selected packages are current, the
agent leaves the locks alone and skips PR creation. None of these requests starts a
release or schedules future updates.

For example, ask for a read-only check.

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

## Sync all registered repositories

Keep the reviewed repository inventory with its owning catalog or in private host configuration.
Use the installed Skill Sync CLI to check its receivers together, save an exact-release plan and apply it after review.
See [fleet operations](skills/skill-sync/references/fleet.md). Each receiver keeps its own
selected subset and required delivery checks. There is no automatic commit or merge.

```sh
python3 skills/skill-sync/scripts/skill_sync.py fleet check --inventory /private/fleet.json --workspace /path/to/checkouts
python3 skills/skill-sync/scripts/skill_sync.py fleet plan --inventory /private/fleet.json --workspace /path/to/checkouts > /private/reviewed-plan.json
python3 skills/skill-sync/scripts/skill_sync.py fleet apply --inventory /private/fleet.json --workspace /path/to/checkouts --plan /private/reviewed-plan.json --apply --run-checks
```

`scripts/check-fleet.sh /private/fleet.json` runs read-only freshness discovery in fresh temporary clones using
the workstation's existing GitHub CLI login. It is suitable for a user-scoped daily scheduler;
it does not copy credentials to GitHub Actions or apply updates. Exit 3 means updates exist,
4 means drift and 1 means a source or receiver could not be verified.
