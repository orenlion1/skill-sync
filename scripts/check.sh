#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/release.py
python3 skills/skill-ownership/scripts/ownership.py check --repository .
python3 skills/skill-sync/scripts/skill_sync.py validate --source .
python3 -m compileall -q scripts skills tests
python3 -m unittest discover -s tests -v
cmp AGENTS.md CLAUDE.md
git diff --check
