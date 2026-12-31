# Email via Mailgun (decision Nash 2026-11-25)

Email for Realty Atlas goes through AutomationOwl's existing Mailgun account. SMS is undecided and has no provider
(phone OTP is mandatory, so launch check 6b stays NOT OK until one exists).

## How it works
- `ATLAS_MAIL_TRANSPORT=mailgun` selects `accounts/mailgun.py` (HTTP API, basic auth `api:KEY`, 3 attempts with 1 s / 2 s
  backoff, then the outbox worker retries the row up to 5 passes). Missing env fails closed by variable NAME; there is no file fallback.
  The API also refuses to start without `MAILGUN_WEBHOOK_SIGNING_KEY` when mailgun is selected.
- The send passes `v:atlas_outbox_id` and the RFC 8058 `h:List-Unsubscribe*` headers; the Mailgun message id is stored on the
  outbox row as status `accepted`. A provider 200 is NOT a receipt.
- `POST /api/v1/webhooks/mailgun` (migration 0035): HMAC-SHA256(timestamp+token), constant-time, 5 min window, token replay -> 409,
  bad signature -> 401, failed-verification rate limit -> 429. Only a signed `delivered` event becomes an
  `accounts.delivery_receipt` row (no address stored). Test-mode events (code 650 or a test-mode flag) are ignored.
- Suppression (`accounts.email_suppression`, applied in `outbox_take`): `unsubscribed` blocks the weekly digest only;
  `complained` blocks digest and alert confirmations but not an explicitly requested login link; a permanent failure
  (hard bounce) blocks all email to that account.
- `deploy/launch_check.sh` 6a = email receipt in the last 30 days, 6b = `sms` / `phone_otp` receipt. Tests: `platform/tests/test_mailgun.py`,
  `deploy/test_launch_mail.sh` (compose host).

## Nash to-do
1. Choose the sending domain: a separately verified Realty Atlas sending subdomain (e.g. `mg.<public domain>`) is needed before
   public launch. An AutomationOwl sender is acceptable only for private tests, and only if Nash wants that From brand.
2. In the Mailgun dashboard add the domain and publish the SPF, DKIM (and tracking CNAME / MX if wanted) records it shows; wait for "verified".
3. Put these in the server's `platform/.env` (never in git): `ATLAS_MAIL_TRANSPORT=mailgun`, `MAILGUN_API_KEY`, `MAILGUN_DOMAIN`,
   `MAILGUN_REGION` (us|eu), `MAILGUN_FROM`, `MAILGUN_WEBHOOK_SIGNING_KEY`.
4. Once the public domain exists, register `https://<public domain>/api/v1/webhooks/mailgun` for the events delivered, failed,
   complained and unsubscribed.
5. Send one real sign-in email to a mailbox you own; check 6a turns OK after the `delivered` webhook arrives.
