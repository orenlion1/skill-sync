# Publication security

This repository contains reusable skills and synthetic examples. Investigation inputs,
reports, telemetry, customer or patient records, credentials, and institutional identifiers
must stay outside published Git objects. A clean scan is evidence for the configured rules,
not proof that arbitrary prose or encoded data contains no confidential information.

## Before the first push

CI runs after GitHub receives content. Scan locally before uploading any commit, branch, or
tag. After initializing the fresh repository, enable the checked-in pre-push hook:

```sh
git config --local core.hooksPath .githooks
bash scripts/check-disclosure.sh
```

Gitleaks **8.30.1**, Git, Bash, and Python 3.10+ must be available. The hook fails when a
scanner or policy is missing; it never installs tools during a push. Do not use `--no-verify`
or relax a rule to publish a finding. Enable the supplied hook in each local clone. The scanners read Git objects and the index, so
stage intended files again after editing; unstaged and ignored local files are not audited.
Before the initial commit, the institutional preflight can run with
`python3 scripts/scan-institutional-data.py --staged`.

## GitHub gates

[Security](.github/workflows/security.yml) runs on pull requests, merge queues, branch and
tag pushes, and manual dispatch. It uses read-only permissions, full-depth fetches,
SHA-pinned actions, and a checksum-pinned Gitleaks release. Checkout credentials are cleared.

- **Secret scan** first runs `python3 scripts/test_secret_scan.py`, then
  `bash scripts/scan-secrets.sh .`. The real-scanner tests exercise deleted credentials,
  detached heads, merge-only content, deleted paths, blob-only tags, ref names,
  commit messages, direct and nested tag annotations, missing tools,
  shallow clones, and suppression attempts. The scan uses a
  temporary bare mirror, every fetched ref, and the exact detached checkout head; repository
  ignore files, inline allow comments, and custom Gitleaks configuration cannot suppress it.
  Gitleaks scans both historical patches and private temporary exports of every reachable
  blob, commit, and tag object, including intermediate annotations without their own refs.
  Every reachable tree's unquoted paths and all ref names are scanned as text too.
  Exports use object IDs as filenames and never materialize repository paths or symlinks.
- **Trusted institutional data** runs from the protected default-branch revision when the
  Security workflow completes. It fetches the triggering commit's Git objects into an
  isolated bare repository. It reads candidate contents as data and posts its verdict to
  that exact commit. The scanner checks reachable commit trees and metadata. Private paths,
  symlinks, submodules, oversize objects, and unreviewed binary content fail closed.
  A binary approval binds the exact path and SHA-256 digest. Findings omit matched
  content and paths.

Require **Secret scan**, **Trusted institutional data**, **Tests**, and
**Skill Quality Gate** on main and before stable tag creation. Keep the tag-creator
restriction in a separate ruleset so its designated actor cannot bypass the checks
or tag immutability. Require code-owner review for workflow, scanner, hook, and policy
changes. Before publishing a GitHub Release, also require the tag-triggered verification
runs on its exact tag and SHA.

## Disclosure policy

[security/disclosure-policy.json](security/disclosure-policy.json) stores the reviewed public
URL hosts, public email domains, and institution fingerprints. Reserved example domains are
allowed; add a real public host only after review. Corporate domains are not approved merely
because their website is public. Keep integration endpoints generic and examples synthetic.
The exact GitHub merge-bot email is approved for generated commit metadata; this does
not approve other addresses at its domain.

Institution fingerprints use SHA-256 of NFKC-normalized, case-folded ASCII letters/digits,
plus the normalized length. The scanner hashes sliding windows, detecting names embedded in
domains, longer identifiers, or punctuation-separated text. Fingerprints avoid committing the
literal names; they do not hide easily guessed names from dictionary attacks, so real
fingerprints are never committed. The public policy holds only a placeholder. The scanner adds
a JSON list of `{"length", "sha256"}` entries from the `DISCLOSURE_PRIVATE_FINGERPRINTS`
secret in the `disclosure` GitHub environment. Restrict deployments to the `main` branch
with admin bypass disabled. Do not store this secret at repository scope. The protected
workflow can scan fork or Dependabot commits without giving those workflows the secret.
Branch writers should be trusted to publish GitHub Actions commit statuses.

Use `python3 scripts/configure-disclosure-secret.py --local` with an approved input to
rotate the environment value. A GitHub-side transfer requires the source workflow to be
reviewed against the environment recipient key before dispatch.
The local `scripts/check-disclosure.sh` reads fingerprints from
`~/.config/disclosure/private-fingerprints.json` (or
`DISCLOSURE_PRIVATE_FINGERPRINTS_FILE`) and warns when it is absent. Do not submit the original values to a
public issue, PR discussion, workflow variable, test fixture, or scan log.

Private paths (`docs`, `logs`, `outputs`, `inputs`, tool caches, real environment files, key
material, and history bundles) are blocked independently of `.gitignore`. Use generic source
assets under a skill's established directories. Ordinary public text is scanned, including
tests; test fixtures assemble prohibited examples only in disposable repositories.

## Coverage and response

Before changing visibility, dispatch **Protected Disclosure** on main. The manual run
scans the advertised Git refs and retained repository metadata, PRs, issues, release notes,
and Actions logs using the private fingerprints. Review the public scanner results as well.
Wikis, deleted server-retained objects, other clones, and ignored local evidence are
outside this run. Discussions and retained assets require separate review. Unknown institutional names, semantic disclosures, novel secret
formats, and encoded/steganographic content still require human review. Reviewed binary
approvals are not OCR or content analysis.

If a credential reaches a remote, revoke or rotate it before history cleanup. Remove
institutional data from every affected ref and address hosted copies separately. Avoid
echoing the finding into CI logs or a public issue. Use a private reporting channel with
the repository owner; no hosted reporting channel has been configured for the new repository.
