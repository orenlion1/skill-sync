# Skill Sync

A private, dependency-free tool for publishing and adopting versioned carried skills.
Canonical skills stay with their source owners. Receiving repositories choose packages,
review updates and retain their own configuration and workflows.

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

The agent obtains a reviewed stable release and carries the complete `skills/skill-sync/`
folder with its pin. Existing GitHub access is required for this private source repository.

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

### 4. Check for updates

```text
Use skill-sync to check whether this repository's carried skills are up to date. Report available updates and undeclared drift without changing files.
```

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
and Institutional data gate PRs. Workflows use pinned Actions and read-only default tokens.
Report vulnerabilities through [SECURITY.md](SECURITY.md). This is a private source release,
not an npm publication. External source catalogs retain their own licenses and access rules.

## Configure the disclosure secret from the source repo

The setup client can transfer the existing approved secret without exposing its plaintext
or adding a cross-repository token to Actions:

```sh
python3 scripts/configure-disclosure-secret.py --prepare-transfer /path/to/investigation-skills
# Review and merge the source workflow through its normal protected PR.
python3 scripts/configure-disclosure-secret.py --transfer
```

The source workflow embeds only the verified destination public key. It runs on protected
source main, seals the fingerprint inside Actions, and retains only ciphertext for one day.
The client verifies run/revision/request identity, retrieves the sealed artifact into memory,
checks the destination key again, submits ciphertext through the existing local gh session,
and reads secret metadata back. Plaintext is never downloaded. A pending run can be resumed
using the request ID and source commit printed by the client.

The source workflow needs no checkout or target token. Its pinned PyNaCl dependencies are
installed before the secret is supplied to the sealing step. Local crypto regression tests
use `scripts/requirements-transfer.txt`; the distribution CLI remains standard-library-only.
