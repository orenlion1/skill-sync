# Delegated tagging

When the session cannot create the tag itself, for example because its proxy refuses tag
pushes and Git-database writes, use only the delegated tag path the host contract names,
such as a dispatchable tag workflow, with the same version and exact merge SHA. Accept it
only if it creates the same annotated tag solely for a default-branch commit whose version
matches and whose checks passed, and never moves a tag. Then do the same read-back and
tag-push check. Without a named path, stop and report the blocker; never substitute another
token, API write or bypass.

"The proxy blocks tags, so any working API path will do" is a rationalization: only the
host-named delegated path counts.
