# Publication security

This repository contains reusable skills and synthetic examples. Investigation inputs,
reports, telemetry, customer or patient records, credentials, and institutional identifiers
must stay outside published Git objects. A clean scan is evidence for the configured rules,
not proof that arbitrary prose or encoded data contains no confidential information.

## Reporting a vulnerability

Report vulnerabilities privately through GitHub's private vulnerability reporting: open the
repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue,
pull request or discussion, and do not include credentials or institutional data in the report.

## Before the first push

CI runs after GitHub receives content. Scan locally before uploading any commit, branch, or
tag. After initializing the fresh repository, enable the checked-in pre-push hook:

```sh
git config --local core.hooksPath .githooks
bash scripts/check-disclosure.sh
```

Gitleaks **8.30.1**, Git, Bash, and Python 3.11+ must be available. The hook fails when a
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
  content and paths. A public repository's candidate job uses only the public policy
  and has no disclosure environment or private fingerprint input. Both jobs verify
  live visibility before scanning. The private job also requires a private event.
- **Private institutional data** also runs from protected main when the Security workflow
  completes, but only for a commit pushed to this repository: never for a fork or a pull
  request run, whose attacker-chosen text could turn a verdict into a guessing oracle. It
  scans that commit's Git objects and ref name with the `DISCLOSURE_PRIVATE_FINGERPRINTS`
  secret of the `disclosure` environment, restricted to `main`, discards the scanner's
  output, and posts only pass or fail. A fork contribution gets this status after a
  maintainer imports the reviewed commit into a branch here.

