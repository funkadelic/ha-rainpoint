#!/usr/bin/env bash
# Pre-commit Vale hook: fail on any alert, since vale itself exits 0 on warnings and suggestions.
set -uo pipefail

# The Slop package is synced, not committed; re-sync when the Packages line changes.
want=$(grep '^Packages' .vale.ini)
if [[ ! -d .vale/Slop || "$(cat .vale/.synced 2>/dev/null)" != "$want" ]]; then
    vale sync >/dev/null || exit 1
    printf '%s' "$want" > .vale/.synced
fi

out=$(vale --output=line -- "$@") || { printf '%s\n' "$out"; exit 1; }
[[ -z "$out" ]] || { printf '%s\n' "$out"; exit 1; }
