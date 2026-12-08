# Sync a repository fleet

Keep one reviewed inventory of receiving repositories. Each entry names its GitHub identity,
a checkout path relative to an explicit workspace, and optional host check argument arrays:

```json
{
  "schema": "skill-sync-fleet/v1",
  "upstream": "https://github.com/orenlion1/workflow-skills",
  "repositories": [
    {"repository": "example/service", "path": "service", "checks": [["bash", "scripts/check.sh"]]}
  ]
}
```

`fleet check` reports each repository independently. `--clone-missing` permits fresh clones
under that workspace for checks or plans; existing checkouts and branches are preserved.
Inventory paths must be unique, contained, non-symlink paths and match their origin remotes.
No discovery result automatically becomes an authorized write target.

```sh
python3 skills/skill-sync/scripts/skill_sync.py fleet check --inventory fleet.json --workspace /checkouts
python3 skills/skill-sync/scripts/skill_sync.py fleet plan --inventory fleet.json --workspace /checkouts > /private/reviewed-plan.json
python3 skills/skill-sync/scripts/skill_sync.py fleet apply --inventory fleet.json --workspace /checkouts --plan /private/reviewed-plan.json --apply --run-checks
```

Review every plan result and its exact release/commit before applying. Apply revalidates the
inventory, receiving Git identity, clean HEAD/state and package preview, then uses the exact
reviewed release even if a newer one appears. Drift, source errors and failed host checks are
reported per repository and never treated as current. A check failure leaves the applied
files available for review; it does not revert unrelated work or create a commit. The fleet
is not one transaction: successful repositories remain applied if another fails.

Checks run only with `--run-checks`, from the receiver, as explicit argument arrays without a
shell. They are host-owned code and need the caller's authorization. Output reports their exit
codes and withholds raw output. The tool never commits, pushes, merges, deploys or publishes.
An agent may deliver each reviewed change through that host's separately authorized process.

## Offline consumer CI

`verify --repository /target` compares each carried package's files and executable modes with
its local lock, rejecting undeclared drift and duplicate ownership without contacting upstream.
Declared adaptations remain explicit exceptions. Offline checking does not authenticate a
publisher or prove freshness; use online check for those questions.

Hosts that do not carry the updater can vendor the standalone `scripts/verify.py` from a
reviewed Skill Sync release as `scripts/verify-skill-locks.py`, keeping its MIT attribution.
Run it in ordinary CI with `--repository .`; it needs only Python's standard library.

## Scheduled discovery

Run `fleet check --clone-missing` in a new private temporary workspace on each scheduled run.
Save its JSON report and propagate exit 1 (unknown/error), 4 (drift), or 3 (update available).
No update is applied by a freshness schedule. Private-source and private-receiver access must
use an already authorized identity; never silently substitute the scheduler's repository token.
On a signed-in workstation, the existing GitHub CLI login can perform these reads without
copying its credentials into a workflow or another repository.
