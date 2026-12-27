# Tag protection

Before creating or dispatching a tag, read the live rules that match the release tag and
confirm all three:

- Tags cannot be moved or deleted.
- A new tag requires passing checks, and every one of them reports on default-branch commits.
- Nobody can bypass either rule, including the releasing account.

If one is missing or unreadable, stop before tagging and report the exact gap. Do not create,
change or remove protection as part of a release; the repository owner decides that separately.

A bypass is never acceptable, even when the host contract names an exception. If the tag push
reports a bypassed rule, stop before publishing and report it.

These are rationalizations:

- "The owner is on the bypass list, so it is allowed." A bypass stops the release.
- "The host has no tag rules, so there is nothing to check." Missing protection is the finding.
