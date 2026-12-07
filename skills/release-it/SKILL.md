---
name: release-it
description: "Release a verified GitHub repository through its own protected pull request, version preparation, annotated tag, exact-SHA CI and curated release notes. Use when the user says `run release-it` or explicitly requests a repository release."
---

# Release It

## Overview

The receiving repository owns its release contract, version files, required checks and
publication identity. Read that host's `VERSIONING.md` or explicitly selected contract
completely before preparation. Confirm that it identifies the actual GitHub remote, version
source, bumper, tests, security gates, tag format, release verification and publication rules.
A missing or ambiguous contract blocks release preparation; never copy another repository's
version files, scripts, protection or release workflow as a fallback.

An explicit release request authorizes the host contract's documented lifecycle within the
user's scope. Existing independent approval, credentials and protection gates still apply.
Use the host's artifact naming and disclosure checks; preserve unrelated work.

## When to Use

- The user says `run release-it`.
- An explicit request to publish a new GitHub release of the verified receiving repository.
- Publication of supplied documents stays with the host's document-publication workflow.

## Preparation

Verify remote identity, GitHub authentication, clean synchronized default branch, current
version, tags, releases and protection. Inspect existing outcomes first. Choose
the host's next compatible or the user's explicit version; verify its stable tag and
release do not already exist. Follow a first-release exception only if the host explicitly
defines one and there are no existing stable releases.

Run the host bumper's check/preview mode before mutation. Review the complete preparation
diff, run all required tests and security/disclosure gates, then use the protected PR path.
Interpret optional local fingerprints and required CI coverage through
[disclosure checks](references/disclosure-checks.md); do not invent a local secret-copy prerequisite.
Reread checks, protection, review threads, mergeability and the head right before
merge. Bind the host-supported merge operation to the exact reviewed head; never use bypass
flags. Auto-merge configuration does not make pending or failed checks pass.

## Tag and publish

Read back the merge commit and synchronize the default branch. Rerun required gates on that
exact clean revision. Create one annotated tag on that SHA using the host's tag format;
verify the remote tag, peeled commit and any host tag-push check. Require the host's
push-triggered release and security checks to succeed on that exact tag/SHA before creating
a draft release.

No tag access: [delegated tagging](references/delegated-tagging.md).

Curate release notes from the actual tag range. Use the host title, repository and
changelog URLs, never the source repository's. Publish only after verifying the draft and
read back its exact tag, title, target, notes, publication timestamp and
non-draft/non-prerelease state. Report preparation PR/head, merge/tag/peeled SHAs, CI and
release URLs, local validation and remaining gaps.

Never move a published tag, overwrite a release, force-push, bypass protection beyond a
single exception the host contract names and verifies, discard unrelated changes, publish
to a package registry or deploy; those need their own explicit scope.

## Common Rationalizations

- "A carried skill supplies a release contract." The receiving repository defines its own release identity and gates.
- "The tag was pushed." Require successful exact-revision CI and publication read-back.

## Red Flags

Stop the affected step for missing host inputs, version drift, target conflicts, a changed
PR head, failed or missing checks, blocked protection, mismatched tag/workflow SHA or failed
publication read-back. Fix forward through protected work without lowering gates.

## Verification

- Host contract and GitHub remote identity agree before version preparation.
- All host-required checks and protected exact-head merge requirements passed.
- Annotated tag peeled SHA matches the verified merge and successful tag CI.
- Published release identity, notes and state were read back.
