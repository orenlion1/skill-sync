# Distribution contract

## Catalog and packages

A source root supplies `VERSION`, `LICENSE` and `skill-sync-catalog.json`. The catalog has
schema `skill-sync-catalog/v1`, a kebab-case `id`, selectable `roots`, and a `packages`
mapping. Each package owns `skills/<name>/` and declares `dependencies`, `host_files`,
and optional `integrations`. Dependencies are installation requirements; integrations
are caller-selected capabilities, not automatic installations. Classify sibling links;
required targets must exist. Keep generic skills self-contained whenever practical.

Publish maintained source bytes, never generated rewrites. Export creates a reproducible
catalog tarball, `manifest.json` with per-file SHA-256/modes, and `SHA256SUMS`. The archive
includes upstream LICENSE. Export reads the Git repository root at its current HEAD
and reports the source commit. Commit reviewed changes before exporting. Staged,
unstaged, ignored, and untracked working-copy content is excluded. Export destinations
must be new. Consumers currently read
Git release trees directly, validate catalog contents, and do not execute source code.
Exports are portable review/download artifacts, not an alternative package installer.
Git stdout is limited to 80 MiB while streaming, with a 120-second deadline per command;
exceeding either limit stops and reaps the Git process before any receiving files change.
These limits bound captured output, not the temporary fetch's disk use. Select trusted sources.

Only package folders travel. Templates, root policies, report artifacts, private settings,
source tests and source-repository workflows do not. A package must bundle its own runtime
helpers and reference docs. Package transport discloses host-owned inputs; it never synthesizes or copies them.
Activate integration requirements explicitly in the host, preserving all applicable gates.

## Package renames

To rename a published package, move its folder, update the catalog and every dependent, and
declare the change in `skill-sync-renames.json` beside the catalog, in the same release:

```json
{"schema":"skill-sync-renames/v1","renames":{"old-name":"new-name"}}
```

Each entry points at the current name; when a package is renamed again, repoint its earlier
entries. Targets must be published packages, and a retired name cannot be published again. Keep
entries permanently, because a receiver may update from any older release. The file is separate
so releases of this tool without rename support can still read the catalog. Those releases stop
with `selected package is not an adoptable root` when a receiver selected the renamed package;
update Skill Sync first, then that catalog.

For a receiver, `check`, `adopt` and `update` follow the entries. The preview reports `renamed`
and `host_references`: tracked files outside the carried packages whose text, path or symlink
target mentions a retired name.
Apply moves the package folder and rewrites the lock's roots, packages and files together. It
never edits host files, so update each reported route, script, test and document in the same
change. The search covers the name's hyphen, space and underscore spellings; review matches,
since history such as a changelog should keep the old name. A package may also read a
host-owned file named after it; follow that package's guidance to migrate the file.

An existing folder at the new name is a collision. An adaptation inside the renamed folder
stops the update: restore the pinned bytes, remove its declaration, update, then reapply and
declare it at the new path.

## Host setup

The CLI only transports packages and reports their declared `host_files`; it never executes
upstream helpers or creates host configuration. The agent handling an import follows the
selected package's own setup contract to resolve required inputs, optional configuration and
supported alternatives. Do not turn every mentioned configuration file into a requirement.
If the released catalog contradicts that contract, disclose the mismatch for upstream correction;
do not silently change the carried package or its lock.

Inspect existing host inputs first. Within the user's authorized setup scope, configure a
package using actual host choices and preserve existing configuration. Do not synthesize
private settings or copy source templates, policies or workflows. Ask only for required choices
that the host and current instructions do not resolve. A missing input blocks the operation
that needs it, not package installation. Import alone grants no investigation or publication
authority.

For Config Manager, use the host's `templates/TASK.md` by default. A different host template
can be selected with `--template` or optional `config-manager.json`; that JSON file is not
mandatory for use. Its owning skill supplies the configuration schema. After authorized
installation/setup, run its read-only `schema` command against the receiving root and confirm
the selected template and fields. If no Resources template exists, identify the missing host
template and resolve its intended fields with the user instead of ending with a generic warning.

Report installation/pin verification separately from setup verification: name the inputs
resolved, optional configuration needed, and any remaining dependent operation that is blocked.
Package freshness and checksums do not establish runtime readiness.

## Bootstrap and selection

