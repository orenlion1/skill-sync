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
helpers and reference docs. Host-owned inputs are disclosed, never synthesized or copied.
Activate integration requirements explicitly in the host, preserving all applicable gates.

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
successful Verify Release and Security push runs for it. An unavailable check blocks the operation.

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