Require **Secret scan**, **Trusted institutional data**, **Private institutional data**, **Tests**, and
**Skill Quality Gate** on main and before stable tag creation. Give the tag rulesets
no bypass actors, so nobody can skip the checks or tag immutability. Do not add a tag
creation restriction: it can only admit a maintainer by logging a bypass. Require code-owner review for scanner, hook, and policy
changes. Workflows are the exception described in [Dependabot merges](#dependabot-merges), so review
any other contributor's workflow change yourself before merging it. Before publishing a GitHub Release, also require the tag-triggered verification
runs on its exact tag and SHA.

## Disclosure policy

[security/disclosure-policy.json](security/disclosure-policy.json) stores the reviewed public
URL hosts, public email domains, and institution fingerprints. Reserved example domains are
allowed; add a real public host only after review. Corporate domains are not approved merely
because their website is public. Keep integration endpoints generic and examples synthetic.
The GitHub merge-bot email and the
[documented GitHub SSH service identities](https://docs.github.com/en/authentication/troubleshooting-ssh/using-ssh-over-the-https-port)
are approved as exact values.

Institution fingerprints use SHA-256 of NFKC-normalized, case-folded ASCII letters and
digits, plus the normalized length. The scanner detects names in domains, longer
identifiers, and punctuation-separated text. Three-character aliases match contiguous
text or complete fragments separated by dots, hyphens, underscores, or inline
whitespace. The short-alias check excludes armored OpenPGP commit signature payloads.
The credential scan still covers the raw Git objects.

Keep real fingerprints out of Git. A guessable identifier can be inferred from its
digest or from an observable scan verdict. While the repository is private, the
protected scanner reads `{"length", "sha256"}` entries from the
`DISCLOSURE_PRIVATE_FINGERPRINTS` secret in the `disclosure` environment, restricted
to `main` with admin bypass disabled. Keep branch write access limited to maintainers
trusted to publish GitHub Actions commit statuses.

Use `python3 scripts/configure-disclosure-secret.py --local` with an approved input to
rotate the environment value. A GitHub-side transfer requires the source workflow to be
reviewed against the environment recipient key and checked-in wheel hashes before
dispatch. Update previously prepared source workflows through protected review before
the next transfer. Both provisioning paths require a private destination repository.
The local `scripts/check-disclosure.sh` reads fingerprints from
`~/.config/disclosure/private-fingerprints.json` (or
`DISCLOSURE_PRIVATE_FINGERPRINTS_FILE`) and warns when it is absent; a local copy is never a
prerequisite for pushing, merging or releasing, because **Private institutional data** holds
the private coverage. On this public repository, set that environment secret in GitHub's
settings or API; the provisioning helpers above serve private destinations only. Do not submit the original values to a
public issue, PR discussion, workflow variable, test fixture, or scan log.

Private paths (`docs`, `logs`, `outputs`, `inputs`, tool caches, real environment files, key
material, and history bundles) are blocked independently of `.gitignore`. Use generic source
assets under a skill's established directories. Ordinary public text is scanned, including
tests; test fixtures assemble prohibited examples only in disposable repositories.

## Coverage and response

Before changing visibility, dispatch **Protected Disclosure** on main while the repository is
private. Require a passing private preflight with the approved local policy as well. Review
any differences before proceeding. The manual workflow scans advertised Git refs and checks
retained repository metadata, PRs, issues, release notes, and Actions logs for private
fingerprints. Scan those hosted inputs for credentials separately. Retained logs will become
public, including private policy verdicts from older runs. Review that history and remove
sensitive hosted copies before cutover. After the change, private fingerprint checks continue only through **Private
institutional data**, which judges maintainer-pushed commits and publishes no detail.

Wikis, deleted server-retained objects, other clones, and ignored local evidence are
outside the manual scan. Discussions and retained assets require separate review.
Unknown names, semantic disclosures, novel secret formats, and encoded content require
human review. Reviewed binary approvals authorize specific bytes and paths.

If a credential reaches a remote, revoke or rotate it before history cleanup. Remove
institutional data from every affected ref and address hosted copies separately. Avoid
echoing the finding into CI logs or a public issue. Report it privately as described in
[Reporting a vulnerability](#reporting-a-vulnerability).

## GitHub text and code scanning

[GitHub text](.github/workflows/github-text.yml) scans pull request, issue and comment text
from the owner and collaborators. New issues and comments are scanned as they arrive. A sweep of
all text, including reviews and releases, runs after each pull request's **Security** run and
daily, which is when an edited pull request description is rescanned. The workflow runs
`main`'s scanner in the protected `disclosure` environment, never checks out pull request
code and never logs what matched. Text from anyone else is skipped, so nobody can test guesses
against the private fingerprints. GitHub publishes text before this scan runs, so treat it as
detection, not prevention. To locate a finding, run
`scripts/scan-github-text.py --repository OWNER/REPO --show-locations` locally.

[CodeQL](.github/workflows/codeql.yml) scans the workflows and code on every pull request, on `main`
and weekly. Keep GitHub's CodeQL default setup off: it skips Dependabot pull requests and rejects
this workflow's results. The **Require CodeQL** ruleset blocks a merge
to `main` until CodeQL has analyzed the change, and while it adds an error-level alert or a
security alert rated high or critical. Dismiss a false positive on GitHub with a reason. Remove
the ruleset before making the repository private, because CodeQL may stop running there.

The workflow runs `security-and-quality` for every configured language. The
[Python queries](.github/codeql) also flag functions above 15 cognitive complexity
points and nontrivial strings used at least three times in one file. Both report
errors so the existing CodeQL rule blocks new alerts on pull requests. Review
existing alerts separately. Keep default setup off while this workflow uploads
analysis results.

Replacement refs, local secret files and any Gitleaks version other than 8.30.1 fail the scans.

## Dependabot merges

[Merge Dependabot updates](.github/workflows/merge-dependabot.yml) merges Dependabot pull requests
without a review once every check passes, including checks the branch rules don't require. It runs
only `main`'s own script, never pull request code, and refuses a pull request unless Dependabot
wrote every commit and GitHub signed it. A daily run fails, and GitHub emails the owner, when one
cannot merge. GitHub starts no push workflows for these merges, so the merged commit on `main` has
no checks of its own and cannot be tagged; a release needs its usual preparation pull request.
[CODEOWNERS](.github/CODEOWNERS) leaves the files Dependabot updates unowned for
this, including the workflows. Restore those owners before giving anyone else write access.
