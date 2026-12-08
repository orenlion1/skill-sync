#!/usr/bin/env bash
# Read-only discovery with the current user's existing gh authentication.
set -euo pipefail
inventory=${1:?Usage: check-fleet.sh /private/fleet.json}
repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
workspace=$(mktemp -d "${TMPDIR:-/tmp}/skill-sync-freshness.XXXXXXXX")
trap 'rm -rf -- "$workspace"' EXIT
exec_python=${SKILL_SYNC_PYTHON:-python3}
"$exec_python" "$repo_root/skills/skill-sync/scripts/skill_sync.py" fleet check \
  --inventory "$inventory" --workspace "$workspace" --clone-missing
