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
includes upstream LICENSE. Export destinations must be new. Consumers currently read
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

Clone the tool repository through the user's existing Git access, select a reviewed stable
tag, and run `skills/skill-sync/scripts/skill_sync.py` from that checkout. No installer,
package registry, service credentials or billing integration is required. Alternatively,
adopt `skill-sync` itself from its released catalog to carry the complete tool folder.

`adopt --skill NAME` is repeatable to select multiple roots. Preview includes their complete
declared dependency closure. A source catalog gets one lock at
`policy/skill-sync/<catalog-id>.json`; independent sources must use distinct catalog IDs and
must not claim an existing skill folder. Update keeps all selected roots on one compatible
release. Selection removal and uninstall are intentionally not implemented.

The canonical `--upstream-url` records identity when `--upstream` is a local clone or SSH
transport. Thereafter use the same source or a transport mirror of the same immutable
releases. Each operation verifies the old tag's peeled commit and reconstructs its file
hashes; a changed/deleted tag or modified lock fails closed. Tags use stable unprefixed SemVer.
A plain main-branch merge is not an adoptable release. Downgrades are refused.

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
