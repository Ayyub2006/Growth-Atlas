#!/usr/bin/env bash
# Integration test for launch_check item 6 (provider-confirmed email + SMS) in a THROWAWAY database.
# Run on the compose host: deploy/test_launch_mail.sh. Email needs a signed Mailgun `delivered` receipt;
# a send that merely returned 200 is not one; SMS stays required, so 6 is never fully OK until an SMS provider exists.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
P="${COMPOSE_PROJECT:-realty-atlas}"
ok=0
db() { docker exec "${P}-db-1" psql -U atlas -d "$1" -Atq -c "$2"; }
drop() { db postgres "drop database if exists $1 with (force)" >/dev/null; }
D="lm_$$"; T="$(mktemp -d)"
trap 'drop "$D"; rm -rf "$T"' EXIT
db postgres "create database $D" >/dev/null
( cd "$ROOT/platform" && docker compose -p "$P" run --rm -T jobs sh -c "DATABASE_URL=\"postgresql://atlas:\$ATLAS_PG_PASSWORD@db:5432/$D\" atlas-platform migrate-db" >/dev/null 2>&1 )
echo "ATLAS_MAIL_TRANSPORT=mailgun" > "$T/env_mg"; echo "ATLAS_MAIL_TRANSPORT=file" > "$T/env_file"
check() { LAUNCH_ENV_FILE="$1" LAUNCH_DB="$D" LAUNCH_SKIP_DB=1 PERF_JSON=/nonexistent GEO_FILE=/nonexistent REVISION_FILE=/nonexistent "$ROOT/deploy/launch_check.sh" 2>&1 | grep -E "^(OK|NOT OK) +6"; }
expect() { local name="$1" pat="$2" out="$3"; if printf '%s' "$out" | grep -qE "$pat"; then echo "PASS  $name"; else echo "FAIL  $name"; printf '%s\n' "$out" | sed 's/^/      /'; ok=1; fi; }

out="$(check "$T/env_file")"
expect "dev stub transport names both channels" "NOT OK  6 messaging.*email AND sms" "$out"

out="$(check "$T/env_mg")"
expect "no receipts: email NOT OK" "^NOT OK  6a email: .*: 0 " "$out"
expect "no receipts: sms NOT OK" "^NOT OK  6b sms: .*: 0 " "$out"

db "$D" "insert into accounts.outbox(kind, channel, subject, provider, provider_message_id, delivery_status, sent_at)
         values ('login', 'email', 's', 'mailgun', 'm1@mg.example.test', 'accepted', now())" >/dev/null
out="$(check "$T/env_mg")"
expect "a provider 200 (accepted) alone is still NOT OK" "^NOT OK  6a email: .*: 0 " "$out"

db "$D" "insert into accounts.delivery_receipt(outbox_id, channel, kind, provider, provider_message_id, event, confirmed_at, raw_event_hash)
         values (1, 'email', 'login', 'mailgun', 'old@mg.example.test', 'delivered', now() - interval '31 days', '\x00')" >/dev/null
out="$(check "$T/env_mg")"
expect "a 31-day-old receipt does not count" "^NOT OK  6a email: .*: 0 " "$out"

db "$D" "insert into accounts.delivery_receipt(outbox_id, channel, kind, provider, provider_message_id, event, confirmed_at, raw_event_hash)
         values (1, 'email', 'login', 'mailgun', 'm1@mg.example.test', 'delivered', now(), '\x01')" >/dev/null
out="$(check "$T/env_mg")"
expect "a delivered email receipt makes the email part OK" "^OK      6a email: .*: 1 " "$out"
expect "SMS is still NOT OK without an SMS receipt" "^NOT OK  6b sms: .*: 0 " "$out"

db "$D" "insert into accounts.delivery_receipt(outbox_id, channel, kind, provider, provider_message_id, event, confirmed_at, raw_event_hash)
         values (2, 'sms', 'otp', 'sms-provider', 's0', 'delivered', now(), '\x02')" >/dev/null
out="$(check "$T/env_mg")"
expect "an sms receipt of kind 'otp' (not the outbox kind) does NOT count" "^NOT OK  6b sms: .*: 0 " "$out"

db "$D" "insert into accounts.delivery_receipt(outbox_id, channel, kind, provider, provider_message_id, event, confirmed_at, raw_event_hash)
         values (3, 'sms', 'phone_otp', 'sms-provider', 's1', 'delivered', now(), '\x03')" >/dev/null
out="$(check "$T/env_mg")"
expect "positive control: an sms phone_otp receipt makes 6b OK" "^OK      6b sms: .*: 1 " "$out"
exit $ok
