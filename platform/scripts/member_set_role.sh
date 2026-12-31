#!/usr/bin/env bash
# Make a registered member an admin (or back to a member). Run from the VPS operator's shell; there is no web route that does this.
# Usage: member_set_role.sh <email> [admin|member]   (the member is signed out everywhere; an admin sets up an authenticator at the next sign-in)
# The PII key is read on the server from /opt/realty-atlas/platform/.env and goes to psql on stdin, never on a command line or into a log.
set -euo pipefail
EMAIL="${1:?usage: member_set_role.sh <email> [admin|member]}"; ROLE="${2:-admin}"
case "$ROLE" in admin|member) ;; *) echo "role must be admin or member" >&2; exit 2;; esac
[[ "$EMAIL" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+$ ]] || { echo "not an email address" >&2; exit 2; }
REMOTE='set -a; . /opt/realty-atlas/platform/.env; set +a
{ printf "SELECT set_config(\047atlas.pii_key\047, \047%s\047, false);\n" "$ATLAS_PII_KEY"; cat; } | docker exec -i realty-atlas-db-1 psql -U atlas -d atlas -At -v ON_ERROR_STOP=1'
printf "SELECT members.cli_set_role('%s', '%s');\n" "$EMAIL" "$ROLE" | ssh -o BatchMode=yes ucrscraper "$REMOTE" | tail -1 \
  | sed 's/^t$/done: role set/; s/^f$/no change: no active member with that address/'
