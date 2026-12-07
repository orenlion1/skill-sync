# Skill Sync overview

Source notes for the README's opening figure. The authoritative Graphviz source is
[DIAGRAM-skill-sync-overview.dot](DIAGRAM-skill-sync-overview.dot); regenerate every rendition
with [render-diagrams.sh](../scripts/render-diagrams.sh). The style follows
`investigation-skills/diagrams`.

The figure answers three questions in order. **Problem:** a plainly copied skill keeps no
record of its release, mixes local edits into upstream bytes, brings the source's policies
along and trusts whatever the transport returned. **How it works:** Skill Sync selects a
published release, verifies it, previews the change, applies exactly the reviewed version and
commit, and later checks the copy against its lock. **Benefit:** every carried copy is pinned
by version, commit and per-file SHA-256; drift is reported and intentional adaptations are
declared; updates arrive as ordinary changes for the receiving repository to review.

Boxes are conditions or outcomes, ovals are activities and solid arrows are handoffs. The
detailed flow, including the lock, carried folder and the upstream fix path, is the README's
second figure: [DIAGRAM-carried-skills-flow.md](DIAGRAM-carried-skills-flow.md).
