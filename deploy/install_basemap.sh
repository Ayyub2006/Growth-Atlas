#!/usr/bin/env bash
# Basemap for Caddy: /opt/realty-atlas/tiles/basemap.pmtiles (bind-mounted read-only; served with range requests).
#   deploy/install_basemap.sh                      status only; exit 0 even when absent (the map falls back to boundaries)
#   deploy/install_basemap.sh /path/file.pmtiles   link it in; skipped when its sha256 equals the current one; the
#                                                  previous link is kept as basemap.pmtiles.prev
# deploy.sh calls it with $BASEMAP_SRC (optional), so a fresh checkout never silently runs with an unnoticed empty slot.
set -eu
DEST="$(cd "$(dirname "$0")/.." && pwd)/tiles"
CUR="$DEST/basemap.pmtiles"
sha() { sha256sum "$1" | cut -d' ' -f1; }
if [ -z "${1:-}" ]; then
  if [ -s "$CUR" ]; then echo "basemap: present ($(readlink -f "$CUR"), sha256 $(sha "$CUR" | cut -c1-16)...)"; else echo "basemap: ABSENT, maps use the boundary-only fallback"; fi
  exit 0
fi
SRC="$1"
[ -s "$SRC" ] || { echo "no such file: $SRC" >&2; exit 1; }
mkdir -p "$DEST"
if [ -s "$CUR" ] && [ "$(sha "$CUR")" = "$(sha "$SRC")" ]; then echo "basemap: unchanged (sha256 matches), skipped"; exit 0; fi
[ -e "$CUR" ] && mv "$CUR" "$DEST/basemap.pmtiles.prev"
ln -s "$(readlink -f "$SRC")" "$CUR"
echo "basemap: installed $(readlink -f "$CUR")"
