#!/usr/bin/env bash
# Envoie le code sur le serveur puis reconstruit les conteneurs.
# Les données (data/, backups/, .env) ne partent jamais.
#
#   SERVER_IP=203.0.113.10 ./scripts/deploy.sh        # déploie
#   SERVER_IP=203.0.113.10 ./scripts/deploy.sh -n     # essai à blanc (rien n'est envoyé)
set -euo pipefail

: "${SERVER_IP:?Définir SERVER_IP, par exemple : SERVER_IP=203.0.113.10 ./scripts/deploy.sh}"
KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_USER="${SSH_USER:-deploy}"
DEST="${DEST:-pointage}"

# Jamais --delete : il effacerait sur le serveur les dossiers exclus ici, donc les données.
rsync -avz "$@" -e "ssh -i $KEY" \
  --exclude '/.venv' --exclude '/.git' --exclude '__pycache__' --exclude '.pytest_cache' \
  --exclude '/data' --exclude '/backups' --exclude '/.env' \
  ./ "$SSH_USER@$SERVER_IP:~/$DEST/"

if [[ " $* " != *" -n "* ]]; then
  ssh -i "$KEY" "$SSH_USER@$SERVER_IP" "cd ~/$DEST && docker compose up -d --build && docker compose ps"
fi