Clone the tool repository through the user's existing Git access. Confirm the published stable
GitHub Release, peeled commit and successful tag-triggered Verify Release run before running
`skills/skill-sync/scripts/skill_sync.py` from that checkout. The helper can then carry Skill Sync
itself from its released catalog. GitHub verification uses GitHub CLI with the user's authorized
account. Read access to source contents is required, along with Actions read access for Skill Sync
release verification.

`adopt --skill NAME` is repeatable to select multiple roots. Preview includes their complete
declared dependency closure. A source catalog gets one lock at
`policy/skill-sync/<catalog-id>.json`; independent sources must use distinct catalog IDs and
must not claim an existing skill folder. Update keeps all selected roots on one compatible
release. Selection removal and uninstall are intentionally not implemented.

Use the publisher's HTTPS URL or GitHub SSH address for `--upstream`. To fetch from a local
Git mirror, pass its directory with `--upstream` and the publisher's canonical HTTPS URL with
`--upstream-url` on every operation. The recorded publisher must agree with the existing lock.

For GitHub publishers, `check`, `adopt` and `update` select the highest stable unprefixed SemVer
with a published, non-draft, non-prerelease GitHub Release by default. GitHub's repository and
Git tag APIs establish publisher identity and the peeled commit. The Git transport must return
the same commit. The official Skill Sync publisher also requires a successful Verify Release
push run for that exact tag and commit, and the official Skill Ownership publisher requires
successful Verify Release and Security push runs for it. The official Workflow Skills publisher also requires both exact-tag workflows. An unavailable check blocks the operation.

For a non-GitHub publisher, obtain a version and full commit SHA through a trusted channel
independently of the transport, then supply `--to VERSION --expect-commit SHA` even for preview.
An offline selection has no authoritative `latest` value. GitHub publishers always require live
release verification, including when the content is available in a local mirror.

Each operation also verifies the old tag's peeled commit and reconstructs its file hashes.
A changed or deleted pinned tag, modified lock, or downgrade stops the operation.

## Drift and adaptations

Unpinned skill folders are collisions, even if bytes match. Do not delete them to make
adoption pass: inspect provenance and migrate under a separately reviewed change.
Extra/missing/changed carried files or executable modes are drift. Generated Python caches
are excluded. Symlinks, case/Unicode collisions and unsafe paths fail before writes.

Declare intentional file differences in the lock's `local_adaptations` array as
`{"path":"skills/example-skill/SKILL.md","reason":"Host-specific behavior"}`.
Adapted files retain their bytes on update. If an adapted path disappears upstream or
locally, resolve that conflict before updating. The lock records upstream checksums, not
adapted checksums; pinning does not imply local byte identity for declared adaptations.
Prefer host configuration outside carried directories to adaptations.

## Applying and delivery

Preview reports the canonical publisher, target and commit. Pass `--to` and `--expect-commit`
from the reviewed preview with `--apply`; a different version or commit requires a fresh review.
Preview is read-only apart from temporary Git fetches outside the receiver. Apply stages
all content, validates paths and original bytes again, updates selected files and the lock,
then reads them back. Normal write/read-back errors roll back prior file bytes and modes.
This is not a filesystem-wide transaction or crash-recovery journal: interruption or power
loss can require restoring the reviewed change through Git. Preserve private untracked data.
The receiving directory hierarchy must not be concurrently changed by untrusted processes;
path checks do not provide isolation against filesystem races.

An unrelated source release with identical selected package contents produces no lock churn.
A package update preserves unrelated skills, root configuration, `.env`, tasks and output files.
The tool never commits, pushes, merges, publishes a GitHub Release or changes repository rules.
Use the host's reviewed delivery path after apply. Review compatibility when preserving an
adaptation; a checksum does not prove behavioral compatibility.

Check exits 0 for current/clean, 3 for an available package update, 4 for undeclared drift,
and 1 when it cannot establish the result. Failed or unreachable source reads are not clean.
`check` without `--upstream` checks every lock in `policy/skill-sync/` against its recorded
publisher, reports each catalog, and exits with the most severe result: 1, then 4, then 3.
A non-GitHub publisher needs its explicit version and commit, so check it alone.

## Migrating a legacy pin

Skill Ownership releases up to 0.1.12 carried `skills/skill-ownership/` with
`policy/skill-ownership-pin.json` instead of a lock. That folder is an unlocked collision.
Migrate it in one reviewed change: confirm the copy holds no undeclared change from its
pinned release, delete the folder and the legacy pin, adopt `skill-ownership` from
https://github.com/orenlion1/skill-ownership, then reapply and declare any intended
difference. The carried skill's `references/carrying.md` owns the ownership-side checks.
