#!/usr/bin/env sh
set -eu
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.twopc"
TEMPLATE="$SCRIPT_DIR/traefik/dynamic-services.template.yml"
OUT_DIR="$SCRIPT_DIR/traefik/dynamic"
OUT_FILE="$OUT_DIR/dynamic-services.yml"

read_env_value() {
  key="$1"
  grep -E "^[[:space:]]*$key=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f 2- | sed 's/^"//; s/"$//; s/^'"'"'//; s/'"'"'$//'
}

[ -f "$ENV_FILE" ] || { echo "Fichier manquant: $ENV_FILE" >&2; exit 1; }
[ -f "$TEMPLATE" ] || { echo "Template manquant: $TEMPLATE" >&2; exit 1; }
PC1_IP="$(read_env_value PC1_IP)"
PC2_IP="$(read_env_value PC2_IP)"
mkdir -p "$OUT_DIR"
sed "s/__PC1_IP__/$PC1_IP/g; s/__PC2_IP__/$PC2_IP/g" "$TEMPLATE" > "$OUT_FILE"
echo "Traefik dynamic config generated: $OUT_FILE"
