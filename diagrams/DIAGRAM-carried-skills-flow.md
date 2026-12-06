# How a carried skill flows

Source notes for the README's carried-skills figure. The authoritative Graphviz source is
[DIAGRAM-carried-skills-flow.dot](DIAGRAM-carried-skills-flow.dot).

The README embeds the `-light.png` and `-dark.png` renditions through a theme-aware
`picture` element. Regenerate every PNG and SVG rendition, including the adaptive SVG, with
[render-diagrams.sh](../scripts/render-diagrams.sh) after editing the source. Both palettes
come from the same layout, following `investigation-skills/diagrams`.

Ovals are activities and boxes are artifacts. The source repository publishes a release
whose catalog records the tag, commit and per-file checksums. Skill Sync, run in the
receiving repository, reads that catalog without executing it, verifies the release,
previews the change, then applies exactly the reviewed version and commit. Apply writes
only the carried skill folder and its lock or pin. The receiving repository reviews and
merges the change through its own gates. `check` later compares the copy with its lock;
when it reports a newer release, the next update starts again at Verify release.

Declared adaptations record a path and a reason. The dashed return arrow shows how they
end: the fix goes upstream, and the next release lets the receiver drop the adaptation.
