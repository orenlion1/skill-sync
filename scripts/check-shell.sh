#!/usr/bin/env bash
# Run the pinned ShellCheck at its strictest severity on every tracked shell script.
set -euo pipefail
cd "$(dirname "$0")/.."

expected=0.12.0
actual="$(shellcheck --version | sed -n 's/^version: //p')"
if [ "$actual" != "$expected" ]; then
  printf 'ShellCheck %s is required; found %s\n' "$expected" "${actual:-none}" >&2
  exit 2
fi

shebang='^#!.*[/ ](ba|da|k)?sh([[:space:]]|$)'
files=()
while IFS= read -r -d '' file; do
  if [ ! -f "$file" ] || [ -L "$file" ]; then continue; fi
  first=''
  IFS= read -r first <"$file" || true
  if [[ "$file" == *.sh || "$first" =~ $shebang ]]; then files+=("$file"); fi
done < <(git ls-files -z)

if [ "${#files[@]}" -eq 0 ]; then
  echo 'No tracked shell scripts found' >&2
  exit 2
fi
shellcheck --severity=style -- "${files[@]}"
printf 'ShellCheck passed: %s scripts\n' "${#files[@]}"
