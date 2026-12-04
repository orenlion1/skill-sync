# Skill Sync

A private, dependency-free tool for publishing and adopting versioned carried skills.
Canonical skills stay with their source owners. Receiving repositories choose packages,
review updates and retain their own configuration and workflows.

## Skill philosophy

Root files route work to one owning skill. Source distribution, adoption and updating belong
to [Skill Sync](skills/skill-sync/SKILL.md); ownership audits belong to the carried
[Skill Ownership](skills/skill-ownership/SKILL.md). Neither activates a distributed workflow.

## Quick start

Use Python 3.10+ and Git. Clone this private repo using existing GitHub access and select a
reviewed release tag. From that checkout:

```sh
python3 skills/skill-sync/scripts/skill_sync.py adopt --repository /target/repo --upstream https://github.com/orenlion1/investigation-skills --skill profile-manager
```

Review the JSON preview, then repeat with `--apply` to install. Profile Manager needs the
receiving repo's own Resources template (`--template` or `profile-manager.json`); adoption
copies no investigation template or policy. See the
[distribution contract](skills/skill-sync/references/distribution.md) for catalog format,
bootstrap, pin identity, adaptations, status codes, upgrades and failure limits.

```sh
python3 skills/skill-sync/scripts/skill_sync.py check --repository /target/repo --upstream https://github.com/orenlion1/investigation-skills
python3 skills/skill-sync/scripts/skill_sync.py update --repository /target/repo --upstream https://github.com/orenlion1/investigation-skills
bash scripts/check.sh
bash scripts/run-skill-quality-gate.sh
```

The source must have a released catalog; versions predating catalog support cannot be adopted.
Git tags and published GitHub Releases are distinct: the CLI accepts validated stable Git tags.

## Releases and security

[VERSIONING.md](VERSIONING.md) owns protected releases. Tests, Skill Quality Gate, Secret scan
and Institutional data gate PRs. Workflows use pinned Actions and read-only default tokens.
Report vulnerabilities through [SECURITY.md](SECURITY.md). This is a private source release,
not an npm publication. External source catalogs retain their own licenses and access rules.
