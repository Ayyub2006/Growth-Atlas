# growthatlas.in: how the public domain goes live (prepared 2026-11-25, NOT applied)

Nash registered growthatlas.in and approved the server changes. DNS is done and verified: `growthatlas.in` and `www.growthatlas.in` are A records to 13.140.240.50 (ucrscraper, vmi3710203); nothing else uses ports 80/443 there (the Lead Engine's hostname points to a different server). The repo's own rule still holds: no public routing before `deploy/launch_check.sh` reports READY, and no server change during the 23:07 UTC deploy window (the deploy rebuilds the stack from the repo, so a hand edit on the box would be overwritten).

Prepared on branch `platform/growthatlas-domain` (not merged, not deployed):
- `deploy/Caddyfile`: the site is a snippet used by `:8088` (SSH tunnel, unchanged behaviour) and by `growthatlas.in` (automatic HTTPS plus HSTS); `www` redirects to the apex. `/admin` stays limited to `ADMIN_ALLOW_IPS` and a login on the public host too.
- `platform/docker-compose.yml`: publishes 80, 443 and 443/udp, adds the persistent `caddy_data` volume for the certificate.

WARNING (Codex preflight, 22:55 UTC): the public host block serves as soon as this branch is deployed AND ports 80/443 are open, whatever `PUBLIC_LAUNCH` says; that variable only drives the app's own indexing behaviour. So merging or deploying this branch IS the go-live act. Keep step 1 (launch_check READY) before the merge, never after, and open the firewall last (step 3) so nothing answers publicly until everything else is verified over the tunnel.

Apply, in this order, only after the 23:07 release and its gates finish:
1. Run `deploy/launch_check.sh`. Not READY means stop and report which checks fail; going public with the range-only migration unapplied or checks failing would show "Tracking" and unverified pages.
2. Validate the Caddyfile on the server: `docker run --rm -v <repo>/deploy/Caddyfile:/etc/caddy/Caddyfile:ro caddy:2.8-alpine caddy validate --config /etc/caddy/Caddyfile` (not yet run: no caddy image locally).
3. Open the firewall: `ufw allow 80/tcp`, `ufw allow 443/tcp`, `ufw allow 443/udp` (ufw is active with no 80/443 rule today).
4. Deploy the branch through `deploy/deploy.sh` (it refuses 14:00-23:00 UTC). Set `SITE_URL=https://growthatlas.in` in the stack's environment so canonicals, sitemap and robots use the domain, and `PUBLIC_LAUNCH=true` only when step 1 was READY.
5. Check: `https://growthatlas.in/healthz` returns ok with a valid certificate, `/admin` from a non-allow-listed address returns 403, `http://` redirects to https, www redirects to the apex, then run `/canary`.

Rollback: set `PUBLIC_LAUNCH=false`, redeploy the previous Caddyfile and compose (loopback-only), `ufw delete allow 80/tcp` (and 443 tcp and udp). DNS can stay; with no listener the domain simply does not answer.

## Update 2026-11-26 (01:20 UTC): temporary edge and port variables
A separate container `growthatlas-edge` (caddy 2.8, host network, `/opt/growthatlas-edge/Caddyfile`) already serves https://growthatlas.in in front of the preview Caddy (noindex header, /admin 403) so the site was reachable before release 2. Because it holds host ports 80/443, the compose file now publishes the stack Caddy on loopback spare ports by default (`EDGE_BIND`, `EDGE_HTTP`, `EDGE_HTTPS`, defaults 127.0.0.1, 8081, 8444). Swap to the repo Caddyfile at go-live, in this order, after `launch_check.sh` is READY:
1. In `/opt/realty-atlas/platform/.env` set `SITE_URL=https://growthatlas.in`, `PUBLIC_LAUNCH=true`, `EDGE_BIND=0.0.0.0`, `EDGE_HTTP=80`, `EDGE_HTTPS=443`.
2. `docker stop growthatlas-edge` then `docker compose -p realty-atlas up -d caddy web` (about a minute of downtime; the certificate is re-requested into `caddy_data`; Let's Encrypt limits allow it).
3. Verify TLS, `/healthz`, outside `/admin` 403, www and http redirects, a real browser, then `docker rm growthatlas-edge`.
Rollback: restore the three values, `docker compose up -d caddy web`, `docker start growthatlas-edge`.
