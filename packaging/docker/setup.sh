#!/bin/sh
# Run from the downloaded deployment directory; no elevated privileges required.
set -eu
cd "$(dirname "$0")"
if [ -e .env ]; then
  echo 'Le fichier .env existe déjà. Il est conservé ; consultez le guide pour modifier le dongle.' >&2
  exit 1
fi
if [ "$#" -gt 1 ]; then
  echo 'Usage : sh setup.sh [/dev/serial/by-id/IDENTIFIANT_DU_DONGLE]' >&2
  exit 1
fi
device=${1:-}
gid=
if [ -n "$device" ]; then
  if [ "$(uname -s)" != Linux ]; then
    echo 'La configuration USB automatique nécessite Docker Engine sur Linux.' >&2
    exit 1
  fi
  case "$device" in
    /dev/serial/by-id/*) ;;
    *) echo 'Utilisez le chemin stable /dev/serial/by-id/ du dongle.' >&2; exit 1 ;;
  esac
  # Restrict values to Compose-safe characters before saving environment values.
  case "$device" in
    *[!a-zA-Z0-9/_.:-]*) echo 'Chemin USB non pris en charge.' >&2; exit 1 ;;
  esac
  if [ ! -c "$device" ]; then
    echo 'Dongle introuvable : branchez-le sur la machine qui exécute Docker.' >&2
    exit 1
  fi
  gid=$(stat -Lc '%g' "$device")
fi
umask 077
# noclobber prevents accidentally replacing an existing configuration.
set -C
{
  sed '/^ZIGBEE_DEVICE=/d; /^ZIGBEE_GID=/d' env.example
  if [ -n "$device" ]; then
    printf '\nZIGBEE_DEVICE=%s\nZIGBEE_GID=%s\nCOMPOSE_FILE=compose.yaml:compose.zigbee.yaml\n' "$device" "$gid"
  fi
} > .env
echo 'Configuration créée. Lancez : docker compose up -d'
echo 'Interface : http://localhost:8080 — Capteurs pour associer les sondes.'
