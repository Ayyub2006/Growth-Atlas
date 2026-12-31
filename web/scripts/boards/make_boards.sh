#!/usr/bin/env bash
# Rebuild web/components/tpl/boards/*.tsx and web/app/boards.css from Nash's reference boards (bind -> convert -> scope).
set -euo pipefail
S=$(dirname "$0"); D=$S/../artifact-files/f4d09f3b-8e0a-4b44-98db-b16f518b6971/project; W=/root/wt-release/web
cd "$S"
for b in "$@"; do
  python3 bind.py "$D/$b.dc.html" "$b.bound.html" "$b"
  python3 board2tsx.py "$b.bound.html" "$b" > "$b.tsx"
done
python3 scope.py Main State City Area > boards.css 2>/dev/null || true
F="s/'Space Grotesk',Inter,sans-serif/var(--serif)/g; s/Inter,system-ui,sans-serif/var(--sans)/g; s/Inter,sans-serif/var(--sans)/g"
for b in "$@"; do sed -e "$F" "$b.tsx" > "$W/components/tpl/boards/$b.tsx"; done
