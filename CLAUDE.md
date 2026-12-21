# Repository Policy

This document routes requests to their owners. Each owner holds its workflow, guidance, and verification; follow the owner rather than restating or overriding it here. Everything else here is policy that no owner covers, and where such a policy limits an owner, the limit holds.

## Routing

| Request | Owner |
| --- | --- |
| Publish packages, adopt, check or update carried skills, including `check upstream`, `get latest upstream`, `sync skills from upstream` and `get latest upstream; push and merge` | [Skill Sync](skills/skill-sync/SKILL.md) |
| Ownership audits and quality gate | [Skill Ownership](skills/skill-ownership/SKILL.md) |
| Repository releases | [Release It](skills/release-it/SKILL.md) |

## Required Dependencies

Use Python 3.10+, Git, Bash, Node.js 22+, GitHub CLI and Gitleaks. Required user-scoped
setup is authorized within the global tooling safeguards. Report changes and versions.

## CodeGraph

Run `codegraph init` at the verified root before inspection; use `codegraph explore` before
source searches and reads. Keep generated `.codegraph/` local and unstaged.

## Skill Quality Gate

After changing a skill or eval, run `scripts/run-skill-quality-gate.sh`. Every skill needs
3 positive triggers, 2 negatives and a behavioral eval. Model execution is opt-in.

## Policy Synchronization

Keep AGENTS.md and CLAUDE.md byte-identical. Never weaken gates or overwrite unrelated work.
