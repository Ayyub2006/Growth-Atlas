#!/usr/bin/env bash
# One-time VPN credential setup. Run it yourself in the terminal: `! make vpn-setup` (credentials are typed hidden and never printed or logged).
# Writes OPENVPN_USER / OPENVPN_PASSWORD / VPN_SERVER_COUNTRIES / ATLAS_VPN_PROXY_URL into engine/.env (mode 600), starts the tunnel and verifies a US exit.
set -euo pipefail
cd "$(dirname "$0")/.."
ENV_FILE="${ENV_FILE:-.env}"

read -rp "Privado VPN username: " vpn_user
read -rsp "Privado VPN password (hidden): " vpn_pass
echo
[ -n "$vpn_user" ] && [ -n "$vpn_pass" ] || { echo "both username and password are required" >&2; exit 1; }
case "$vpn_user$vpn_pass" in *$'\n'*|*"'"*) echo "username/password must not contain a single quote or a line break" >&2; exit 1 ;; esac

touch "$ENV_FILE"; chmod 600 "$ENV_FILE"
tmp="$(mktemp)"; chmod 600 "$tmp"
grep -v -E '^(OPENVPN_USER|OPENVPN_PASSWORD|VPN_SERVER_COUNTRIES|ATLAS_VPN_PROXY_URL)=' "$ENV_FILE" > "$tmp" || true
{
  echo "OPENVPN_USER='$vpn_user'"        # single-quoted: literal for shells and docker compose, so ; & ( ) $ # are safe
  echo "OPENVPN_PASSWORD='$vpn_pass'"
  echo "VPN_SERVER_COUNTRIES=USA"
  echo "ATLAS_VPN_PROXY_URL=http://127.0.0.1:8888"
} >> "$tmp"
mv "$tmp" "$ENV_FILE"; chmod 600 "$ENV_FILE"
echo "saved to $ENV_FILE (mode 600)"

[ "${VPN_NO_START:-0}" = "1" ] && exit 0
export OPENVPN_USER="$vpn_user" OPENVPN_PASSWORD="$vpn_pass" VPN_SERVER_COUNTRIES=USA  # from memory: the file is never sourced
unset vpn_user vpn_pass
make vpn-up
echo "waiting for the tunnel (up to 2 minutes)..."
for _ in $(seq 1 24); do
  country="$(curl -s -m 15 -x http://127.0.0.1:8888 https://ipinfo.io/country || true)"
  case "$(echo "$country" | tr '[:upper:]' '[:lower:]')" in
    us*) echo "VPN is up: exit country = $country"; exit 0 ;;
  esac
  sleep 5
done
echo "VPN did not come up with a US exit; check: docker logs atlas-vpn --tail 30" >&2
exit 1
