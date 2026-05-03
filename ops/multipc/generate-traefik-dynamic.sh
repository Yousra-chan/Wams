#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env.multipc"
TEMPLATE="$SCRIPT_DIR/traefik/dynamic-services.template.yml"
OUTPUT="$SCRIPT_DIR/traefik/dynamic/services.yml"

read_env_value() {
  key="$1"
  grep -E "^[[:space:]]*$key=" "$ENV_FILE" | tail -n 1 | cut -d '=' -f 2- | sed 's/^\"//; s/\"$//; s/^'\''//; s/'\''$//'
}

if [ ! -f "$ENV_FILE" ]; then
  echo "Fichier manquant: $ENV_FILE"
  echo "Copiez .env.multipc.example vers .env.multipc puis renseignez les IP."
  exit 1
fi

PC1_IP="$(read_env_value PC1_IP)"
PC2_IP="$(read_env_value PC2_IP)"
PC3_IP="$(read_env_value PC3_IP)"

if [ -z "$PC1_IP" ] || [ -z "$PC2_IP" ] || [ -z "$PC3_IP" ]; then
  echo "PC1_IP, PC2_IP ou PC3_IP est manquant dans .env.multipc"
  exit 1
fi

mkdir -p "$(dirname "$OUTPUT")"
sed \
  -e "s/__PC1_IP__/$PC1_IP/g" \
  -e "s/__PC2_IP__/$PC2_IP/g" \
  -e "s/__PC3_IP__/$PC3_IP/g" \
  "$TEMPLATE" > "$OUTPUT"

echo "Configuration Traefik générée : $OUTPUT"
echo "PC1=$PC1_IP, PC2=$PC2_IP, PC3=$PC3_IP"
