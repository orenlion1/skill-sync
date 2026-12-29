# Carrying

A downstream repository carries `skills/skill-ownership/` as a
[Skill Sync](https://github.com/orenlion1/skill-sync) package. Skill Sync verifies the
published release, writes the copy, and records it in a lock under `policy/skill-sync/`.
This repository publishes the package through its `skill-sync-catalog.json`. Skill Sync owns
adoption, updates, release verification and the lock format; this page covers only what the
ownership checks need from them.

## Adopt or update

Install Skill Sync first by following its README, then run its helper from the repository
root. Adopt and update preview by default; apply only the reviewed version and commit.

```sh
python3 skills/skill-sync/scripts/skill_sync.py adopt --repository . \
  --upstream https://github.com/orenlion1/skill-ownership --skill skill-ownership
python3 skills/skill-sync/scripts/skill_sync.py check --repository . \
  --upstream https://github.com/orenlion1/skill-ownership
python3 skills/skill-sync/scripts/skill_sync.py update --repository . \
  --upstream https://github.com/orenlion1/skill-ownership
```

`check` exits 0 when current and clean, 3 when a release is available, 4 on undeclared drift,
and 1 when it cannot decide. Skill Sync accepts a Skill Ownership release only when its
`Verify Release` and `Security` tag runs succeeded on the exact tag commit.

After an update, bring a copied agent fix workflow up to the carried template in the same
change. Skill Sync does not write outside the carried folder, so `ownership.py check` fails
until this is done:

```sh
python3 skills/skill-ownership/scripts/ownership.py workflows --repository . --update
```

## What the `workflow-copies` check enforces

It finds each file in `.github/workflows/` that sets the agent fix marker, including a renamed
one, and compares it with the carried `templates/workflows/skill-ownership-fix.yml`. The host
may choose action pins, `runs-on`, `python-version` and the opening comment; any other
difference fails. `--update` keeps those choices, except that it takes the template's opening
comment. It reuses commit pins from the host's workflows and names each action it could not pin.
A repository without a copy reports `not configured`. When the host needs different steps,
change the carried template, declare it in `local_adaptations` as below, then run the update.

## What the `lock` check enforces

`ownership.py check` requires exactly one lock in `policy/skill-sync/` whose `packages`
include `skill-ownership`. The lock's `version` must equal the carried `metadata.version`,
and every carried file must match the lock's SHA-256 and mode unless the lock declares it in
`local_adaptations`. The check reads only local files, so it runs offline in CI; whether a
newer release exists is Skill Sync's `check`.

Keep host-specific behavior outside the carried folder. If a file must differ, declare it
in the lock as `{"path": "skills/skill-ownership/<file>", "reason": "..."}`. A declared
file keeps its bytes across updates, so never declare `SKILL.md`: its `metadata.version`
must follow each release.

## Migrate a legacy pin

Releases up to 0.1.12 carried this skill with `policy/skill-ownership-pin.json` and an
`ownership.py sync` command. Both are retired; the check fails while the old pin exists.
Migrate in one reviewed change:

1. Confirm the legacy copy holds no undeclared change: compare `skills/skill-ownership/`
   with the pinned release's tree, and carry any intended difference forward by hand.
2. Delete `skills/skill-ownership/` and `policy/skill-ownership-pin.json` from the working
   tree. Skill Sync refuses to take over an unlocked folder, even with identical bytes.
3. Adopt the latest release with Skill Sync, as above, and apply the reviewed preview.
4. Reapply any intended difference and declare it in the new lock.
5. Run `ownership.py check`, update root-file routes that named the old sync, and deliver
   the change through the repository's normal review.
