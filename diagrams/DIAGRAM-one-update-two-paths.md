# One update, two paths

Source notes for the README's figure. The authoritative Graphviz source is
[DIAGRAM-one-update-two-paths.dot](DIAGRAM-one-update-two-paths.dot). Regenerate every
rendition with [render-diagrams.sh](../scripts/render-diagrams.sh) after editing it: the light
and dark PNGs the README embeds, their SVGs, and an adaptive SVG that follows the reader's
colour scheme. New PNG bytes need a matching path-and-SHA-256 approval in
[disclosure-policy.json](../security/disclosure-policy.json), merged before the README change
that uses them.

## What it shows

The figure follows one upstream change along two paths. The investigation-skills repository
publishes release 0.1.41, which adds a line to its profile-manager skill. The receiving
repository has 0.1.40 plus an edit of its own, made to a different file.

- **Amber, labelled PROBLEM:** the folder was copied by hand. Nothing reports the new
  release, and copying the folder again brings the fix but erases the local edit.
- **Blue, labelled SOLUTION:** Skill Sync carried the folder and wrote a lock file,
  `policy/skill-sync/investigation-skills.json`, recording the release, commit and each
  file's SHA-256. The local edit is declared in the lock's `local_adaptations`. `check`
  reports `update-available`. The update adds the fix, moves the lock to 0.1.41, keeps the
  declared edit and leaves the change uncommitted for review.

Both lanes share the same four rows, so each row compares the same moment. Every file change
is a diff: the path, then lines prefixed with `+` or `-`. The release numbers and line text
are illustrative. The paths, the lock format and the `check` fields are real.

The local edit and the upstream fix are in different files on purpose. A declared adaptation
keeps its local bytes on update, so an upstream change to that same file would not arrive.
The [distribution contract](../skills/skill-sync/references/distribution.md) explains this.

## Style

Amber (`#b26f00`) and blue (`#0072b2`) come from the Okabe–Ito palette, which stays distinct
under common colour-vision deficiencies. The words PROBLEM and SOLUTION repeat the meaning in
text. The source is written in the light palette. The render script maps each light colour to
a dark counterpart and fails on any colour it cannot map. Paired boxes share a fixed minimum
height so both lanes stay top-aligned: if one box grows, raise its pair's `HEIGHT` too. The
figure has no edge labels.
